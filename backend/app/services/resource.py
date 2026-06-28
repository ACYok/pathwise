"""资源生成服务 — 为知识点并发生成学习资源。"""

import asyncio
import json
import logging
import threading
from datetime import datetime, timedelta, timezone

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
from app.core.database import SessionLocal
from app.models.resource import ResourceTask, ResourceItem
from app.models.assessment import FeedbackEvent, ResourceLearningEvent
from app.services.knowledge import search_knowledge

logger = logging.getLogger(__name__)

AGENT_CLASSES = {
    "doc": DocGeneratorAgent,
    "quiz": QuizGeneratorAgent,
    "mindmap": MindmapGeneratorAgent,
    "code": CodeGeneratorAgent,
    "video": VideoGeneratorAgent,
}

STALE_PENDING_RESOURCE_TASK_AFTER = timedelta(minutes=1)
STALE_RUNNING_RESOURCE_TASK_AFTER = timedelta(minutes=10)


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


def _legacy_video_items(db: Session, knowledge_node_id: str, course_id: int) -> list[ResourceItem]:
    items = db.execute(
        select(ResourceItem).where(
            ResourceItem.knowledge_node_id == knowledge_node_id,
            ResourceItem.course_id == course_id,
            ResourceItem.resource_type == "video",
            ResourceItem.status == "published",
        )
    ).scalars().all()
    return [item for item in items if not _is_playable_video_content(item.content)]


