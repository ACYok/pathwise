"""Resource generation service."""

import asyncio
import json
import logging
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.agents.resource_agents import (
    DocGeneratorAgent,
    QuizGeneratorAgent,
    MindmapGeneratorAgent,
    CodeGeneratorAgent,
    VideoGeneratorAgent,
)
from app.agents.base import AgentInput
from app.agents.resource_quality_evaluator import ResourceQualityEvaluatorAgent
from app.core.config import settings
from app.core.database import SessionLocal
from app.models.resource import ResourceTask, ResourceItem
from app.models.assessment import FeedbackEvent, ResourceLearningEvent
from app.services.knowledge import search_knowledge
from app.services.path_personalization import (
    RESOURCE_TYPE_ORDER,
    build_profile_resource_blueprint,
    build_resource_filter_summary,
)

logger = logging.getLogger(__name__)

AGENT_CLASSES = {
    "doc": DocGeneratorAgent,
    "quiz": QuizGeneratorAgent,
    "mindmap": MindmapGeneratorAgent,
    "code": CodeGeneratorAgent,
    "video": VideoGeneratorAgent,
}

OPENMAIC_CLASSROOM_RESOURCE_TYPE = "openmaic_classroom"
AUXILIARY_RESOURCE_TYPES = {OPENMAIC_CLASSROOM_RESOURCE_TYPE}
OPENMAIC_CLASSROOM_BASE_URL = settings.openmaic_public_base_url.rstrip("/")
OPENMAIC_CLASSROOM_DATA_DIR = Path(__file__).resolve().parents[3] / "OpenMAIC" / "data" / "classrooms"
INTERNAL_OPENMAIC_HOSTS = {"openmaic", "localhost", "127.0.0.1", "0.0.0.0"}
INTERNAL_OPENMAIC_PORT = 3000

STALE_PENDING_RESOURCE_TASK_AFTER = timedelta(minutes=1)
STALE_RUNNING_RESOURCE_TASK_AFTER = timedelta(minutes=10)


def normalize_openmaic_classroom_url(url: str | None, classroom_id: str | None = None) -> str:
    raw_url = (url or "").strip()
    public_base = settings.openmaic_public_base_url.rstrip("/")
    if not raw_url:
        return f"{public_base}/classroom/{classroom_id}" if classroom_id else ""

    if raw_url.startswith("/"):
        return f"{public_base}/{raw_url.lstrip('/')}"

    current = urlsplit(raw_url)
    if not current.scheme or not current.netloc:
        return f"{public_base}/{raw_url.lstrip('/')}"

    internal = urlsplit(settings.openmaic_base_url.rstrip("/"))
    is_configured_internal = (
        current.scheme == internal.scheme
        and current.netloc == internal.netloc
    )
    is_common_internal = current.hostname in INTERNAL_OPENMAIC_HOSTS and current.port == INTERNAL_OPENMAIC_PORT
    if is_configured_internal or is_common_internal:
        public = urlsplit(public_base)
        return urlunsplit((public.scheme, public.netloc, current.path, current.query, current.fragment))
    return raw_url


async def evaluate_resource_quality(
    *,
    resource_type: str,
    title: str,
    content: str,
    source_model: str,
    knowledge_node_id: str,
    node_name: str,
    category: str,
    description: str,
    chunk_context: str,
    profile_context: str,
) -> dict:
    """Evaluate a generated resource with the independent quality evaluator."""
    evaluator = ResourceQualityEvaluatorAgent()
    output = await evaluator.run(AgentInput(
        task_data={
            "resource_type": resource_type,
            "title": title,
            "content": content,
            "source_model": source_model,
            "knowledge_node_id": knowledge_node_id,
            "node_name": node_name,
            "category": category,
            "description": description,
            "chunk_context": chunk_context,
            "profile_context": profile_context,
        },
        context={"knowledge_node_id": knowledge_node_id},
    ))
    return output.data or {}


def _is_playable_video_content(content: str | None) -> bool:
    value = (content or "").strip()
    if not value:
        return False
    if value.startswith("{"):
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError:
            parsed = {}
        if isinstance(parsed, dict):
            value = str(parsed.get("video_url") or parsed.get("url") or parsed.get("src") or "").strip()
    return (
        value.startswith(("http://", "https://", "/media/", "/storage/", "data:video/"))
        or value.lower().split("?", 1)[0].endswith((".mp4", ".webm", ".mov"))
    )


def _resource_owner_filters(model: type, user_id: int | None) -> list:
    """用户态资源查询严格按归属过滤；user_id=None 仅供内部/迁移调用（不带归属过滤）。"""
    if user_id is None:
        return []
    return [model.user_id == user_id]


def _legacy_video_items(
    db: Session,
    knowledge_node_id: str,
    course_id: int,
    user_id: int | None = None,
) -> list[ResourceItem]:
    items = db.execute(
        select(ResourceItem).where(
            ResourceItem.knowledge_node_id == knowledge_node_id,
            ResourceItem.course_id == course_id,
            *_resource_owner_filters(ResourceItem, user_id),
            ResourceItem.resource_type == "video",
            ResourceItem.status == "published",
        )
    ).scalars().all()
    return [item for item in items if not _is_playable_video_content(item.content)]


def _published_resource_types(
    db: Session,
    knowledge_node_id: str,
    course_id: int,
    user_id: int | None = None,
) -> set[str]:
    items = db.execute(
        select(ResourceItem).where(
            ResourceItem.knowledge_node_id == knowledge_node_id,
            ResourceItem.course_id == course_id,
            *_resource_owner_filters(ResourceItem, user_id),
            ResourceItem.status == "published",
        )
    ).scalars().all()
    published: set[str] = set()
    for item in items:
        if item.resource_type == "video" and not _is_playable_video_content(item.content):
            continue
        published.add(item.resource_type)
    return published


def _normalize_resource_types(resource_types: list[str] | None) -> list[str]:
    selected: list[str] = []
    for resource_type in resource_types or []:
        normalized = str(resource_type).strip()
        if normalized in AGENT_CLASSES and normalized not in selected:
            selected.append(normalized)
    return selected


