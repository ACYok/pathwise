"""学习路径规划 API 路由。"""

import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.auth import ApiResponse
from app.schemas.path_planner import PlanPathRequest, PathNodeData
from app.services import auth as auth_service
from app.services import path_planner as path_service

router = APIRouter(prefix="/api/path", tags=["学习路径"])
security = HTTPBearer()
logger = logging.getLogger(__name__)


@router.post("/plan", response_model=ApiResponse)
def plan_path(
    req: PlanPathRequest = None,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """生成个性化学习路径。"""
    user = auth_service.get_current_user(cred.credentials, db)
    if req is None:
        req = PlanPathRequest()

    result = path_service.plan_path(db, user.id, req.course_id)

    if result.get("error"):
        return ApiResponse(code=-1, message=result["error"], data=result)

    return ApiResponse(data=result)


@router.get("/current", response_model=ApiResponse)
def get_current_path(
    course_id: int = Query(1, ge=1),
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
    auth_service.get_current_user(cred.credentials, db)

    result = path_service.get_path_detail(db, path_id)

    if not result:
        raise HTTPException(status_code=404, detail="学习路径不存在")

    return ApiResponse(data=result)


@router.post("/node/{node_id}/complete", response_model=ApiResponse)
def complete_node(
    node_id: int,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """完成当前节点，自动解锁下一个。"""
    user = auth_service.get_current_user(cred.credentials, db)

    result = path_service.complete_node(db, user.id, node_id)

    if result.get("error"):
        return ApiResponse(code=-1, message=result["error"], data=result)

    return ApiResponse(data=result)


@router.get("/progress/course", response_model=ApiResponse)
def get_course_progress(
    course_id: int = Query(1, ge=1),
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """查询学生在某课程的进度概览。"""
    user = auth_service.get_current_user(cred.credentials, db)

    result = path_service.get_course_progress(db, user.id, course_id)

    return ApiResponse(data=result)
