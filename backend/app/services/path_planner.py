"""学习路径规划服务 — 基于学生画像和知识图谱生成个性化学习路径。"""

import asyncio
import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.path_planner import AgentInput, PathPlannerAgent
from app.models.learning_path import LearningPath, LearningPathNode, LearningPathBranch, StudentCourseProgress
from app.models.student_profile import StudentProfile
from app.services.knowledge_graph import get_graph_data
from app.core.graph import query_node_detail, get_session as get_graph_session

logger = logging.getLogger(__name__)


def plan_path(db: Session, user_id: int, course_id: int) -> dict:
    """生成个性化学习路径。

    1. 查询学生画像
    2. 查询 Neo4j 知识图谱
    3. 调用 PathPlannerAgent
    4. 保存学习路径到 MySQL
    5. 更新学习进度
    """
    # 1. 检查画像
    profile = db.execute(
        select(StudentProfile).where(StudentProfile.user_id == user_id)
    ).scalar_one_or_none()
    if not profile:
        return {"error": "请先完成学习画像采集", "status": "no_profile"}

    if profile.status != "completed":
        return {"error": "学习画像尚未固化完成，请先完成画像采集对话", "status": "profile_incomplete"}

    # 2. 确保课程知识库存在
    from app.models.course_material import CourseKnowledgeBase

    kb = db.execute(
        select(CourseKnowledgeBase).where(CourseKnowledgeBase.course_id == course_id)
    ).scalar_one_or_none()
    if not kb:
        return {"error": "课程知识库不存在，请先在课程知识库页面上传教材", "status": "no_knowledge_base"}

    # 获取课程名称
    course_name = kb.name

    # 3. 查询知识图谱
    graph_data = get_graph_data(course_id)
    if not graph_data or not graph_data.get("nodes"):
        return {"error": "课程知识图谱为空，请先在知识图谱页面构建图谱", "status": "no_graph"}

    # 4. 构建画像数据
    profile_data = {
        "major": profile.major,
        "grade": profile.grade,
        "knowledge_base": profile.knowledge_base,
        "learning_goal": profile.learning_goal,
        "learning_pace": profile.learning_pace,
        "cognitive_style": profile.cognitive_style,
        "weak_points": profile.weak_points,
        "resource_preference": profile.resource_preference,
    }

    # 5. 调用 Agent
    agent = PathPlannerAgent()
    agent_input = AgentInput(
        task_data={
            "profile": profile_data,
            "graph_data": graph_data,
            "course_name": course_name,
        },
        context={"user_id": user_id, "course_id": course_id},
    )
    result = asyncio.run(agent.run(agent_input))

    if result.status.value == "error":
        return {"error": result.error or "路径规划失败", "status": "agent_error"}

    nodes_data = result.data.get("nodes", []) if result.data else []
    if not nodes_data:
        return {"error": "路径规划结果为空", "status": "empty_result"}

    # 6. 归档旧路径
    old_paths = db.execute(
        select(LearningPath).where(
            LearningPath.user_id == user_id,
            LearningPath.course_id == course_id,
            LearningPath.status == "active",
        )
    ).scalars().all()
    for old in old_paths:
        old.status = "archived"

    # 7. 保存新路径（复用前面查到的 kb）
    path = LearningPath(
        user_id=user_id,
        course_id=course_id,
        knowledge_base_id=kb.id,
        status="active",
    )
    db.add(path)
    db.flush()

    saved_nodes = []
    for i, nd in enumerate(nodes_data):
        order_idx = nd.get("order_index", i)
        node = LearningPathNode(
            path_id=path.id,
            knowledge_node_id=nd.get("knowledge_node_id", ""),
            order_index=order_idx,
            status="active" if order_idx == 0 else "locked",
            suggested_duration_minutes=nd.get("suggested_duration_minutes", 30),
            unlocked_at=None,
            completed_at=None,
        )
        db.add(node)
        db.flush()
        saved_nodes.append(node)

    db.commit()

    # 9. 更新课程进度
    progress = db.execute(
        select(StudentCourseProgress).where(
            StudentCourseProgress.user_id == user_id,
            StudentCourseProgress.course_id == course_id,
        )
    ).scalar_one_or_none()

    if not progress:
        progress = StudentCourseProgress(
            user_id=user_id,
            course_id=course_id,
            current_node_id=saved_nodes[0].id if saved_nodes else None,
            completed_nodes_count=0,
            total_nodes_count=len(saved_nodes),
            status="in_progress",
        )
        db.add(progress)
    else:
        progress.current_node_id = saved_nodes[0].id if saved_nodes else None
        progress.completed_nodes_count = 0
        progress.total_nodes_count = len(saved_nodes)
        progress.status = "in_progress"
        progress.started_at = None
        progress.completed_at = None
    db.commit()

    # 10. 构建返回数据（包含节点名称和类别）
    return _build_path_response(db, path, saved_nodes, result.data.get("summary", ""))


