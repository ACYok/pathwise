from __future__ import annotations

from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.mastery import StudentKnowledgeMastery

BKT_INITIAL = 0.3
BKT_TRANSIT = 0.2
BKT_SLIP = 0.1
BKT_GUESS = 0.2

SELF_ASSESSMENT_LEVELS = {
    "unknown": (0.0, "not_started"),
    "not_started": (0.0, "not_started"),
    "heard": (0.2, "learning"),
    "weak": (0.35, "weak"),
    "basic": (0.65, "learning"),
    "mastered": (0.9, "mastered"),
}


def clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def _score_to_unit(value) -> float | None:
    if value is None:
        return None
    try:
        return clamp(float(value) / 100.0)
    except (TypeError, ValueError):
        return None


def update_bkt(p_known: float, correct: bool) -> float:
    p = clamp(p_known)
    if correct:
        denom = p * (1 - BKT_SLIP) + (1 - p) * BKT_GUESS
        p_post = p if denom == 0 else p * (1 - BKT_SLIP) / denom
    else:
        denom = p * BKT_SLIP + (1 - p) * (1 - BKT_GUESS)
        p_post = p if denom == 0 else p * BKT_SLIP / denom
    return clamp(p_post + (1 - p_post) * BKT_TRANSIT)


def _status_for(score: float, dims: dict, attempts: int) -> str:
    dim_values = [
        dims.get("concept_understanding"),
        dims.get("detail_recall"),
        dims.get("application"),
    ]
    numeric_dims = [float(v) for v in dim_values if isinstance(v, (int, float))]
    if score >= 70 and len(numeric_dims) == 3 and all(v >= 60 for v in numeric_dims):
        return "mastered"
    if any(v < 60 for v in numeric_dims):
        return "weak"
    if attempts > 0:
        return "learning"
    return "not_started"


def update_mastery_from_eval(
    db: Session,
    user_id: int,
    course_id: int,
    knowledge_node_id: str,
    eval_data: dict,
) -> StudentKnowledgeMastery:
    mastery = db.execute(
        select(StudentKnowledgeMastery).where(
            StudentKnowledgeMastery.user_id == user_id,
            StudentKnowledgeMastery.knowledge_node_id == knowledge_node_id,
        )
    ).scalar_one_or_none()
    if mastery is None:
        mastery = StudentKnowledgeMastery(
            user_id=user_id,
            course_id=course_id,
            knowledge_node_id=knowledge_node_id,
            bkt_p_known=BKT_INITIAL,
        )
        db.add(mastery)

    score = float(eval_data.get("score", 0) or 0)
    dims = eval_data.get("dimension_scores") or {}
    mastery.course_id = course_id
    mastery.mastery_score = clamp(score / 100.0)
    mastery.concept_score = _score_to_unit(dims.get("concept_understanding"))
    mastery.detail_score = _score_to_unit(dims.get("detail_recall"))
    mastery.application_score = _score_to_unit(dims.get("application"))
    mastery.attempts = (mastery.attempts or 0) + 1
    mastery.last_score = int(round(score))
    mastery.status = _status_for(score, dims, mastery.attempts)
    mastery.mastery_level = mastery.status
    mastery.score = mastery.mastery_score
    mastery.source = "assessment"
    mastery.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    mastery.bkt_p_known = update_bkt(mastery.bkt_p_known or BKT_INITIAL, bool(eval_data.get("passed")))
    db.flush()
    return mastery


def get_course_mastery(db: Session, user_id: int, course_id: int) -> dict[str, dict]:
    rows = db.execute(
        select(StudentKnowledgeMastery).where(
            StudentKnowledgeMastery.user_id == user_id,
            StudentKnowledgeMastery.course_id == course_id,
        )
    ).scalars().all()
    return {
        row.knowledge_node_id: {
            "mastery_score": row.mastery_score,
            "mastery_status": row.status,
            "status": row.status,
            "concept_score": row.concept_score,
            "detail_score": row.detail_score,
            "application_score": row.application_score,
            "attempts": row.attempts,
            "last_score": row.last_score,
            "bkt_p_known": row.bkt_p_known,
        }
        for row in rows
    }


