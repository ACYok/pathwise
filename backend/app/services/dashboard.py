"""控制台数据聚合服务。"""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.assessment import CourseLearningAssessment
from app.models.course_material import CourseMaterial
from app.models.knowledge_point import CourseKnowledgePoint
from app.models.learning_path import LearningPath, LearningPathNode, StudentCourseProgress
from app.models.mastery import StudentKnowledgeMastery
from app.models.student_profile import Course, StudentProfile
from app.models.study_session import DailyLearningGoal, StudySession

DEFAULT_DAILY_GOAL = 3
COMPLETED_NODE_STATUSES = {"passed", "completed", "branch_passed"}


def _date_key(value: datetime) -> str:
    return value.strftime("%Y-%m-%d")


def _safe_json(value: str | None, fallback):
    if not value:
        return fallback
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return fallback


def _node_name_map(db: Session, course_id: int) -> dict[str, str]:
    points = db.execute(
        select(CourseKnowledgePoint).where(CourseKnowledgePoint.course_id == course_id)
    ).scalars().all()
    names: dict[str, str] = {}
    for point in points:
        names[str(point.id)] = point.name
        if point.neo4j_node_id:
            names[point.neo4j_node_id] = point.name
    return names


def _streak_days(active_dates: set[str], now: datetime) -> int:
    cursor = now
    if _date_key(cursor) not in active_dates:
        cursor -= timedelta(days=1)

    streak = 0
    while _date_key(cursor) in active_dates:
        streak += 1
        cursor -= timedelta(days=1)
    return streak