def _active_path_node(
    db: Session,
    user_id: int | None,
    course_id: int,
    knowledge_node_id: str,
):
    if user_id is None:
        return None

    from app.models.learning_path import LearningPath, LearningPathNode

    return db.execute(
        select(LearningPathNode)
        .join(LearningPath, LearningPath.id == LearningPathNode.path_id)
        .where(
            LearningPath.user_id == user_id,
            LearningPath.course_id == course_id,
            LearningPath.status == "active",
            LearningPathNode.knowledge_node_id == knowledge_node_id,
        )
        .order_by(LearningPathNode.id.desc())
        .limit(1)
    ).scalar_one_or_none()


def _planned_resource_types(
    db: Session,
    user_id: int | None,
    course_id: int,
    knowledge_node_id: str,
) -> list[str]:
    if user_id is None:
        return list(AGENT_CLASSES.keys())

    path_node = _active_path_node(db, user_id, course_id, knowledge_node_id)
    if not path_node or not path_node.resource_plan_json:
        return list(AGENT_CLASSES.keys())

    try:
        parsed = json.loads(path_node.resource_plan_json)
    except json.JSONDecodeError:
        return list(AGENT_CLASSES.keys())
    if not isinstance(parsed, list):
        return list(AGENT_CLASSES.keys())
    planned = _normalize_resource_types([str(item) for item in parsed])
    return planned or list(AGENT_CLASSES.keys())


def _node_difficulty(
    db: Session,
    user_id: int | None,
    course_id: int,
    knowledge_node_id: str,
) -> str:
    if user_id is None:
        return "medium"
    path_node = _active_path_node(db, user_id, course_id, knowledge_node_id)
    depth = (path_node.depth if path_node else "") or "standard"
    return {"basic": "easy", "deep": "hard"}.get(depth, "medium")


def _profile_resource_blueprint(db: Session, user_id: int | None) -> dict:
    if user_id is None:
        return {}

    from app.models.student_profile import StudentProfile

    profile = db.execute(
        select(StudentProfile).where(StudentProfile.user_id == user_id)
    ).scalar_one_or_none()
    if not profile:
        return {}

    if profile.resource_blueprint_json:
        try:
            parsed = json.loads(profile.resource_blueprint_json)
        except json.JSONDecodeError:
            parsed = {}
        if isinstance(parsed, dict):
            return parsed

    return build_profile_resource_blueprint({
        "resource_preference": profile.resource_preference,
        "cognitive_style": profile.cognitive_style,
        "learning_goal": profile.learning_goal,
    })


def _with_displayed_types(resource_filter: dict, displayed_types: list[str]) -> dict:
    result = {**resource_filter}
    result["displayed_resource_types"] = _normalize_resource_types(displayed_types)
    return result


def get_node_resource_filter(
    db: Session,
    user_id: int | None,
    course_id: int,
    knowledge_node_id: str,
    displayed_resource_types: list[str] | None = None,
) -> dict:
    """Return the profile preference filter result for one path node."""
    path_node = _active_path_node(db, user_id, course_id, knowledge_node_id)
    planned = _planned_resource_types(db, user_id, course_id, knowledge_node_id)
    if planned == list(AGENT_CLASSES.keys()):
        planned = [item for item in RESOURCE_TYPE_ORDER if item in AGENT_CLASSES]

    blueprint = _profile_resource_blueprint(db, user_id)
    strategy = path_node.personalization_strategy if path_node else "standard"
    resource_filter = build_resource_filter_summary(planned, blueprint, strategy or "standard")
    return _with_displayed_types(resource_filter, displayed_resource_types or [])


def _missing_resource_types(
    db: Session,
    knowledge_node_id: str,
    course_id: int,
    user_id: int | None = None,
    allowed_resource_types: list[str] | None = None,
) -> list[str]:
    published = _published_resource_types(db, knowledge_node_id, course_id, user_id)
    candidates = _normalize_resource_types(allowed_resource_types) or list(AGENT_CLASSES.keys())
    return [resource_type for resource_type in candidates if resource_type not in published]


def _current_profile_version(db: Session, user_id: int | None) -> int | None:
    if user_id is None:
        return None

    from app.models.student_profile import StudentProfile, StudentProfileVersion

    profile = db.execute(
        select(StudentProfile).where(StudentProfile.user_id == user_id)
    ).scalar_one_or_none()
    if not profile:
        return None

    return db.execute(
        select(StudentProfileVersion.version)
        .where(StudentProfileVersion.profile_id == profile.id)
        .order_by(StudentProfileVersion.version.desc())
        .limit(1)
    ).scalar_one_or_none()


def _resource_profile_version(item: ResourceItem) -> int | None:
    metadata = item.metadata_json if isinstance(item.metadata_json, dict) else {}
    try:
        return int(metadata.get("profile_version"))
    except (TypeError, ValueError):
        return None


def _profile_stale_resource_types(
    db: Session,
    knowledge_node_id: str,
    course_id: int,
    user_id: int | None,
    planned_resource_types: list[str],
) -> list[str]:
    """Return planned types whose latest published resource predates the current profile version."""
    current_version = _current_profile_version(db, user_id)
    if current_version is None:
        return []

    items = db.execute(
        select(ResourceItem).where(
            ResourceItem.knowledge_node_id == knowledge_node_id,
            ResourceItem.course_id == course_id,
            *_resource_owner_filters(ResourceItem, user_id),
            ResourceItem.status == "published",
            ResourceItem.resource_type.in_(planned_resource_types),
        )
    ).scalars().all()

    latest_by_type: dict[str, ResourceItem] = {}
    for item in items:
        existing = latest_by_type.get(item.resource_type)
        if existing is None or (item.id or 0) > (existing.id or 0):
            latest_by_type[item.resource_type] = item

    stale_types: list[str] = []
    for resource_type in planned_resource_types:
        item = latest_by_type.get(resource_type)
        if not item:
            continue
        version = _resource_profile_version(item)
        if version is not None and version < current_version:
            stale_types.append(resource_type)
    return stale_types


def _is_stale_resource_task(task: ResourceTask, now: datetime | None = None) -> bool:
    if task.status not in {"pending", "running"}:
        return False
    if task.created_at is None:
        return True
    current_time = now or datetime.now(timezone.utc).replace(tzinfo=None)
    stale_after = (
        STALE_PENDING_RESOURCE_TASK_AFTER
        if task.status == "pending"
        else STALE_RUNNING_RESOURCE_TASK_AFTER
    )
    return task.created_at <= current_time - stale_after


