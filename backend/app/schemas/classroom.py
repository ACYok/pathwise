from pydantic import BaseModel, Field


class GeneratePersonalizedClassroomRequest(BaseModel):
    course_id: int = Field(..., ge=1)
    knowledge_node_id: str = Field(..., min_length=1)
    node_name: str | None = None
    branch_id: int | None = Field(default=None, ge=1)
    force_regenerate: bool = False


class ClassroomRunResponse(BaseModel):
    run_id: str
    status: str
    resource_id: int | None = None
    classroom_url: str | None = None
    openmaic_job_id: str | None = None
    poll_interval_ms: int = 3000
    message: str


class ClassroomEventRequest(BaseModel):
    resource_id: int = Field(..., ge=1)
    course_id: int = Field(..., ge=1)
    knowledge_node_id: str = Field(..., min_length=1)
    event_type: str = Field(..., pattern="^(viewed|completed|feedback)$")
    progress_percent: int | None = Field(default=None, ge=0, le=100)
    duration_seconds: int | None = Field(default=None, ge=0)
    rating: int | None = Field(default=None, ge=1, le=5)
    note: str | None = Field(default=None, max_length=1000)
