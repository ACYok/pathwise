from pydantic import BaseModel, Field


class GeneratePersonalizedClassroomRequest(BaseModel):
    course_id: int = Field(..., ge=1)
    knowledge_node_id: str
    node_name: str | None = None
    branch_id: int | None = Field(default=None, ge=1)


class ClassroomRunResponse(BaseModel):
    classroom_id: str | None = None
    classroom_url: str | None = None
    job_id: str | None = None
    status: str = "pending"
    spec: dict = Field(default_factory=dict)
    source_resource_ids: list[int] = Field(default_factory=list)
    message: str = ""


class ClassroomEventRequest(BaseModel):
    event_type: str
    classroom_id: str | None = None
    job_id: str | None = None
    payload: dict = Field(default_factory=dict)
