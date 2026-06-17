"""学习画像页面的数据聚合与学习目标服务。"""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.assessment import CourseLearningAssessment
from app.models.knowledge_point import CourseKnowledgePoint
from app.models.learning_path import LearningPath, LearningPathNode, StudentCourseProgress
from app.models.mastery import StudentKnowledgeMastery
from app.models.student_profile import StudentProfile
from app.models.study_session import LearningGoal, StudySession

RADAR_CATEGORIES = (
    ("concept", "概念理解"),
    ("theory", "理论基础"),
    ("algorithm", "算法掌握"),
    ("technique", "技术方法"),
    ("tool", "工具应用"),
)
VALID_GOAL_STATUSES = {"not_started", "in_progress", "completed"}


def _safe_json(value: str | None, fallback):
    if not value:
        return fallback
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return fallback


def _percent(value: float | int | None) -> int | None:
    if value is None:
        return None
    numeric = float(value)
    if numeric <= 1:
        numeric *= 100
    return max(0, min(100, round(numeric)))


def _naive_utc(value: datetime | None) -> datetime | None:
    if value is None or value.tzinfo is None:
        return value
    return value.astimezone(timezone.utc).replace(tzinfo=None)


def _profile_dict(profile: StudentProfile | None) -> dict | None:
    if profile is None:
        return None
    return {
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
        "summary": None,
        "created_at": profile.created_at.isoformat() if profile.created_at else None,
        "updated_at": profile.updated_at.isoformat() if profile.updated_at else None,
    }


def _knowledge_maps(
    db: Session,
    course_id: int,
) -> tuple[dict[str, str], dict[str, str]]:
    points = db.execute(
        select(CourseKnowledgePoint).where(CourseKnowledgePoint.course_id == course_id)
    ).scalars().all()
    names: dict[str, str] = {}
    categories: dict[str, str] = {}
    for point in points:
        keys = {str(point.id), point.name}
        if point.neo4j_node_id:
            keys.add(point.neo4j_node_id)
        for key in keys:
            names[key] = point.name
            categories[key] = point.category or "concept"
    return names, categories


def _dimension_description(row: StudentKnowledgeMastery) -> str:
    dimensions = [
        ("概念理解", row.concept_score),
        ("细节与推导", row.detail_score),
        ("实践应用", row.application_score),
    ]
    measured = [(label, value) for label, value in dimensions if value is not None]
    if not measured:
        return "已有评估记录，建议继续针对性巩固"
    label, value = min(measured, key=lambda item: item[1])
    return f"{label}得分最低（{_percent(value)}%），建议优先练习"


def _build_radar(
    mastery_rows: list[StudentKnowledgeMastery],
    categories: dict[str, str],
) -> dict:
    scores: dict[str, list[int]] = defaultdict(list)
    for row in mastery_rows:
        category = categories.get(row.knowledge_node_id, "concept")
        if category not in {key for key, _ in RADAR_CATEGORIES}:
            category = "concept"
        score = _percent(row.mastery_score)
        if score is not None:
            scores[category].append(score)

    return {
        "dimensions": [label for _, label in RADAR_CATEGORIES],
        "requirement": [80 for _ in RADAR_CATEGORIES],
        "mastery": [
            round(sum(scores[key]) / len(scores[key])) if scores[key] else 0
            for key, _ in RADAR_CATEGORIES
        ],
        "sample_counts": [len(scores[key]) for key, _ in RADAR_CATEGORIES],
        "max": 100,
    }


def _build_weaknesses(
    mastery_rows: list[StudentKnowledgeMastery],
    names: dict[str, str],
) -> list[dict]:
    weak_rows = [
        row
        for row in mastery_rows
        if row.status == "weak" or float(row.mastery_score or 0) < 0.7
    ]
    weak_rows.sort(key=lambda row: (float(row.mastery_score or 0), -(row.attempts or 0)))
    return [
        {
            "knowledge_node_id": row.knowledge_node_id,
            "name": names.get(row.knowledge_node_id, row.knowledge_node_id),
            "description": _dimension_description(row),
            "mastery": _percent(row.mastery_score),
            "attempts": row.attempts or 0,
            "status": row.status,
        }
        for row in weak_rows[:8]
    ]