def get_path_detail(db: Session, path_id: int) -> dict | None:
    """查询路径详情。"""
    path = db.get(LearningPath, path_id)
    if not path:
        return None

    nodes = db.execute(
        select(LearningPathNode)
        .where(LearningPathNode.path_id == path_id)
        .order_by(LearningPathNode.order_index)
    ).scalars().all()

    return _build_path_response(db, path, list(nodes), "")


def get_current_path(db: Session, user_id: int, course_id: int) -> dict | None:
    """获取用户当前课程的最新活跃路径。"""
    path = db.execute(
        select(LearningPath).where(
            LearningPath.user_id == user_id,
            LearningPath.course_id == course_id,
            LearningPath.status == "active",
        ).order_by(LearningPath.id.desc())
    ).scalar_one_or_none()

    if not path:
        return None

    nodes = db.execute(
        select(LearningPathNode)
        .where(LearningPathNode.path_id == path.id)
        .order_by(LearningPathNode.order_index)
    ).scalars().all()

    return _build_path_response(db, path, list(nodes), "")


def evaluate_node(db: Session, user_id: int, node_id: int, result: str) -> dict:
    """评价学习节点。

    result = "passed": 节点通过，解锁下一个。
    result = "need_reinforce": 节点不牢固，创建补强分支，状态变为 branching。
    """
    node = db.get(LearningPathNode, node_id)
    if not node:
        return {"error": "节点不存在", "status": "not_found"}

    path = db.get(LearningPath, node.path_id)
    if not path or path.user_id != user_id:
        return {"error": "无权操作此节点", "status": "forbidden"}

    if node.status != "active":
        return {"error": f"节点状态为 {node.status}，无法评价", "status": "invalid_status"}

    if result not in ("passed", "need_reinforce"):
        return {"error": f"无效的评价结果: {result}", "status": "invalid_result"}

    if result == "passed":
        return _pass_node(db, user_id, node, path)
    else:
        return _reinforce_node(db, node, path)


def evaluate_branch(db: Session, user_id: int, branch_id: int, result: str) -> dict:
    """评价补强分支。

    result = "passed": 分支通过，原始节点标记为 passed，解锁下一个。
    result = "need_reinforce": 分支不通过，节点保持 branching，分支保持 pending，不创建新分支。
    """
    branch = db.get(LearningPathBranch, branch_id)
    if not branch:
        return {"error": "分支不存在", "status": "not_found"}

    node = db.get(LearningPathNode, branch.node_id)
    if not node:
        return {"error": "关联节点不存在", "status": "not_found"}

    path = db.get(LearningPath, node.path_id)
    if not path or path.user_id != user_id:
        return {"error": "无权操作此分支", "status": "forbidden"}

    if node.status != "branching":
        return {"error": f"节点状态为 {node.status}，不在补强中", "status": "invalid_status"}

    if result not in ("passed", "need_reinforce"):
        return {"error": f"无效的评价结果: {result}", "status": "invalid_result"}

    if result == "passed":
        branch.status = "completed"
        db.flush()
        return _pass_node(db, user_id, node, path)
    else:
        # 不创建新分支，节点保持 branching，分支保持 pending
        # 前端重新进入副本节点继续学习
        return _build_path_response(db, path, _get_path_nodes(db, path.id), "")


