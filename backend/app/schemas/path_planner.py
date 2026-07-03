"""路径规划的 Pydantic 请求/响应模型。"""

from datetime import datetime
from pydantic import BaseModel, Field


class PlanPathRequest(BaseModel):
    course_id: int = Field(..., ge=1, description="课程 ID")
    goal_id: int | None = Field(default=None, ge=1, description="Learning goal ID")


class CandidateNodeData(BaseModel):
    """候选池中的节点（尚未创建学习任务）。"""
    knowledge_node_id: str
    name: str = ""
    category: str = ""
    order_index: int = 0
    suggested_duration_minutes: int = 30
    reason: str = ""
    task_profile: dict = Field(default_factory=dict)


class PathNodeData(BaseModel):
    id: int
    knowledge_node_id: str
    knowledge_node_name: str = ""
    category: str = ""
    description: str = ""
    order_index: int
    status: str
    suggested_duration_minutes: int = 30
    node_source: str = "initial"  # initial / adjusted / reinforced
    depth: str = "standard"  # basic / standard / deep
    adjustment_reason: str | None = None
    personalization_strategy: str = "standard"
    resource_plan: list[str] = Field(default_factory=list)
    task_profile: dict = Field(default_factory=dict)
    skip_recommended: bool = False
    priority_score: int = 50
    personalization_reason: str = ""
    success_criteria: str = ""
    remediation_strategy: str = ""
    unlocked_at: datetime | None = None
    completed_at: datetime | None = None
    branch_id: int | None = None


class EvaluateNodeRequest(BaseModel):
    result: str = Field(default="passed", description="评价结果: passed 或 need_reinforce")


class EvaluateBranchRequest(BaseModel):
    result: str = Field(default="passed", description="评价结果: passed 或 need_reinforce")


class GoalCompletionDecisionRequest(BaseModel):
    decision: str = Field(..., description="continue_to_full or finish_at_threshold")


class PathAdjustmentItem(BaseModel):
    """单条调整动作。"""
    action: str  # skip / insert / reorder / deepen / compress
    target_node_id: str
    before_node_id: str | None = None
    depth: str = "standard"
    reason: str = ""


class PathAdjustmentData(BaseModel):
    """路径调整结果。"""
    path_id: int
    path_version: int
    adjustments: list[PathAdjustmentItem]
    summary: str = ""
    next_node_suggestion: str = ""


class PathAdjustmentLogData(BaseModel):
    """调整历史记录。"""
    id: int
    trigger_event: str
    adjustments: list[PathAdjustmentItem]
    summary: str = ""
    path_version: int
    created_at: str | None = None


class GoalContractData(BaseModel):
    goal_id: int | None = None
    goal_text: str = ""
    target_node_ids: list[str] = Field(default_factory=list)
    required_node_ids: list[str] = Field(default_factory=list)
    optional_node_ids: list[str] = Field(default_factory=list)
    evidence: str = ""
    completion_threshold: float = 0.8


class GoalCoverageData(BaseModel):
    required_completed_count: int = 0
    required_total_count: int = 0
    target_completed_count: int = 0
    target_total_count: int = 0
    coverage_percent: int = 0
    threshold_percent: int = 80
    threshold_met: bool = False
    fully_completed: bool = False
    remaining_required_count: int = 0
    completion_decision: str = "pending"
    goal_achieved: bool = False

class PathData(BaseModel):
    id: int
    user_id: int
    course_id: int
    status: str
    nodes: list[PathNodeData]
    candidate_nodes: list[CandidateNodeData] = []
    path_version: int = 1
    goal_id: int | None = None
    goal_contract: GoalContractData | None = None
    goal_coverage: GoalCoverageData | None = None
    goal_completion_decision: str = "pending"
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