def _published_resource_types(db: Session, knowledge_node_id: str, course_id: int) -> set[str]:
    items = db.execute(
        select(ResourceItem).where(
            ResourceItem.knowledge_node_id == knowledge_node_id,
            ResourceItem.course_id == course_id,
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


def _planned_resource_types(
    db: Session,
    user_id: int | None,
    course_id: int,
    knowledge_node_id: str,
) -> list[str]:
    if user_id is None:
        return list(AGENT_CLASSES.keys())

    from app.models.learning_path import LearningPath, LearningPathNode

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


def _missing_resource_types(
    db: Session,
    knowledge_node_id: str,
    course_id: int,
    allowed_resource_types: list[str] | None = None,
) -> list[str]:
    published = _published_resource_types(db, knowledge_node_id, course_id)
    candidates = _normalize_resource_types(allowed_resource_types) or list(AGENT_CLASSES.keys())
    return [resource_type for resource_type in candidates if resource_type not in published]


def _is_stale_resource_task(task: ResourceTask, now: datetime | None = None) -> bool:
    if task.status not in {"pending", "running"}:
        return False
    if task.created_at is None:
        return True
    current_time = now or datetime.now()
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
    resource_types: list[str],
) -> None:
    now = datetime.now()
    for res_type in resource_types:
        task = db.execute(
            select(ResourceTask)
            .where(
                ResourceTask.knowledge_node_id == knowledge_node_id,
                ResourceTask.course_id == course_id,
                ResourceTask.resource_type == res_type,
            )
            .order_by(ResourceTask.id.desc())
            .limit(1)
        ).scalars().first()
        if task is None:
            task = ResourceTask(
                knowledge_node_id=knowledge_node_id,
                course_id=course_id,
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
                                   resource_types: list[str] | None = None):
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
                    ResourceTask.resource_type == res_type,
                    ResourceTask.status == "pending",
                )
            ).scalars().first()
            if existing_task:
                existing_task.status = "running"
                tasks[res_type] = existing_task
            else:
                task = ResourceTask(
                    knowledge_node_id=knowledge_node_id,
                    course_id=course_id,
                    resource_type=res_type,
                    status="running",
                )
                db.add(task)
                db.flush()
                tasks[res_type] = task
        db.commit()

        chunk_results = search_knowledge(db, node_name, course_id=course_id, top_k=5)
        chunk_context = "\n\n".join(
            [f"---\n{c.get('content', '')}" for c in chunk_results]
        ) if chunk_results else "No related material content"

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
                    "difficulty": "medium",
                },
                context={"knowledge_node_id": knowledge_node_id, "course_id": course_id},
            )
            try:
                result = await agent.run(agent_input)
                return res_type, task, result, None
            except Exception as e:
                return res_type, task, None, e

        def _save_result(res_type, task, result):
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

            data = result.data or {}
            title = data.get("title", f"{node_name} {res_type}")
            content = data.get("content", "")
            metadata = data.get("metadata")

            if res_type == "video":
                for stale_item in _legacy_video_items(db, knowledge_node_id, course_id):
                    stale_item.status = "archived"

            item_obj = ResourceItem(
                task_id=task.id,
                knowledge_node_id=knowledge_node_id,
                course_id=course_id,
                resource_type=res_type,
                title=title,
                content=content,
                file_path=data.get("file_path"),
                metadata_json=metadata if isinstance(metadata, dict) else None,
                status="published",
                version=1,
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
                res_type, task, result, error = await future
                if error:
                    logger.error(f"Resource generation failed for {res_type}: {error}")
                _save_result(res_type, task, result)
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
    """触发资源生成任务（后台线程执行）。

    已有任务时会补齐缺失资源；过期的 pending/running 任务会重新入队。
    """
    planned_resource_types = _planned_resource_types(db, user_id, course_id, knowledge_node_id)
    all_tasks = db.execute(
        select(ResourceTask).where(
            ResourceTask.knowledge_node_id == knowledge_node_id,
            ResourceTask.course_id == course_id,
            ResourceTask.resource_type.in_(planned_resource_types),
        )
    ).scalars().all()
    missing_resource_types = _missing_resource_types(db, knowledge_node_id, course_id, planned_resource_types)
    legacy_video_items = _legacy_video_items(db, knowledge_node_id, course_id) if "video" in planned_resource_types else []

    if all_tasks:
        if not missing_resource_types and not legacy_video_items:
            return {
                "knowledge_node_id": knowledge_node_id,
                "status": "already_generated",
                "message": "该节点资源已生成",
            }

        fresh_running_types = {
            task.resource_type
            for task in all_tasks
            if task.resource_type in missing_resource_types
            and task.status in {"pending", "running"}
            and not _is_stale_resource_task(task)
        }
        resource_types_to_start = [
            resource_type for resource_type in missing_resource_types if resource_type not in fresh_running_types
        ]

        if not resource_types_to_start:
            return {
                "knowledge_node_id": knowledge_node_id,
                "status": "generating",
                "message": "资源正在生成中",
            }

        for item in legacy_video_items:
            item.status = "archived"
        _queue_resource_tasks(db, knowledge_node_id, course_id, resource_types_to_start)
        db.commit()

        profile_context = build_resource_profile_context(db, user_id, course_id, knowledge_node_id) if user_id else ""
        thread = threading.Thread(
            target=generate_resources_background,
            args=(knowledge_node_id, course_id, node_name, category, description, profile_context, resource_types_to_start),
            daemon=True,
        )
        thread.start()
        return {
            "knowledge_node_id": knowledge_node_id,
            "status": "started",
            "message": f"正在为 {node_name} 补齐缺失学习资源: {', '.join(resource_types_to_start)}",
        }

    resource_types_to_start = planned_resource_types
    _queue_resource_tasks(db, knowledge_node_id, course_id, resource_types_to_start)
    db.commit()

    profile_context = build_resource_profile_context(db, user_id, course_id, knowledge_node_id) if user_id else ""
    thread = threading.Thread(
        target=generate_resources_background,
        args=(knowledge_node_id, course_id, node_name, category, description, profile_context, resource_types_to_start),
        daemon=True,
    )
    thread.start()

    return {
        "knowledge_node_id": knowledge_node_id,
        "status": "started",
        "message": f"资源生成已启动，正在为 {node_name} 生成个性化学习资源",
    }


def get_node_resources(db: Session, knowledge_node_id: str, course_id: int, user_id: int | None = None) -> list[dict]:
    """获取某个知识点已生成的资源列表。"""
    planned_resource_types = _planned_resource_types(db, user_id, course_id, knowledge_node_id)
    items = db.execute(
        select(ResourceItem).where(
            ResourceItem.knowledge_node_id == knowledge_node_id,
            ResourceItem.course_id == course_id,
            ResourceItem.status == "published",
            ResourceItem.resource_type.in_(planned_resource_types),
        )
    ).scalars().all()
    order = {resource_type: index for index, resource_type in enumerate(planned_resource_types)}
    items.sort(key=lambda item: (order.get(item.resource_type, len(order)), item.created_at or datetime.min, item.id or 0))

    return [
        {
            "id": item.id,
            "knowledge_node_id": item.knowledge_node_id,
            "resource_type": item.resource_type,
            "title": item.title,
            "content": item.content,
            "file_path": item.file_path,
            "metadata_json": item.metadata_json,
            "difficulty": item.difficulty,
            "created_at": item.created_at.isoformat() if item.created_at else None,
        }
        for item in items
    ]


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
            ("专业", profile.major),
            ("年级", profile.grade),
            ("知识基础", profile.knowledge_base),
            ("学习目标", profile.learning_goal),
            ("学习节奏", profile.learning_pace),
            ("认知风格", profile.cognitive_style),
            ("薄弱点", profile.weak_points),
            ("资源偏好", profile.resource_preference),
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
            f"节点学习策略: {path_node.personalization_strategy or 'standard'}",
            f"推荐资源类型: {', '.join(resource_plan) if resource_plan else 'doc, quiz, mindmap'}",
            f"个性化原因: {path_node.personalization_reason or ''}",
            f"达标标准: {path_node.success_criteria or ''}",
        ])
        if task_profile:
            completion_gate = task_profile.get("completion_gate") or {}
            failure_policy = task_profile.get("failure_policy") or {}
            action_steps = task_profile.get("action_steps") or []
            lines.extend([
                f"学习任务类型: {task_profile.get('task_type', '')}",
                f"学习任务标题: {task_profile.get('task_title', '')}",
                f"是否必学: {'是' if task_profile.get('required', True) else '否，可诊断跳过'}",
                f"学习深度: {task_profile.get('learning_depth', '')}",
                f"任务步骤: {'；'.join(str(step) for step in action_steps)}",
                f"任务通过线: {completion_gate.get('min_score', '')}",
                f"失败处理: {failure_policy.get('next_action', '')}",
            ])

    return "\n".join(line for line in lines if line.strip())


