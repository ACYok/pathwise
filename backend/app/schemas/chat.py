from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    history: list[dict] = []
    conversation_id: int | None = None


class ChatProfileResponse(BaseModel):
    id: int
    user_id: int
    major: str | None = None
    grade: str | None = None
    knowledge_base: str | None = None
    learning_goal: str | None = None
    learning_pace: str | None = None
    cognitive_style: str | None = None
    weak_points: str | None = None
    resource_preference: str | None = None
    status: str
    summary: str | None = None