def _queue_resource_tasks(
    db: Session,
    knowledge_node_id: str,
    course_id: int,
    user_id: int | None,
    resource_types: list[str],
) -> None:
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    for res_type in resource_types:
        task = db.execute(
            select(ResourceTask)
            .where(
                ResourceTask.knowledge_node_id == knowledge_node_id,
                ResourceTask.course_id == course_id,
                *_resource_owner_filters(ResourceTask, user_id),
                ResourceTask.resource_type == res_type,
            )
            .order_by(ResourceTask.id.desc())
            .limit(1)
        ).scalars().first()
        if task is None:
            task = ResourceTask(
                knowledge_node_id=knowledge_node_id,
                course_id=course_id,
                user_id=user_id,
                resource_type=res_type,
                status="pending",
                created_at=now,
            )
            db.add(task)
        else:
            task.status = "pending"
            task.error_msg = None
            task.completed_at = None
            task.created_at = now


def generate_resources_background(knowledge_node_id: str, course_id: int,
                                   node_name: str, category: str, description: str,
                                   profile_context: str = "",
                                   resource_types: list[str] | None = None,
                                   user_id: int | None = None):
    """Generate learning resources in a background thread."""
    db = SessionLocal()
    selected_resource_types = resource_types or list(AGENT_CLASSES.keys())
    tasks: dict[str, ResourceTask] = {}
    try:
        # Mark tasks running before external lookups, so early failures are persisted.
        for res_type in selected_resource_types:
            existing_task = db.execute(
                select(ResourceTask).where(
                    ResourceTask.knowledge_node_id == knowledge_node_id,
                    ResourceTask.course_id == course_id,
                    *_resource_owner_filters(ResourceTask, user_id),
                    ResourceTask.resource_type == res_type,
                    ResourceTask.status == "pending",
                ).order_by(ResourceTask.id.desc())
            ).scalars().first()
            if existing_task:
                existing_task.status = "running"
                tasks[res_type] = existing_task
            else:
                task = ResourceTask(
                    knowledge_node_id=knowledge_node_id,
                    course_id=course_id,
                    user_id=user_id,
                    resource_type=res_type,
                    status="running",
                )
                db.add(task)
                db.flush()
                tasks[res_type] = task
        db.commit()

        chunk_results = search_knowledge(db, node_name, course_id=course_id, top_k=5)
        if not chunk_results:
            raise RuntimeError("知识库未检索到与当前节点相关的教材内容，已停止资源生成")
        chunk_context = "\n\n".join(
            [f"---\n{c.get('content', '')}" for c in chunk_results]
        )
        profile_version = _current_profile_version(db, user_id)

        async def _generate_one(res_type, task):
            agent_cls = AGENT_CLASSES[res_type]
            agent = agent_cls()
            agent_input = AgentInput(
                task_data={
                    "node_name": node_name,
                    "category": category,
                    "description": description,
                    "chunk_context": chunk_context,
                    "profile_context": profile_context,
                    "difficulty": _node_difficulty(db, user_id, course_id, knowledge_node_id),
                },
                context={"knowledge_node_id": knowledge_node_id, "course_id": course_id},
            )
            try:
                result = None
                last_error = None
                for attempt in range(1, 4):
                    try:
                        result = await agent.run(agent_input)
                    except Exception as exc:
                        result = None
                        last_error = str(exc)
                    if result is not None and result.status.value != "error":
                        break
                    if result is not None:
                        last_error = result.error or "Unknown error"
                    logger.warning(
                        "Resource generation attempt %s/3 failed for %s: %s",
                        attempt,
                        res_type,
                        last_error,
                    )
                    result = None

                if result is None:
                    return res_type, task, None, {}, last_error or "Resource generation failed"

                quality_report = {}
                data = result.data or {}
                try:
                    quality_report = await evaluate_resource_quality(
                        resource_type=res_type,
                        title=data.get("title", f"{node_name} {res_type}"),
                        content=data.get("content", ""),
                        source_model=data.get("source_model", "deepseek-chat"),
                        knowledge_node_id=knowledge_node_id,
                        node_name=node_name,
                        category=category,
                        description=description,
                        chunk_context=chunk_context,
                        profile_context=profile_context,
                    )
                except Exception as quality_error:
                    logger.warning(
                        "Resource quality evaluation failed for %s/%s: %s",
                        knowledge_node_id,
                        res_type,
                        quality_error,
                    )
                return res_type, task, result, quality_report, None
            except Exception as e:
                return res_type, task, None, {}, e

        def _save_result(res_type, task, result, quality_report=None):
            if result is None:
                task.status = "error"
                task.error_msg = "Resource generation failed"
                db.flush()
                return

            if result.status.value == "error":
                task.status = "error"
                task.error_msg = result.error or "Unknown error"
                db.flush()
                return

            quality_evaluation = quality_report.get("quality_evaluation") if isinstance(quality_report, dict) else {}
            if isinstance(quality_evaluation, dict) and quality_evaluation.get("verdict") == "fail":
                task.status = "error"
                task.error_msg = (
                    f"Resource quality check failed: score "
                    f"{quality_report.get('quality_score', 0)}, verdict fail"
                )
                db.flush()
                return

            data = result.data or {}
            title = data.get("title", f"{node_name} {res_type}")
            content = data.get("content", "")
            metadata = data.get("metadata")
            metadata_dict = dict(metadata) if isinstance(metadata, dict) else {}
            if isinstance(quality_report, dict):
                metadata_dict.update(quality_report)
            if profile_version is not None:
                metadata_dict["profile_version"] = profile_version

            previous_items = db.execute(
                select(ResourceItem).where(
                    ResourceItem.knowledge_node_id == knowledge_node_id,
                    ResourceItem.course_id == course_id,
                    *_resource_owner_filters(ResourceItem, user_id),
                    ResourceItem.resource_type == res_type,
                    ResourceItem.status == "published",
                )
            ).scalars().all()
            next_version = max((item.version or 0 for item in previous_items), default=0) + 1
            for previous_item in previous_items:
                previous_item.status = "archived"

            item_obj = ResourceItem(
                task_id=task.id,
                user_id=user_id,
                knowledge_node_id=knowledge_node_id,
                course_id=course_id,
                difficulty=_node_difficulty(db, user_id, course_id, knowledge_node_id),
                resource_type=res_type,
                title=title,
                content=content,
                file_path=data.get("file_path"),
                metadata_json=metadata_dict or None,
                status="published",
                version=next_version,
                source_model=data.get("source_model", "deepseek-chat"),
            )
            db.add(item_obj)

            task.status = "completed"
            task.completed_at = datetime.now(timezone.utc).replace(tzinfo=None)
            db.flush()
            logger.info(f"Generated {res_type} for node {knowledge_node_id}")

        async def _run_all():
            futures = [_generate_one(rt, t) for rt, t in tasks.items()]
            for future in asyncio.as_completed(futures):
                res_type, task, result, quality_report, error = await future
                if error:
                    logger.error(f"Resource generation failed for {res_type}: {error}")
                _save_result(res_type, task, result, quality_report)
                db.commit()

        loop = asyncio.new_event_loop()
        loop.run_until_complete(_run_all())
        loop.close()
    except Exception as e:
        logger.error(f"Resource generation failed for {knowledge_node_id}: {e}")
        for task in tasks.values():
            if task.status in {"pending", "running"}:
                task.status = "error"
                task.error_msg = str(e)
        try:
            db.commit()
        except Exception:
            db.rollback()
            logger.exception("Failed to persist resource generation error state")
    finally:
        db.close()

