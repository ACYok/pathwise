"""Build personalized classroom specs for the OpenMAIC adapter."""

from __future__ import annotations

import base64
import binascii
import json
import re
import time
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.learning_path import LearningPath, LearningPathBranch, LearningPathNode
from app.models.resource import ResourceItem
from app.models.student_profile import Course, StudentProfile
from app.core.config import settings
from app.services.openmaic_client import OpenmaicClient
from app.services.resource import (
    OPENMAIC_CLASSROOM_RESOURCE_TYPE,
    record_resource_learning_event,
    save_openmaic_classroom_resource,
)

RESOURCE_CONTENT_LIMIT = 2400
POLL_INTERVAL_MS = 3000
PERSONALIZATION_VERSION = "zhijing-openmaic-v1"
RUN_TOKEN_PREFIX = "zj_"
RUN_CACHE_TTL_SECONDS = 6 * 60 * 60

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
    branch_id: int | None = None,
) -> LearningPathNode | None:
    if branch_id is not None:
        branch_node = db.execute(
            select(LearningPathNode)
            .join(LearningPath, LearningPathNode.path_id == LearningPath.id)
            .join(LearningPathBranch, LearningPathBranch.node_id == LearningPathNode.id)
            .where(
                LearningPath.user_id == user_id,
                LearningPath.course_id == course_id,
                LearningPath.status == "active",
                LearningPathNode.knowledge_node_id == knowledge_node_id,
                LearningPathNode.status.in_(("active", "branching")),
                LearningPathBranch.id == branch_id,
            )
            .order_by(LearningPathNode.order_index.asc(), LearningPathNode.id.asc())
        ).scalars().first()
        if branch_node is not None:
            return branch_node
        if db.get(LearningPathBranch, branch_id) is not None:
            return None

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
    progress_percent: int | None = None,
    progress_step: str | None = None,
    progress_message: str | None = None,
    scenes_generated: int | None = None,
    total_scenes: int | None = None,
) -> dict:
    if progress_percent is None:
        progress_percent = 100 if status == "ready" else 0
    if progress_step is None:
        progress_step = "completed" if status == "ready" else "failed" if status == "error" else "queued"
    if progress_message is None:
        progress_message = message
    return {
        "run_id": run_id,
        "status": status,
        "resource_id": resource_id,
        "classroom_url": classroom_url,
        "openmaic_job_id": openmaic_job_id,
        "poll_interval_ms": POLL_INTERVAL_MS,
        "message": message,
        "progress_percent": max(0, min(100, int(progress_percent))),
        "progress_step": progress_step,
        "progress_message": progress_message,
        "scenes_generated": scenes_generated,
        "total_scenes": total_scenes,
    }


def _extract_job_id(result: dict) -> str:
    return str(
        result.get("job_id")
        or result.get("jobId")
        or result.get("openmaic_job_id")
        or result.get("openmaicJobId")
        or result.get("id")
        or result.get("run_id")
        or result.get("runId")
        or ""
    )


def _nested_openmaic_result(result: dict) -> dict:
    nested = result.get("result")
    return nested if isinstance(nested, dict) else {}


def _normalize_openmaic_status(result: dict) -> str:
    return str(result.get("status") or result.get("state") or "").lower()


def _extract_classroom_id(result: dict) -> str:
    nested = _nested_openmaic_result(result)
    return str(
        result.get("classroom_id")
        or result.get("classroomId")
        or result.get("id")
        or nested.get("classroom_id")
        or nested.get("classroomId")
        or nested.get("id")
        or ""
    )


def _extract_classroom_url(result: dict, classroom_id: str) -> str:
    nested = _nested_openmaic_result(result)
    url = str(
        result.get("classroom_url")
        or result.get("classroomUrl")
        or result.get("url")
        or nested.get("classroom_url")
        or nested.get("classroomUrl")
        or nested.get("url")
        or ""
    )
    if url:
        if url.startswith(("http://", "https://")):
            return _rewrite_internal_openmaic_url(url)
        return f"{settings.openmaic_public_base_url.rstrip('/')}/{url.lstrip('/')}"
    return f"{settings.openmaic_public_base_url.rstrip('/')}/classroom/{classroom_id}" if classroom_id else ""


def _rewrite_internal_openmaic_url(url: str) -> str:
    internal = urlsplit(settings.openmaic_base_url.rstrip("/"))
    current = urlsplit(url)
    if (
        current.scheme == internal.scheme
        and current.netloc == internal.netloc
    ):
        public = urlsplit(settings.openmaic_public_base_url.rstrip("/"))
        return urlunsplit((public.scheme, public.netloc, current.path, current.query, current.fragment))
    return url


