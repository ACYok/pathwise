"""辅导相关 Pydantic Schema。"""

from pydantic import BaseModel, Field


class TutorChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    course_id: int = Field(..., ge=1)
    node_id: int | None = None
    history: list[dict] = []


class ConversationItem(BaseModel):
    id: int
    role: str
    content: str
    node_id: int | None = None
    created_at: str

    class Config:
        from_attributes = True


class ConversationListResponse(BaseModel):
    conversations: list[ConversationItem]
