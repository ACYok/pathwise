"""Personalized classroom API routes."""

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.auth import ApiResponse
from app.schemas.classroom import ClassroomEventRequest, GeneratePersonalizedClassroomRequest
from app.services import auth as auth_service
from app.services.personalized_classroom import (
    get_personalized_classroom_status,
    record_personalized_classroom_event,
    start_personalized_classroom_generation,
)

router = APIRouter(prefix="/api/classroom", tags=["personalized_classroom"])
security = HTTPBearer()


@router.post("/generate", response_model=ApiResponse)
def generate_personalized_classroom(
    req: GeneratePersonalizedClassroomRequest,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    user = auth_service.get_current_user(cred.credentials, db)
    result = start_personalized_classroom_generation(
        db,
        user_id=user.id,
        course_id=req.course_id,
        knowledge_node_id=req.knowledge_node_id,
        node_name=req.node_name,
        branch_id=req.branch_id,
        force_regenerate=req.force_regenerate,
    )
    return ApiResponse(data=result)


@router.get("/status/{run_id}", response_model=ApiResponse)
def get_classroom_status(
    run_id: str,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    user = auth_service.get_current_user(cred.credentials, db)
    result = get_personalized_classroom_status(db, run_id, user_id=user.id)
    if result.get("status") == "not_found":
        raise HTTPException(status_code=404, detail=result.get("message") or "Classroom run not found.")
    return ApiResponse(data=result)


@router.post("/events", response_model=ApiResponse)
def record_classroom_event(
    req: ClassroomEventRequest,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    user = auth_service.get_current_user(cred.credentials, db)
    result = record_personalized_classroom_event(
        db,
        user_id=user.id,
        resource_id=req.resource_id,
        course_id=req.course_id,
        knowledge_node_id=req.knowledge_node_id,
        event_type=req.event_type,
        progress_percent=req.progress_percent,
        duration_seconds=req.duration_seconds,
        rating=req.rating,
        note=req.note,
    )
    if result.get("error"):
        if result.get("status") == "not_found":
            raise HTTPException(status_code=404, detail=result["error"])
        return ApiResponse(code=-1, message=result["error"], data=result)
    return ApiResponse(data=result)
