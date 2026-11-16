"""反馈闭环服务 — 画像更新、路径调整。"""

import asyncio
import json
import logging
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.assessment import FeedbackEvent
from app.models.student_profile import StudentProfile, StudentProfileVersion
from app.prompts.feedback import PROFILE_UPDATE_SYSTEM_PROMPT, PROFILE_UPDATE_USER_PROMPT
from app.services.llm import chat

logger = logging.getLogger(__name__)


def apply_feedback_to_profile(db: Session, user_id: int, course_id: int) -> dict | None:
    """根据评估结果更新学生画像。

    汇总最近的反馈事件，调用 LLM 生成更新后的 knowledge_base 和 weak_points。
    """
    profile = db.execute(
        select(StudentProfile).where(StudentProfile.user_id == user_id)
    ).scalar_one_or_none()

    if not profile:
        return None

    # 获取最近 30 条反馈事件
    events = db.execute(
        select(FeedbackEvent).where(
            FeedbackEvent.user_id == user_id,
            FeedbackEvent.course_id == course_id,
        ).order_by(FeedbackEvent.created_at.desc()).limit(30)
    ).scalars().all()

    if not events:
        return None

    # 构建评估摘要
    evaluation_parts = []
    recent_events_text = []
    for evt in events:
        recent_events_text.append(
            f"- [{evt.event_type}] {evt.created_at.isoformat() if evt.created_at else ''}"
        )
        if evt.source_data_json and evt.event_type in (
            "node_passed", "node_reinforced", "branch_passed", "branch_reinforced"
        ):
            try:
                data = json.loads(evt.source_data_json)
                node_name = data.get("node_name", "")
                score = data.get("score", "N/A")
                weak_points = data.get("weak_points") or []
                dimension_scores = data.get("dimension_scores") or {}
                weak_text = "、".join(str(item) for item in weak_points) if weak_points else "无"
                evaluation_parts.append(
                    f"节点: {node_name}, 得分: {score}, 薄弱点: {weak_text}, "
                    f"维度得分: {json.dumps(dimension_scores, ensure_ascii=False)}"
                )
            except json.JSONDecodeError:
                pass

    evaluation_summary = "\n".join(evaluation_parts[:20])
    recent_text = "\n".join(recent_events_text[:20])

    # 保存旧画像快照
    old_snapshot = {
        "knowledge_base": profile.knowledge_base,
        "weak_points": profile.weak_points,
    }

    # 调用 LLM 更新画像
    user_prompt = PROFILE_UPDATE_USER_PROMPT.format(
        knowledge_base=profile.knowledge_base or "暂无",
        weak_points=profile.weak_points or "暂无",
        learning_goal=profile.learning_goal or "暂无",
        evaluation_summary=evaluation_summary or "暂无评估数据",
        recent_events=recent_text or "暂无事件",
    )

    try:
        messages = [
            {"role": "system", "content": PROFILE_UPDATE_SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ]
        text = asyncio.run(chat(messages, temperature=0.2, max_tokens=1024))

        result = _parse_profile_update(text)
    except Exception as e:
        logger.error(f"LLM profile update failed: {e}")
        result = None

    # 更新画像
    if result:
        if result.get("knowledge_base"):
            profile.knowledge_base = result["knowledge_base"]
        if result.get("weak_points"):
            profile.weak_points = result["weak_points"]

    db.commit()

    # 创建版本快照（存更新后的完整画像）
    from sqlalchemy import func as sql_func

    version_count = db.execute(
        select(sql_func.count()).where(StudentProfileVersion.profile_id == profile.id)
    ).scalar() or 0

    new_snapshot = json.dumps({
        "major": profile.major,
        "grade": profile.grade,
        "knowledge_base": profile.knowledge_base,
        "learning_goal": profile.learning_goal,
        "learning_pace": profile.learning_pace,
        "cognitive_style": profile.cognitive_style,
        "weak_points": profile.weak_points,
        "resource_preference": profile.resource_preference,
    }, ensure_ascii=False)

    version = StudentProfileVersion(
        profile_id=profile.id,
        version=version_count + 1,
        changes_json=new_snapshot,
        source="feedback",
    )
    db.add(version)

    # 记录反馈事件
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    event = FeedbackEvent(
        user_id=user_id,
        course_id=course_id,
        event_type="profile_updated",
        source_data_json=json.dumps(old_snapshot, ensure_ascii=False),
        result_data_json=json.dumps(
            {"knowledge_base": profile.knowledge_base, "weak_points": profile.weak_points},
            ensure_ascii=False,
        ),
    )
    db.add(event)
    db.commit()

    return {
        "knowledge_base": profile.knowledge_base,
        "weak_points": profile.weak_points,
        "version": version_count + 1,
    }


def adjust_learning_path(db: Session, user_id: int, course_id: int) -> dict | None:
    """根据画像变化调整学习路径。

    当检测到显著变化时（如多个薄弱点被确认），重新规划路径。
    """
    events = db.execute(
        select(FeedbackEvent).where(
            FeedbackEvent.user_id == user_id,
            FeedbackEvent.course_id == course_id,
            FeedbackEvent.event_type == "node_reinforced",
        ).limit(5)
    ).scalars().all()

    if len(events) < 3:
        return {"adjusted": False, "reason": "补强节点不足 3 个，暂不调整路径"}

    from app.services.path_planner import plan_path

    result = plan_path(db, user_id, course_id)
    if "error" in result:
        return {"adjusted": False, "reason": result.get("error", "路径规划失败")}

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    path_adjusted_event = FeedbackEvent(
        user_id=user_id,
        course_id=course_id,
        event_type="path_adjusted",
        source_data_json=json.dumps({"trigger": "multiple_reinforcements", "count": len(events)}),
    )
    db.add(path_adjusted_event)
    db.commit()

    return {"adjusted": True, "path": result}


def get_feedback_events(
    db: Session,
    user_id: int,
    course_id: int,
    limit: int = 20,
) -> list[dict]:
    """获取反馈事件历史。"""
    events = db.execute(
        select(FeedbackEvent).where(
            FeedbackEvent.user_id == user_id,
            FeedbackEvent.course_id == course_id,
        ).order_by(FeedbackEvent.created_at.desc()).limit(limit)
    ).scalars().all()

    result = []
    for evt in events:
        source_data = None
        result_data = None
        if evt.source_data_json:
            try:
                source_data = json.loads(evt.source_data_json)
            except json.JSONDecodeError:
                pass
        if evt.result_data_json:
            try:
                result_data = json.loads(evt.result_data_json)
            except json.JSONDecodeError:
                pass

        result.append({
            "id": evt.id,
            "event_type": evt.event_type,
            "source_data": source_data,
            "result_data": result_data,
            "created_at": evt.created_at.isoformat() if evt.created_at else None,
        })

    return result


def _parse_profile_update(text: str) -> dict | None:
    """从 LLM 回复中解析画像更新 JSON。"""
    import re

    match = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if match:
        return json.loads(match.group(1).strip())
    try:
        return json.loads(text.strip())
    except json.JSONDecodeError:
        logger.warning(f"Failed to parse profile update: {text[:200]}")
        return None