def trigger_resource_generation(
    db: Session,
    knowledge_node_id: str,
    course_id: int,
    user_id: int | None = None,
    node_name: str = "",
    category: str = "",
    description: str = "",
) -> dict:
    """Trigger resource generation tasks."""
    planned_resource_types = _planned_resource_types(db, user_id, course_id, knowledge_node_id)
    all_tasks = db.execute(
        select(ResourceTask).where(
            ResourceTask.knowledge_node_id == knowledge_node_id,
            ResourceTask.course_id == course_id,
            *_resource_owner_filters(ResourceTask, user_id),
            ResourceTask.resource_type.in_(planned_resource_types),
        )
    ).scalars().all()
    missing_resource_types = _missing_resource_types(
        db, knowledge_node_id, course_id, user_id, planned_resource_types
    )
    stale_resource_types = _profile_stale_resource_types(
        db, knowledge_node_id, course_id, user_id, planned_resource_types
    )
    regeneration_types = [
        resource_type
        for resource_type in planned_resource_types
        if resource_type in missing_resource_types or resource_type in stale_resource_types
    ]
    legacy_video_items = (
        _legacy_video_items(db, knowledge_node_id, course_id, user_id)
        if "video" in planned_resource_types
        else []
    )

    if all_tasks:
        if not regeneration_types and not legacy_video_items:
            return {
                "knowledge_node_id": knowledge_node_id,
                "status": "already_generated",
                "message": "Resource generation is already running",
            }

        fresh_running_types = {
            task.resource_type
            for task in all_tasks
            if task.resource_type in regeneration_types
            and task.status in {"pending", "running"}
            and not _is_stale_resource_task(task)
        }
        resource_types_to_start = [
            resource_type for resource_type in regeneration_types if resource_type not in fresh_running_types
        ]

        if not resource_types_to_start:
            return {
                "knowledge_node_id": knowledge_node_id,
                "status": "generating",
                "message": "Resource generation is already running",
            }

        for item in legacy_video_items:
            item.status = "archived"
        _queue_resource_tasks(db, knowledge_node_id, course_id, user_id, resource_types_to_start)
        db.commit()

        profile_context = build_resource_profile_context(db, user_id, course_id, knowledge_node_id) if user_id else ""
        thread = threading.Thread(
            target=generate_resources_background,
            args=(
                knowledge_node_id,
                course_id,
                node_name,
                category,
                description,
                profile_context,
                resource_types_to_start,
            ),
            kwargs={"user_id": user_id},
            daemon=True,
        )
        thread.start()
        return {
            "knowledge_node_id": knowledge_node_id,
            "status": "started",
            "message": "Resource generation started",
        }

    resource_types_to_start = planned_resource_types
    _queue_resource_tasks(db, knowledge_node_id, course_id, user_id, resource_types_to_start)
    db.commit()

    profile_context = build_resource_profile_context(db, user_id, course_id, knowledge_node_id) if user_id else ""
    thread = threading.Thread(
        target=generate_resources_background,
        args=(
            knowledge_node_id,
            course_id,
            node_name,
            category,
            description,
            profile_context,
            resource_types_to_start,
        ),
        kwargs={"user_id": user_id},
        daemon=True,
    )
    thread.start()

    return {
        "knowledge_node_id": knowledge_node_id,
        "status": "started",
        "message": "Resource generation started",
    }


def _serialize_resource_item(item: ResourceItem, resource_filter: dict | None = None) -> dict:
    content = item.content
    metadata_json = item.metadata_json
    if item.resource_type == OPENMAIC_CLASSROOM_RESOURCE_TYPE:
        metadata = dict(item.metadata_json or {}) if isinstance(item.metadata_json, dict) else {}
        classroom_id = str(metadata.get("classroom_id") or "").strip()
        classroom_url = normalize_openmaic_classroom_url(
            str(metadata.get("classroom_url") or content or ""),
            classroom_id,
        )
        if classroom_url:
            content = classroom_url
            metadata["classroom_url"] = classroom_url
        metadata_json = metadata

    data = {
        "id": item.id,
        "user_id": item.user_id,
        "knowledge_node_id": item.knowledge_node_id,
        "resource_type": item.resource_type,
        "title": item.title,
        "content": content,
        "file_path": item.file_path,
        "metadata_json": metadata_json,
        "difficulty": item.difficulty,
        "source_model": item.source_model,
        "created_at": item.created_at.isoformat() if item.created_at else None,
    }
    if resource_filter is not None:
        data["resource_filter"] = resource_filter
    return data


def _normalize_openmaic_match_text(value: str | None) -> str:
    return "".join((value or "").lower().split())


def _openmaic_classroom_text(data: dict) -> str:
    text_parts: list[str] = []
    stage = data.get("stage")
    if isinstance(stage, dict):
        for key in ("name", "title", "topic", "description", "languageDirective"):
            value = stage.get(key)
            if isinstance(value, str):
                text_parts.append(value)

    scenes = data.get("scenes")
    if isinstance(scenes, list):
        for scene in scenes:
            if not isinstance(scene, dict):
                continue
            for key in ("title", "name", "description"):
                value = scene.get(key)
                if isinstance(value, str):
                    text_parts.append(value)

    return "\n".join(text_parts)