def _build_error_patterns(mastery_rows: list[StudentKnowledgeMastery]) -> list[dict]:
    definitions = (
        ("concept", "概念理解偏差", "concept_score"),
        ("detail", "推导过程遗漏", "detail_score"),
        ("application", "实践应用生疏", "application_score"),
    )
    patterns = []
    for key, label, attr in definitions:
        values = [float(getattr(row, attr)) for row in mastery_rows if getattr(row, attr) is not None]
        if values:
            patterns.append({
                "key": key,
                "label": label,
                "percentage": max(0, min(100, round((1 - sum(values) / len(values)) * 100))),
                "sample_size": len(values),
            })

    attempted = [row for row in mastery_rows if (row.attempts or 0) > 0]
    if attempted:
        repeated = sum(1 for row in attempted if (row.attempts or 0) > 1)
        patterns.append({
            "key": "transfer",
            "label": "知识迁移不足",
            "percentage": round(repeated * 100 / len(attempted)),
            "sample_size": len(attempted),
        })
    return sorted(patterns, key=lambda item: item["percentage"], reverse=True)


def _goal_to_dict(goal: LearningGoal) -> dict:
    return {
        "id": goal.id,
        "kind": "custom",
        "title": goal.title,
        "note": goal.note or "",
        "status": goal.status,
        "deadline": goal.deadline.isoformat() if goal.deadline else None,
        "completed_at": goal.completed_at.isoformat() if goal.completed_at else None,
        "editable": True,
    }


def _build_goals(
    db: Session,
    user_id: int,
    course_id: int,
    profile: StudentProfile | None,
    progress: StudentCourseProgress | None,
    study_days: int,
) -> list[dict]:
    custom = db.execute(
        select(LearningGoal)
        .where(LearningGoal.user_id == user_id, LearningGoal.course_id == course_id)
        .order_by(LearningGoal.status, LearningGoal.created_at.desc())
    ).scalars().all()
    goals = [_goal_to_dict(goal) for goal in custom]

    if progress and progress.total_nodes_count:
        goals.append({
            "id": None,
            "kind": "course_progress",
            "title": (
                f"完成课程核心节点学习"
                f"（{progress.completed_nodes_count}/{progress.total_nodes_count}）"
            ),
            "note": "来自当前课程学习路径",
            "status": (
                "completed"
                if progress.status == "completed"
                else "in_progress"
                if progress.completed_nodes_count
                else "not_started"
            ),
            "deadline": None,
            "completed_at": (
                progress.completed_at.isoformat() if progress.completed_at else None
            ),
            "editable": False,
        })

    if profile and profile.learning_goal:
        goals.append({
            "id": None,
            "kind": "profile",
            "title": profile.learning_goal,
            "note": "来自学习画像采集",
            "status": "in_progress",
            "deadline": None,
            "completed_at": None,
            "editable": False,
        })

    goals.append({
        "id": None,
        "kind": "study_habit",
        "title": "累计完成 7 个有效学习日",
        "note": f"当前已记录 {study_days} 个学习日",
        "status": "completed" if study_days >= 7 else "in_progress",
        "deadline": None,
        "completed_at": None,
        "editable": False,
    })
    return goals[:8]


def _build_suggestion(
    profile: StudentProfile | None,
    assessment: CourseLearningAssessment | None,
    weaknesses: list[dict],
    patterns: list[dict],
) -> dict:
    summary = (
        assessment.recommendation_text
        if assessment and assessment.recommendation_text
        else "完成节点评估后，系统会基于真实掌握数据生成学习建议。"
    )
    actions: list[str] = []
    if weaknesses:
        actions.append(f"优先复习「{weaknesses[0]['name']}」，完成一次针对性练习")
    if patterns:
        actions.append(f"重点改善“{patterns[0]['label']}”，练习后立即复盘")
    if profile and profile.resource_preference:
        actions.append(f"优先使用偏好的学习资源：{profile.resource_preference}")
    return {"summary": summary, "action_items": actions[:3]}


