"""资源相关的 Pydantic 请求/响应模型。"""

from datetime import datetime

from pydantic import BaseModel, Field


class GenerateResourceRequest(BaseModel):
    knowledge_node_id: str = Field(description="知识图谱中的节点 ID")
    course_id: int = Field(..., ge=1)


class SaveOpenmaicClassroomRequest(BaseModel):
    knowledge_node_id: str
    course_id: int = Field(..., ge=1)
    node_name: str = ""
    classroom_id: str
    classroom_url: str
    job_id: str | None = None
    scenes_count: int | None = Field(default=None, ge=0)
    source_resource_ids: list[int] = Field(default_factory=list)


class ResourceItemData(BaseModel):
    id: int
    knowledge_node_id: str
    resource_type: str
    title: str
    content: str | None = None
    difficulty: str = "medium"
    created_at: datetime | None = None


class ResourceListData(BaseModel):
    knowledge_node_id: str
    resources: list[ResourceItemData]



class ResourceLearningEventRequest(BaseModel):
    event_type: str = Field(..., pattern="^(viewed|completed|feedback)$")
    progress_percent: int | None = Field(default=None, ge=0, le=100)
    duration_seconds: int | None = Field(default=None, ge=0)
    rating: int | None = Field(default=None, ge=1, le=5)
    note: str | None = Field(default=None, max_length=1000)
