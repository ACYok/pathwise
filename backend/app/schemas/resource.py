"""资源相关的 Pydantic 请求/响应模型。"""

from datetime import datetime
from pydantic import BaseModel, Field


class GenerateResourceRequest(BaseModel):
    knowledge_node_id: str = Field(description="知识图谱中的节点 ID")
    course_id: int = Field(default=1, ge=1)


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