def get_profile_dashboard(
    db: Session,
    user_id: int,
    course_id: int,
) -> dict:
    profile = db.execute(
        select(StudentProfile).where(StudentProfile.user_id == user_id)
    ).scalar_one_or_none()
    progress = db.execute(
        select(StudentCourseProgress).where(
            StudentCourseProgress.user_id == user_id,
            StudentCourseProgress.course_id == course_id,
        )
    ).scalar_one_or_none()
    latest_path = db.execute(
        select(LearningPath)
        .where(LearningPath.user_id == user_id, LearningPath.course_id == course_id)
        .order_by(LearningPath.id.desc())
        .limit(1)
    ).scalar_one_or_none()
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
    study_days = db.execute(
        select(func.count(func.distinct(func.date(StudySession.created_at)))).where(
            StudySession.user_id == user_id,
            StudySession.course_id == course_id,
            StudySession.duration_seconds > 0,
        )
    ).scalar() or 0

    names, categories = _knowledge_maps(db, course_id)
    weaknesses = _build_weaknesses(mastery_rows, names)
    if not weaknesses:
        assessed_weaknesses = (
            _safe_json(assessment.weakness_areas_text, [])
            if assessment
            else []
        )
        if not assessed_weaknesses and profile and profile.weak_points:
            assessed_weaknesses = [
                item.strip()
                for item in profile.weak_points.replace("；", ",").replace("，", ",").split(",")
                if item.strip()
            ]
        weaknesses = [
            {
                "knowledge_node_id": "",
                "name": name,
                "description": "来自最近画像或课程评估，尚无节点掌握度记录",
                "mastery": None,
                "attempts": 0,
                "status": "unmeasured",
            }
            for name in assessed_weaknesses[:8]
        ]
    patterns = _build_error_patterns(mastery_rows)
    application_values = [
        float(row.application_score)
        for row in mastery_rows
        if row.application_score is not None
    ]
    practice_score = (
        int(sum(application_values) * 100 / len(application_values) + 0.500000001)
        if application_values
        else None
    )
    total_nodes = progress.total_nodes_count if progress else 0
    completed_nodes = progress.completed_nodes_count if progress else 0
    progress_percent = round(completed_nodes * 100 / total_nodes) if total_nodes else 0
    mastered_count = sum(1 for row in mastery_rows if row.status == "mastered")

    return {
        "profile": _profile_dict(profile),
        "summary": {
            "level": max(1, 1 + mastered_count // 3),
            "progress_percent": progress_percent,
            "study_days": int(study_days),
            "overall_score": assessment.overall_score if assessment else None,
            "practice_score": practice_score,
            "practice_level": (
                "熟练"
                if practice_score is not None and practice_score >= 80
                else "进阶中"
                if practice_score is not None and practice_score >= 60
                else "基础"
                if practice_score is not None
                else "待评估"
            ),
        },
        "progress": {
            "course_id": course_id,
            "path_id": latest_path.id if latest_path else None,
            "current_node_id": progress.current_node_id if progress else None,
            "completed_nodes_count": completed_nodes,
            "total_nodes_count": total_nodes,
            "status": progress.status if progress else "not_started",
        },
        "assessment": {
            "overall_score": assessment.overall_score,
            "dimension_scores": _safe_json(assessment.dimension_scores_json, {}),
            "strength_areas": _safe_json(assessment.strength_areas_text, []),
            "weakness_areas": _safe_json(assessment.weakness_areas_text, []),
            "recommendation": assessment.recommendation_text or "",
            "assessed_at": assessment.assessed_at.isoformat() if assessment.assessed_at else None,
        } if assessment else None,
        "radar": _build_radar(mastery_rows, categories),
        "weaknesses": weaknesses,
        "error_patterns": patterns,
        "goals": _build_goals(db, user_id, course_id, profile, progress, int(study_days)),
        "suggestion": _build_suggestion(profile, assessment, weaknesses, patterns),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }


def create_goal(
    db: Session,
    user_id: int,
    course_id: int,
    title: str,
    note: str | None = None,
    deadline: datetime | None = None,
) -> dict:
    goal = LearningGoal(
        user_id=user_id,
        course_id=course_id,
        title=title.strip(),
        note=note.strip() if note else None,
        deadline=_naive_utc(deadline),
        status="not_started",
    )
    db.add(goal)
    db.commit()
    db.refresh(goal)
    return _goal_to_dict(goal)


def update_goal(
    db: Session,
    user_id: int,
    goal_id: int,
    changes: dict,
) -> dict | None:
    goal = db.execute(
        select(LearningGoal).where(
            LearningGoal.id == goal_id,
            LearningGoal.user_id == user_id,
        )
    ).scalar_one_or_none()
    if goal is None:
        return None
    if "title" in changes and changes["title"] is not None:
        goal.title = changes["title"].strip()
    if "note" in changes:
        goal.note = changes["note"].strip() if changes["note"] else None
    if "deadline" in changes:
        goal.deadline = _naive_utc(changes["deadline"])
    if changes.get("status") in VALID_GOAL_STATUSES:
        goal.status = changes["status"]
        goal.completed_at = (
            datetime.now(timezone.utc).replace(tzinfo=None)
            if goal.status == "completed"
            else None
        )
    db.commit()
    db.refresh(goal)
    return _goal_to_dict(goal)


def delete_goal(db: Session, user_id: int, goal_id: int) -> bool:
    goal = db.execute(
        select(LearningGoal).where(
            LearningGoal.id == goal_id,
            LearningGoal.user_id == user_id,
        )
    ).scalar_one_or_none()
    if goal is None:
        return False
    db.delete(goal)
    db.commit()
    return True
