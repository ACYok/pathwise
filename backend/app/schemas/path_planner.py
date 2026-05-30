"""路径规划的 Pydantic 请求/响应模型。"""

from datetime import datetime
from pydantic import BaseModel, Field


class PlanPathRequest(BaseModel):
    course_id: int = Field(default=1, ge=1, description="课程 ID")


class PathNodeData(BaseModel):
    id: int
    knowledge_node_id: str
    knowledge_node_name: str = ""
    category: str = ""
    description: str = ""
    order_index: int
    status: str
    suggested_duration_minutes: int = 30
    unlocked_at: datetime | None = None
    completed_at: datetime | None = None
    branch_id: int | None = None


class EvaluateNodeRequest(BaseModel):
    result: str = Field(default="passed", description="评价结果: passed 或 need_reinforce")


class EvaluateBranchRequest(BaseModel):
    result: str = Field(default="passed", description="评价结果: passed 或 need_reinforce")


class PathData(BaseModel):
    id: int
    user_id: int
    course_id: int
    status: str
    nodes: list[PathNodeData]
    summary: str = ""
    created_at: datetime | None = None


class CourseProgressData(BaseModel):
    course_id: int
    current_node_id: int | None = None
    completed_nodes_count: int = 0
    total_nodes_count: int = 0
    status: str = "not_started"
    started_at: datetime | None = None
    completed_at: datetime | None = None
