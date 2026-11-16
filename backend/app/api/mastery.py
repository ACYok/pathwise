from fastapi import APIRouter, Depends, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.auth import ApiResponse
from app.schemas.mastery import SelfAssessmentRequest
from app.services import auth as auth_service
from app.services import knowledge_graph as kg_service
from app.services.course_access import require_course_access
from app.services.mastery import get_self_assessment_status, save_self_assessment

router = APIRouter(prefix="/api/mastery", tags=["mastery"])
security = HTTPBearer()


@router.get("/self-assessment/status", response_model=ApiResponse)
def self_assessment_status(
    course_id: int = Query(..., ge=1),
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    user = auth_service.get_current_user(cred.credentials, db)
    require_course_access(db, user.id, course_id)
    graph_data = kg_service.get_graph_data(course_id, db=db, user_id=user.id, with_mastery=True)
    status = get_self_assessment_status(db, user.id, course_id, graph_data)
    return ApiResponse(data=status)


@router.post("/self-assessment", response_model=ApiResponse)
def submit_self_assessment(
    req: SelfAssessmentRequest,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    user = auth_service.get_current_user(cred.credentials, db)
    require_course_access(db, user.id, req.course_id)
    result = save_self_assessment(
        db,
        user_id=user.id,
        course_id=req.course_id,
        items=[item.model_dump() for item in req.items],
    )
    db.commit()
    return ApiResponse(data=result)
