"""Build personalized classroom specs for the OpenMAIC adapter."""

from __future__ import annotations

import json
import re
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.learning_path import LearningPath, LearningPathNode
from app.models.resource import ResourceItem
from app.models.student_profile import Course, StudentProfile
from app.services.openmaic_client import OpenmaicClient
from app.services.resource import OPENMAIC_CLASSROOM_RESOURCE_TYPE, save_openmaic_classroom_resource

RESOURCE_CONTENT_LIMIT = 2400
POLL_INTERVAL_MS = 3000
PERSONALIZATION_VERSION = "zhijing-openmaic-v1"

CLASSROOM_RUNS: dict[str, dict] = {}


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


def _find_existing_classroom_resource(
    db: Session,
    user_id: int,
    course_id: int,
    knowledge_node_id: str,
) -> ResourceItem | None:
    return db.execute(
        select(ResourceItem)
        .where(
            ResourceItem.user_id == user_id,
            ResourceItem.course_id == course_id,
            ResourceItem.knowledge_node_id == knowledge_node_id,
            ResourceItem.resource_type == OPENMAIC_CLASSROOM_RESOURCE_TYPE,
            ResourceItem.status == "published",
        )
        .order_by(ResourceItem.id.asc())
    ).scalars().first()


def _classroom_url_from_resource(resource: ResourceItem) -> str | None:
    metadata = resource.metadata_json if isinstance(resource.metadata_json, dict) else {}
    return metadata.get("classroom_url") or resource.content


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


def _run_response(
    run_id: str,
    status: str,
    message: str,
    resource_id: int | None = None,
    classroom_url: str | None = None,
    openmaic_job_id: str | None = None,
) -> dict:
    return {
        "run_id": run_id,
        "status": status,
        "resource_id": resource_id,
        "classroom_url": classroom_url,
        "openmaic_job_id": openmaic_job_id,
        "poll_interval_ms": POLL_INTERVAL_MS,
        "message": message,
    }


def _extract_job_id(result: dict) -> str:
    return str(
        result.get("job_id")
        or result.get("openmaic_job_id")
        or result.get("id")
        or result.get("run_id")
        or ""
    )


def _normalize_openmaic_status(result: dict) -> str:
    return str(result.get("status") or result.get("state") or "").lower()


def _extract_classroom_id(result: dict) -> str:
    return str(result.get("classroom_id") or result.get("id") or result.get("classroomId") or "")


def _extract_classroom_url(result: dict, classroom_id: str) -> str:
    url = str(result.get("classroom_url") or result.get("url") or result.get("classroomUrl") or "")
    if url:
        return url
    return f"http://localhost:3000/classroom/{classroom_id}" if classroom_id else ""


def _openmaic_error_message(result: dict) -> str:
    for key in ("error", "message", "details"):
        value = result.get(key)
        if value:
            return str(value)
    return "OpenMAIC returned success=false."


def start_personalized_classroom_generation(
    db: Session,
    user_id: int,
    course_id: int,
    knowledge_node_id: str,
    node_name: str | None = None,
    branch_id: int | None = None,
    force_regenerate: bool = False,
    client: OpenmaicClient | None = None,
) -> dict:
    if not force_regenerate:
        existing = _find_existing_classroom_resource(db, user_id, course_id, knowledge_node_id)
        if existing is not None:
            return _run_response(
                run_id=f"resource-{existing.id}",
                status="ready",
                resource_id=existing.id,
                classroom_url=_classroom_url_from_resource(existing),
                message="Reused existing OpenMAIC classroom resource.",
            )

    spec = build_personalized_classroom_spec(
        db,
        user_id=user_id,
        course_id=course_id,
        knowledge_node_id=knowledge_node_id,
        node_name=node_name,
        branch_id=branch_id,
    )
    openmaic_client = client or OpenmaicClient()
    try:
        start_result = openmaic_client.start_zhijing_classroom(spec)
    except RuntimeError as exc:
        return _run_response(
            run_id="",
            status="error",
            message=str(exc),
        )
    if isinstance(start_result, dict) and start_result.get("success") is False:
        return _run_response(
            run_id="",
            status="error",
            message=_openmaic_error_message(start_result),
        )
    openmaic_job_id = _extract_job_id(start_result)
    run_id = str(uuid.uuid4())
    CLASSROOM_RUNS[run_id] = {
        "run_id": run_id,
        "status": "running",
        "user_id": user_id,
        "course_id": course_id,
        "knowledge_node_id": knowledge_node_id,
        "node_name": node_name or knowledge_node_id,
        "branch_id": branch_id,
        "openmaic_job_id": openmaic_job_id,
        "spec": spec,
    }
    return _run_response(
        run_id=run_id,
        status="running",
        openmaic_job_id=openmaic_job_id,
        message="OpenMAIC classroom generation started.",
    )


