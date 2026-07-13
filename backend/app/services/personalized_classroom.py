"""Build personalized classroom specs for the OpenMAIC adapter."""

from __future__ import annotations

import json
import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.learning_path import LearningPath, LearningPathNode
from app.models.resource import ResourceItem
from app.models.student_profile import Course, StudentProfile
from app.services.resource import OPENMAIC_CLASSROOM_RESOURCE_TYPE

RESOURCE_CONTENT_LIMIT = 2400


def _parse_json(value: str | None, default: Any) -> Any:
    if not value:
        return default
    try:
        parsed = json.loads(value)
    except (TypeError, json.JSONDecodeError):
        return default
    if isinstance(default, list) and isinstance(parsed, list):
        return parsed
    if isinstance(default, dict) and isinstance(parsed, dict):
        return parsed
    return default


def _split_weak_points(value: str | None) -> list[str]:
    if not value:
        return []
    return [part.strip() for part in re.split(r"[,\uff0c\u3001;\uff1b\u3002\n\r]+", value) if part.strip()]


def _active_path_node(
    db: Session,
    user_id: int,
    course_id: int,
    knowledge_node_id: str,
) -> LearningPathNode | None:
    return db.execute(
        select(LearningPathNode)
        .join(LearningPath, LearningPathNode.path_id == LearningPath.id)
        .where(
            LearningPath.user_id == user_id,
            LearningPath.course_id == course_id,
            LearningPath.status == "active",
            LearningPathNode.knowledge_node_id == knowledge_node_id,
            LearningPathNode.status == "active",
        )
        .order_by(LearningPathNode.order_index.asc(), LearningPathNode.id.asc())
    ).scalars().first()


def _source_resources(
    db: Session,
    user_id: int,
    course_id: int,
    knowledge_node_id: str,
) -> list[ResourceItem]:
    return list(
        db.execute(
            select(ResourceItem)
            .where(
                ResourceItem.user_id == user_id,
                ResourceItem.course_id == course_id,
                ResourceItem.knowledge_node_id == knowledge_node_id,
                ResourceItem.status == "published",
                ResourceItem.resource_type != OPENMAIC_CLASSROOM_RESOURCE_TYPE,
            )
            .order_by(ResourceItem.id.asc())
        ).scalars()
    )


def _resource_bundle(resources: list[ResourceItem]) -> dict:
    sections = []
    for resource in resources:
        content = (resource.content or "")[:RESOURCE_CONTENT_LIMIT]
        sections.append(
            "\n".join(
                [
                    f"[{resource.id}] {resource.title}",
                    f"type: {resource.resource_type}",
                    content,
                ]
            ).strip()
        )
    return {
        "source_resource_ids": [resource.id for resource in resources],
        "items": [
            {
                "id": resource.id,
                "type": resource.resource_type,
                "title": resource.title,
                "content": (resource.content or "")[:RESOURCE_CONTENT_LIMIT],
            }
            for resource in resources
        ],
        "text": "\n\n".join(section for section in sections if section),
    }


def build_personalized_classroom_spec(
    db: Session,
    user_id: int,
    course_id: int,
    knowledge_node_id: str,
    node_name: str | None = None,
    branch_id: int | None = None,
) -> dict:
    profile = db.execute(
        select(StudentProfile).where(StudentProfile.user_id == user_id)
    ).scalars().first()
    course = db.get(Course, course_id)
    path_node = _active_path_node(db, user_id, course_id, knowledge_node_id)
    weak_points = _split_weak_points(profile.weak_points if profile else None)
    resources = _source_resources(db, user_id, course_id, knowledge_node_id)

    return {
        "brand": {
            "product_name": "智径互动课堂",
            "engine": "OpenMAIC",
            "adapter": "zhijing-openmaic-v1",
        },
        "course": {
            "id": course_id,
            "name": course.name if course else "",
            "description": course.description if course else "",
        },
        "knowledge_node": {
            "id": knowledge_node_id,
            "name": node_name or knowledge_node_id,
        },
        "student_profile": {
            "user_id": user_id,
            "major": profile.major if profile else "",
            "grade": profile.grade if profile else "",
            "knowledge_base": profile.knowledge_base if profile else "",
            "learning_goal": profile.learning_goal if profile else "",
            "learning_pace": profile.learning_pace if profile else "",
            "cognitive_style": profile.cognitive_style if profile else "",
            "weak_points": weak_points,
            "resource_preference": profile.resource_preference if profile else "",
            "resource_blueprint": _parse_json(profile.resource_blueprint_json if profile else None, {}),
        },
        "learning_context": {
            "path_node_id": path_node.id if path_node else None,
            "branch_id": branch_id,
            "depth": path_node.depth if path_node else "standard",
            "personalization_strategy": path_node.personalization_strategy if path_node else "standard",
            "resource_plan": _parse_json(path_node.resource_plan_json if path_node else None, []),
            "task_profile": _parse_json(path_node.task_profile_json if path_node else None, {}),
            "success_criteria": path_node.success_criteria if path_node else "",
            "remediation_strategy": path_node.remediation_strategy if path_node else "",
            "priority_score": path_node.priority_score if path_node else 50,
        },
        "classroom_strategy": {
            "must_focus_on": weak_points,
            "strategy": path_node.personalization_strategy if path_node else "standard",
            "remediation": path_node.remediation_strategy if path_node else "",
        },
        "resource_bundle": _resource_bundle(resources),
    }