def get_dashboard(db: Session, user_id: int, course_id: int, now: datetime | None = None) -> dict:
    """聚合控制台需要的真实学习数据。"""
    now = now or datetime.now()
    today = _date_key(now)
    seven_day_start = now - timedelta(days=6)
    calendar_start = now - timedelta(days=89)

    course = db.get(Course, course_id)
    profile = db.execute(
        select(StudentProfile).where(StudentProfile.user_id == user_id)
    ).scalar_one_or_none()

    path = db.execute(
        select(LearningPath)
        .where(LearningPath.user_id == user_id, LearningPath.course_id == course_id)
        .order_by(LearningPath.id.desc())
        .limit(1)
    ).scalar_one_or_none()
    nodes = []
    if path:
        nodes = list(
            db.execute(
                select(LearningPathNode)
                .where(LearningPathNode.path_id == path.id)
                .order_by(LearningPathNode.order_index)
            ).scalars().all()
        )

    progress_row = db.execute(
        select(StudentCourseProgress).where(
            StudentCourseProgress.user_id == user_id,
            StudentCourseProgress.course_id == course_id,
        )
    ).scalar_one_or_none()
    completed_nodes = [node for node in nodes if node.completed_at]
    completed_count = (
        progress_row.completed_nodes_count
        if progress_row
        else len(completed_nodes)
    )
    total_nodes = progress_row.total_nodes_count if progress_row else len(nodes)

    active_node = next(
        (node for node in nodes if node.status in {"active", "branching", "evaluating"}),
        None,
    )
    node_names = _node_name_map(db, course_id)

    assessment = db.execute(
        select(CourseLearningAssessment)
        .where(
            CourseLearningAssessment.user_id == user_id,
            CourseLearningAssessment.course_id == course_id,
        )
        .order_by(CourseLearningAssessment.id.desc())
        .limit(1)
    ).scalar_one_or_none()

    mastery_rows = list(
        db.execute(
            select(StudentKnowledgeMastery).where(
                StudentKnowledgeMastery.user_id == user_id,
                StudentKnowledgeMastery.course_id == course_id,
            )
        ).scalars().all()
    )
    path_node_ids = {node.knowledge_node_id for node in nodes}
    completed_node_ids = {
        node.knowledge_node_id
        for node in nodes
        if node.status in COMPLETED_NODE_STATUSES or node.completed_at
    }
    if path_node_ids:
        mastered_ids = completed_node_ids | {
            row.knowledge_node_id
            for row in mastery_rows
            if row.knowledge_node_id in path_node_ids and row.status == "mastered"
        }
        weak_ids = {
            row.knowledge_node_id
            for row in mastery_rows
            if row.knowledge_node_id in path_node_ids and row.status == "weak"
        } - mastered_ids
        mastered = min(total_nodes, len(mastered_ids))
        weak = min(max(0, total_nodes - mastered), len(weak_ids))
        learning = max(0, total_nodes - mastered - weak)
    else:
        mastered = sum(1 for row in mastery_rows if row.status == "mastered")
        weak = sum(1 for row in mastery_rows if row.status == "weak")
        learning = 0
    average_mastery = 0
    if mastery_rows:
        average_mastery = round(
            sum(float(row.mastery_score or 0) for row in mastery_rows) * 100 / len(mastery_rows)
        )
    overall_score = (
        assessment.overall_score
        if assessment and assessment.overall_score is not None
        else average_mastery
    )

    sessions = list(
        db.execute(
            select(StudySession)
            .where(
                StudySession.user_id == user_id,
                StudySession.course_id == course_id,
                StudySession.created_at >= calendar_start,
            )
            .order_by(StudySession.created_at.desc())
        ).scalars().all()
    )
    total_seconds = db.execute(
        select(func.coalesce(func.sum(StudySession.duration_seconds), 0)).where(
            StudySession.user_id == user_id,
            StudySession.course_id == course_id,
        )
    ).scalar() or 0
    session_count = db.execute(
        select(func.count(StudySession.id)).where(
            StudySession.user_id == user_id,
            StudySession.course_id == course_id,
        )
    ).scalar() or 0

    daily_seconds: dict[str, int] = defaultdict(int)
    for session in sessions:
        daily_seconds[_date_key(session.created_at)] += max(0, session.duration_seconds or 0)

    completed_by_date: dict[str, int] = defaultdict(int)
    for node in completed_nodes:
        completed_by_date[_date_key(node.completed_at)] += 1

    active_dates = {
        date for date, seconds in daily_seconds.items() if seconds > 0
    } | set(completed_by_date)
    week_keys = {
        _date_key(seven_day_start + timedelta(days=offset))
        for offset in range(7)
    }
    trend = []
    for offset in range(7):
        date = seven_day_start + timedelta(days=offset)
        key = _date_key(date)
        trend.append({
            "date": key,
            "seconds": daily_seconds.get(key, 0),
            "completed_nodes": completed_by_date.get(key, 0),
        })

    material_count = db.execute(
        select(func.count(CourseMaterial.id)).where(CourseMaterial.course_id == course_id)
    ).scalar() or 0
    knowledge_point_count = db.execute(
        select(func.count(CourseKnowledgePoint.id)).where(
            CourseKnowledgePoint.course_id == course_id
        )
    ).scalar() or 0
    graph_node_count = db.execute(
        select(func.count(CourseKnowledgePoint.id)).where(
            CourseKnowledgePoint.course_id == course_id,
            CourseKnowledgePoint.neo4j_node_id.is_not(None),
        )
    ).scalar() or 0

    goal = db.execute(
        select(DailyLearningGoal).where(
            DailyLearningGoal.user_id == user_id,
            DailyLearningGoal.course_id == course_id,
        )
    ).scalar_one_or_none()
    target_nodes = goal.target_nodes if goal else DEFAULT_DAILY_GOAL

    activities = []
    for node in completed_nodes:
        activities.append({
            "type": "node_completed",
            "occurred_at": node.completed_at.isoformat(),
            "title": f"完成「{node_names.get(node.knowledge_node_id, node.knowledge_node_id)}」节点",
            "tone": "green",
            "path": f"/learning/{course_id}/node/{node.id}",
        })
    for session in sessions:
        if (session.duration_seconds or 0) <= 0:
            continue
        minutes = max(1, round(session.duration_seconds / 60))
        activities.append({
            "type": "study_session",
            "occurred_at": session.created_at.isoformat(),
            "title": f"完成 {minutes} 分钟专注学习",
            "tone": "blue",
            "path": "/statistics",
        })
    activities.sort(key=lambda item: item["occurred_at"], reverse=True)

    profile_complete = bool(profile and profile.status in {"complete", "completed"})

    return {
        "course": {
            "id": course_id,
            "name": course.name if course else "当前课程",
        },
        "profile": {
            "complete": profile_complete,
            "learning_pace": profile.learning_pace if profile else None,
            "weak_points": profile.weak_points if profile else None,
        },
        "onboarding": {
            "profile_complete": profile_complete,
            "material_uploaded": material_count > 0,
            "graph_built": graph_node_count > 0,
            "path_planned": path is not None,
        },
        "progress": {
            "course_id": course_id,
            "current_node_id": progress_row.current_node_id if progress_row else None,
            "completed_nodes_count": completed_count,
            "total_nodes_count": total_nodes,
            "status": progress_row.status if progress_row else "not_started",
            "started_at": progress_row.started_at.isoformat() if progress_row and progress_row.started_at else None,
            "completed_at": progress_row.completed_at.isoformat() if progress_row and progress_row.completed_at else None,
        },
        "active_node": {
            "id": active_node.id,
            "knowledge_node_name": node_names.get(
                active_node.knowledge_node_id,
                active_node.knowledge_node_id,
            ),
            "status": active_node.status,
        } if active_node else None,
        "assessment": {
            "overall_score": overall_score,
            "weakness_areas": _safe_json(assessment.weakness_areas_text, []) if assessment else [],
            "recommendation": assessment.recommendation_text or "" if assessment else "",
            "assessed_at": assessment.assessed_at.isoformat() if assessment and assessment.assessed_at else None,
        },
        "mastery": {
            "mastered": mastered,
            "weak": weak,
            "learning": learning,
            "overall_score": overall_score,
        },
        "statistics": {
            "total_seconds": int(total_seconds),
            "session_count": int(session_count),
            "study_days": len(active_dates),
            "today_seconds": daily_seconds.get(today, 0),
            "week_seconds": sum(daily_seconds.get(key, 0) for key in week_keys),
            "week_days": sum(1 for key in week_keys if key in active_dates),
            "week_completed_nodes": sum(completed_by_date.get(key, 0) for key in week_keys),
            "streak_days": _streak_days(active_dates, now),
        },
        "trend": trend,
        "calendar": [
            {
                "date": key,
                "seconds": daily_seconds.get(key, 0),
                "completed_nodes": completed_by_date.get(key, 0),
            }
            for key in sorted(active_dates)
            if key >= _date_key(calendar_start)
        ],
        "daily_goal": {
            "target_nodes": target_nodes,
            "completed_nodes": completed_by_date.get(today, 0),
        },
        "knowledge": {
            "material_count": material_count,
            "knowledge_point_count": knowledge_point_count,
            "graph_node_count": graph_node_count,
        },
        "recent_activities": activities[:8],
        "updated_at": now.isoformat(),
    }


def save_daily_goal(db: Session, user_id: int, course_id: int, target_nodes: int) -> dict:
    goal = db.execute(
        select(DailyLearningGoal).where(
            DailyLearningGoal.user_id == user_id,
            DailyLearningGoal.course_id == course_id,
        )
    ).scalar_one_or_none()
    if goal is None:
        goal = DailyLearningGoal(
            user_id=user_id,
            course_id=course_id,
            target_nodes=target_nodes,
        )
        db.add(goal)
    else:
        goal.target_nodes = target_nodes
    db.commit()
    db.refresh(goal)
    return {
        "course_id": course_id,
        "target_nodes": goal.target_nodes,
        "updated_at": goal.updated_at.isoformat() if goal.updated_at else None,
    }
