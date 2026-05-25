"""学生画像 API 路由。"""

from fastapi import APIRouter, Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session
from sqlalchemy import select

from app.core.database import get_db
from app.models.student_profile import StudentProfile
from app.schemas.auth import ApiResponse
from app.services import auth as auth_service

router = APIRouter(prefix="/api/profile", tags=["学生画像"])
security = HTTPBearer()


@router.get("/me", response_model=ApiResponse)
def get_my_profile(
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """查询当前用户的画像。"""
    user = auth_service.get_current_user(cred.credentials, db)

    profile = db.execute(
        select(StudentProfile).where(StudentProfile.user_id == user.id)
    ).scalar_one_or_none()

    if not profile:
        return ApiResponse(data=None)

    return ApiResponse(data={
        "id": profile.id,
        "user_id": profile.user_id,
        "major": profile.major,
        "grade": profile.grade,
        "knowledge_base": profile.knowledge_base,
        "learning_goal": profile.learning_goal,
        "learning_pace": profile.learning_pace,
        "cognitive_style": profile.cognitive_style,
        "weak_points": profile.weak_points,
        "resource_preference": profile.resource_preference,
        "status": profile.status,
        "summary": getattr(profile, "summary", ""),
        "created_at": profile.created_at.isoformat() if profile.created_at else None,
        "updated_at": profile.updated_at.isoformat() if profile.updated_at else None,
    })
