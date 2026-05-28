"""资源生成 API 路由。"""

import logging

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.auth import ApiResponse
from app.schemas.resource import GenerateResourceRequest
from app.services import auth as auth_service
from app.services import resource as resource_service
from app.core.graph import query_node_detail, get_session as get_graph_session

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
    auth_service.get_current_user(cred.credentials, db)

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
        db, req.knowledge_node_id, req.course_id, node_name, category, description
    )

    if result.get("status") == "already_generated":
        return ApiResponse(data=result)

    return ApiResponse(data=result)


@router.get("/node/{knowledge_node_id}", response_model=ApiResponse)
def get_node_resources(
    knowledge_node_id: str,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """获取知识点已生成的资源列表。"""
    auth_service.get_current_user(cred.credentials, db)

    resources = resource_service.get_node_resources(db, knowledge_node_id)
    return ApiResponse(data={
        "knowledge_node_id": knowledge_node_id,
        "resources": resources,
    })


@router.get("/status/{knowledge_node_id}", response_model=ApiResponse)
def get_generation_status(
    knowledge_node_id: str,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """查询知识点资源生成状态。"""
    auth_service.get_current_user(cred.credentials, db)

    status = resource_service.get_generation_status(db, knowledge_node_id)
    return ApiResponse(data=status)
