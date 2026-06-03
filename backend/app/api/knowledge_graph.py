import logging
import threading

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select, func, desc
from sqlalchemy.orm import Session

from app.core.database import SessionLocal, get_db
from app.schemas.auth import ApiResponse
from app.schemas.knowledge_graph import BuildGraphRequest
from app.services import auth as auth_service
from app.services import knowledge_graph as kg_service

router = APIRouter(prefix="/api/knowledge-graph", tags=["知识图谱"])
security = HTTPBearer()
logger = logging.getLogger(__name__)

_last_build_result: dict | None = None


def _build_background(course_id: int, knowledge_base_id: int | None):
    global _last_build_result
    db = SessionLocal()
    try:
        result = kg_service.extract_and_build_graph(db, course_id, knowledge_base_id)
        _last_build_result = result
        logger.info(f"Knowledge graph build completed: {result}")
    except Exception as e:
        _last_build_result = {"status": "error", "message": str(e)}
        logger.error(f"Knowledge graph build failed: {e}")
    finally:
        db.close()


@router.get("/build/status", response_model=ApiResponse)
def get_build_status(
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """查询最近一次构建结果。"""
    auth_service.get_current_user(cred.credentials, db)
    return ApiResponse(data=_last_build_result or {"status": "idle"})


@router.get("", response_model=ApiResponse)
def get_graph(
    course_id: int = Query(1, ge=1),
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """获取课程完整知识图谱。"""
    auth_service.get_current_user(cred.credentials, db)
    data = kg_service.get_graph_data(course_id)
    return ApiResponse(data=data)


@router.get("/node/{node_id}", response_model=ApiResponse)
def get_node(
    node_id: str,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """获取单个知识点详情及邻居节点（含资源数和学习状态）。"""
    auth_service.get_current_user(cred.credentials, db)
    detail = kg_service.get_node_detail(node_id)
    if not detail:
        raise HTTPException(status_code=404, detail="知识点不存在")

    # 查询该知识点关联的资源数量
    from app.models.resource import ResourceItem
    resource_count = db.execute(
        select(func.count(ResourceItem.id)).where(
            ResourceItem.knowledge_node_id == node_id
        )
    ).scalar() or 0
    detail["resource_count"] = resource_count

    # 查询该知识点的学习进度
    from app.models.learning_path import LearningPath, LearningPathNode
    path_nodes = db.execute(
        select(LearningPathNode).where(
            LearningPathNode.knowledge_node_id == node_id
        ).order_by(desc(LearningPathNode.completed_at))
    ).scalars().all()

    if path_nodes:
        latest = path_nodes[0]
        detail["learning_status"] = latest.status
        detail["suggested_duration"] = latest.suggested_duration_minutes

    return ApiResponse(data=detail)


@router.post("/build", response_model=ApiResponse)
def build_graph(
    req: BuildGraphRequest = None,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """触发知识图谱构建（后台线程异步执行）。"""
    auth_service.get_current_user(cred.credentials, db)
    if req is None:
        req = BuildGraphRequest()

    # 前置检查：Neo4j 是否可用 + 是否有已完成材料
    neo4j_ok, neo4j_msg = kg_service.check_prerequisites(db, req.course_id)
    if not neo4j_ok:
        return ApiResponse(code=-1, message=neo4j_msg, data={"status": "error"})

    # 后台线程执行
    global _last_build_result
    _last_build_result = {"status": "building"}
    thread = threading.Thread(
        target=_build_background,
        args=(req.course_id, req.knowledge_base_id),
        daemon=True,
    )
    thread.start()

    return ApiResponse(data={"status": "building", "message": "知识图谱构建已启动，请稍后刷新查看"})


@router.delete("", response_model=ApiResponse)
def delete_graph(
    course_id: int = Query(1, ge=1),
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """清除课程知识图谱。"""
    auth_service.get_current_user(cred.credentials, db)
    kg_service.delete_graph(course_id)
    return ApiResponse(data={"status": "deleted"})
