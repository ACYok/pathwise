"""辅导相关 Pydantic Schema。"""

from pydantic import BaseModel, Field


class TutorChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    course_id: int = Field(..., ge=1)
    node_id: int | None = None
    history: list[dict] = []
    answer_mode: str | None = Field(default=None, max_length=30)
    question_type: str | None = Field(default=None, max_length=30)
    modalities: list[str] = Field(default_factory=list)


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


class TutorValidationCase(BaseModel):
    case_id: str
    question_type: str
    title: str
    student_question: str
    modalities: list[str]
    socratic_checks: list[str]
    verification_focus: str
