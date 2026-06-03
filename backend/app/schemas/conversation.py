"""对话相关 Pydantic 模型。"""

from datetime import datetime
from pydantic import BaseModel, Field


class ConversationCreate(BaseModel):
    """创建新对话（无参数，后端自动生成标题）。"""
    pass


class ConversationUpdate(BaseModel):
    """更新对话（重命名）。"""
    title: str = Field(min_length=1, max_length=200)


class ConversationOut(BaseModel):
    """对话列表项。"""
    id: int
    title: str
    status: str
    message_count: int = 0
    created_at: str | None = None
    updated_at: str | None = None


class ChatMessageOut(BaseModel):
    """单条消息。"""
    id: int
    role: str
    content: str
    created_at: str | None = None


class ConversationDetail(BaseModel):
    """对话详情（含消息列表）。"""
    id: int
    title: str
    status: str
    messages: list[ChatMessageOut] = []
    created_at: str | None = None
