import logging
import threading

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.core.database import SessionLocal, get_db
from app.schemas.auth import ApiResponse
from app.schemas.knowledge_graph import BuildGraphRequest
from app.services import auth as auth_service
from app.services import knowledge_graph as kg_service

router = APIRouter(prefix="/api/knowledge-graph", tags=["knowledge-graph"])
security = HTTPBearer()
logger = logging.getLogger(__name__)

_last_build_result: dict | None = None


def _build_background(course_id: int, knowledge_base_id: int | None):
    global _last_build_result
    db = SessionLocal()
    try:
        result = kg_service.extract_and_build_graph(db, course_id, knowledge_base_id)
        _last_build_result = result
        logger.info("Knowledge graph build completed: %s", result)
    except Exception as exc:
        _last_build_result = {"status": "error", "message": str(exc)}
        logger.error("Knowledge graph build failed: %s", exc)
    finally:
        db.close()


@router.get("/build/status", response_model=ApiResponse)
def get_build_status(
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    auth_service.get_current_user(cred.credentials, db)
    return ApiResponse(data=_last_build_result or {"status": "idle"})


@router.get("", response_model=ApiResponse)
def get_graph(
    course_id: int = Query(1, ge=1),
    with_mastery: bool = Query(False),
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    user = auth_service.get_current_user(cred.credentials, db)
    data = kg_service.get_graph_data(
        course_id,
        db=db,
        user_id=user.id,
        with_mastery=with_mastery,
    )
    return ApiResponse(data=data)


@router.get("/node/{node_id}", response_model=ApiResponse)
def get_node(
    node_id: str,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    auth_service.get_current_user(cred.credentials, db)
    detail = kg_service.get_node_detail(node_id)
    if not detail:
        raise HTTPException(status_code=404, detail="Knowledge node not found")

    from app.models.resource import ResourceItem

    detail["resource_count"] = db.execute(
        select(func.count(ResourceItem.id)).where(ResourceItem.knowledge_node_id == node_id)
    ).scalar() or 0

    from app.models.learning_path import LearningPathNode

    path_nodes = db.execute(
        select(LearningPathNode)
        .where(LearningPathNode.knowledge_node_id == node_id)
        .order_by(desc(LearningPathNode.completed_at))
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
    auth_service.get_current_user(cred.credentials, db)
    if req is None:
        req = BuildGraphRequest()

    ok, msg = kg_service.check_prerequisites(db, req.course_id)
    if not ok:
        return ApiResponse(code=-1, message=msg, data={"status": "error"})

    global _last_build_result
    _last_build_result = {"status": "building"}
    thread = threading.Thread(
        target=_build_background,
        args=(req.course_id, req.knowledge_base_id),
        daemon=True,
    )
    thread.start()
    return ApiResponse(data={"status": "building", "message": "Knowledge graph build started."})


@router.delete("", response_model=ApiResponse)
def delete_graph(
    course_id: int = Query(1, ge=1),
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    auth_service.get_current_user(cred.credentials, db)
    kg_service.delete_graph(course_id)
    return ApiResponse(data={"status": "deleted"})