def get_mastery_vector(db: Session, user_id: int, course_id: int, ordered_node_ids: list[str]):
    try:
        import numpy as np
    except ImportError:
        return [0.0 for _ in ordered_node_ids]

    mastery = get_course_mastery(db, user_id, course_id)
    return np.array(
        [float(mastery.get(node_id, {}).get("bkt_p_known", 0.0) or 0.0) for node_id in ordered_node_ids],
        dtype="float32",
    )


def _self_assessment_level(value: str | None) -> tuple[float, str, str]:
    level = str(value or "unknown").strip() or "unknown"
    if level not in SELF_ASSESSMENT_LEVELS:
        level = "unknown"
    score, status = SELF_ASSESSMENT_LEVELS[level]
    return score, status, level


def save_self_assessment(
    db: Session,
    user_id: int,
    course_id: int,
    items: list[dict],
) -> dict:
    assessed_count = 0
    updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    for item in items:
        node_id = str(item.get("knowledge_node_id") or "").strip()
        if not node_id:
            continue

        mastery_score, status, level = _self_assessment_level(item.get("level"))
        confidence = item.get("confidence")
        row = db.execute(
            select(StudentKnowledgeMastery).where(
                StudentKnowledgeMastery.user_id == user_id,
                StudentKnowledgeMastery.knowledge_node_id == node_id,
            )
        ).scalar_one_or_none()
        if row is None:
            row = StudentKnowledgeMastery(
                user_id=user_id,
                course_id=course_id,
                knowledge_node_id=node_id,
                bkt_p_known=BKT_INITIAL,
            )
            db.add(row)

        row.course_id = course_id
        row.mastery_score = mastery_score
        row.status = status
        row.mastery_level = status
        row.score = mastery_score
        row.source = "self_assessment"
        row.evidence = f"Self assessment: {level}; confidence={confidence}" if confidence is not None else f"Self assessment: {level}"
        row.concept_score = mastery_score
        row.detail_score = mastery_score
        row.application_score = mastery_score
        row.attempts = max(row.attempts or 0, 1)
        row.last_score = int(round(mastery_score * 100))
        row.bkt_p_known = max(row.bkt_p_known or BKT_INITIAL, mastery_score)
        row.updated_at = updated_at
        assessed_count += 1

    db.flush()
    return {
        "course_id": course_id,
        "assessed_count": assessed_count,
        "status": "ready_for_path_planning" if assessed_count else "empty",
    }


def get_self_assessment_status(
    db: Session,
    user_id: int,
    course_id: int,
    graph_data: dict,
) -> dict:
    nodes = graph_data.get("nodes", []) if isinstance(graph_data, dict) else []
    mastery = get_course_mastery(db, user_id, course_id)
    items = []
    missing_items = []
    assessed_count = 0
    for node in nodes:
        node_id = str(node.get("id") or node.get("knowledge_node_id") or "").strip()
        if not node_id:
            continue
        item = mastery.get(node_id)
        assessed = bool(item and item.get("mastery_status") != "not_started")
        row = {
            "knowledge_node_id": node_id,
            "name": node.get("name") or node_id,
            "category": node.get("category") or "",
            "chapter_name": node.get("chapter_name") or "",
            "mastery_score": float(item.get("mastery_score", 0.0)) if item else 0.0,
            "mastery_status": item.get("mastery_status", "not_started") if item else "not_started",
            "assessed": assessed,
        }
        items.append(row)
        if assessed:
            assessed_count += 1
        else:
            missing_items.append(row)

    total_count = len(items)
    return {
        "course_id": course_id,
        "total_count": total_count,
        "assessed_count": assessed_count,
        "complete": total_count > 0 and assessed_count == total_count,
        "items": items,
        "missing_items": missing_items,
    }
