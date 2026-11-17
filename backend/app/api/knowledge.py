import logging
import threading

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import SessionLocal, get_db
from app.models.course_material import CourseMaterial
from app.models.knowledge_point import CourseKnowledgePoint
from app.schemas.auth import ApiResponse
from app.services import auth as auth_service
from app.services import knowledge as knowledge_service
from app.services.course_access import require_course_access

router = APIRouter(prefix="/api/knowledge", tags=["知识库"])
security = HTTPBearer()
logger = logging.getLogger(__name__)


@router.post("/upload", response_model=ApiResponse)
def upload_material(
    file: UploadFile,
    course_id: int = Query(..., ge=1),
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    user = auth_service.get_current_user(cred.credentials, db)
    require_course_access(db, user.id, course_id, write=True)
    if not file.filename:
        return ApiResponse(code=-1, message="文件名为空")
    content = file.file.read()
    if len(content) == 0:
        return ApiResponse(code=-1, message="文件内容为空")

    # 1. 保存文件，创建材料记录，立即返回
    result = knowledge_service.save_material(db, course_id, file.filename, content)
    material_id = result["material_id"]

    # 2. 后台线程处理（MinerU + 分块 + 向量化）
    thread = threading.Thread(
        target=_process_background, args=(material_id,), daemon=True
    )
    thread.start()

    return ApiResponse(data=result)


def _process_background(material_id: int):
    """后台处理：MinerU 解析 → 分块 → 向量化"""
    db = SessionLocal()
    try:
        knowledge_service.process_material(db, material_id)
    except Exception as e:
        logger.error(f"Material {material_id} processing failed: {e}", exc_info=True)
        try:
            material = db.get(CourseMaterial, material_id)
            if material and material.status not in ("completed", "failed"):
                material.status = "failed"
                db.commit()
        except Exception:
            pass
    finally:
        db.close()


@router.get("/search", response_model=ApiResponse)
def search(
    q: str = Query(..., min_length=1),
    course_id: int = Query(0),
    top_k: int = Query(5, ge=1, le=20),
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    user = auth_service.get_current_user(cred.credentials, db)
    if course_id <= 0:
        return ApiResponse(data=[])
    require_course_access(db, user.id, course_id)
    results = knowledge_service.search_knowledge(db, q, course_id=course_id, top_k=top_k)
    return ApiResponse(data=results)


@router.get("/materials", response_model=ApiResponse)
def list_materials(
    course_id: int = Query(0),
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    user = auth_service.get_current_user(cred.credentials, db)
    if course_id <= 0:
        return ApiResponse(data=[])
    require_course_access(db, user.id, course_id)
    results = knowledge_service.list_materials(db, course_id=course_id)
    return ApiResponse(data=results)


@router.get("/points", response_model=ApiResponse)
def list_knowledge_points(
    course_id: int = Query(..., ge=1),
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """获取知识点树（按章节分组）。"""
    user = auth_service.get_current_user(cred.credentials, db)
    require_course_access(db, user.id, course_id)
    results = knowledge_service.list_knowledge_points(db, course_id)
    return ApiResponse(data=results)


@router.delete("/materials/{material_id}", response_model=ApiResponse)
def delete_material(
    material_id: int,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """删除教材及其关联的 chunk、向量、知识点。"""
    user = auth_service.get_current_user(cred.credentials, db)
    material = db.get(CourseMaterial, material_id)
    if material is None:
        raise HTTPException(status_code=404, detail="教材不存在")
    require_course_access(db, user.id, material.course_id, write=True)
    knowledge_service.delete_material(db, material_id)
    return ApiResponse(data={"status": "ok"})


@router.get("/points/{point_id}", response_model=ApiResponse)
def get_knowledge_point(
    point_id: int,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """获取知识点详情。"""
    user = auth_service.get_current_user(cred.credentials, db)
    kp = db.get(CourseKnowledgePoint, point_id)
    if kp is None:
        raise HTTPException(status_code=404, detail="知识点不存在")
    require_course_access(db, user.id, kp.course_id)
    result = knowledge_service.get_knowledge_point(db, point_id)
    if not result:
        raise HTTPException(status_code=404, detail="知识点不存在")
    return ApiResponse(data=result)


@router.post("/points/extract", response_model=ApiResponse)
def extract_knowledge_points(
    course_id: int = Query(..., ge=1),
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """对已完成的教材手动触发知识点提取。"""
    user = auth_service.get_current_user(cred.credentials, db)
    require_course_access(db, user.id, course_id, write=True)

    materials = db.execute(
        select(CourseMaterial).where(
            CourseMaterial.course_id == course_id,
            CourseMaterial.status == "completed",
        )
    ).scalars().all()

    count = 0
    for m in materials:
        existing = db.execute(
            select(CourseKnowledgePoint).where(CourseKnowledgePoint.material_id == m.id)
        ).scalars().first()
        if existing:
            continue
        knowledge_service._extract_knowledge_points(db, m.id, course_id)
        count += 1

    return ApiResponse(data={"extracted": count, "message": f"已为 {count} 本教材提取知识点"})
