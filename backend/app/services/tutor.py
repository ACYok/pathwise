"""智能辅导服务 — SSE 流式对话、对话历史管理。"""

import json
import logging
from collections.abc import AsyncIterator

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.assessment import ConversationLog
from app.models.student_profile import StudentProfile
from app.prompts.tutor import TUTOR_SYSTEM_PROMPT, TUTOR_USER_PROMPT
from app.services.knowledge import search_knowledge
from app.services.llm import chat_stream
from app.services.tutor_attachments import (
    attachment_modalities,
    build_tutor_attachment_context,
    normalize_tutor_attachments,
)
from app.services.tutor_guidance import build_socratic_reply_instruction, build_tutor_guidance_packet
from app.services.tutor_multimodal import enrich_tutor_attachments_with_vision

logger = logging.getLogger(__name__)


async def tutor_chat_stream(
    db: Session,
    user_id: int,
    message: str,
    node_id: int | None,
    history: list[dict],
    course_id: int,
    answer_mode: str | None = None,
    question_type: str | None = None,
    modalities: list[str] | None = None,
    attachments: list[dict] | None = None,
) -> AsyncIterator[dict]:
    """SSE 流式辅导对话。

    Yields:
        {"event": "token", "data": str}
        {"event": "sources", "data": list[dict]}
        {"event": "done", "data": str}
        {"event": "error", "data": str}
    """
    # 1. 查画像
    profile = db.execute(
        select(StudentProfile).where(StudentProfile.user_id == user_id)
    ).scalar_one_or_none()

    profile_context = ""
    if profile:
        parts = []
        if profile.major:
            parts.append(f"专业: {profile.major}")
        if profile.grade:
            parts.append(f"年级: {profile.grade}")
        if profile.knowledge_base:
            parts.append(f"知识基础: {profile.knowledge_base}")
        if profile.weak_points:
            parts.append(f"薄弱点: {profile.weak_points}")
        if profile.learning_goal:
            parts.append(f"学习目标: {profile.learning_goal}")
        profile_context = "\n".join(parts)

    # 2. 查节点上下文
    node_context = "未指定具体学习节点"
    if node_id:
        from app.core.graph import get_session as get_graph_session
        from app.core.graph import query_node_detail
        from app.models.learning_path import LearningPathNode

        db_node = db.get(LearningPathNode, node_id)
        if db_node:
            try:
                with get_graph_session() as session:
                    detail = query_node_detail(session, db_node.knowledge_node_id)
                    if detail:
                        node_context = f"正在学习：{detail.get('name', db_node.knowledge_node_id)}"
                        if detail.get("description"):
                            node_context += f"（{detail.get('description', '')[:100]}）"
            except Exception:
                node_context = f"正在学习节点 #{node_id}"

    normalized_attachments = await enrich_tutor_attachments_with_vision(
        normalize_tutor_attachments(attachments)
    )
    attachment_context = build_tutor_attachment_context(normalized_attachments)
    retrieval_query = f"{message}\n{attachment_context}" if attachment_context else message

    # 3. RAG 召回
    chunks = search_knowledge(db, retrieval_query, course_id=course_id, top_k=3)
    chunk_context = ""
    sources = []
    if chunks:
        chunk_parts = []
        for i, ch in enumerate(chunks):
            content = ch.get("content", "")[:1000]
            chunk_parts.append(f"--- 参考资料 {i+1} ---\n{content}")
            sources.append({
                "chunk_id": ch.get("chunk_id", 0),
                "content": content[:200],
                "score": ch.get("score", 0),
            })
        chunk_context = "\n\n".join(chunk_parts)

    requested_modalities = list(modalities or [])
    if answer_mode == "diagram" and "diagram" not in requested_modalities:
        requested_modalities.append("diagram")
    if answer_mode == "video" and "video" not in requested_modalities:
        requested_modalities.append("video")
    for modality in attachment_modalities(normalized_attachments):
        if modality not in requested_modalities:
            requested_modalities.append(modality)
    if "text" not in requested_modalities:
        requested_modalities.insert(0, "text")
    guidance_packet = build_tutor_guidance_packet(
        db=db,
        user_id=user_id,
        course_id=course_id,
        node_id=node_id,
        message=message,
        requested_modalities=requested_modalities,
        sources=sources,
        explicit_question_type=question_type,
    )

    # 4. 构建 messages
    user_prompt = TUTOR_USER_PROMPT.format(
        profile_context=profile_context or "暂无画像信息",
        node_context=node_context,
        chunk_context="\n\n".join(
            item for item in [chunk_context or "暂无相关教材内容", attachment_context] if item
        ),
        question=f"{message}\n\n## 辅导方式要求\n{build_socratic_reply_instruction(guidance_packet)}",
    )

    messages = [{"role": "system", "content": TUTOR_SYSTEM_PROMPT}]
    for h in history[-10:]:
        role = h.get("role", "user")
        if role in ("user", "assistant"):
            messages.append({"role": role, "content": h.get("content", "")})
    messages.append({"role": "user", "content": user_prompt})

    # 5. 保存用户消息
    _save_message(
        db,
        user_id,
        course_id,
        node_id,
        "user",
        message,
        context_json=json.dumps({"attachments": normalized_attachments}, ensure_ascii=False)
        if normalized_attachments else None,
    )

    # 6. 流式输出
    full_answer = ""
    try:
        yield {"event": "sources", "data": sources}
        yield {"event": "guidance", "data": guidance_packet["guidance"]}
        yield {"event": "multimodal_cards", "data": guidance_packet["multimodal_cards"]}
        yield {"event": "case_evidence", "data": guidance_packet["case_evidence"]}
        async for token in chat_stream(messages, temperature=0.4, max_tokens=2048):
            full_answer += token
            yield {"event": "token", "data": token}
        yield {"event": "done", "data": full_answer}
    except Exception as e:
        logger.error(f"Tutor stream error: {e}")
        yield {"event": "error", "data": str(e)}
        return

    # 7. 保存助手回复
    _save_message(
        db, user_id, course_id, node_id, "assistant", full_answer,
        context_json=json.dumps({
            "sources": sources,
            "guidance": guidance_packet["guidance"],
            "multimodal_cards": guidance_packet["multimodal_cards"],
            "case_evidence": guidance_packet["case_evidence"],
            "input_attachments": normalized_attachments,
        }, ensure_ascii=False),
    )


