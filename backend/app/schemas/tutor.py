"""辅导相关 Pydantic Schema。"""

from pydantic import BaseModel, Field


class TutorAttachment(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    mime_type: str = Field(default="application/octet-stream", max_length=120)
    modality: str | None = Field(default=None, max_length=30)
    size: int | None = Field(default=None, ge=0)
    content_text: str | None = Field(default=None, max_length=8000)
    image_data_url: str | None = Field(default=None, max_length=3000000)
    description: str | None = Field(default=None, max_length=1000)


class TutorChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    course_id: int = Field(..., ge=1)
    node_id: int | None = None
    history: list[dict] = []
    answer_mode: str | None = Field(default=None, max_length=30)
    question_type: str | None = Field(default=None, max_length=30)
    modalities: list[str] = Field(default_factory=list)
    attachments: list[TutorAttachment] = Field(default_factory=list, max_length=4)


class TutorImageRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=2000)
    course_id: int = Field(..., ge=1)
    node_id: int | None = None
    width: int = Field(default=1024, ge=512, le=2048)
    height: int = Field(default=576, ge=512, le=2048)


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