def _openmaic_classroom_stage_title_text(data: dict) -> str:
    text_parts: list[str] = []
    stage = data.get("stage")
    if isinstance(stage, dict):
        for key in ("name", "title", "topic"):
            value = stage.get(key)
            if isinstance(value, str):
                text_parts.append(value)
    return "\n".join(text_parts)


def _score_openmaic_classroom_match(data: dict, match_terms: list[str]) -> int:
    score = 0
    stage_title_text = _normalize_openmaic_match_text(_openmaic_classroom_stage_title_text(data))
    if any(term in stage_title_text for term in match_terms):
        score += 2

    scenes = data.get("scenes")
    if isinstance(scenes, list):
        for scene in scenes:
            if not isinstance(scene, dict):
                continue
            scene_title_text = _normalize_openmaic_match_text(
                "\n".join(str(scene.get(key) or "") for key in ("title", "name"))
            )
            if any(term in scene_title_text for term in match_terms):
                score += 2

    if score > 0:
        return score

    searchable_text = _normalize_openmaic_match_text(_openmaic_classroom_text(data))
    if any(term in searchable_text for term in match_terms):
        return 1

    return 0


def _openmaic_resource_classroom_id(resource: ResourceItem) -> str:
    metadata = resource.metadata_json if isinstance(resource.metadata_json, dict) else {}
    classroom_id = str(metadata.get("classroom_id") or "").strip()
    if classroom_id:
        return classroom_id
    content = (resource.content or "").rstrip("/")
    if "/classroom/" in content:
        return content.rsplit("/classroom/", 1)[-1]
    return ""


def _openmaic_resource_match_score(
    resource: ResourceItem,
    node_name: str | None,
    knowledge_node_id: str,
) -> int:
    match_terms = [
        _normalize_openmaic_match_text(term)
        for term in (node_name, knowledge_node_id)
        if _normalize_openmaic_match_text(term)
    ]
    if not match_terms:
        return 0

    score = 0
    if resource.knowledge_node_id == knowledge_node_id:
        score += 8

    metadata = resource.metadata_json if isinstance(resource.metadata_json, dict) else {}
    strong_text = _normalize_openmaic_match_text(
        "\n".join([
            resource.title or "",
            str(metadata.get("node_name") or ""),
            str(metadata.get("knowledge_node_id") or ""),
        ])
    )
    if any(term in strong_text for term in match_terms):
        score += 4

    weak_text = _normalize_openmaic_match_text(
        "\n".join([
            resource.content or "",
            str(metadata.get("classroom_id") or ""),
            str(metadata.get("classroom_url") or ""),
        ])
    )
    if any(term in weak_text for term in match_terms):
        score += 1

    return score


def _clone_openmaic_classroom_resource_for_node(
    db: Session,
    source: ResourceItem,
    knowledge_node_id: str,
    course_id: int,
    user_id: int | None,
    node_name: str | None,
) -> ResourceItem:
    metadata = dict(source.metadata_json or {})
    classroom_id = str(metadata.get("classroom_id") or _openmaic_resource_classroom_id(source)).strip()
    classroom_url = normalize_openmaic_classroom_url(
        str(metadata.get("classroom_url") or source.content or ""),
        classroom_id,
    )
    metadata.update({
        "user_id": user_id,
        "node_name": node_name or metadata.get("node_name") or knowledge_node_id,
        "knowledge_node_id": knowledge_node_id,
        "classroom_id": classroom_id or metadata.get("classroom_id"),
        "classroom_url": classroom_url or metadata.get("classroom_url"),
        "reused_from_resource_id": source.id,
    })
    resource = ResourceItem(
        task_id=source.task_id,
        user_id=user_id,
        knowledge_node_id=knowledge_node_id,
        course_id=course_id,
        resource_type=OPENMAIC_CLASSROOM_RESOURCE_TYPE,
        title=f"{node_name or knowledge_node_id} 智径互动课堂",
        content=classroom_url or source.content,
        file_path=source.file_path,
        metadata_json=metadata,
        difficulty=source.difficulty,
        status="published",
        version=1,
        source_model=source.source_model or "OpenMAIC",
    )
    db.add(resource)
    db.commit()
    db.refresh(resource)
    return resource


def _find_user_openmaic_classroom_resource(
    db: Session,
    knowledge_node_id: str,
    course_id: int,
    user_id: int,
    node_name: str | None,
) -> ResourceItem | None:
    candidates = db.execute(
        select(ResourceItem).where(
            ResourceItem.user_id == user_id,
            ResourceItem.course_id == course_id,
            ResourceItem.resource_type == OPENMAIC_CLASSROOM_RESOURCE_TYPE,
            ResourceItem.status == "published",
        )
    ).scalars().all()
    scored = [
        (_openmaic_resource_match_score(item, node_name, knowledge_node_id), item)
        for item in candidates
    ]
    scored = [(score, item) for score, item in scored if score > 0]
    if not scored:
        return None
    scored.sort(key=lambda entry: (entry[0], entry[1].created_at or datetime.min, entry[1].id or 0), reverse=True)
    match = scored[0][1]
    if match.knowledge_node_id == knowledge_node_id:
        return match
    return _clone_openmaic_classroom_resource_for_node(
        db,
        match,
        knowledge_node_id,
        course_id,
        user_id,
        node_name,
    )


def _parse_openmaic_datetime_value(value) -> datetime:
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    return datetime.max.replace(tzinfo=timezone.utc)


def _parse_openmaic_created_at(data: dict) -> datetime:
    return _parse_openmaic_datetime_value(data.get("createdAt") or data.get("created_at"))


