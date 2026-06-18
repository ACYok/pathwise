"""学生画像 API 路由。"""

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session
from sqlalchemy import desc, select

from app.core.database import get_db
from app.models.student_profile import StudentProfile, StudentProfileVersion
from app.schemas.auth import ApiResponse
from app.schemas.profile import LearningGoalCreate, LearningGoalUpdate
from app.services import auth as auth_service
from app.services import profile_dashboard as profile_dashboard_service

router = APIRouter(prefix="/api/profile", tags=["学生画像"])
security = HTTPBearer()


@router.get("/dashboard", response_model=ApiResponse)
def get_profile_dashboard(
    course_id: int = Query(..., ge=1),
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """获取学习画像页面所需的真实聚合数据。"""
    user = auth_service.get_current_user(cred.credentials, db)
    return ApiResponse(
        data=profile_dashboard_service.get_profile_dashboard(
            db,
            user.id,
            course_id,
        )
    )


@router.post("/goals", response_model=ApiResponse)
def create_learning_goal(
    body: LearningGoalCreate,
    course_id: int = Query(..., ge=1),
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    user = auth_service.get_current_user(cred.credentials, db)
    return ApiResponse(data=profile_dashboard_service.create_goal(
        db,
        user.id,
        course_id,
        body.title,
        body.note,
        body.deadline,
    ))


@router.patch("/goals/{goal_id}", response_model=ApiResponse)
def update_learning_goal(
    goal_id: int,
    body: LearningGoalUpdate,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    user = auth_service.get_current_user(cred.credentials, db)
    data = profile_dashboard_service.update_goal(
        db,
        user.id,
        goal_id,
        body.model_dump(exclude_unset=True),
    )
    if data is None:
        raise HTTPException(status_code=404, detail="学习目标不存在")
    return ApiResponse(data=data)


@router.delete("/goals/{goal_id}", response_model=ApiResponse)
def delete_learning_goal(
    goal_id: int,
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    user = auth_service.get_current_user(cred.credentials, db)
    if not profile_dashboard_service.delete_goal(db, user.id, goal_id):
        raise HTTPException(status_code=404, detail="学习目标不存在")
    return ApiResponse(data={"deleted": True, "goal_id": goal_id})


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


@router.get("/versions", response_model=ApiResponse)
def get_profile_versions(
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """获取画像版本历史。"""
    user = auth_service.get_current_user(cred.credentials, db)

    profile = db.execute(
        select(StudentProfile).where(StudentProfile.user_id == user.id)
    ).scalar_one_or_none()

    if not profile:
        return ApiResponse(data=[])

    versions = db.execute(
        select(StudentProfileVersion)
        .where(StudentProfileVersion.profile_id == profile.id)
        .order_by(desc(StudentProfileVersion.version))
    ).scalars().all()

    return ApiResponse(data=[
        {
            "id": v.id,
            "version": v.version,
            "changes_json": v.changes_json,
            "source": v.source,
            "created_at": v.created_at.isoformat() if v.created_at else None,
        }
        for v in versions
    ])


@router.get("/radar", response_model=ApiResponse)
def get_profile_radar(
    course_id: int = Query(..., ge=1),
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """获取知识掌握雷达图数据，与画像仪表盘使用同一真实数据口径。"""
    user = auth_service.get_current_user(cred.credentials, db)
    dashboard = profile_dashboard_service.get_profile_dashboard(
        db,
        user.id,
        course_id,
    )
    return ApiResponse(data=dashboard["radar"])
