from __future__ import annotations

from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.mastery import StudentKnowledgeMastery

BKT_INITIAL = 0.3
BKT_TRANSIT = 0.2
BKT_SLIP = 0.1
BKT_GUESS = 0.2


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