def _pass_node(db: Session, user_id: int, node: LearningPathNode, path) -> dict:
    """节点通过：标记 passed，解锁下一个，更新进度。"""
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    node.status = "passed"
    node.completed_at = now
    db.flush()

    # 查找下一个节点
    next_node = db.execute(
        select(LearningPathNode).where(
            LearningPathNode.path_id == node.path_id,
            LearningPathNode.order_index > node.order_index,
        ).order_by(LearningPathNode.order_index).limit(1)
    ).scalar_one_or_none()

    if next_node:
        next_node.status = "active"
        next_node.unlocked_at = now
    else:
        path.status = "completed"
    db.flush()

    # 更新进度
    progress = db.execute(
        select(StudentCourseProgress).where(
            StudentCourseProgress.user_id == user_id,
            StudentCourseProgress.course_id == path.course_id,
        )
    ).scalar_one_or_none()

    if progress:
        from sqlalchemy import func as sql_func

        progress.completed_nodes_count = db.execute(
            select(sql_func.count()).where(
                LearningPathNode.path_id == path.id,
                LearningPathNode.status == "passed",
            )
        ).scalar() or 0
        progress.current_node_id = next_node.id if next_node else None
        if not next_node:
            progress.status = "completed"
            progress.completed_at = datetime.now(timezone.utc).replace(tzinfo=None)

    db.commit()
    return _build_path_response(db, path, _get_path_nodes(db, path.id), "")


def _reinforce_node(db: Session, node: LearningPathNode, path, reason: str = "") -> dict:
    """节点不牢固，创建补强分支。可选的 reason 存储补强上下文 JSON。"""
    branch = LearningPathBranch(
        node_id=node.id,
        reason=reason,
        status="pending",
    )
    db.add(branch)
    node.status = "branching"
    db.flush()
    db.commit()
    return _build_path_response(db, path, _get_path_nodes(db, path.id), "")


def get_course_progress(db: Session, user_id: int, course_id: int) -> dict:
    """查询学生课程学习进度。"""
    progress = db.execute(
        select(StudentCourseProgress).where(
            StudentCourseProgress.user_id == user_id,
            StudentCourseProgress.course_id == course_id,
        )
    ).scalar_one_or_none()

    if not progress:
        return {
            "course_id": course_id,
            "current_node_id": None,
            "completed_nodes_count": 0,
            "total_nodes_count": 0,
            "status": "not_started",
            "started_at": None,
            "completed_at": None,
        }

    return {
        "course_id": progress.course_id,
        "current_node_id": progress.current_node_id,
        "completed_nodes_count": progress.completed_nodes_count,
        "total_nodes_count": progress.total_nodes_count,
        "status": progress.status,
        "started_at": progress.started_at.isoformat() if progress.started_at else None,
        "completed_at": progress.completed_at.isoformat() if progress.completed_at else None,
    }


# ---- 内部函数 ----


def _get_path_nodes(db: Session, path_id: int) -> list[LearningPathNode]:
    return list(
        db.execute(
            select(LearningPathNode)
            .where(LearningPathNode.path_id == path_id)
            .order_by(LearningPathNode.order_index)
        ).scalars().all()
    )


def _build_path_response(db: Session, path: LearningPath, nodes: list[LearningPathNode], summary: str) -> dict:
    """将路径和节点列表转为 API 响应格式，补充 Neo4j 知识点名称和类别。"""
    node_list = []
    for n in nodes:
        name = n.knowledge_node_id
        category = ""
        description = ""
        branch_id = None
        # 从 Neo4j 获取节点详情
        try:
            with get_graph_session() as session:
                detail = query_node_detail(session, n.knowledge_node_id)
                if detail:
                    name = detail.get("name", n.knowledge_node_id)
                    category = detail.get("category", "")
                    description = detail.get("description", "")
        except Exception:
            pass

        # 检查是否有活跃的补强分支
        if n.status == "branching":
            branch = db.execute(
                select(LearningPathBranch).where(
                    LearningPathBranch.node_id == n.id,
                    LearningPathBranch.status == "pending",
                )
            ).scalar_one_or_none()
            if branch:
                branch_id = branch.id

        node_list.append({
            "id": n.id,
            "knowledge_node_id": n.knowledge_node_id,
            "knowledge_node_name": name,
            "category": category,
            "description": description,
            "order_index": n.order_index,
            "status": n.status,
            "suggested_duration_minutes": n.suggested_duration_minutes,
            "unlocked_at": n.unlocked_at.isoformat() if n.unlocked_at else None,
            "completed_at": n.completed_at.isoformat() if n.completed_at else None,
            "branch_id": branch_id,
        })

    return {
        "id": path.id,
        "user_id": path.user_id,
        "course_id": path.course_id,
        "status": path.status,
        "nodes": node_list,
        "summary": summary,
        "created_at": path.created_at.isoformat() if path.created_at else None,
    }
