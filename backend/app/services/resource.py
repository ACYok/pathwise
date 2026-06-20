"""资源生成服务 — 为知识点并发生成学习资源。"""

import asyncio
import logging
import threading
from datetime import datetime, timezone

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
from app.services.knowledge import search_knowledge

logger = logging.getLogger(__name__)

AGENT_CLASSES = {
    "doc": DocGeneratorAgent,
    "quiz": QuizGeneratorAgent,
    "mindmap": MindmapGeneratorAgent,
    "code": CodeGeneratorAgent,
    "video": VideoGeneratorAgent,
}


def generate_resources_background(knowledge_node_id: str, course_id: int,
                                   node_name: str, category: str, description: str,
                                   profile_context: str = ""):
    """后台并发生成文档和题库资源。"""
    db = SessionLocal()
    try:
        # 1. 从知识库检索相关 chunks（带 course_id 过滤）
        chunk_results = search_knowledge(db, node_name, course_id=course_id, top_k=5)
        chunk_context = "\n\n".join(
            [f"---\n{c.get('content', '')}" for c in chunk_results]
        ) if chunk_results else "暂无相关教材内容"

        # 2. 复用 trigger 创建的 pending task，改为 running
        tasks = {}
        for res_type in AGENT_CLASSES:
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

        # 3. 并发生成资源（doc + quiz 优先，其余异步跟上）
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
                task.error_msg = "资源生成异常"
                db.flush()
                return

            if result.status.value == "error":
                task.status = "error"
                task.error_msg = result.error or "未知错误"
                db.flush()
                return

            data = result.data or {}
            title = data.get("title", f"{node_name} {res_type}")
            content = data.get("content", "")

            item_obj = ResourceItem(
                task_id=task.id,
                knowledge_node_id=knowledge_node_id,
                course_id=course_id,
                resource_type=res_type,
                title=title,
                content=content,
                status="published",
                version=1,
                source_model="deepseek-chat",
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
    finally:
        db.close()


def trigger_resource_generation(
    db: Session,
    knowledge_node_id: str,
    course_id: int,
    node_name: str = "",
    category: str = "",
    description: str = "",
) -> dict:
    """触发资源生成任务（后台线程执行）。

    如果该节点已有已完成的资源，则跳过。
    返回当前任务状态。
    """
    # 检查是否已有完成的任务
    existing = db.execute(
        select(ResourceTask).where(
            ResourceTask.knowledge_node_id == knowledge_node_id,
            ResourceTask.course_id == course_id,
            ResourceTask.status == "completed",
        )
    ).scalars().all()

    if existing:
        return {
            "knowledge_node_id": knowledge_node_id,
            "status": "already_generated",
            "message": "该节点资源已生成",
        }

    # 检查是否有运行中的任务
    running = db.execute(
        select(ResourceTask).where(
            ResourceTask.knowledge_node_id == knowledge_node_id,
            ResourceTask.course_id == course_id,
            ResourceTask.status.in_(["pending", "running"]),
        ).limit(1)
    ).scalars().first()

    if running:
        return {
            "knowledge_node_id": knowledge_node_id,
            "status": "generating",
            "message": "资源正在生成中",
        }

    # 创建 pending 任务标记
    for res_type in AGENT_CLASSES:
        task = ResourceTask(
            knowledge_node_id=knowledge_node_id,
            course_id=course_id,
            resource_type=res_type,
            status="pending",
        )
        db.add(task)
    db.commit()

    # 后台线程执行
    thread = threading.Thread(
        target=generate_resources_background,
        args=(knowledge_node_id, course_id, node_name, category, description, ""),
        daemon=True,
    )
    thread.start()

    return {
        "knowledge_node_id": knowledge_node_id,
        "status": "started",
        "message": f"资源生成已启动，正在为 {node_name} 生成 doc, quiz",
    }


def get_node_resources(db: Session, knowledge_node_id: str, course_id: int) -> list[dict]:
    """获取某个知识点已生成的资源列表。"""
    items = db.execute(
        select(ResourceItem).where(
            ResourceItem.knowledge_node_id == knowledge_node_id,
            ResourceItem.course_id == course_id,
            ResourceItem.status == "published",
        )
    ).scalars().all()

    return [
        {
            "id": item.id,
            "knowledge_node_id": item.knowledge_node_id,
            "resource_type": item.resource_type,
            "title": item.title,
            "content": item.content,
            "difficulty": item.difficulty,
            "created_at": item.created_at.isoformat() if item.created_at else None,
        }
        for item in items
    ]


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
        "difficulty": item.difficulty,
        "source_model": item.source_model,
        "created_at": item.created_at.isoformat() if item.created_at else None,
    }


def get_generation_status(db: Session, knowledge_node_id: str, course_id: int) -> dict:
    """查询节点资源生成状态。"""
    tasks = db.execute(
        select(ResourceTask).where(
            ResourceTask.knowledge_node_id == knowledge_node_id,
            ResourceTask.course_id == course_id,
        )
    ).scalars().all()

    if not tasks:
        return {"knowledge_node_id": knowledge_node_id, "status": "not_started"}

    statuses = {t.resource_type: t.status for t in tasks}
    all_completed = all(s == "completed" for s in statuses.values())
    has_error = any(s == "error" for s in statuses.values())

    return {
        "knowledge_node_id": knowledge_node_id,
        "status": "completed" if all_completed else ("error" if has_error else "generating"),
        "tasks": statuses,
    }
