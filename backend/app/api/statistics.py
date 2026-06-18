"""学习统计 API。"""

from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.study_session import StudySession
from app.schemas.auth import ApiResponse
from app.services import auth as auth_service

router = APIRouter(prefix="/api/statistics", tags=["学习统计"])
security = HTTPBearer()


@router.post("/session/start")
def start_study_session(
    course_id: int = Query(..., ge=1),
    node_id: int = Query(0),
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """开始学习会话，返回 session_id。"""
    user = auth_service.get_current_user(cred.credentials, db)
    session = StudySession(user_id=user.id, course_id=course_id, node_id=node_id or None, duration_seconds=0)
    db.add(session)
    db.commit()
    db.refresh(session)
    return ApiResponse(data={"session_id": session.id})


@router.post("/session/{session_id}/stop")
def stop_study_session(
    session_id: int,
    duration_seconds: int = Query(0),
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """结束学习会话，记录时长。"""
    user = auth_service.get_current_user(cred.credentials, db)
    session = db.get(StudySession, session_id)
    if session and session.user_id == user.id:
        session.duration_seconds = duration_seconds
        db.commit()
    return ApiResponse(data={"status": "ok"})


@router.get("/overview")
def get_statistics_overview(
    course_id: int = Query(..., ge=1),
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """获取学习统计总览。"""
    user = auth_service.get_current_user(cred.credentials, db)

    total_seconds = db.execute(
        select(func.coalesce(func.sum(StudySession.duration_seconds), 0))
        .where(StudySession.user_id == user.id, StudySession.course_id == course_id)
    ).scalar()

    session_count = db.execute(
        select(func.count(StudySession.id))
        .where(StudySession.user_id == user.id, StudySession.course_id == course_id)
    ).scalar() or 0

    study_days = db.execute(
        select(func.count(func.distinct(func.date(StudySession.created_at))))
        .where(StudySession.user_id == user.id, StudySession.course_id == course_id)
    ).scalar() or 0

    return ApiResponse(data={
        "total_seconds": total_seconds or 0,
        "session_count": session_count,
        "study_days": study_days,
    })


@router.get("/calendar")
def get_study_calendar(
    course_id: int = Query(..., ge=1),
    months: int = Query(3),
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """获取学习日历热力图数据（最近几个月每天的学习时长）。"""
    user = auth_service.get_current_user(cred.credentials, db)
    since = datetime.now() - timedelta(days=months * 30)

    sessions = db.execute(
        select(StudySession)
        .where(
            StudySession.user_id == user.id,
            StudySession.course_id == course_id,
            StudySession.created_at >= since,
        )
        .order_by(StudySession.created_at)
    ).scalars().all()

    # 按日期聚合
    daily: dict[str, int] = {}
    for s in sessions:
        date_key = s.created_at.strftime("%Y-%m-%d")
        daily[date_key] = daily.get(date_key, 0) + s.duration_seconds

    return ApiResponse(data=[
        {"date": k, "seconds": v} for k, v in sorted(daily.items())
    ])