def _save_message(
    db: Session,
    user_id: int,
    course_id: int,
    node_id: int | None,
    role: str,
    content: str,
    context_json: str | None = None,
):
    log = ConversationLog(
        user_id=user_id,
        course_id=course_id,
        node_id=node_id,
        role=role,
        content=content,
        context_json=context_json,
    )
    db.add(log)
    db.commit()


def get_conversations(
    db: Session,
    user_id: int,
    course_id: int,
    node_id: int | None = None,
    limit: int = 50,
) -> list[dict]:
    """查询对话历史。"""
    stmt = (
        select(ConversationLog)
        .where(ConversationLog.user_id == user_id, ConversationLog.course_id == course_id)
    )
    if node_id is not None:
        stmt = stmt.where(ConversationLog.node_id == node_id)
    stmt = stmt.order_by(ConversationLog.created_at.desc()).limit(limit)

    logs = db.execute(stmt).scalars().all()

    return [
        {
            "id": log.id,
            "role": log.role,
            "content": log.content,
            "node_id": log.node_id,
            "created_at": log.created_at.isoformat() if log.created_at else None,
        }
        for log in reversed(logs)
    ]


def clear_conversations(db: Session, user_id: int, course_id: int):
    """清除对话历史。"""
    from sqlalchemy import delete

    db.execute(
        delete(ConversationLog).where(
            ConversationLog.user_id == user_id,
            ConversationLog.course_id == course_id,
        )
    )
    db.commit()
