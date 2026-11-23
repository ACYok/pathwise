import json
from collections.abc import AsyncIterator

from sqlalchemy.orm import Session

from app.models.student_profile import StudentProfile, StudentProfileVersion
from app.prompts.profile import PROFILE_EXTRACTION_PROMPT, SYSTEM_PROMPT
from app.services import llm
from app.services.path_personalization import build_profile_resource_blueprint

_PROFILE_COMPLETE_MARKER = "[PROFILE_COMPLETE]"


def _trailing_marker_prefix_length(text: str) -> int:
    """返回 text 末尾与完成标记前缀重合的最长长度，用于流式时扣住不完整的标记。"""
    for size in range(min(len(_PROFILE_COMPLETE_MARKER) - 1, len(text)), 0, -1):
        if text.endswith(_PROFILE_COMPLETE_MARKER[:size]):
            return size
    return 0


async def profile_chat_stream(
    db: Session,
    user_id: int,
    history: list[dict],
    user_message: str,
) -> AsyncIterator[dict]:
    """Stream the profile interview and persist the completed student profile."""
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    for item in history[-20:]:
        messages.append(item)
    messages.append({"role": "user", "content": user_message})

    full_reply = ""
    buffer = ""
    async for token in llm.chat_stream(messages, temperature=0.7):
        full_reply += token
        buffer += token

        while (marker_at := buffer.find(_PROFILE_COMPLETE_MARKER)) >= 0:
            if marker_at:
                yield {"event": "token", "data": buffer[:marker_at]}
            buffer = buffer[marker_at + len(_PROFILE_COMPLETE_MARKER):]

        # 标记可能被拆在多个 token 中，末尾可能是标记的前缀，先扣住不发
        hold = _trailing_marker_prefix_length(buffer)
        if hold:
            if len(buffer) > hold:
                yield {"event": "token", "data": buffer[:-hold]}
            buffer = buffer[-hold:]
        elif buffer:
            yield {"event": "token", "data": buffer}
            buffer = ""

    if buffer:
        yield {"event": "token", "data": buffer}

    profile_complete = _PROFILE_COMPLETE_MARKER in full_reply
    reply_text = full_reply.replace(_PROFILE_COMPLETE_MARKER, "").strip()

    yield {"event": "done", "data": reply_text}

    if profile_complete:
        yield {"event": "status", "data": "Generating student profile and resource blueprint..."}

        dialog_text = _format_history(history, user_message, reply_text)
        try:
            profile_json = await llm.extract_json(
                PROFILE_EXTRACTION_PROMPT.format(dialog=dialog_text)
            )
        except (json.JSONDecodeError, KeyError):
            profile_json = _fallback_profile(reply_text)

        resource_blueprint = profile_json.get("resource_blueprint") or build_profile_resource_blueprint(profile_json)
        profile_json["resource_blueprint"] = resource_blueprint
        profile = _save_profile(db, user_id, profile_json)
        yield {
            "event": "profile",
            "data": {
                "id": profile.id,
                "user_id": profile.user_id,
                "major": profile.major,
                "grade": profile.grade,
                "knowledge_base": profile.knowledge_base,
                "learning_goal": profile.learning_goal,
                "learning_pace": profile.learning_pace,
                "cognitive_style": profile.cognitive_style,
                "weak_points": profile.weak_points,
                "resource_preference": profile.resource_preference,
                "resource_blueprint": resource_blueprint,
                "status": profile.status,
                "summary": profile_json.get("summary", ""),
            },
        }


def _format_history(history: list[dict], user_msg: str, assistant_reply: str) -> str:
    lines = []
    for item in history:
        role = "student" if item["role"] == "user" else "assistant"
        lines.append(f"{role}: {item['content']}")
    lines.append(f"student: {user_msg}")
    lines.append(f"assistant: {assistant_reply}")
    return "\n".join(lines)


def _has_profile_value(value: object) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    return True


_PROFILE_FIELDS = (
    "major",
    "grade",
    "knowledge_base",
    "learning_goal",
    "learning_pace",
    "cognitive_style",
    "weak_points",
    "resource_preference",
)


def _save_profile(db: Session, user_id: int, data: dict) -> StudentProfile:
    existing = db.query(StudentProfile).filter(StudentProfile.user_id == user_id).first()

    if existing:
        merged = {
            field: data.get(field) if _has_profile_value(data.get(field)) else getattr(existing, field)
            for field in _PROFILE_FIELDS
        }
        for field, value in merged.items():
            setattr(existing, field, value)
        resource_blueprint = data.get("resource_blueprint") or build_profile_resource_blueprint(merged)
        existing.resource_blueprint_json = json.dumps(resource_blueprint, ensure_ascii=False)
        existing.status = "completed"
        profile = existing
        is_update = True
    else:
        resource_blueprint = data.get("resource_blueprint") or build_profile_resource_blueprint(data)
        resource_blueprint_json = json.dumps(resource_blueprint, ensure_ascii=False)
        profile = StudentProfile(
            user_id=user_id,
            major=data.get("major"),
            grade=data.get("grade"),
            knowledge_base=data.get("knowledge_base"),
            learning_goal=data.get("learning_goal"),
            learning_pace=data.get("learning_pace"),
            cognitive_style=data.get("cognitive_style"),
            weak_points=data.get("weak_points"),
            resource_preference=data.get("resource_preference"),
            resource_blueprint_json=resource_blueprint_json,
            status="completed",
        )
        db.add(profile)
        db.flush()
        is_update = False

    version_num = 1
    if is_update:
        latest = (
            db.query(StudentProfileVersion)
            .filter(StudentProfileVersion.profile_id == existing.id)
            .order_by(StudentProfileVersion.version.desc())
            .first()
        )
        if latest:
            version_num = latest.version + 1

    new_snapshot = json.dumps({
        "major": profile.major,
        "grade": profile.grade,
        "knowledge_base": profile.knowledge_base,
        "learning_goal": profile.learning_goal,
        "learning_pace": profile.learning_pace,
        "cognitive_style": profile.cognitive_style,
        "weak_points": profile.weak_points,
        "resource_preference": profile.resource_preference,
        "resource_blueprint": resource_blueprint,
    }, ensure_ascii=False)

    version = StudentProfileVersion(
        profile_id=profile.id,
        version=version_num,
        changes_json=new_snapshot,
        source="chat" if not is_update else "chat_update",
    )
    db.add(version)
    db.commit()
    db.refresh(profile)
    return profile


def _fallback_profile(text: str) -> dict:
    return {
        "major": text[:200],
        "grade": None,
        "knowledge_base": None,
        "learning_goal": None,
        "learning_pace": None,
        "cognitive_style": None,
        "weak_points": None,
        "resource_preference": None,
        "summary": "Profile extraction failed; raw dialog was saved.",
    }