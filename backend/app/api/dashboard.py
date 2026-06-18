"""首页控制台 API。"""

from fastapi import APIRouter, Depends, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.auth import ApiResponse
from app.services import auth as auth_service
from app.services import dashboard as dashboard_service

router = APIRouter(prefix="/api/dashboard", tags=["首页控制台"])
security = HTTPBearer()


class DailyGoalUpdate(BaseModel):
    target_nodes: int = Field(ge=1, le=20)


@router.get("", response_model=ApiResponse)
def get_dashboard(
    course_id: int = Query(..., ge=1),
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    user = auth_service.get_current_user(cred.credentials, db)
    return ApiResponse(data=dashboard_service.get_dashboard(db, user.id, course_id))


@router.put("/daily-goal", response_model=ApiResponse)
def update_daily_goal(
    body: DailyGoalUpdate,
    course_id: int = Query(..., ge=1),
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    user = auth_service.get_current_user(cred.credentials, db)
    data = dashboard_service.save_daily_goal(
        db,
        user.id,
        course_id,
        body.target_nodes,
    )
    return ApiResponse(data=data)
