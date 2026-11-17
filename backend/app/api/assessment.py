"""评估 API — 节点评估 + 课程评估。"""

from fastapi import APIRouter, Depends, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.learning_path import LearningPath, LearningPathBranch, LearningPathNode
from app.schemas.assessment import NodeEvaluationRequest, BranchEvaluationRequest
from app.services import auth as auth_service
from app.services import assessment as assessment_service
from app.services.course_access import require_course_access, require_course_learning_access

router = APIRouter(prefix="/api/assessment", tags=["评估"])
security = HTTPBearer()


def _node_course_id(db: Session, node_id: int) -> int | None:
    """反查学习节点所属课程；节点/路径缺失返回 None（由业务层保持原有错误）。"""
    node = db.get(LearningPathNode, node_id)
    if node is None:
        return None
    path = db.get(LearningPath, node.path_id)
    return path.course_id if path is not None else None


def _branch_course_id(db: Session, branch_id: int) -> int | None:
    """反查补强分支所属课程；分支/节点/路径缺失返回 None（由业务层保持原有错误）。"""
    branch = db.get(LearningPathBranch, branch_id)
    if branch is None:
        return None
    node = db.get(LearningPathNode, branch.node_id)
    if node is None:
        return None
    path = db.get(LearningPath, node.path_id)
    return path.course_id if path is not None else None


@router.post("/node")
def evaluate_node(
    req: NodeEvaluationRequest,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    user = auth_service.get_current_user(cred.credentials, db)
    course_id = _node_course_id(db, req.node_id)
    if course_id is not None:
        require_course_learning_access(db, user.id, course_id)
    code_practice = req.code_practice.model_dump() if req.code_practice else None
    result = assessment_service.evaluate_node_with_llm(
        db, user.id, req.node_id, req.quiz_results, req.study_duration_seconds, code_practice
    )
    if "error" in result:
        return {"code": -1, "message": result.get("error", "评估失败"), "data": None}
    return {"code": 0, "message": "ok", "data": result}


@router.post("/branch")
def evaluate_branch(
    req: BranchEvaluationRequest,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """LLM 多维评估补强分支。通过则将原学习节点标记为通过并解锁下一个节点。"""
    user = auth_service.get_current_user(cred.credentials, db)
    course_id = _branch_course_id(db, req.branch_id)
    if course_id is not None:
        require_course_learning_access(db, user.id, course_id)
    code_practice = req.code_practice.model_dump() if req.code_practice else None
    result = assessment_service.evaluate_branch_with_llm(
        db, user.id, req.branch_id, req.quiz_results, req.study_duration_seconds, code_practice
    )
    if "error" in result:
        return {"code": -1, "message": result.get("error", "评估失败"), "data": None}
    return {"code": 0, "message": "ok", "data": result}


@router.post("/course")
def assess_course(
    course_id: int = Query(..., ge=1),
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    user = auth_service.get_current_user(cred.credentials, db)
    require_course_learning_access(db, user.id, course_id)
    result = assessment_service.assess_course(db, user.id, course_id)
    if "error" in result:
        return {"code": -1, "message": result.get("error", "课程评估失败"), "data": None}
    return {"code": 0, "message": "ok", "data": result}


@router.get("/course")
def get_course_assessment(
    course_id: int = Query(..., ge=1),
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    user = auth_service.get_current_user(cred.credentials, db)
    require_course_access(db, user.id, course_id)
    result = assessment_service.get_course_assessment(db, user.id, course_id)
    return {"code": 0, "message": "ok", "data": result}

@router.get("/history")
def get_assessment_history(
    course_id: int = Query(..., ge=1),
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    user = auth_service.get_current_user(cred.credentials, db)
    require_course_access(db, user.id, course_id)
    result = assessment_service.get_assessment_history(db, user.id, course_id)
    return {"code": 0, "message": "ok", "data": result}
