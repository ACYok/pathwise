"""课程 API 路由：我的课程 / 发现 / 归档 / 详情 / 创建 / 更新 / 选课退课 / 生命周期。"""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.auth import ApiResponse
from app.schemas.course import CourseCreateRequest, CourseUpdateRequest
from app.services import auth as auth_service
from app.services import course as course_service
from app.services import course_access as course_access_service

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


# 注意：/archived 必须在 /{course_id} 之前注册，否则会被动态段吞掉
@router.get("/archived", response_model=ApiResponse)
def list_archived_courses(
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """归档列表：创建者看自己的归档课程，管理员看全部，可从中恢复。"""
    user = auth_service.get_current_user(cred.credentials, db)
    return ApiResponse(data=course_service.list_archived_courses(db, user.id))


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


@router.put("/{course_id}", response_model=ApiResponse)
def update_course(
    course_id: int,
    body: CourseUpdateRequest,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """更新课程名称/简介：仅创建者/管理员，无权视为 404。"""
    user = auth_service.get_current_user(cred.credentials, db)
    result = course_service.update_course(db, user.id, course_id, body.name, body.description)
    if result["status"] == "not_found":
        raise HTTPException(status_code=404, detail=result["error"])
    if result["status"] == "invalid_operation":
        raise HTTPException(status_code=400, detail=result["error"])
    return ApiResponse(data=result)


@router.get("/{course_id}/readiness", response_model=ApiResponse)
def get_course_readiness(
    course_id: int,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """发布就绪校验：KB / 已处理教材 / 知识图谱节点，仅创建者/管理员。"""
    user = auth_service.get_current_user(cred.credentials, db)
    course_access_service.require_course_access(db, user.id, course_id, write=True)
    return ApiResponse(data=course_service.get_course_readiness(db, course_id))


@router.post("/{course_id}/publish", response_model=ApiResponse)
def publish_course(
    course_id: int,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """发布课程：内容未就绪返回 400，成功置公开 + 已发布。"""
    user = auth_service.get_current_user(cred.credentials, db)
    result = course_service.publish_course(db, user.id, course_id)
    if result["status"] == "not_found":
        raise HTTPException(status_code=404, detail=result["error"])
    if result["status"] == "not_ready":
        raise HTTPException(status_code=400, detail=result["error"])
    if result["status"] == "invalid_operation":
        raise HTTPException(status_code=400, detail=result["error"])
    return ApiResponse(data=result)


@router.post("/{course_id}/unpublish", response_model=ApiResponse)
def unpublish_course(
    course_id: int,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """撤回课程：置私有草稿，已选学生保留读取与学习能力。"""
    user = auth_service.get_current_user(cred.credentials, db)
    result = course_service.unpublish_course(db, user.id, course_id)
    if result["status"] == "not_found":
        raise HTTPException(status_code=404, detail=result["error"])
    return ApiResponse(data=result)


@router.post("/{course_id}/archive", response_model=ApiResponse)
def archive_course(
    course_id: int,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """归档课程：保存归档前状态，从我的课程/发现页隐藏。"""
    user = auth_service.get_current_user(cred.credentials, db)
    result = course_service.archive_course(db, user.id, course_id)
    if result["status"] == "not_found":
        raise HTTPException(status_code=404, detail=result["error"])
    return ApiResponse(data=result)


@router.post("/{course_id}/restore", response_model=ApiResponse)
def restore_course(
    course_id: int,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """恢复归档课程：回到归档前的可见性与状态，可重复执行。"""
    user = auth_service.get_current_user(cred.credentials, db)
    result = course_service.restore_course(db, user.id, course_id)
    if result["status"] == "not_found":
        raise HTTPException(status_code=404, detail=result["error"])
    return ApiResponse(data=result)