def _find_openmaic_classroom_in_storage(
    node_name: str | None,
    knowledge_node_id: str,
) -> dict | None:
    data_dir = OPENMAIC_CLASSROOM_DATA_DIR
    if not data_dir.exists():
        return None

    match_terms = [
        _normalize_openmaic_match_text(term)
        for term in (node_name, knowledge_node_id)
        if _normalize_openmaic_match_text(term)
    ]
    if not match_terms:
        return None

    candidates: list[tuple[int, datetime, Path, dict]] = []
    for path in data_dir.glob("*.json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(data, dict):
            continue
        classroom_id = str(data.get("id") or path.stem).strip()
        if not classroom_id:
            continue

        match_score = _score_openmaic_classroom_match(data, match_terms)
        if match_score <= 0:
            continue

        data["id"] = classroom_id
        created_at = _parse_openmaic_created_at(data)
        candidates.append((match_score, created_at, path, data))

    if not candidates:
        return None
    candidates.sort(key=lambda item: (item[0], item[1], item[2].stat().st_mtime), reverse=True)
    return candidates[0][3]


def _ensure_openmaic_classroom_resource_from_storage(
    db: Session,
    knowledge_node_id: str,
    course_id: int,
    user_id: int | None = None,
    node_name: str | None = None,
) -> ResourceItem | None:
    if user_id is not None:
        return _find_user_openmaic_classroom_resource(
            db,
            knowledge_node_id,
            course_id,
            user_id,
            node_name,
        )

    existing = db.execute(
        select(ResourceItem)
        .where(
            ResourceItem.knowledge_node_id == knowledge_node_id,
            ResourceItem.course_id == course_id,
            ResourceItem.resource_type == OPENMAIC_CLASSROOM_RESOURCE_TYPE,
            ResourceItem.status == "published",
        )
        .order_by(ResourceItem.id.desc())
        .limit(1)
    ).scalar_one_or_none()

    classroom = _find_openmaic_classroom_in_storage(node_name, knowledge_node_id)
    if not classroom:
        return existing

    classroom_id = classroom["id"]
    if existing:
        if _openmaic_resource_classroom_id(existing) == classroom_id:
            return existing
        metadata = existing.metadata_json if isinstance(existing.metadata_json, dict) else {}
        if not metadata.get("recovered_from_storage"):
            return existing
        existing.status = "archived"

    classroom_url = f"{OPENMAIC_CLASSROOM_BASE_URL}/classroom/{classroom_id}"
    scenes = classroom.get("scenes") if isinstance(classroom.get("scenes"), list) else []
    resource = ResourceItem(
        knowledge_node_id=knowledge_node_id,
        course_id=course_id,
        user_id=user_id,
        resource_type=OPENMAIC_CLASSROOM_RESOURCE_TYPE,
        title=f"{node_name or knowledge_node_id} 智径互动课堂",
        content=classroom_url,
        metadata_json={
            "classroom_id": classroom_id,
            "classroom_url": classroom_url,
            "job_id": None,
            "scenes_count": len(scenes),
            "source_resource_ids": [],
            "storage": "openmaic:data/classrooms",
            "status": "succeeded",
            "generated_at": classroom.get("createdAt"),
            "recovered_from_storage": True,
        },
        status="published",
        version=1,
        source_model="OpenMAIC",
    )
    db.add(resource)
    db.commit()
    db.refresh(resource)
    return resource


def get_node_resources(
    db: Session,
    knowledge_node_id: str,
    course_id: int,
    user_id: int | None = None,
    node_name: str | None = None,
) -> list[dict]:
    """Return generated resources for a node."""
    _ensure_openmaic_classroom_resource_from_storage(db, knowledge_node_id, course_id, user_id, node_name)
    planned_resource_types = _planned_resource_types(db, user_id, course_id, knowledge_node_id)
    visible_resource_types = [
        *planned_resource_types,
        *[resource_type for resource_type in AUXILIARY_RESOURCE_TYPES if resource_type not in planned_resource_types],
    ]
    items = db.execute(
        select(ResourceItem).where(
            ResourceItem.knowledge_node_id == knowledge_node_id,
            ResourceItem.course_id == course_id,
            *_resource_owner_filters(ResourceItem, user_id),
            ResourceItem.status == "published",
            ResourceItem.resource_type.in_(visible_resource_types),
        )
    ).scalars().all()
    order = {resource_type: index for index, resource_type in enumerate(visible_resource_types)}
    items.sort(key=lambda item: (order.get(item.resource_type, len(order)), item.created_at or datetime.min, item.id or 0))
    resource_filter = get_node_resource_filter(
        db,
        user_id,
        course_id,
        knowledge_node_id,
        [item.resource_type for item in items],
    )

    return [_serialize_resource_item(item, resource_filter) for item in items]


def save_openmaic_classroom_resource(
    db: Session,
    knowledge_node_id: str,
    course_id: int,
    user_id: int | None,
    node_name: str,
    classroom_id: str,
    classroom_url: str,
    job_id: str | None = None,
    scenes_count: int | None = None,
    source_resource_ids: list[int] | None = None,
    extra_metadata: dict | None = None,
) -> dict:
    """Persist the OpenMAIC classroom index as a normal node resource."""
    classroom_url = normalize_openmaic_classroom_url(classroom_url, classroom_id)
    existing_items = db.execute(
        select(ResourceItem)
        .where(
            ResourceItem.knowledge_node_id == knowledge_node_id,
            ResourceItem.course_id == course_id,
            *_resource_owner_filters(ResourceItem, user_id),
            ResourceItem.resource_type == OPENMAIC_CLASSROOM_RESOURCE_TYPE,
            ResourceItem.status == "published",
        )
        .order_by(ResourceItem.id.asc())
    ).scalars().all()
    resource = existing_items[0] if existing_items else None
    for stale_resource in existing_items[1:]:
        stale_resource.status = "archived"

    metadata = {
        "classroom_id": classroom_id,
        "classroom_url": classroom_url,
        "user_id": user_id,
        "node_name": node_name,
        "knowledge_node_id": knowledge_node_id,
        "job_id": job_id,
        "scenes_count": scenes_count,
        "source_resource_ids": source_resource_ids or [],
        "storage": "openmaic:data/classrooms",
        "status": "succeeded",
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
    if extra_metadata:
        metadata.update(extra_metadata)

    title = f"{node_name or knowledge_node_id} 智径互动课堂"
    if resource is None:
        resource = ResourceItem(
            user_id=user_id,
            knowledge_node_id=knowledge_node_id,
            course_id=course_id,
            resource_type=OPENMAIC_CLASSROOM_RESOURCE_TYPE,
            status="published",
        )
        db.add(resource)

    resource.title = title
    resource.user_id = user_id
    resource.content = classroom_url
    resource.metadata_json = metadata
    resource.status = "published"
    resource.source_model = "OpenMAIC"
    resource.version = (resource.version or 0) + 1

    db.commit()
    db.refresh(resource)
    return _serialize_resource_item(resource)


def build_resource_profile_context(
    db: Session,
    user_id: int | None,
    course_id: int,
    knowledge_node_id: str,
) -> str:
    """Build student and path-node context for personalized resource generation."""
    if user_id is None:
        return ""

    from app.models.learning_path import LearningPath, LearningPathNode
    from app.models.student_profile import StudentProfile

    lines = []
    profile = db.execute(
        select(StudentProfile).where(StudentProfile.user_id == user_id)
    ).scalar_one_or_none()
    if profile:
        for label, value in [
            ("major", profile.major),
            ("grade", profile.grade),
            ("knowledge_base", profile.knowledge_base),
            ("learning_goal", profile.learning_goal),
            ("learning_pace", profile.learning_pace),
            ("cognitive_style", profile.cognitive_style),
            ("weak_points", profile.weak_points),
            ("resource_preference", profile.resource_preference),
            ("resource_blueprint", profile.resource_blueprint_json),
        ]:
            if value:
                lines.append(f"{label}: {value}")

    path_node = db.execute(
        select(LearningPathNode)
        .join(LearningPath, LearningPath.id == LearningPathNode.path_id)
        .where(
            LearningPath.user_id == user_id,
            LearningPath.course_id == course_id,
            LearningPath.status == "active",
            LearningPathNode.knowledge_node_id == knowledge_node_id,
        )
        .order_by(LearningPathNode.id.desc())
        .limit(1)
    ).scalar_one_or_none()
    if path_node:
        resource_plan = []
        if path_node.resource_plan_json:
            try:
                parsed = json.loads(path_node.resource_plan_json)
                if isinstance(parsed, list):
                    resource_plan = [str(item) for item in parsed]
            except json.JSONDecodeError:
                resource_plan = []
        task_profile = {}
        if path_node.task_profile_json:
            try:
                parsed_task = json.loads(path_node.task_profile_json)
                if isinstance(parsed_task, dict):
                    task_profile = parsed_task
            except json.JSONDecodeError:
                task_profile = {}
        lines.extend([
            f"node_strategy: {path_node.personalization_strategy or 'standard'}",
            f"recommended_resource_types: {', '.join(resource_plan) if resource_plan else 'doc, quiz, mindmap'}",
            f"personalization_reason: {path_node.personalization_reason or ''}",
            f"success_criteria: {path_node.success_criteria or ''}",
        ])
        if task_profile:
            completion_gate = task_profile.get("completion_gate") or {}
            failure_policy = task_profile.get("failure_policy") or {}
            action_steps = task_profile.get("action_steps") or []
            lines.extend([
                f"task_type: {task_profile.get('task_type', '')}",
                f"task_title: {task_profile.get('task_title', '')}",
                f"required: {bool(task_profile.get('required', True))}",
                f"learning_depth: {task_profile.get('learning_depth', '')}",
                f"action_steps: {'; '.join(str(step) for step in action_steps)}",
                f"passing_score: {completion_gate.get('min_score', '')}",
                f"failure_action: {failure_policy.get('next_action', '')}",
            ])

    return "\n".join(line for line in lines if line.strip())

def list_user_path_resources(
    db: Session, user_id: int, course_id: int, page: int, page_size: int
) -> dict:
    """Return generated resources for the current personalized path."""
    from app.models.learning_path import LearningPath, LearningPathNode
    from app.models.knowledge_point import CourseKnowledgePoint
    from sqlalchemy import and_

    # Step 1: ?active 
    path = db.execute(
        select(LearningPath).where(
            LearningPath.user_id == user_id,
            LearningPath.course_id == course_id,
            LearningPath.status == "active",
        ).order_by(LearningPath.created_at.desc()).limit(1)
    ).scalars().first()

    if not path:
        return {"total": 0, "page": page, "page_size": page_size, "items": []}

    # Step 2: get current path nodes and their personalized resource plans.
    path_nodes = db.execute(
        select(LearningPathNode).where(
            LearningPathNode.path_id == path.id,
        )
    ).scalars().all()
    node_ids = list({node.knowledge_node_id for node in path_nodes})

    if not node_ids:
        return {"total": 0, "page": page, "page_size": page_size, "items": []}

    allowed_by_node: dict[str, set[str]] = {}
    for node in path_nodes:
        if not node.resource_plan_json:
            continue
        try:
            parsed = json.loads(node.resource_plan_json)
        except json.JSONDecodeError:
            continue
        planned = _normalize_resource_types([str(item) for item in parsed] if isinstance(parsed, list) else [])
        if planned:
            allowed_by_node[node.knowledge_node_id] = set(planned)

    rows = db.execute(
        select(ResourceItem, CourseKnowledgePoint.name).outerjoin(
            CourseKnowledgePoint,
            and_(
                CourseKnowledgePoint.neo4j_node_id == ResourceItem.knowledge_node_id,
                CourseKnowledgePoint.course_id == course_id,
            )
        ).where(
            ResourceItem.knowledge_node_id.in_(node_ids),
            ResourceItem.course_id == course_id,
            ResourceItem.user_id == user_id,
            ResourceItem.status == "published",
        ).order_by(ResourceItem.created_at.desc())
    ).all()

    filtered_rows = []
    for item, point_name in rows:
        allowed = allowed_by_node.get(item.knowledge_node_id)
        if (
            allowed is not None
            and item.resource_type not in allowed
            and item.resource_type not in AUXILIARY_RESOURCE_TYPES
        ):
            continue
        filtered_rows.append((item, point_name))

    total = len(filtered_rows)
    start = (page - 1) * page_size
    rows = filtered_rows[start:start + page_size]

    items = []
    for item, point_name in rows:
        items.append({
            "id": item.id,
            "user_id": item.user_id,
            "knowledge_node_id": item.knowledge_node_id,
            "knowledge_point_name": point_name or item.knowledge_node_id,
            "course_id": item.course_id,
            "resource_type": item.resource_type,
            "title": item.title,
            "content": item.content,
            "file_path": item.file_path,
            "metadata_json": item.metadata_json,
            "difficulty": item.difficulty,
            "source_model": item.source_model,
            "created_at": item.created_at.isoformat() if item.created_at else None,
        })

    return {"total": total, "page": page, "page_size": page_size, "items": items}


def get_resource_by_id(db: Session, resource_id: int, user_id: int) -> dict | None:
    """按 id 获取当前用户名下的单个已发布资源（严格归属隔离）。"""
    from app.models.knowledge_point import CourseKnowledgePoint
    from sqlalchemy import and_

    row = db.execute(
        select(ResourceItem, CourseKnowledgePoint.name).outerjoin(
            CourseKnowledgePoint,
            and_(
                CourseKnowledgePoint.neo4j_node_id == ResourceItem.knowledge_node_id,
                CourseKnowledgePoint.course_id == ResourceItem.course_id,
            )
        ).where(
            ResourceItem.id == resource_id,
            ResourceItem.user_id == user_id,
            ResourceItem.status == "published",
        )
    ).first()

    if not row:
        return None
    item, point_name = row
    return {
        "id": item.id,
        "user_id": item.user_id,
        "knowledge_node_id": item.knowledge_node_id,
        "knowledge_point_name": point_name or item.knowledge_node_id,
        "course_id": item.course_id,
        "resource_type": item.resource_type,
        "title": item.title,
        "content": item.content,
        "file_path": item.file_path,
        "metadata_json": item.metadata_json,
        "difficulty": item.difficulty,
        "source_model": item.source_model,
        "created_at": item.created_at.isoformat() if item.created_at else None,
    }


def get_generation_status(db: Session, knowledge_node_id: str, course_id: int, user_id: int | None = None) -> dict:
    """Return generation status for a node."""
    planned_resource_types = _planned_resource_types(db, user_id, course_id, knowledge_node_id)
    tasks = db.execute(
        select(ResourceTask).where(
            ResourceTask.knowledge_node_id == knowledge_node_id,
            ResourceTask.course_id == course_id,
            *_resource_owner_filters(ResourceTask, user_id),
            ResourceTask.resource_type.in_(planned_resource_types),
        )
    ).scalars().all()

    if not tasks:
        return {"knowledge_node_id": knowledge_node_id, "status": "not_started"}

    statuses = {t.resource_type: t.status for t in tasks}
    task_errors = {
        t.resource_type: t.error_msg
        for t in tasks
        if t.status == "error" and t.error_msg
    }
    stale_tasks = [t.resource_type for t in tasks if _is_stale_resource_task(t)]
    stale_task_types = set(stale_tasks)
    has_active_task = any(
        t.status in {"pending", "running"} and t.resource_type not in stale_task_types
        for t in tasks
    )
    stale_resource_types = _profile_stale_resource_types(
        db, knowledge_node_id, course_id, user_id, planned_resource_types
    )
    all_completed = all(s == "completed" for s in statuses.values())
    has_error = any(s == "error" for s in statuses.values())
    has_stale_task = bool(stale_tasks)

    if all_completed and stale_resource_types:
        status = "stale"
    elif all_completed:
        status = "completed"
    elif has_active_task:
        status = "generating"
    elif has_error:
        status = "error"
    elif has_stale_task:
        status = "stale"
    else:
        status = "generating"

    return {
        "knowledge_node_id": knowledge_node_id,
        "status": status,
        "tasks": statuses,
        "task_errors": task_errors,
        "stale_tasks": stale_tasks,
        "stale_resource_types": stale_resource_types,
    }



def record_resource_learning_event(
    db: Session,
    user_id: int,
    resource_id: int,
    event_type: str,
    progress_percent: int | None = None,
    duration_seconds: int | None = None,
    rating: int | None = None,
    note: str | None = None,
    occurred_at: datetime | None = None,
) -> dict:
    """Record a student's interaction with a generated resource."""
    if event_type not in {"viewed", "completed", "feedback"}:
        return {"error": "Unsupported resource learning event type", "status": "invalid_event_type"}

    resource = db.get(ResourceItem, resource_id)
    if (
        not resource
        or resource.status not in {"published", "completed"}
        or resource.user_id != user_id
    ):
        return {"error": "Resource not found", "status": "not_found"}

    event_time = occurred_at or datetime.now(timezone.utc).replace(tzinfo=None)
    event = ResourceLearningEvent(
        user_id=user_id,
        course_id=resource.course_id,
        resource_item_id=resource.id,
        knowledge_node_id=resource.knowledge_node_id,
        resource_type=resource.resource_type,
        event_type=event_type,
        progress_percent=progress_percent,
        duration_seconds=duration_seconds,
        rating=rating,
        note=note,
        occurred_at=event_time,
    )
    db.add(event)
    db.flush()

    feedback_type = {
        "viewed": "resource_viewed",
        "completed": "resource_completed",
        "feedback": "resource_feedback",
    }[event_type]
    source_data = {
        "resource_event_id": event.id,
        "resource_id": resource.id,
        "resource_title": resource.title,
        "resource_type": resource.resource_type,
        "knowledge_node_id": resource.knowledge_node_id,
        "progress_percent": progress_percent,
        "duration_seconds": duration_seconds,
        "rating": rating,
        "note": note,
    }
    if rating is not None:
        source_data["score"] = rating * 20

    db.add(FeedbackEvent(
        user_id=user_id,
        course_id=resource.course_id,
        event_type=feedback_type,
        node_id=None,
        source_data_json=json.dumps(source_data, ensure_ascii=False),
    ))
    db.commit()
    db.refresh(event)

    return {
        "id": event.id,
        "resource_id": resource.id,
        "course_id": resource.course_id,
        "knowledge_node_id": resource.knowledge_node_id,
        "resource_type": resource.resource_type,
        "event_type": event.event_type,
        "progress_percent": event.progress_percent,
        "duration_seconds": event.duration_seconds,
        "rating": event.rating,
        "note": event.note,
        "occurred_at": event.occurred_at.isoformat() if event.occurred_at else None,
    }


def get_resource_learning_state(db: Session, user_id: int, resource_id: int) -> dict:
    """Return the latest learning state for one resource and user."""
    events = db.execute(
        select(ResourceLearningEvent)
        .where(
            ResourceLearningEvent.user_id == user_id,
            ResourceLearningEvent.resource_item_id == resource_id,
        )
        .order_by(ResourceLearningEvent.occurred_at.desc(), ResourceLearningEvent.id.desc())
    ).scalars().all()

    completed_events = [event for event in events if event.event_type == "completed"]
    latest = events[0] if events else None
    return {
        "completed": bool(completed_events),
        "latest_event_type": latest.event_type if latest else None,
        "progress_percent": latest.progress_percent if latest else None,
        "duration_seconds": latest.duration_seconds if latest else None,
        "rating": latest.rating if latest else None,
        "note": latest.note if latest else None,
        "updated_at": latest.occurred_at.isoformat() if latest and latest.occurred_at else None,
    }
