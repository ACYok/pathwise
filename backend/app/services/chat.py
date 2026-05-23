import json
from typing import AsyncIterator

from sqlalchemy.orm import Session

from app.models.student_profile import StudentProfile, StudentProfileVersion
from app.prompts.profile import PROFILE_EXTRACTION_PROMPT, SYSTEM_PROMPT
from app.services import llm


async def profile_chat_stream(
    db: Session,
    user_id: int,
    history: list[dict],
    user_message: str,
) -> AsyncIterator[dict]:
    """画像对话流式处理。yield 每步的 SSE event dict。"""

    # 构建消息列表
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    for h in history[-20:]:  # 只保留最近 20 轮
        messages.append(h)
    messages.append({"role": "user", "content": user_message})

    # 流式生成回复（缓冲合并，避免单字输出）
    full_reply = ""
    buf = ""
    async for token in llm.chat_stream(messages, temperature=0.7):
        full_reply += token
        buf += token
        # 每积累 4 个字符或遇到换行/标点才推送
        if len(buf) >= 4 or token in ("\n", "。", "，", "？", "！", "：", "；", ".", ",", "?", "!"):
            yield {"event": "token", "data": buf}
            buf = ""
    if buf:
        yield {"event": "token", "data": buf}

    # 检查画像是否完成
    profile_complete = "[PROFILE_COMPLETE]" in full_reply
    reply_text = full_reply.replace("[PROFILE_COMPLETE]", "").strip()

    yield {"event": "done", "data": reply_text}

    # 如果画像完成，抽取并保存
    if profile_complete:
        yield {"event": "status", "data": "正在生成学习画像..."}

        # 拼接全部对话用于抽取
        dialog_text = _format_history(history, user_message, reply_text)
        try:
            profile_json = await llm.extract_json(
                PROFILE_EXTRACTION_PROMPT.format(dialog=dialog_text)
            )
        except (json.JSONDecodeError, KeyError):
            profile_json = _fallback_profile(reply_text)

        # 保存画像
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
                "status": profile.status,
                "summary": profile_json.get("summary", ""),
            },
        }


def _format_history(history: list[dict], user_msg: str, assistant_reply: str) -> str:
    lines = []
    for h in history:
        role = "学生" if h["role"] == "user" else "助手"
        lines.append(f"{role}: {h['content']}")
    lines.append(f"学生: {user_msg}")
    lines.append(f"助手: {assistant_reply}")
    return "\n".join(lines)


def _save_profile(db: Session, user_id: int, data: dict) -> StudentProfile:
    existing = db.query(StudentProfile).filter(StudentProfile.user_id == user_id).first()

    if existing:
        old_snapshot = json.dumps({
            "major": existing.major,
            "grade": existing.grade,
            "knowledge_base": existing.knowledge_base,
            "learning_goal": existing.learning_goal,
            "learning_pace": existing.learning_pace,
            "cognitive_style": existing.cognitive_style,
            "weak_points": existing.weak_points,
            "resource_preference": existing.resource_preference,
        }, ensure_ascii=False)

        existing.major = data.get("major")
        existing.grade = data.get("grade")
        existing.knowledge_base = data.get("knowledge_base")
        existing.learning_goal = data.get("learning_goal")
        existing.learning_pace = data.get("learning_pace")
        existing.cognitive_style = data.get("cognitive_style")
        existing.weak_points = data.get("weak_points")
        existing.resource_preference = data.get("resource_preference")
        existing.status = "completed"
        profile = existing
        is_update = True
    else:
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
            status="completed",
        )
        db.add(profile)
        db.flush()
        old_snapshot = None
        is_update = False

    # 记录版本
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

    version = StudentProfileVersion(
        profile_id=profile.id,
        version=version_num,
        changes_json=old_snapshot or json.dumps(data, ensure_ascii=False),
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
        "summary": "画像抽取异常，已保存原始对话",
    }
