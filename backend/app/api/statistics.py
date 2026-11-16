"""学习统计 API — 完整版（支持总览/趋势/日历/诊断/排行/复盘）。"""

from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.study_session import StudySession
from app.schemas.auth import ApiResponse
from app.services import auth as auth_service
from app.services import statistics as stats_svc
from app.services.course_access import require_course_access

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
    require_course_access(db, user.id, course_id)
    session = StudySession(
        user_id=user.id,
        course_id=course_id,
        node_id=node_id or None,
        duration_seconds=0,
    )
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
        require_course_access(db, user.id, session.course_id)
        session.duration_seconds = duration_seconds
        db.commit()
    return ApiResponse(data={"status": "ok"})


@router.get("/overview")
def get_statistics_overview(
    course_id: int = Query(..., ge=1),
    days: int = Query(30, description="时间范围天数：7/30/90/0(全部)"),
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """获取增强版学习统计总览（含周环比、目标达成率、掌握度）。"""
    user = auth_service.get_current_user(cred.credentials, db)
    require_course_access(db, user.id, course_id)
    data = stats_svc.get_overview(db, user.id, course_id)
    return ApiResponse(data=data)


@router.get("/trend")
def get_trend_data(
    course_id: int = Query(..., ge=1),
    days: int = Query(30, ge=7, le=90),
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """获取学习趋势数据（每日学习时长、完成节点数、评估得分）。"""
    user = auth_service.get_current_user(cred.credentials, db)
    require_course_access(db, user.id, course_id)
    data = stats_svc.get_trend(db, user.id, course_id, days=days)
    return ApiResponse(data=data)


@router.get("/calendar")
def get_study_calendar(
    course_id: int = Query(..., ge=1),
    months: int = Query(3, ge=1, le=6),
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """获取学习日历热力图数据（最近N个月每天的学习时长+完成节点数）。"""
    user = auth_service.get_current_user(cred.credentials, db)
    require_course_access(db, user.id, course_id)
    data = stats_svc.get_calendar(db, user.id, course_id, months=months)
    return ApiResponse(data=data)


@router.get("/diagnosis")
def get_diagnosis_data(
    course_id: int = Query(..., ge=1),
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """获取学习诊断数据（高效时段、薄弱维度、建议操作）。"""
    user = auth_service.get_current_user(cred.credentials, db)
    require_course_access(db, user.id, course_id)
    data = stats_svc.get_diagnosis(db, user.id, course_id)
    return ApiResponse(data=data)


@router.get("/efficiency-ranking")
def get_efficiency_ranking(
    course_id: int = Query(..., ge=1),
    limit: int = Query(10, ge=1, le=50),
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """获取知识点效率排行。"""
    user = auth_service.get_current_user(cred.credentials, db)
    require_course_access(db, user.id, course_id)
    data = stats_svc.get_efficiency_ranking(db, user.id, course_id, limit=limit)
    return ApiResponse(data=data)


@router.get("/goal-review")
def get_goal_review_data(
    course_id: int = Query(..., ge=1),
    cred: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """获取目标复盘数据（按星期聚合达标情况）。"""
    user = auth_service.get_current_user(cred.credentials, db)
    require_course_access(db, user.id, course_id)
    data = stats_svc.get_goal_review(db, user.id, course_id)
    return ApiResponse(data=data)