def list_user_path_resources(
    db: Session, user_id: int, course_id: int, page: int, page_size: int
) -> dict:
    """获取用户学习路径中已生成资源列表（分页）。

    查询逻辑：
    1. 找用户在该课程的最新 active 学习路径
    2. 提取路径中所有节点的 knowledge_node_id
    3. 用这些 node_id 过滤已发布的 ResourceItem
    4. LEFT JOIN CourseKnowledgePoint 获取知识点中文名称
    """
    from app.models.learning_path import LearningPath, LearningPathNode
    from app.models.knowledge_point import CourseKnowledgePoint
    from sqlalchemy import and_

    # Step 1: 获取当前用户的最新 active 学习路径
    path = db.execute(
        select(LearningPath).where(
            LearningPath.user_id == user_id,
            LearningPath.course_id == course_id,
            LearningPath.status == "active",
        ).order_by(LearningPath.created_at.desc()).limit(1)
    ).scalars().first()

    if not path:
        return {"total": 0, "page": page, "page_size": page_size, "items": []}

    # Step 2: 提取该路径所有 knowledge_node_id（去重）
    node_ids = db.execute(
        select(LearningPathNode.knowledge_node_id).where(
            LearningPathNode.path_id == path.id,
        ).distinct()
    ).scalars().all()

    if not node_ids:
        return {"total": 0, "page": page, "page_size": page_size, "items": []}

    # Step 3: 总数
    total = db.execute(
        select(func.count(ResourceItem.id)).where(
            ResourceItem.knowledge_node_id.in_(node_ids),
            ResourceItem.course_id == course_id,
            ResourceItem.status == "published",
        )
    ).scalar() or 0

    # Step 4: 分页查询 + LEFT JOIN 知识点名称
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
            ResourceItem.status == "published",
        ).order_by(ResourceItem.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    items = []
    for item, point_name in rows:
        items.append({
            "id": item.id,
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


def get_resource_by_id(db: Session, resource_id: int) -> dict | None:
    """按 ID 获取单个资源，含知识点名称。"""
    from app.models.knowledge_point import CourseKnowledgePoint
    from sqlalchemy import and_

    row = db.execute(
        select(ResourceItem, CourseKnowledgePoint.name).outerjoin(
            CourseKnowledgePoint,
            and_(
                CourseKnowledgePoint.neo4j_node_id == ResourceItem.knowledge_node_id,
                CourseKnowledgePoint.course_id == ResourceItem.course_id,
            )
        ).where(ResourceItem.id == resource_id, ResourceItem.status == "published")
    ).first()

    if not row:
        return None
    item, point_name = row
    return {
        "id": item.id,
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
    """查询节点资源生成状态。"""
    planned_resource_types = _planned_resource_types(db, user_id, course_id, knowledge_node_id)
    tasks = db.execute(
        select(ResourceTask).where(
            ResourceTask.knowledge_node_id == knowledge_node_id,
            ResourceTask.course_id == course_id,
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
    all_completed = all(s == "completed" for s in statuses.values())
    has_error = any(s == "error" for s in statuses.values())
    has_stale_task = bool(stale_tasks)

    return {
        "knowledge_node_id": knowledge_node_id,
        "status": "completed" if all_completed else ("error" if has_error else ("stale" if has_stale_task else "generating")),
        "tasks": statuses,
        "task_errors": task_errors,
        "stale_tasks": stale_tasks,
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
    if not resource or resource.status not in {"published", "completed"}:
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
