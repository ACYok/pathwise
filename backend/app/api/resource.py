"""资源生成 API 路由。"""

import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.graph import get_session as get_graph_session
from app.core.graph import query_node_detail
from app.models.resource import ResourceItem
from app.schemas.auth import ApiResponse
from app.schemas.resource import (
    GenerateResourceRequest,
    ResourceLearningEventRequest,
    SaveOpenmaicClassroomRequest,
)
from app.services import auth as auth_service
from app.services import resource as resource_service
from app.services.course_access import require_course_access, require_course_learning_access

router = APIRouter(prefix="/api/resource", tags=["资源生成"])
security = HTTPBearer()
logger = logging.getLogger(__name__)


@router.post("/generate", response_model=ApiResponse)
def generate_resources(
    req: GenerateResourceRequest,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """触发知识点资源生成（后台线程执行）。"""
    user = auth_service.get_current_user(cred.credentials, db)
    require_course_learning_access(db, user.id, req.course_id)

    # 从 Neo4j 获取节点名称和类别
    node_name = req.knowledge_node_id
    category = ""
    description = ""
    try:
        with get_graph_session() as session:
            detail = query_node_detail(session, req.knowledge_node_id)
            if detail:
                node_name = detail.get("name", req.knowledge_node_id)
                category = detail.get("category", "")
                description = detail.get("description", "")
    except Exception as e:
        logger.warning(f"Failed to get Neo4j node detail: {e}")

    result = resource_service.trigger_resource_generation(
        db, req.knowledge_node_id, req.course_id, user.id, node_name, category, description
    )

    if result.get("status") == "already_generated":
        return ApiResponse(data=result)

    return ApiResponse(data=result)


@router.get("/node/{knowledge_node_id}", response_model=ApiResponse)
def get_node_resources(
    knowledge_node_id: str,
    course_id: int = Query(..., ge=1, description="课程ID"),
    node_name: str | None = Query(None, description="知识点名称"),
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """获取知识点已生成的资源列表。"""
    user = auth_service.get_current_user(cred.credentials, db)
    require_course_access(db, user.id, course_id)

    resources = resource_service.get_node_resources(db, knowledge_node_id, course_id, user.id, node_name)
    resource_filter = resource_service.get_node_resource_filter(
        db,
        user.id,
        course_id,
        knowledge_node_id,
        [item.get("resource_type", "") for item in resources],
    )
    return ApiResponse(data={
        "knowledge_node_id": knowledge_node_id,
        "resources": resources,
        "resource_filter": resource_filter,
    })


@router.post("/openmaic-classroom", response_model=ApiResponse)
def save_openmaic_classroom(
    req: SaveOpenmaicClassroomRequest,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """Save a generated OpenMAIC classroom as a reviewable node resource index."""
    user = auth_service.get_current_user(cred.credentials, db)
    require_course_learning_access(db, user.id, req.course_id)
    result = resource_service.save_openmaic_classroom_resource(
        db,
        knowledge_node_id=req.knowledge_node_id,
        course_id=req.course_id,
        user_id=user.id,
        node_name=req.node_name,
        classroom_id=req.classroom_id,
        classroom_url=req.classroom_url,
        job_id=req.job_id,
        scenes_count=req.scenes_count,
        source_resource_ids=req.source_resource_ids,
    )
    return ApiResponse(data=result)


@router.get("/list", response_model=ApiResponse)
def list_resources(
    course_id: int = Query(..., ge=1, description="课程ID"),
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(20, ge=1, le=100, description="每页条数"),
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """获取当前用户学习路径中已生成的资源列表（分页）。"""
    user = auth_service.get_current_user(cred.credentials, db)
    require_course_access(db, user.id, course_id)
    result = resource_service.list_user_path_resources(db, user.id, course_id, page, page_size)
    return ApiResponse(data=result)


@router.get("/item/{resource_id}", response_model=ApiResponse)
def get_resource_item(
    resource_id: int,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """\u6309 ID \u83b7\u53d6\u5355\u4e2a\u8d44\u6e90\u8be6\u60c5\u3002"""
    user = auth_service.get_current_user(cred.credentials, db)
    resource_row = db.get(ResourceItem, resource_id)
    if resource_row is not None:
        require_course_access(db, user.id, resource_row.course_id)
    item = resource_service.get_resource_by_id(db, resource_id, user.id)
    if not item:
        raise HTTPException(status_code=404, detail="\u8d44\u6e90\u4e0d\u5b58\u5728")
    item["learning_state"] = resource_service.get_resource_learning_state(db, user.id, resource_id)
    return ApiResponse(data=item)


@router.get("/status/{knowledge_node_id}", response_model=ApiResponse)
def get_generation_status(
    knowledge_node_id: str,
    course_id: int = Query(..., ge=1, description="课程ID"),
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """查询知识点资源生成状态。"""
    user = auth_service.get_current_user(cred.credentials, db)
    require_course_access(db, user.id, course_id)

    status = resource_service.get_generation_status(db, knowledge_node_id, course_id, user.id)
    return ApiResponse(data=status)


@router.post("/item/{resource_id}/event", response_model=ApiResponse)
def record_resource_event(
    resource_id: int,
    body: ResourceLearningEventRequest,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """\u8bb0\u5f55\u5b66\u751f\u5bf9\u8d44\u6e90\u7684\u6d4f\u89c8\u3001\u5b8c\u6210\u6216\u53cd\u9988\u884c\u4e3a\u3002"""
    user = auth_service.get_current_user(cred.credentials, db)
    resource_row = db.get(ResourceItem, resource_id)
    if resource_row is not None:
        require_course_learning_access(db, user.id, resource_row.course_id)
    result = resource_service.record_resource_learning_event(
        db,
        user_id=user.id,
        resource_id=resource_id,
        event_type=body.event_type,
        progress_percent=body.progress_percent,
        duration_seconds=body.duration_seconds,
        rating=body.rating,
        note=body.note,
    )
    if result.get("error"):
        if result.get("status") == "not_found":
            raise HTTPException(status_code=404, detail=result["error"])
        return ApiResponse(code=-1, message=result["error"], data=result)
    return ApiResponse(data=result)
