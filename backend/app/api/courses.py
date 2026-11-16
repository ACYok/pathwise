"""课程 API 路由：我的课程 / 发现 / 详情 / 创建 / 选课 / 退课。"""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.auth import ApiResponse
from app.schemas.course import CourseCreateRequest
from app.services import auth as auth_service
from app.services import course as course_service

router = APIRouter(prefix="/api/courses", tags=["课程"])
security = HTTPBearer()


@router.get("", response_model=ApiResponse)
def list_my_courses(
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """我的课程：owner 的课程 + active 选课的课程（不含归档）。"""
    user = auth_service.get_current_user(cred.credentials, db)
    return ApiResponse(data=course_service.list_my_courses(db, user.id))


@router.get("/discover", response_model=ApiResponse)
def list_discover_courses(
    q: str = Query("", max_length=100),
    sort: Literal["learners", "updated"] = Query("learners"),
    page: int = Query(1, ge=1),
    page_size: int = Query(12, ge=1, le=50),
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """发现页：仅公开 + 已发布课程，支持搜索 / 排序 / 分页。"""
    user = auth_service.get_current_user(cred.credentials, db)
    return ApiResponse(
        data=course_service.list_discover_courses(
            db,
            user.id,
            query=q,
            sort=sort,
            page=page,
            page_size=page_size,
        )
    )


@router.get("/{course_id}", response_model=ApiResponse)
def get_course_detail(
    course_id: int,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """课程详情：无读取权限返回 404，不暴露课程存在性。"""
    user = auth_service.get_current_user(cred.credentials, db)
    detail = course_service.get_course_detail(db, user.id, course_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="课程不存在")
    return ApiResponse(data=detail)


@router.post("", response_model=ApiResponse)
def create_course(
    body: CourseCreateRequest,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """创建课程：创建者自动成为 owner 选课，默认私有草稿。"""
    user = auth_service.get_current_user(cred.credentials, db)
    return ApiResponse(data=course_service.create_course(db, user.id, body.name, body.description))


@router.post("/{course_id}/enroll", response_model=ApiResponse)
def enroll_course(
    course_id: int,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """选课：仅公开 + 已发布课程可选，幂等。"""
    user = auth_service.get_current_user(cred.credentials, db)
    result = course_service.enroll_course(db, user.id, course_id)
    if result["status"] == "not_found":
        raise HTTPException(status_code=404, detail=result["error"])
    return ApiResponse(data=result)


@router.delete("/{course_id}/enroll", response_model=ApiResponse)
def unenroll_course(
    course_id: int,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """退课：保留选课历史，创建者不能退出自己的课程。"""
    user = auth_service.get_current_user(cred.credentials, db)
    result = course_service.unenroll_course(db, user.id, course_id)
    if result["status"] == "not_found":
        raise HTTPException(status_code=404, detail=result["error"])
    if result["status"] == "invalid_operation":
        raise HTTPException(status_code=400, detail=result["error"])
    return ApiResponse(data=result)
