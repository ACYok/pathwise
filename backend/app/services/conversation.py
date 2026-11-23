"""对话管理服务。"""

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.models.conversation import ChatConversation, ChatMessage


def list_conversations(db: Session, user_id: int) -> list[dict]:
    """获取用户的所有对话列表，按最近更新降序。"""
    rows = db.execute(
        select(
            ChatConversation.id,
            ChatConversation.title,
            ChatConversation.status,
            ChatConversation.created_at,
            ChatConversation.updated_at,
            func.count(ChatMessage.id).label("msg_count"),
        )
        .outerjoin(ChatMessage, ChatMessage.conversation_id == ChatConversation.id)
        .where(ChatConversation.user_id == user_id)
        .group_by(ChatConversation.id)
        .order_by(desc(ChatConversation.updated_at))
    ).all()

    return [
        {
            "id": r.id,
            "title": r.title,
            "status": r.status,
            "message_count": r.msg_count,
            "created_at": r.created_at.isoformat() if r.created_at else None,
            "updated_at": r.updated_at.isoformat() if r.updated_at else None,
        }
        for r in rows
    ]


WELCOME_MESSAGE = (
    "你好！我是你的 AI 学习导师。为了更好地为你规划个性化学习路径，"
    "我先简单了解下你的学习背景。\n\n首先，你是学什么专业的？目前大几了？有机器学习的基础吗？"
)


def create_conversation(db: Session, user_id: int, title: str = "新对话") -> ChatConversation:
    """创建新对话，自动保存欢迎语。"""
    conv = ChatConversation(user_id=user_id, title=title)
    db.add(conv)
    db.flush()
    # 自动保存 AI 欢迎语
    msg = ChatMessage(conversation_id=conv.id, role="assistant", content=WELCOME_MESSAGE)
    db.add(msg)
    db.commit()
    db.refresh(conv)
    return conv


def get_conversation(db: Session, conversation_id: int, user_id: int) -> dict | None:
    """获取对话详情（含消息列表）。"""
    conv = db.execute(
        select(ChatConversation).where(
            ChatConversation.id == conversation_id,
            ChatConversation.user_id == user_id,
        )
    ).scalar_one_or_none()
    if not conv:
        return None

    messages = db.execute(
        select(ChatMessage)
        .where(ChatMessage.conversation_id == conversation_id)
        .order_by(ChatMessage.created_at)
    ).scalars().all()

    return {
        "id": conv.id,
        "title": conv.title,
        "status": conv.status,
        "messages": [
            {
                "id": m.id,
                "role": m.role,
                "content": m.content,
                "created_at": m.created_at.isoformat() if m.created_at else None,
            }
            for m in messages
        ],
        "created_at": conv.created_at.isoformat() if conv.created_at else None,
    }


def save_message(db: Session, conversation_id: int, role: str, content: str) -> ChatMessage:
    """保存一条对话消息。"""
    msg = ChatMessage(conversation_id=conversation_id, role=role, content=content)
    db.add(msg)
    db.commit()
    db.refresh(msg)
    # 更新对话的 updated_at
    conv = db.get(ChatConversation, conversation_id)
    if conv:
        conv.updated_at = func.now()
        db.commit()
    return msg


def update_conversation(db: Session, conversation_id: int, user_id: int, title: str) -> bool:
    """重命名对话。"""
    conv = db.execute(
        select(ChatConversation).where(
            ChatConversation.id == conversation_id,
            ChatConversation.user_id == user_id,
        )
    ).scalar_one_or_none()
    if not conv:
        return False
    conv.title = title
    db.commit()
    return True


def delete_conversation(db: Session, conversation_id: int, user_id: int) -> bool:
    """删除对话及其消息。"""
    conv = db.execute(
        select(ChatConversation).where(
            ChatConversation.id == conversation_id,
            ChatConversation.user_id == user_id,
        )
    ).scalar_one_or_none()
    if not conv:
        return False
    db.delete(conv)
    db.commit()
    return True


def generate_title(db: Session, conversation_id: int, first_message: str):
    """根据首条用户消息生成对话标题（简单截断）。"""
    conv = db.get(ChatConversation, conversation_id)
    if conv and (not conv.title or conv.title == "新对话"):
        # 截取首条消息前 30 个字符作为标题
        clean = first_message.strip().replace("\n", " ")
        conv.title = clean[:30] + ("..." if len(clean) > 30 else "")
        db.commit()
