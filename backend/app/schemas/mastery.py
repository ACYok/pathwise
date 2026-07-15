from pydantic import BaseModel, Field


class SelfAssessmentItem(BaseModel):
    knowledge_node_id: str = Field(..., min_length=1)
    level: str = Field(default="unknown")
    confidence: int | None = Field(default=None, ge=1, le=5)


class SelfAssessmentRequest(BaseModel):
    course_id: int = Field(..., ge=1)
    items: list[SelfAssessmentItem] = Field(default_factory=list)
