"""评估相关 Pydantic Schema。"""

from pydantic import BaseModel, Field


class CodePracticeResult(BaseModel):
    code: str = ""
    output: str = ""
    passed: bool = False


class NodeEvaluationRequest(BaseModel):
    node_id: int
    quiz_results: list[dict] = []
    code_practice: CodePracticeResult | None = None
    study_duration_seconds: int = 0


class NodeEvaluationResponse(BaseModel):
    node_id: int
    passed: bool
    score: int
    dimension_scores: dict
    understanding_summary: str
    weak_points: list[str]
    recommendation: str
    reinforcement_content: str | None = None
    branch_id: int | None = None
    path: dict | None = None
    path_adjusted: bool = False
    path_adjustment: dict | None = None


class BranchEvaluationRequest(BaseModel):
    branch_id: int
    quiz_results: list[dict] = []
    code_practice: CodePracticeResult | None = None
    study_duration_seconds: int = 0


class BranchEvaluationResponse(BaseModel):
    node_id: int
    passed: bool
    score: int
    dimension_scores: dict
    understanding_summary: str
    weak_points: list[str]
    recommendation: str
    reinforcement_content: str | None = None
    branch_id: int | None = None
    path: dict | None = None
    path_adjusted: bool = False
    path_adjustment: dict | None = None


class CourseAssessmentResponse(BaseModel):
    id: int
    overall_score: int
    dimension_scores: dict
    strength_areas: list[str]
    weakness_areas: list[str]
    recommendation: str
    assessed_at: str | None = None

    class Config:
        from_attributes = True