def _extract_scenes_count(result: dict) -> int | None:
    nested = _nested_openmaic_result(result)
    value = (
        result.get("scenes_count")
        if result.get("scenes_count") is not None
        else result.get("scenesCount")
    )
    if value is None:
        value = nested.get("scenes_count") if nested.get("scenes_count") is not None else nested.get("scenesCount")
    return value


def _extract_int(result: dict, *keys: str) -> int | None:
    for key in keys:
        value = result.get(key)
        if value is None:
            continue
        try:
            return int(value)
        except (TypeError, ValueError):
            continue
    return None


def _extract_progress_percent(result: dict) -> int:
    progress = _extract_int(result, "progress", "progress_percent", "progressPercent")
    if progress is None:
        return 0
    return max(0, min(100, progress))


def _extract_progress_step(result: dict) -> str:
    return str(result.get("step") or result.get("progress_step") or result.get("progressStep") or "running")


def _extract_progress_message(result: dict) -> str:
    return str(
        result.get("message")
        or result.get("progress_message")
        or result.get("progressMessage")
        or "OpenMAIC classroom generation is still running."
    )


def _extract_scenes_generated(result: dict) -> int | None:
    return _extract_int(result, "scenes_generated", "scenesGenerated")


def _extract_total_scenes(result: dict) -> int | None:
    return _extract_int(result, "total_scenes", "totalScenes")


def _openmaic_error_message(result: dict) -> str:
    for key in ("error", "message", "details"):
        value = result.get(key)
        if value:
            return str(value)
    return "OpenMAIC returned success=false."


def _prune_classroom_runs() -> None:
    now = time.time()
    stale_run_ids = [
        run_id
        for run_id, run in CLASSROOM_RUNS.items()
        if now - float(run.get("created_at") or now) > RUN_CACHE_TTL_SECONDS
    ]
    for run_id in stale_run_ids:
        CLASSROOM_RUNS.pop(run_id, None)


def _token_payload_from_run(run: dict) -> dict:
    return {
        "v": 1,
        "user_id": run.get("user_id"),
        "course_id": run.get("course_id"),
        "knowledge_node_id": run.get("knowledge_node_id"),
        "node_name": run.get("node_name"),
        "branch_id": run.get("branch_id"),
        "openmaic_job_id": run.get("openmaic_job_id"),
        "source_resource_ids": run.get("source_resource_ids") or [],
        "focus_weak_points": run.get("focus_weak_points") or [],
        "path_node_id": run.get("path_node_id"),
    }


