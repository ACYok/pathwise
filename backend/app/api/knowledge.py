import threading

from fastapi import APIRouter, Depends, Query, UploadFile
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import SessionLocal, get_db
from app.schemas.auth import ApiResponse
from app.services import auth as auth_service
from app.services import knowledge as knowledge_service

router = APIRouter(prefix="/api/knowledge", tags=["知识库"])
security = HTTPBearer()


@router.post("/upload", response_model=ApiResponse)
def upload_material(
    file: UploadFile,
    course_id: int = 1,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    auth_service.get_current_user(cred.credentials, db)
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
    finally:
        db.close()


@router.get("/search", response_model=ApiResponse)
def search(
    q: str = Query(..., min_length=1),
    top_k: int = Query(5, ge=1, le=20),
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    auth_service.get_current_user(cred.credentials, db)
    results = knowledge_service.search_knowledge(db, q, top_k)
    return ApiResponse(data=results)


@router.get("/materials", response_model=ApiResponse)
def list_materials(
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    auth_service.get_current_user(cred.credentials, db)
    results = knowledge_service.list_materials(db)
    return ApiResponse(data=results)