def get_personalized_classroom_status(
    db: Session,
    run_id: str,
    client: OpenmaicClient | None = None,
) -> dict:
    run = CLASSROOM_RUNS.get(run_id)
    if run is None:
        return _run_response(run_id=run_id, status="not_found", message="Classroom run not found.")

    if run.get("status") == "ready":
        return _run_response(
            run_id=run_id,
            status="ready",
            resource_id=run.get("resource_id"),
            classroom_url=run.get("classroom_url"),
            openmaic_job_id=run.get("openmaic_job_id"),
            message=run.get("message", "OpenMAIC classroom is ready."),
        )
    if run.get("status") == "error":
        return _run_response(
            run_id=run_id,
            status="error",
            openmaic_job_id=run.get("openmaic_job_id"),
            message=run.get("message", "OpenMAIC classroom generation failed."),
        )

    openmaic_client = client or OpenmaicClient()
    openmaic_job_id = run.get("openmaic_job_id") or ""
    try:
        status_result = openmaic_client.get_generation_status(openmaic_job_id)
    except RuntimeError as exc:
        message = str(exc)
        run["status"] = "error"
        run["message"] = message
        return _run_response(
            run_id=run_id,
            status="error",
            openmaic_job_id=openmaic_job_id,
            message=message,
        )
    if isinstance(status_result, dict) and status_result.get("success") is False:
        message = _openmaic_error_message(status_result)
        run["status"] = "error"
        run["message"] = message
        return _run_response(
            run_id=run_id,
            status="error",
            openmaic_job_id=openmaic_job_id,
            message=message,
        )
    openmaic_status = _normalize_openmaic_status(status_result)

    if openmaic_status in {"failed", "error"}:
        message = str(status_result.get("message") or status_result.get("error") or "OpenMAIC classroom generation failed.")
        run["status"] = "error"
        run["message"] = message
        return _run_response(
            run_id=run_id,
            status="error",
            openmaic_job_id=openmaic_job_id,
            message=message,
        )

    if openmaic_status not in {"succeeded", "success", "completed", "ready"}:
        return _run_response(
            run_id=run_id,
            status="running",
            openmaic_job_id=openmaic_job_id,
            message="OpenMAIC classroom generation is still running.",
        )

    classroom_id = _extract_classroom_id(status_result)
    classroom_url = _extract_classroom_url(status_result, classroom_id)
    spec = run.get("spec") or {}
    resource_bundle = spec.get("resource_bundle") if isinstance(spec, dict) else {}
    if not isinstance(resource_bundle, dict):
        resource_bundle = {}
    learning_context = spec.get("learning_context") if isinstance(spec, dict) else {}
    if not isinstance(learning_context, dict):
        learning_context = {}
    classroom_strategy = spec.get("classroom_strategy") if isinstance(spec, dict) else {}
    if not isinstance(classroom_strategy, dict):
        classroom_strategy = {}

    saved = save_openmaic_classroom_resource(
        db,
        knowledge_node_id=run["knowledge_node_id"],
        course_id=run["course_id"],
        user_id=run["user_id"],
        node_name=run.get("node_name") or run["knowledge_node_id"],
        classroom_id=classroom_id,
        classroom_url=classroom_url,
        job_id=openmaic_job_id,
        scenes_count=status_result.get("scenes_count"),
        source_resource_ids=resource_bundle.get("source_resource_ids") or [],
    )
    resource_id = saved.get("resource_id") or saved.get("id")
    resource = db.get(ResourceItem, resource_id) if resource_id is not None else None
    metadata = dict(resource.metadata_json or {}) if resource is not None else dict(saved.get("metadata_json") or {})
    metadata.update(
        {
            "engine": "OpenMAIC",
            "adapter": PERSONALIZATION_VERSION,
            "personalization_version": PERSONALIZATION_VERSION,
            "focus_weak_points": classroom_strategy.get("must_focus_on") or [],
            "path_node_id": learning_context.get("path_node_id"),
            "branch_id": run.get("branch_id"),
        }
    )
    if resource is not None:
        resource.metadata_json = metadata
        db.commit()
        db.refresh(resource)
    saved["metadata_json"] = metadata

    run.update(
        {
            "status": "ready",
            "resource_id": resource_id,
            "classroom_url": classroom_url,
            "message": "OpenMAIC classroom generation completed.",
        }
    )
    return _run_response(
        run_id=run_id,
        status="ready",
        resource_id=resource_id,
        classroom_url=classroom_url,
        openmaic_job_id=openmaic_job_id,
        message="OpenMAIC classroom generation completed.",
    )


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