def _encode_run_token(run: dict) -> str:
    payload = json.dumps(_token_payload_from_run(run), ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    token = base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")
    return f"{RUN_TOKEN_PREFIX}{token}"


def _decode_run_token(run_id: str) -> dict | None:
    if not run_id.startswith(RUN_TOKEN_PREFIX):
        return None
    token = run_id[len(RUN_TOKEN_PREFIX):]
    padded_token = token + "=" * (-len(token) % 4)
    try:
        payload = json.loads(base64.urlsafe_b64decode(padded_token).decode("utf-8"))
    except (binascii.Error, ValueError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict) or payload.get("v") != 1:
        return None
    required = ("user_id", "course_id", "knowledge_node_id", "openmaic_job_id")
    if any(payload.get(key) in (None, "") for key in required):
        return None
    return {
        "run_id": run_id,
        "status": "running",
        "created_at": time.time(),
        "user_id": payload["user_id"],
        "course_id": payload["course_id"],
        "knowledge_node_id": payload["knowledge_node_id"],
        "node_name": payload.get("node_name") or payload["knowledge_node_id"],
        "branch_id": payload.get("branch_id"),
        "openmaic_job_id": payload["openmaic_job_id"],
        "source_resource_ids": payload.get("source_resource_ids") or [],
        "focus_weak_points": payload.get("focus_weak_points") or [],
        "path_node_id": payload.get("path_node_id"),
    }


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
    _prune_classroom_runs()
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
    if not openmaic_job_id:
        return _run_response(
            run_id="",
            status="error",
            message="OpenMAIC start response did not include a valid job id.",
        )
    resource_bundle = spec.get("resource_bundle") if isinstance(spec.get("resource_bundle"), dict) else {}
    classroom_strategy = spec.get("classroom_strategy") if isinstance(spec.get("classroom_strategy"), dict) else {}
    learning_context = spec.get("learning_context") if isinstance(spec.get("learning_context"), dict) else {}
    run = {
        "status": "running",
        "created_at": time.time(),
        "user_id": user_id,
        "course_id": course_id,
        "knowledge_node_id": knowledge_node_id,
        "node_name": node_name or knowledge_node_id,
        "branch_id": branch_id,
        "openmaic_job_id": openmaic_job_id,
        "source_resource_ids": resource_bundle.get("source_resource_ids") or [],
        "focus_weak_points": classroom_strategy.get("must_focus_on") or [],
        "path_node_id": learning_context.get("path_node_id"),
        "spec": spec,
    }
    run_id = _encode_run_token(run)
    run["run_id"] = run_id
    CLASSROOM_RUNS[run_id] = run
    return _run_response(
        run_id=run_id,
        status="running",
        openmaic_job_id=openmaic_job_id,
        message="OpenMAIC classroom generation started.",
        progress_percent=_extract_progress_percent(start_result),
        progress_step=str(start_result.get("step") or "queued"),
        progress_message=str(start_result.get("message") or "OpenMAIC classroom generation started."),
        scenes_generated=_extract_scenes_generated(start_result) or 0,
        total_scenes=_extract_total_scenes(start_result),
    )


def get_personalized_classroom_status(
    db: Session,
    run_id: str,
    user_id: int,
    client: OpenmaicClient | None = None,
) -> dict:
    _prune_classroom_runs()
    run = CLASSROOM_RUNS.get(run_id)
    if run is None:
        run = _decode_run_token(run_id)
        if run is None:
            return _run_response(run_id=run_id, status="not_found", message="Classroom run not found.")
        CLASSROOM_RUNS[run_id] = run
    if run.get("user_id") != user_id:
        CLASSROOM_RUNS.pop(run_id, None)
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
            progress_step="failed",
            progress_message=message,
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
            progress_step="failed",
            progress_message=message,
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
            progress_percent=_extract_progress_percent(status_result),
            progress_step=_extract_progress_step(status_result) or "failed",
            progress_message=message,
            scenes_generated=_extract_scenes_generated(status_result),
            total_scenes=_extract_total_scenes(status_result),
        )

    if openmaic_status not in {"succeeded", "success", "completed", "ready"}:
        message = _extract_progress_message(status_result)
        return _run_response(
            run_id=run_id,
            status="running",
            openmaic_job_id=openmaic_job_id,
            message=message,
            progress_percent=_extract_progress_percent(status_result),
            progress_step=_extract_progress_step(status_result),
            progress_message=message,
            scenes_generated=_extract_scenes_generated(status_result),
            total_scenes=_extract_total_scenes(status_result),
        )

    classroom_id = _extract_classroom_id(status_result)
    classroom_url = _extract_classroom_url(status_result, classroom_id)
    source_resource_ids = run.get("source_resource_ids") or []
    focus_weak_points = run.get("focus_weak_points") or []
    path_node_id = run.get("path_node_id")

    saved = save_openmaic_classroom_resource(
        db,
        knowledge_node_id=run["knowledge_node_id"],
        course_id=run["course_id"],
        user_id=run["user_id"],
        node_name=run.get("node_name") or run["knowledge_node_id"],
        classroom_id=classroom_id,
        classroom_url=classroom_url,
        job_id=openmaic_job_id,
        scenes_count=_extract_scenes_count(status_result),
        source_resource_ids=source_resource_ids,
        extra_metadata={
            "engine": "OpenMAIC",
            "adapter": PERSONALIZATION_VERSION,
            "personalization_version": PERSONALIZATION_VERSION,
            "focus_weak_points": focus_weak_points,
            "path_node_id": path_node_id,
            "branch_id": run.get("branch_id"),
        },
    )
    resource_id = saved.get("resource_id") or saved.get("id")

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
        progress_percent=100,
        progress_step="completed",
        progress_message="OpenMAIC classroom generation completed.",
        scenes_generated=_extract_scenes_count(status_result),
        total_scenes=_extract_scenes_count(status_result),
    )


def record_personalized_classroom_event(
    db: Session,
    user_id: int,
    resource_id: int,
    course_id: int,
    knowledge_node_id: str,
    event_type: str,
    progress_percent: int | None = None,
    duration_seconds: int | None = None,
    rating: int | None = None,
    note: str | None = None,
) -> dict:
    resource = db.get(ResourceItem, resource_id)
    if resource is None or resource.status not in {"published", "completed"}:
        return {"error": "Resource not found", "status": "not_found"}
    if resource.user_id != user_id:
        return {"error": "Resource not found", "status": "not_found"}
    if resource.course_id != course_id or resource.knowledge_node_id != knowledge_node_id:
        return {"error": "Resource does not match classroom context", "status": "context_mismatch"}
    if resource.resource_type != OPENMAIC_CLASSROOM_RESOURCE_TYPE:
        return {"error": "Resource is not an OpenMAIC classroom", "status": "invalid_resource_type"}

    return record_resource_learning_event(
        db,
        user_id=user_id,
        resource_id=resource_id,
        event_type=event_type,
        progress_percent=progress_percent,
        duration_seconds=duration_seconds,
        rating=rating,
        note=note,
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
    path_node = _active_path_node(db, user_id, course_id, knowledge_node_id, branch_id=branch_id)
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
