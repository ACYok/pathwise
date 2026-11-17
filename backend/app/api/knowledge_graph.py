import logging
import threading

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import SessionLocal, get_db
from app.schemas.auth import ApiResponse
from app.schemas.knowledge_graph import BuildGraphRequest
from app.services import auth as auth_service
from app.services import knowledge_graph as kg_service
from app.services.course_access import require_course_access

router = APIRouter(prefix="/api/knowledge-graph", tags=["knowledge-graph"])
security = HTTPBearer()
logger = logging.getLogger(__name__)

_last_build_results: dict[int, dict] = {}
_last_build_course_id: int | None = None


def _build_background(course_id: int, knowledge_base_id: int | None):
    global _last_build_course_id
    db = SessionLocal()
    try:
        result = kg_service.extract_and_build_graph(db, course_id, knowledge_base_id)
        _last_build_results[course_id] = result
        _last_build_course_id = course_id
        logger.info("Knowledge graph build completed: %s", result)
    except Exception as exc:
        _last_build_results[course_id] = {"status": "error", "message": str(exc)}
        _last_build_course_id = course_id
        logger.error("Knowledge graph build failed: %s", exc)
    finally:
        db.close()


@router.get("/build/status", response_model=ApiResponse)
def get_build_status(
    course_id: int | None = Query(None, ge=1),
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    user = auth_service.get_current_user(cred.credentials, db)
    if course_id is not None:
        require_course_access(db, user.id, course_id)
        return ApiResponse(data=_last_build_results.get(course_id, {"status": "idle", "course_id": course_id}))
    latest = _last_build_results.get(_last_build_course_id) if _last_build_course_id is not None else None
    return ApiResponse(data=latest or {"status": "idle", "course_id": None})


@router.get("", response_model=ApiResponse)
def get_graph(
    course_id: int = Query(..., ge=1),
    with_mastery: bool = Query(False),
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    user = auth_service.get_current_user(cred.credentials, db)
    require_course_access(db, user.id, course_id)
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
    user = auth_service.get_current_user(cred.credentials, db)
    detail = kg_service.get_node_detail(node_id)
    if not detail:
        raise HTTPException(status_code=404, detail="Knowledge node not found")

    node_course_id = detail.get("course_id")
    if node_course_id is None:
        raise HTTPException(status_code=404, detail="Knowledge node not found")
    require_course_access(db, user.id, node_course_id)

    from app.models.resource import ResourceItem

    detail["resource_count"] = db.execute(
        select(func.count(ResourceItem.id)).where(
            ResourceItem.knowledge_node_id == node_id,
            ResourceItem.user_id == user.id,
        )
    ).scalar() or 0

    detail.update(kg_service.get_node_learning_snapshot(db, user.id, node_id))

    return ApiResponse(data=detail)


@router.post("/build", response_model=ApiResponse)
def build_graph(
    req: BuildGraphRequest,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    user = auth_service.get_current_user(cred.credentials, db)
    require_course_access(db, user.id, req.course_id, write=True)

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
    course_id: int = Query(..., ge=1),
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    user = auth_service.get_current_user(cred.credentials, db)
    require_course_access(db, user.id, course_id, write=True)
    kg_service.delete_graph(course_id)
    return ApiResponse(data={"status": "deleted"})
