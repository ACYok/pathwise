"""反馈 API — 反馈事件查询 + 手动触发画像更新。"""

from fastapi import APIRouter, Depends, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.services import auth as auth_service
from app.services import feedback as feedback_service
from app.services.course_access import require_course_access

router = APIRouter(prefix="/api/feedback", tags=["反馈"])
security = HTTPBearer()


@router.get("/events")
def get_feedback_events(
    course_id: int = Query(..., ge=1),
    limit: int = Query(20, ge=1, le=100),
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    user = auth_service.get_current_user(cred.credentials, db)
    require_course_access(db, user.id, course_id)
    events = feedback_service.get_feedback_events(db, user.id, course_id, limit)
    return {"code": 0, "message": "ok", "data": {"events": events}}


@router.post("/apply")
def apply_feedback(
    course_id: int = Query(..., ge=1),
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    user = auth_service.get_current_user(cred.credentials, db)
    require_course_access(db, user.id, course_id)
    result = feedback_service.apply_feedback_to_profile(db, user.id, course_id)
    if result is None:
        return {"code": -1, "message": "未找到画像或无反馈事件", "data": None}
    return {"code": 0, "message": "画像已更新", "data": result}
