"""课程管理 API 路由。"""

from fastapi import APIRouter, Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session
from sqlalchemy import select

from app.core.database import get_db
from app.models.student_profile import Course
from app.schemas.auth import ApiResponse
from app.services import auth as auth_service
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/courses", tags=["课程管理"])
security = HTTPBearer()


class CourseCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = None


class CourseUpdate(BaseModel):
    name: str | None = None
    description: str | None = None


@router.get("")
def list_courses(
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """获取课程列表。"""
    auth_service.get_current_user(cred.credentials, db)
    courses = db.execute(
        select(Course).order_by(Course.created_at)
    ).scalars().all()
    return ApiResponse(data=[
        {"id": c.id, "name": c.name, "description": c.description, "status": c.status,
         "created_at": c.created_at.isoformat() if c.created_at else None}
        for c in courses
    ])


@router.post("")
def create_course(
    body: CourseCreate,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """创建课程。"""
    auth_service.get_current_user(cred.credentials, db)
    course = Course(name=body.name, description=body.description, status="active")
    db.add(course)
    db.commit()
    db.refresh(course)
    return ApiResponse(data={"id": course.id, "name": course.name})


@router.put("/{course_id}")
def update_course(
    course_id: int,
    body: CourseUpdate,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """更新课程。"""
    auth_service.get_current_user(cred.credentials, db)
    course = db.get(Course, course_id)
    if not course:
        return ApiResponse(code=404, message="课程不存在")
    if body.name is not None:
        course.name = body.name
    if body.description is not None:
        course.description = body.description
    db.commit()
    return ApiResponse(data={"status": "ok"})


@router.delete("/{course_id}")
def delete_course(
    course_id: int,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """删除课程（级联清理教材、知识点、图谱数据）。"""
    from sqlalchemy import delete as sql_delete
    auth_service.get_current_user(cred.credentials, db)
    course = db.get(Course, course_id)
    if not course:
        return ApiResponse(code=404, message="课程不存在")

    # 1. 删除 Milvus 向量
    try:
        from app.core.milvus import get_client
        client = get_client()
        if client.has_collection("course_chunks"):
            client.delete("course_chunks", filter=f"course_id == {course_id}")
    except Exception:
        pass

    # 2. 删除知识点
    from app.models.knowledge_point import CourseKnowledgePoint
    db.execute(sql_delete(CourseKnowledgePoint).where(CourseKnowledgePoint.course_id == course_id))

    # 3. 删除教材文件（先查再删）
    from app.models.course_material import CourseMaterial, CourseMaterialChunk, CourseKnowledgeBase
    import os as os_mod
    materials = db.execute(
        select(CourseMaterial).where(CourseMaterial.course_id == course_id)
    ).scalars().all()
    for m in materials:
        if m.file_path and os_mod.path.exists(m.file_path):
            os_mod.remove(m.file_path)

    # 4. 删除 MySQL 关联记录
    db.execute(sql_delete(CourseMaterialChunk).where(
        CourseMaterialChunk.material_id.in_(
            select(CourseMaterial.id).where(CourseMaterial.course_id == course_id)
        )
    ))
    db.execute(sql_delete(CourseMaterial).where(CourseMaterial.course_id == course_id))
    db.execute(sql_delete(CourseKnowledgeBase).where(CourseKnowledgeBase.course_id == course_id))

    # 5. 删除课程
    db.delete(course)
    db.commit()
    return ApiResponse(data={"status": "ok"})
