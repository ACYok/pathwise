"""学习路径规划 API 路由。"""

import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.learning_path import LearningPath, LearningPathBranch, LearningPathNode
from app.schemas.auth import ApiResponse
from app.schemas.path_planner import (
    GoalCompletionDecisionRequest,
    PlanPathRequest,
)
from app.services import assessment as assessment_service
from app.services import auth as auth_service
from app.services import path_planner as path_service
from app.services.course_access import require_course_access, require_course_learning_access

router = APIRouter(prefix="/api/path", tags=["学习路径"])
security = HTTPBearer()
logger = logging.getLogger(__name__)


def _path_course_id(db: Session, path_id: int) -> int | None:
    """反查路径所属课程；路径不存在返回 None（由业务层保持原有 404/错误）。"""
    path = db.get(LearningPath, path_id)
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


def _require_path_course_access(db: Session, user_id: int, path_id: int) -> None:
    """路径存在时校验其所属课程读取权限（查询类操作按读取权限判定）。"""
    course_id = _path_course_id(db, path_id)
    if course_id is not None:
        require_course_access(db, user_id, course_id)


def _require_path_course_learning_access(db: Session, user_id: int, path_id: int) -> None:
    """路径存在时校验其所属课程学习写权限（规划/调整/目标决策需 active 选课）。"""
    course_id = _path_course_id(db, path_id)
    if course_id is not None:
        require_course_learning_access(db, user_id, course_id)


@router.post("/plan", response_model=ApiResponse)
def plan_path(
    req: PlanPathRequest,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """生成个性化学习路径。"""
    user = auth_service.get_current_user(cred.credentials, db)
    require_course_learning_access(db, user.id, req.course_id)

    result = path_service.plan_path(db, user.id, req.course_id, req.goal_id)

    if result.get("error"):
        return ApiResponse(code=-1, message=result["error"], data=result)

    return ApiResponse(data=result)


@router.get("/current", response_model=ApiResponse)
def get_current_path(
    course_id: int = Query(..., ge=1),
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """获取当前用户某课程的最新学习路径。"""
    user = auth_service.get_current_user(cred.credentials, db)
    require_course_access(db, user.id, course_id)

    result = path_service.get_current_path(db, user.id, course_id)

    if not result:
        return ApiResponse(data=None)

    return ApiResponse(data=result)


@router.get("/{path_id}", response_model=ApiResponse)
def get_path_detail(
    path_id: int,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """查询学习路径详情。"""
    user = auth_service.get_current_user(cred.credentials, db)
    _require_path_course_access(db, user.id, path_id)

    result = path_service.get_owned_path_detail(db, user.id, path_id)

    if not result:
        raise HTTPException(status_code=404, detail="学习路径不存在")

    return ApiResponse(data=result)


@router.post("/{path_id}/goal-decision", response_model=ApiResponse)
def set_goal_completion_decision(
    path_id: int,
    req: GoalCompletionDecisionRequest,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    user = auth_service.get_current_user(cred.credentials, db)
    _require_path_course_learning_access(db, user.id, path_id)
    result = path_service.set_goal_completion_decision(db, user.id, path_id, req.decision)
    if result.get("error"):
        return ApiResponse(code=-1, message=result["error"], data=result)
    return ApiResponse(data=result)


@router.post("/branch/{branch_id}/generate-content", response_model=ApiResponse)
def generate_branch_content(
    branch_id: int,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """为补强分支生成个性化学习内容。学生进入副本学习时调用。"""
    user = auth_service.get_current_user(cred.credentials, db)
    course_id = _branch_course_id(db, branch_id)
    if course_id is not None:
        require_course_learning_access(db, user.id, course_id)

    result = assessment_service.generate_branch_content(db, branch_id, user_id=user.id)

    if result.get("error"):
        return ApiResponse(code=-1, message=result["error"], data=result)

    return ApiResponse(data=result)


@router.post("/adjust", response_model=ApiResponse)
def adjust_path(
    path_id: int = Query(..., ge=1, description="路径 ID"),
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """手动触发学习路径动态调整（基于最近完成的节点评估数据）。"""
    user = auth_service.get_current_user(cred.credentials, db)
    _require_path_course_learning_access(db, user.id, path_id)

    result = path_service.adjust_path(db, user.id, path_id)

    if result.get("error"):
        return ApiResponse(code=-1, message=result["error"], data=result)

    return ApiResponse(data=result)


@router.get("/adjustments/{path_id}", response_model=ApiResponse)
def get_path_adjustments(
    path_id: int,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """获取某路径的调整历史。"""
    user = auth_service.get_current_user(cred.credentials, db)
    _require_path_course_access(db, user.id, path_id)

    result = path_service.get_owned_path_adjustments(db, user.id, path_id)

    return ApiResponse(data=result)


@router.get("/progress/course", response_model=ApiResponse)
def get_course_progress(
    course_id: int = Query(..., ge=1),
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """查询学生在某课程的进度概览。"""
    user = auth_service.get_current_user(cred.credentials, db)
    require_course_access(db, user.id, course_id)

    result = path_service.get_course_progress(db, user.id, course_id)

    return ApiResponse(data=result)
