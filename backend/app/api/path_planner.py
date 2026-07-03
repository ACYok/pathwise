"""学习路径规划 API 路由。"""

import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.auth import ApiResponse
from app.schemas.path_planner import (
    EvaluateBranchRequest,
    EvaluateNodeRequest,
    GoalCompletionDecisionRequest,
    PathNodeData,
    PlanPathRequest,
)
from app.services import auth as auth_service
from app.services import path_planner as path_service
from app.services import assessment as assessment_service

router = APIRouter(prefix="/api/path", tags=["学习路径"])
security = HTTPBearer()
logger = logging.getLogger(__name__)


@router.post("/plan", response_model=ApiResponse)
def plan_path(
    req: PlanPathRequest,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """生成个性化学习路径。"""
    user = auth_service.get_current_user(cred.credentials, db)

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
    result = path_service.set_goal_completion_decision(db, user.id, path_id, req.decision)
    if result.get("error"):
        return ApiResponse(code=-1, message=result["error"], data=result)
    return ApiResponse(data=result)


@router.post("/node/{node_id}/complete", response_model=ApiResponse, deprecated=True)
def complete_node(
    node_id: int,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """[已弃用] 请使用 /evaluate 端点。"""
    user = auth_service.get_current_user(cred.credentials, db)
    result = path_service.evaluate_node(db, user.id, node_id, "passed")
    if result.get("error"):
        return ApiResponse(code=-1, message=result["error"], data=result)
    return ApiResponse(data=result)


@router.post("/node/{node_id}/evaluate", response_model=ApiResponse)
def evaluate_node(
    node_id: int,
    req: EvaluateNodeRequest = None,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """评价当前学习节点：掌握则通过并解锁下一个，不牢固则创建补强分支。"""
    user = auth_service.get_current_user(cred.credentials, db)
    if req is None:
        req = EvaluateNodeRequest()

    result = path_service.evaluate_node(db, user.id, node_id, req.result)

    if result.get("error"):
        return ApiResponse(code=-1, message=result["error"], data=result)

    return ApiResponse(data=result)


@router.post("/branch/{branch_id}/evaluate", response_model=ApiResponse)
def evaluate_branch(
    branch_id: int,
    req: EvaluateBranchRequest = None,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """评价补强分支：通过则解锁下一个节点，不通过则复用副本节点继续学习。"""
    user = auth_service.get_current_user(cred.credentials, db)
    if req is None:
        req = EvaluateBranchRequest()

    result = path_service.evaluate_branch(db, user.id, branch_id, req.result)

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

    result = path_service.get_course_progress(db, user.id, course_id)

    return ApiResponse(data=result)
