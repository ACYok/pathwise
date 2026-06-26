"""学习路径规划服务 — 基于学生画像和知识图谱生成个性化学习路径（支持动态调整）。"""

import asyncio
import json
import logging
import re
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.path_planner import AgentInput, PathPlannerAgent
from app.agents.path_adjuster import PathAdjusterAgent
from app.models.learning_path import LearningPath, LearningPathNode, LearningPathBranch, StudentCourseProgress, PathAdjustmentLog
from app.models.student_profile import StudentProfile
from app.models.study_session import LearningGoal
from app.services.knowledge_graph import get_graph_data
from app.services.path_personalization import build_personalized_node_plan
from app.core.graph import query_node_detail, get_session as get_graph_session

logger = logging.getLogger(__name__)

# 初始规划生成的确定节点数
INITIAL_CONFIRMED_NODES = 4

def _graph_node_map(graph_data: dict) -> dict[str, dict]:
    return {
        node.get("id", ""): node
        for node in graph_data.get("nodes", [])
        if node.get("id")
    }


def _filter_planned_nodes_to_graph(nodes_data: list[dict], graph_data: dict) -> list[dict]:
    """Keep only path nodes that still exist in the current course graph."""
    graph_node_map = _graph_node_map(graph_data)
    if not graph_node_map:
        return []

    filtered: list[dict] = []
    seen: set[str] = set()
    for node in nodes_data:
        node_id = node.get("knowledge_node_id", "")
        if not node_id or node_id not in graph_node_map or node_id in seen:
            logger.warning("Drop planned node not found in current graph: %s", node_id)
            continue
        graph_node = graph_node_map[node_id]
        item = dict(node)
        item["order_index"] = len(filtered)
        item.setdefault("name", graph_node.get("name", node_id))
        item.setdefault("category", graph_node.get("category", ""))
        filtered.append(item)
        seen.add(node_id)
    return filtered




def _parse_json_object(value: str | None) -> dict:
    if not value:
        return {}
    try:
        data = json.loads(value)
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def _ordered_unique(items: list[str]) -> list[str]:
    result: list[str] = []
    for item in items:
        if item and item not in result:
            result.append(item)
    return result


def _node_text(node: dict) -> str:
    return " ".join(str(node.get(key) or "") for key in ("id", "name", "category", "description", "chapter_name")).lower()


def _goal_match_score(node: dict, goal_text: str) -> float:
    goal = (goal_text or "").strip().lower()
    if not goal:
        return 0.0
    node_text = _node_text(node)
    name = str(node.get("name") or "").strip().lower()
    node_id = str(node.get("id") or "").strip().lower()
    if name and name in goal:
        return 1.0
    if node_id and node_id.replace("-", " ") in goal:
        return 0.95

    tokens = [token for token in re.split(r"[^\w]+", goal) if len(token) >= 3]
    token_score = 0.0
    if tokens:
        hits = sum(1 for token in tokens if token in node_text)
        token_score = hits / max(1, min(3, len(tokens)))

    goal_chars = {ch for ch in goal if "\u4e00" <= ch <= "\u9fff"}
    char_score = 0.0
    if goal_chars:
        node_chars = {ch for ch in node_text if "\u4e00" <= ch <= "\u9fff"}
        char_score = len(goal_chars & node_chars) / max(1, min(8, len(goal_chars)))

    return max(token_score, min(1.0, char_score))


def build_goal_contract(graph_data: dict, goal_text: str, goal_id: int | None = None) -> dict:
    graph_nodes = graph_data.get("nodes", [])
    graph_node_ids = [node.get("id", "") for node in graph_nodes if node.get("id")]
    if not graph_node_ids:
        return {
            "goal_id": goal_id,
            "goal_text": goal_text or "",
            "target_node_ids": [],
            "required_node_ids": [],
            "optional_node_ids": [],
            "evidence": "No graph nodes available.",
            "completion_threshold": 0.8,
        }

    scored = [(node.get("id", ""), _goal_match_score(node, goal_text)) for node in graph_nodes if node.get("id")]
    target_node_ids = [node_id for node_id, score in scored if score >= 0.45]
    if not target_node_ids and goal_text:
        best_node_id, best_score = max(scored, key=lambda item: item[1])
        if best_score > 0:
            target_node_ids = [best_node_id]
    if not target_node_ids:
        target_node_ids = graph_node_ids[:]

    prerequisites: dict[str, set[str]] = {node_id: set() for node_id in graph_node_ids}
    for edge in graph_data.get("edges", []):
        if edge.get("relation") != "prerequisite_of":
            continue
        source = edge.get("source")
        target = edge.get("target")
        if source in prerequisites and target in prerequisites:
            prerequisites[target].add(source)

    required: set[str] = set()

    def collect(node_id: str) -> None:
        if node_id in required:
            return
        for prereq_id in prerequisites.get(node_id, set()):
            collect(prereq_id)
        required.add(node_id)

    for node_id in target_node_ids:
        collect(node_id)

    required_node_ids = [node_id for node_id in graph_node_ids if node_id in required]
    optional_node_ids = [node_id for node_id in graph_node_ids if node_id not in required]
    return {
        "goal_id": goal_id,
        "goal_text": goal_text or "",
        "target_node_ids": _ordered_unique(target_node_ids),
        "required_node_ids": required_node_ids,
        "optional_node_ids": optional_node_ids,
        "evidence": "Matched goal text to graph nodes and prerequisite chains.",
        "completion_threshold": 0.8,
    }


def apply_goal_contract_to_plan(planned_nodes: list[dict], contract: dict) -> dict:
    required_ids = set(contract.get("required_node_ids") or [])
    if not required_ids:
        return {"required_nodes": planned_nodes, "optional_nodes": []}

    planned_by_id = {node.get("knowledge_node_id", ""): node for node in planned_nodes}
    required_nodes = [dict(planned_by_id[node_id]) for node_id in contract.get("required_node_ids", []) if node_id in planned_by_id]
    missing_required = [
        {"knowledge_node_id": node_id, "order_index": len(required_nodes), "reason": "Required by learning goal."}
        for node_id in contract.get("required_node_ids", [])
        if node_id not in planned_by_id
    ]
    required_nodes.extend(missing_required)
    optional_nodes = [dict(node) for node in planned_nodes if node.get("knowledge_node_id", "") not in required_ids]

    for index, node in enumerate(required_nodes):
        node["order_index"] = index
    for index, node in enumerate(optional_nodes):
        node["order_index"] = index
    return {"required_nodes": required_nodes, "optional_nodes": optional_nodes}


def _goal_contract(path: LearningPath) -> dict:
    return _parse_json_object(path.goal_contract_json)


def _required_node_ids_for_path(path: LearningPath, nodes: list[LearningPathNode]) -> set[str]:
    contract = _goal_contract(path)
    required = set(contract.get("required_node_ids") or [])
    if required:
        return required
    return {node.knowledge_node_id for node in nodes}


def _goal_coverage_for_nodes(path: LearningPath, nodes: list[LearningPathNode]) -> dict:
    contract = _goal_contract(path)
    required_ids = set(contract.get("required_node_ids") or [node.knowledge_node_id for node in nodes])
    target_ids = set(contract.get("target_node_ids") or required_ids)
    completed_ids = {node.knowledge_node_id for node in nodes if node.status in ("passed", "completed", "branch_passed")}
    required_completed = len(required_ids & completed_ids)
    required_total = len(required_ids)
    target_completed = len(target_ids & completed_ids)
    target_total = len(target_ids)
    coverage_percent = round((required_completed / required_total) * 100) if required_total else 0
    goal_achieved = bool(required_total and required_completed == required_total and target_completed == target_total)
    return {
        "required_completed_count": required_completed,
        "required_total_count": required_total,
        "target_completed_count": target_completed,
        "target_total_count": target_total,
        "coverage_percent": coverage_percent,
        "goal_achieved": goal_achieved,
    }


def _refresh_goal_coverage(db: Session, path: LearningPath, nodes: list[LearningPathNode] | None = None) -> dict:
    nodes = nodes or _get_path_nodes(db, path.id)
    coverage = _goal_coverage_for_nodes(path, nodes)
    path.goal_coverage_json = json.dumps(coverage, ensure_ascii=False)
    return coverage


def _path_has_goal_contract(path: LearningPath) -> bool:
    contract = _goal_contract(path)
    return bool(contract.get("required_node_ids"))
def _remove_stale_locked_nodes(db: Session, path: LearningPath, graph_data: dict) -> int:
    """Delete locked path nodes that no longer exist in the current course graph."""
    graph_node_map = _graph_node_map(graph_data)
    if not graph_node_map:
        return 0

    removed = 0
    for node in _get_path_nodes(db, path.id):
        if node.status == "locked" and node.knowledge_node_id not in graph_node_map:
            logger.warning("Remove stale locked path node not found in current graph: %s", node.knowledge_node_id)
            db.delete(node)
            removed += 1

    candidate_nodes = _parse_candidate_nodes(path.candidate_nodes_json)
    if candidate_nodes:
        filtered_candidates = _filter_planned_nodes_to_graph(candidate_nodes, graph_data)
        path.candidate_nodes_json = json.dumps(filtered_candidates, ensure_ascii=False) if filtered_candidates else None

    if removed:
        db.flush()
    return removed

def plan_path(db: Session, user_id: int, course_id: int, goal_id: int | None = None) -> dict:
    """生成个性化学习路径（分段规划模式）。

    1. 查询学生画像
    2. 查询 Neo4j 知识图谱
    3. 调用 PathPlannerAgent 生成完整排序
    4. 前 INITIAL_CONFIRMED_NODES 个节点创建为确定节点
    5. 其余节点存入 candidate_nodes_json
    6. 更新学习进度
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
    explicit_goal = None
    if goal_id is not None:
        explicit_goal = db.execute(
            select(LearningGoal).where(
                LearningGoal.id == goal_id,
                LearningGoal.user_id == user_id,
                LearningGoal.course_id == course_id,
            )
        ).scalar_one_or_none()
        if explicit_goal is None:
            return {"error": "学习目标不存在或不属于当前课程", "status": "goal_not_found"}

    goal_text = ""
    if explicit_goal is not None:
        goal_text = " ".join(part for part in [explicit_goal.title, explicit_goal.note or ""] if part).strip()
    elif profile.learning_goal:
        goal_text = profile.learning_goal
    profile_data["learning_goal"] = goal_text or profile.learning_goal
    from app.services.mastery import get_course_mastery

    mastery_data = get_course_mastery(db, user_id, course_id)

    # 5. 调用 Agent
    agent = PathPlannerAgent()
    agent_input = AgentInput(
        task_data={
            "profile": profile_data,
            "graph_data": graph_data,
            "course_name": course_name,
            "course_id": course_id,
            "mastery": mastery_data,
        },
        context={"user_id": user_id, "course_id": course_id},
    )
    result = asyncio.run(agent.run(agent_input))

    if result.status.value == "error":
        return {"error": result.error or "路径规划失败", "status": "agent_error"}

    nodes_data = result.data.get("nodes", []) if result.data else []
    nodes_data = build_personalized_node_plan(nodes_data, graph_data, profile_data, mastery_data) if nodes_data else nodes_data
    nodes_data = _filter_planned_nodes_to_graph(nodes_data, graph_data) if nodes_data else nodes_data
    goal_contract = build_goal_contract(
        graph_data,
        goal_text,
        explicit_goal.id if explicit_goal is not None else None,
    ) if goal_text else None
    optional_nodes: list[dict] = []
    if goal_contract:
        contracted = apply_goal_contract_to_plan(nodes_data, goal_contract)
        nodes_data = _filter_planned_nodes_to_graph(contracted["required_nodes"], graph_data)
        optional_nodes = _filter_planned_nodes_to_graph(contracted["optional_nodes"], graph_data)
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

    # 7. Store goal-required nodes as the active path; unrelated nodes stay optional.
    if goal_contract:
        confirmed = nodes_data
        candidate = optional_nodes
    else:
        confirmed = nodes_data[:INITIAL_CONFIRMED_NODES]
        candidate = nodes_data[INITIAL_CONFIRMED_NODES:]

    # 为候选节点补充 name/category（从图谱中提取）
    graph_node_map = _graph_node_map(graph_data)
    for cn in candidate:
        gnode = graph_node_map.get(cn.get("knowledge_node_id", ""), {})
        cn["name"] = gnode.get("name", cn.get("knowledge_node_id", ""))
        cn["category"] = gnode.get("category", "")

    path = LearningPath(
        user_id=user_id,
        course_id=course_id,
        knowledge_base_id=kb.id,
        status="active",
        candidate_nodes_json=json.dumps(candidate, ensure_ascii=False),
        goal_id=explicit_goal.id if explicit_goal is not None else None,
        goal_contract_json=json.dumps(goal_contract, ensure_ascii=False) if goal_contract else None,
        path_version=1,
    )
    db.add(path)
    db.flush()

    saved_nodes = []
    for i, nd in enumerate(confirmed):
        order_idx = nd.get("order_index", i)
        node = LearningPathNode(
            path_id=path.id,
            knowledge_node_id=nd.get("knowledge_node_id", ""),
            order_index=order_idx,
            status="active" if i == 0 else "locked",
            suggested_duration_minutes=nd.get("suggested_duration_minutes", 30),
            node_source="initial",
            depth=nd.get("depth", "standard"),
            personalization_strategy=nd.get("personalization_strategy", "standard"),
            resource_plan_json=json.dumps(nd.get("resource_plan", []), ensure_ascii=False),
            task_profile_json=json.dumps(nd.get("task_profile", {}), ensure_ascii=False),
            personalization_reason=nd.get("personalization_reason"),
            success_criteria=nd.get("success_criteria"),
            remediation_strategy=nd.get("remediation_strategy"),
            priority_score=nd.get("priority_score", 50),
        )
        db.add(node)
        db.flush()
        saved_nodes.append(node)

    _refresh_goal_coverage(db, path, saved_nodes)
    db.commit()

    # 8. 更新课程进度
    _update_progress(db, user_id, course_id, saved_nodes, path)

    return _build_path_response(db, path, saved_nodes, result.data.get("summary", ""))


def adjust_path_after_evaluation(
    db: Session,
    user_id: int,
    path_id: int,
    node_id: int,
    eval_result: dict,
) -> dict | None:
    """评估通过后自动调整后续学习路径。

    调用 PathAdjusterAgent，将调整应用到数据库，记录调整日志。
    返回调整摘要或 None（无法调整时）。
    """
    path = db.get(LearningPath, path_id)
    if not path or path.user_id != user_id:
        return None

    course_id = path.course_id

    # 1. 获取知识图谱
    graph_data = get_graph_data(course_id)
    if not graph_data or not graph_data.get("nodes"):
        logger.warning("No graph data, skip path adjustment")
        return None

    # 2. 构建图谱节点映射
    graph_node_map = _graph_node_map(graph_data)

    # 3. 获取当前路径所有节点
    all_nodes = _get_path_nodes(db, path_id)

    # 4. 分离已完成/已规划节点
    completed_nodes = []
    planned_nodes = []
    for n in all_nodes:
        node_info = _node_to_dict(n, graph_node_map)
        if n.status in ("passed", "completed", "branch_passed"):
            completed_nodes.append(node_info)
        else:
            planned_nodes.append(node_info)

    # 5. 候选池节点
    candidate_nodes = _parse_candidate_nodes(path.candidate_nodes_json)

    # 6. 历史评估摘要
    history_summary = _build_history_summary(db, user_id, course_id)

    # 7. 学生画像
    profile = db.execute(
        select(StudentProfile).where(StudentProfile.user_id == user_id)
    ).scalar_one_or_none()
    profile_data = {}
    if profile:
        profile_data = {
            "major": profile.major,
            "grade": profile.grade,
            "knowledge_base": profile.knowledge_base,
            "learning_goal": profile.learning_goal,
            "learning_pace": profile.learning_pace,
            "weak_points": profile.weak_points,
            "cognitive_style": profile.cognitive_style,
        }

    # 8. 调用 PathAdjusterAgent
    rl_adjustment = _try_rl_adjustment(
        db=db,
        user_id=user_id,
        course_id=course_id,
        graph_data=graph_data,
        graph_node_map=graph_node_map,
        completed_nodes=completed_nodes,
        planned_nodes=planned_nodes,
        candidate_nodes=candidate_nodes,
        profile_data=profile_data,
    )
    if rl_adjustment:
        new_version = path.path_version + 1
        apply_path_adjustments(db, path, rl_adjustment["adjustments"], rl_adjustment["remaining_nodes"], new_version)
        log_entry = PathAdjustmentLog(
            path_id=path_id,
            trigger_node_id=node_id,
            trigger_event="rl_node_passed",
            adjustments_json=json.dumps(rl_adjustment["adjustments"], ensure_ascii=False),
            summary=rl_adjustment["summary"],
            path_version=new_version,
        )
        db.add(log_entry)
        db.commit()
        return {
            "adjusted": True,
            "path_version": new_version,
            "adjustments": rl_adjustment["adjustments"],
            "summary": rl_adjustment["summary"],
            "next_node_suggestion": rl_adjustment["next_node_suggestion"],
        }

    agent = PathAdjusterAgent()
    node_name = eval_result.get("node_name", "")
    agent_input = AgentInput(
        task_data={
            "graph_data": graph_data,
            "completed_nodes": completed_nodes,
            "planned_nodes": planned_nodes,
            "candidate_nodes": candidate_nodes,
            "latest_eval": {
                "node_name": node_name,
                "score": eval_result.get("score", 0),
                "dimension_scores": eval_result.get("dimension_scores", {}),
                "weak_points": eval_result.get("weak_points", []),
                "recommendation": eval_result.get("recommendation", ""),
            },
            "history_summary": history_summary,
            "profile": profile_data,
        },
    )
    adjust_result = asyncio.run(agent.run(agent_input))

    if adjust_result.status.value == "error" or not adjust_result.data:
        logger.warning(f"PathAdjuster failed: {adjust_result.error}")
        return None

    adjust_data = adjust_result.data
    adjustments = adjust_data.get("adjustments", [])
    remaining_nodes = adjust_data.get("remaining_nodes", [])
    summary = adjust_data.get("summary", "")
    next_suggestion = adjust_data.get("next_node_suggestion", "")
    if remaining_nodes:
        from app.services.mastery import get_course_mastery

        remaining_nodes = build_personalized_node_plan(
            remaining_nodes,
            graph_data,
            profile_data,
            get_course_mastery(db, user_id, course_id),
        )
        next_suggestion = remaining_nodes[0].get("name", next_suggestion)

    if not adjustments and not remaining_nodes:
        return None

    # 9. 应用调整到数据库
    new_version = path.path_version + 1
    apply_path_adjustments(db, path, adjustments, remaining_nodes, new_version)

    # 10. 记录调整日志
    log_entry = PathAdjustmentLog(
        path_id=path_id,
        trigger_node_id=node_id,
        trigger_event="node_passed",
        adjustments_json=json.dumps(adjustments, ensure_ascii=False),
        summary=summary,
        path_version=new_version,
    )
    db.add(log_entry)
    db.commit()

    return {
        "adjusted": True,
        "path_version": new_version,
        "adjustments": adjustments,
        "summary": summary,
        "next_node_suggestion": next_suggestion,
    }


def _try_rl_adjustment(
    db: Session,
    user_id: int,
    course_id: int,
    graph_data: dict,
    graph_node_map: dict,
    completed_nodes: list[dict],
    planned_nodes: list[dict],
    candidate_nodes: list[dict],
    profile_data: dict,
) -> dict | None:
    try:
        from app.services.mastery import get_course_mastery
        from app.services.rl.policy import RLPlanner

        planner = RLPlanner(course_id)
        if not planner.available:
            return None
        mastery = get_course_mastery(db, user_id, course_id)
        sequence = planner.recommend_sequence(
            graph_data,
            mastery=mastery,
            profile=profile_data,
            top_k=len(graph_data.get("nodes", [])),
        )
    except Exception as exc:
        logger.warning("RL adjustment failed, falling back to LLM: %s", exc)
        return None

    excluded = {
        item.get("knowledge_node_id")
        for item in completed_nodes + planned_nodes
        if item.get("status") in ("passed", "completed", "branch_passed", "active", "branching")
    }
    remaining_ids = [node_id for node_id in sequence if node_id not in excluded]
    if not remaining_ids:
        return None

    remaining_nodes = []
    for index, node_id in enumerate(remaining_ids):
        graph_node = graph_node_map.get(node_id, {})
        remaining_nodes.append({
            "knowledge_node_id": node_id,
            "name": graph_node.get("name", node_id),
            "category": graph_node.get("category", ""),
            "order_index": index,
            "depth": "standard",
            "suggested_duration_minutes": 45 if graph_node.get("category") in {"algorithm", "theory"} else 30,
            "reason": "RL policy recalculated this node from mastery and prerequisite state.",
        })
    remaining_nodes = build_personalized_node_plan(remaining_nodes, graph_data, profile_data, mastery)

    return {
        "adjustments": [{
            "action": "reorder",
            "target_node_id": remaining_nodes[0]["knowledge_node_id"],
            "reason": "RL policy recalculated the remaining path.",
        }],
        "remaining_nodes": remaining_nodes,
        "summary": "RL policy recalculated the remaining learning sequence.",
        "next_node_suggestion": remaining_nodes[0]["name"],
    }


def apply_path_adjustments(
    db: Session,
    path: LearningPath,
    adjustments: list[dict],
    remaining_nodes: list[dict],
    new_version: int,
):
    """将路径调整应用到数据库。

    - remaining_nodes 定义了调整后的完整后续节点序列
    - adjustments 记录了具体的变更动作
    """
    path_id = path.id

    # 1. 获取当前节点中未完成的节点（保留已完成和当前活跃的）
    existing_nodes = _get_path_nodes(db, path_id)
    # 已完成/当前活跃的节点保留
    preserved_ids = {
        n.id for n in existing_nodes
        if n.status in ("passed", "completed", "branch_passed", "active", "branching")
    }

    # 2. 删除旧的未完成节点（状态为 locked 的）
    for n in existing_nodes:
        if n.status == "locked" and n.id not in preserved_ids:
            db.delete(n)
    db.flush()

    # 3. 获取当前最大 order_index
    max_order = 0
    for n in existing_nodes:
        if n.id in preserved_ids and n.order_index > max_order:
            max_order = n.order_index

    # 4. 收集已保留节点的 knowledge_node_id（用于去重）
    preserved_knowledge_ids = {
        n.knowledge_node_id for n in existing_nodes
        if n.id in preserved_ids
    }

    # 5. 根据 remaining_nodes 分段创建后续节点
    #    只推进前 PROMOTE_COUNT 个，其余留在候选池继续待定
    #    处理 adjustment 中的 skip 动作 + 已存在节点的去重
    PROMOTE_COUNT = 4  # 每次调整最多推进 4 个节点到确定状态

    skipped_ids = set()
    for adj in adjustments:
        if adj.get("action") == "skip":
            skipped_ids.add(adj.get("target_node_id", ""))

    # 过滤：跳过被标记 skip 的 + 已存在（去重）
    valid_remaining = [
        rn for rn in remaining_nodes
        if rn.get("knowledge_node_id", "") not in skipped_ids
        and rn.get("knowledge_node_id", "") not in preserved_knowledge_ids
    ]

    # 前 PROMOTE_COUNT 个转为确定节点
    try:
        graph_data = get_graph_data(path.course_id)
    except Exception:
        graph_data = {"nodes": [], "edges": []}
    valid_remaining = _filter_planned_nodes_to_graph(valid_remaining, graph_data) if valid_remaining else []
    optional_adjustment_nodes: list[dict] = []
    if _path_has_goal_contract(path):
        contracted = apply_goal_contract_to_plan(valid_remaining, _goal_contract(path))
        valid_remaining = contracted["required_nodes"]
        optional_adjustment_nodes = contracted["optional_nodes"]

    to_promote = valid_remaining[:PROMOTE_COUNT]
    to_keep_candidate = valid_remaining[PROMOTE_COUNT:] + optional_adjustment_nodes

    order_seq = max_order
    for rn in to_promote:
        nid = rn.get("knowledge_node_id", "")
        depth = rn.get("depth", "standard")
        order_seq += 1
        duration = rn.get("suggested_duration_minutes", 30)
        reason = rn.get("reason", "")

        # 根据 depth 调整时长
        if depth == "basic":
            duration = max(15, int(duration * 0.6))
        elif depth == "deep":
            duration = min(90, int(duration * 1.5))

        node = LearningPathNode(
            path_id=path_id,
            knowledge_node_id=nid,
            order_index=order_seq,
            status="locked",
            suggested_duration_minutes=duration,
            node_source="adjusted",
            depth=depth,
            adjustment_reason=reason if reason else None,
            personalization_strategy=rn.get("personalization_strategy", "standard"),
            resource_plan_json=json.dumps(rn.get("resource_plan", []), ensure_ascii=False),
            task_profile_json=json.dumps(rn.get("task_profile", {}), ensure_ascii=False),
            personalization_reason=rn.get("personalization_reason"),
            success_criteria=rn.get("success_criteria"),
            remediation_strategy=rn.get("remediation_strategy"),
            priority_score=rn.get("priority_score", 50),
        )
        db.add(node)

    db.flush()

    # 6. 更新路径版本和候选池
    #    未推进的节点留在候选池中（保持分段规划模式）
    path.path_version = new_version

    # 保存剩余节点为候选池（补充 Neo4j 中的 name/category）
    graph_node_map = _graph_node_map(graph_data)
    enriched_candidates = []
    for cn in to_keep_candidate:
        nid = cn.get("knowledge_node_id", "")
        gnode = graph_node_map.get(nid, {})
        enriched_candidates.append({
            "knowledge_node_id": nid,
            "name": gnode.get("name", cn.get("name", nid)),
            "category": gnode.get("category", cn.get("category", "")),
            "suggested_duration_minutes": cn.get("suggested_duration_minutes", 30),
            "depth": cn.get("depth", "standard"),
            "reason": cn.get("reason", ""),
            "personalization_strategy": cn.get("personalization_strategy", "standard"),
            "resource_plan": cn.get("resource_plan", []),
            "task_profile": cn.get("task_profile", {}),
            "skip_recommended": cn.get("skip_recommended", False),
            "priority_score": cn.get("priority_score", 50),
            "personalization_reason": cn.get("personalization_reason", ""),
            "success_criteria": cn.get("success_criteria", ""),
            "remediation_strategy": cn.get("remediation_strategy", ""),
        })

    path.candidate_nodes_json = json.dumps(enriched_candidates, ensure_ascii=False) if enriched_candidates else None
    db.flush()

    # 7. 更新进度统计
    progress = db.execute(
        select(StudentCourseProgress).where(
            StudentCourseProgress.user_id == path.user_id,
            StudentCourseProgress.course_id == path.course_id,
        )
    ).scalar_one_or_none()
    if progress:
        all_current = _get_path_nodes(db, path_id)
        progress.total_nodes_count = len(all_current)


def promote_candidate_to_node(db: Session, path_id: int, count: int = 3) -> list[LearningPathNode]:
    """从候选池中提升节点到确定状态（当确定节点不足时自动调用）。"""
    path = db.get(LearningPath, path_id)
    if not path:
        return []

    candidate_nodes = _parse_candidate_nodes(path.candidate_nodes_json)
    if not candidate_nodes:
        return []

    # 取前 count 个候选节点
    try:
        graph_data = get_graph_data(path.course_id)
    except Exception:
        graph_data = {"nodes": [], "edges": []}
    candidate_nodes = _filter_planned_nodes_to_graph(candidate_nodes, graph_data)
    if not candidate_nodes:
        path.candidate_nodes_json = None
        db.commit()
        return []

    to_promote = candidate_nodes[:count]
    remaining = candidate_nodes[count:]

    # 更新候选池
    path.candidate_nodes_json = json.dumps(remaining, ensure_ascii=False) if remaining else None

    # 获取当前最大 order_index
    existing_nodes = _get_path_nodes(db, path_id)
    max_order = max((n.order_index for n in existing_nodes), default=-1)

    promoted = []
    for i, cn in enumerate(to_promote):
        node = LearningPathNode(
            path_id=path_id,
            knowledge_node_id=cn.get("knowledge_node_id", ""),
            order_index=max_order + 1 + i,
            status="locked",
            suggested_duration_minutes=cn.get("suggested_duration_minutes", 30),
            node_source="adjusted",
            depth=cn.get("depth", "standard"),
            personalization_strategy=cn.get("personalization_strategy", "standard"),
            resource_plan_json=json.dumps(cn.get("resource_plan", []), ensure_ascii=False),
            task_profile_json=json.dumps(cn.get("task_profile", {}), ensure_ascii=False),
            personalization_reason=cn.get("personalization_reason"),
            success_criteria=cn.get("success_criteria"),
            remediation_strategy=cn.get("remediation_strategy"),
            priority_score=cn.get("priority_score", 50),
        )
        db.add(node)
        db.flush()
        promoted.append(node)

    db.commit()
    return promoted


def adjust_path(db: Session, user_id: int, path_id: int) -> dict:
    """手动触发路径调整（从评估接口调用或前端手动触发）。

    使用最近完成的节点评估数据作为触发条件。
    """
    path = db.get(LearningPath, path_id)
    if not path or path.user_id != user_id:
        return {"error": "路径不存在或无权限", "status": "not_found"}

    # 获取最近完成的节点
    recent_node = db.execute(
        select(LearningPathNode).where(
            LearningPathNode.path_id == path_id,
            LearningPathNode.status.in_(["passed", "completed"]),
        ).order_by(LearningPathNode.completed_at.desc()).limit(1)
    ).scalar_one_or_none()

    if not recent_node:
        return {"error": "没有已完成的节点，无法调整路径", "status": "no_completed_node"}

    # 获取节点名称
    node_name = _get_node_name(recent_node.knowledge_node_id)

    # 构建模拟的评估结果
    eval_result = {
        "node_name": node_name,
        "score": 80,
        "dimension_scores": {},
        "weak_points": [],
        "recommendation": "",
    }

    # 尝试从最近的反馈事件获取实际评估数据
    from app.models.assessment import FeedbackEvent
    event = db.execute(
        select(FeedbackEvent).where(
            FeedbackEvent.user_id == user_id,
            FeedbackEvent.node_id == recent_node.id,
        ).order_by(FeedbackEvent.created_at.desc()).limit(1)
    ).scalar_one_or_none()

    if event and event.source_data_json:
        try:
            source = json.loads(event.source_data_json)
            eval_result["score"] = source.get("score", 80)
            eval_result["weak_points"] = source.get("weak_points", [])
        except json.JSONDecodeError:
            pass

    result = adjust_path_after_evaluation(db, user_id, path_id, recent_node.id, eval_result)
    if not result:
        return {"adjusted": False, "reason": "无需调整或调整失败"}

    updated_path = _build_path_response(db, path, _get_path_nodes(db, path_id), "")
    return {"adjusted": True, "adjustment": result, "path": updated_path}


def get_path_adjustments(db: Session, path_id: int) -> list[dict]:
    """获取路径调整历史。"""
    logs = db.execute(
        select(PathAdjustmentLog).where(
            PathAdjustmentLog.path_id == path_id,
        ).order_by(PathAdjustmentLog.created_at.desc())
    ).scalars().all()

    result = []
    for log in logs:
        adjustments = []
        if log.adjustments_json:
            try:
                adjustments = json.loads(log.adjustments_json)
            except json.JSONDecodeError:
                pass

        result.append({
            "id": log.id,
            "trigger_event": log.trigger_event,
            "adjustments": adjustments,
            "summary": log.summary,
            "path_version": log.path_version,
            "created_at": log.created_at.isoformat() if log.created_at else None,
        })

    return result


def get_owned_path_adjustments(db: Session, user_id: int, path_id: int) -> list[dict]:
    path = db.execute(
        select(LearningPath).where(
            LearningPath.id == path_id,
            LearningPath.user_id == user_id,
        )
    ).scalar_one_or_none()
    if not path:
        return []
    return get_path_adjustments(db, path_id)


def get_path_detail(db: Session, path_id: int) -> dict | None:
    """查询路径详情。"""
    path = db.get(LearningPath, path_id)
    if not path:
        return None

    nodes = _get_path_nodes(db, path_id)
    return _build_path_response(db, path, nodes, "")


def get_owned_path_detail(db: Session, user_id: int, path_id: int) -> dict | None:
    path = db.execute(
        select(LearningPath).where(
            LearningPath.id == path_id,
            LearningPath.user_id == user_id,
        )
    ).scalar_one_or_none()
    if not path:
        return None

    nodes = _get_path_nodes(db, path_id)
    return _build_path_response(db, path, nodes, "")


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

    try:
        graph_data = get_graph_data(course_id)
        if _remove_stale_locked_nodes(db, path, graph_data):
            db.commit()
    except Exception as exc:
        logger.warning("Skip stale path cleanup because graph query failed: %s", exc)

    nodes = _get_path_nodes(db, path_id=path.id)
    response = _build_path_response(db, path, nodes, "")

    # 检查是否需要自动提升候选节点
    locked_count = sum(1 for n in nodes if n.status == "locked")
    if locked_count <= 1 and path.candidate_nodes_json and not _path_has_goal_contract(path):
        promote_candidate_to_node(db, path.id, count=3)
        nodes = _get_path_nodes(db, path_id=path.id)
        response = _build_path_response(db, path, nodes, "")

    return response


def evaluate_node(db: Session, user_id: int, node_id: int, result: str) -> dict:
    """评价学习节点（向后兼容的简易接口）。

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
    result = "need_reinforce": 分支不通过，节点保持 branching，分支保持 pending。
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

    if branch.status != "pending":
        return {"error": f"分支状态为 {branch.status}，无法继续评估", "status": "invalid_status"}

    _mark_node_branching_for_pending_branch(node)
    db.flush()

    if result not in ("passed", "need_reinforce"):
        return {"error": f"无效的评价结果: {result}", "status": "invalid_result"}

    if result == "passed":
        branch.status = "completed"
        db.flush()
        return _pass_node(db, user_id, node, path)
    else:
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


def _mark_node_branching_for_pending_branch(node: LearningPathNode) -> bool:
    """将存在待完成补强分支的原节点恢复到补强中状态。"""
    if node.status == "branching":
        return False
    node.status = "branching"
    node.completed_at = None
    return True


def _pass_node(db: Session, user_id: int, node: LearningPathNode, path) -> dict:
    """节点通过：标记 passed，解锁下一个，更新进度。"""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    node.status = "passed"
    node.completed_at = now
    db.flush()

    try:
        graph_data = get_graph_data(path.course_id)
        _remove_stale_locked_nodes(db, path, graph_data)
    except Exception as exc:
        logger.warning("Skip stale path cleanup before unlock because graph query failed: %s", exc)

    current_nodes = _get_path_nodes(db, path.id)
    coverage = _refresh_goal_coverage(db, path, current_nodes)
    if _path_has_goal_contract(path) and coverage.get("goal_achieved"):
        path.status = "completed"
        db.flush()
        _update_progress_counts(db, user_id, path)
        db.commit()
        return _build_path_response(db, path, _get_path_nodes(db, path.id), "")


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
        # 检查候选池是否有节点可以自动提升
        if path.candidate_nodes_json and not _path_has_goal_contract(path):
            promoted = promote_candidate_to_node(db, path.id, count=3)
            if promoted:
                promoted[0].status = "active"
                promoted[0].unlocked_at = now
                next_node = promoted[0]

        if not next_node:
            path.status = "completed"

    db.flush()

    # 更新进度
    _update_progress_counts(db, user_id, path)

    db.commit()
    return _build_path_response(db, path, _get_path_nodes(db, path.id), "")


def _reinforce_node(db: Session, node: LearningPathNode, path, reason: str = "") -> dict:
    """节点不牢固，创建补强分支。"""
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


def _get_path_nodes(db: Session, path_id: int) -> list[LearningPathNode]:
    return list(
        db.execute(
            select(LearningPathNode)
            .where(LearningPathNode.path_id == path_id)
            .order_by(LearningPathNode.order_index)
        ).scalars().all()
    )


def _get_node_name(knowledge_node_id: str) -> str:
    try:
        with get_graph_session() as session:
            detail = query_node_detail(session, knowledge_node_id)
            if detail:
                return detail.get("name", knowledge_node_id)
    except Exception:
        pass
    return knowledge_node_id


def _parse_candidate_nodes(candidate_json: str | None) -> list[dict]:
    if not candidate_json:
        return []
    try:
        return json.loads(candidate_json)
    except json.JSONDecodeError:
        return []


def _parse_resource_plan(resource_plan_json: str | None) -> list[str]:
    if not resource_plan_json:
        return []
    try:
        data = json.loads(resource_plan_json)
    except json.JSONDecodeError:
        return []
    if not isinstance(data, list):
        return []
    return [str(item) for item in data if item]


def _parse_task_profile(task_profile_json: str | None) -> dict:
    if not task_profile_json:
        return {}
    try:
        data = json.loads(task_profile_json)
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def _node_to_dict(n: LearningPathNode, graph_node_map: dict) -> dict:
    """将 LearningPathNode 转为 API 用的字典格式。"""
    gnode = graph_node_map.get(n.knowledge_node_id, {})
    return {
        "id": n.id,
        "knowledge_node_id": n.knowledge_node_id,
        "name": gnode.get("name", n.knowledge_node_id),
        "category": gnode.get("category", ""),
        "order_index": n.order_index,
        "status": n.status,
        "depth": n.depth or "standard",
        "node_source": n.node_source or "initial",
        "suggested_duration_minutes": n.suggested_duration_minutes,
        "personalization_strategy": n.personalization_strategy or "standard",
        "resource_plan": _parse_resource_plan(n.resource_plan_json),
        "task_profile": _parse_task_profile(n.task_profile_json),
        "skip_recommended": (n.personalization_strategy == "quick_review"),
        "priority_score": n.priority_score or 50,
        "personalization_reason": n.personalization_reason or "",
        "success_criteria": n.success_criteria or "",
        "remediation_strategy": n.remediation_strategy or "",
    }


def _build_path_response(db: Session, path: LearningPath, nodes: list[LearningPathNode], summary: str) -> dict:
    """将路径和节点列表转为 API 响应格式，补充 Neo4j 知识点名称和类别，并分组为章节。"""
    node_list = []
    for n in nodes:
        name = n.knowledge_node_id
        category = ""
        description = ""
        chapter_name = ""
        branch_id = None
        try:
            with get_graph_session() as session:
                detail = query_node_detail(session, n.knowledge_node_id)
                if detail:
                    name = detail.get("name", n.knowledge_node_id)
                    category = detail.get("category", "")
                    description = detail.get("description", "")
                    chapter_name = detail.get("chapter_name", "")
        except Exception:
            pass

        # 检查是否有活跃的补强分支
        branch = db.execute(
            select(LearningPathBranch)
            .where(
                LearningPathBranch.node_id == n.id,
                LearningPathBranch.status == "pending",
            )
            .order_by(LearningPathBranch.id.desc())
            .limit(1)
        ).scalar_one_or_none()
        if branch:
            branch_id = branch.id
        response_status = "branching" if branch else n.status

        node_list.append({
            "id": n.id,
            "knowledge_node_id": n.knowledge_node_id,
            "knowledge_node_name": name,
            "category": category,
            "description": description,
            "chapter_name": chapter_name,
            "order_index": n.order_index,
            "status": response_status,
            "suggested_duration_minutes": n.suggested_duration_minutes,
            "node_source": n.node_source or "initial",
            "depth": n.depth or "standard",
            "adjustment_reason": n.adjustment_reason,
            "personalization_strategy": n.personalization_strategy or "standard",
            "resource_plan": _parse_resource_plan(n.resource_plan_json),
            "task_profile": _parse_task_profile(n.task_profile_json),
            "skip_recommended": (n.personalization_strategy == "quick_review"),
            "priority_score": n.priority_score or 50,
            "personalization_reason": n.personalization_reason or "",
            "success_criteria": n.success_criteria or "",
            "remediation_strategy": n.remediation_strategy or "",
            "unlocked_at": n.unlocked_at.isoformat() if n.unlocked_at else None,
            "completed_at": n.completed_at.isoformat() if n.completed_at else None,
            "branch_id": branch_id,
        })

    # 解析候选节点
    candidate_nodes = _parse_candidate_nodes(path.candidate_nodes_json)

    # 按章节分组
    chapters = _group_nodes_by_chapter(node_list)
    goal_contract = _goal_contract(path) or None
    goal_coverage = _refresh_goal_coverage(db, path, nodes)

    return {
        "id": path.id,
        "user_id": path.user_id,
        "course_id": path.course_id,
        "status": path.status,
        "nodes": node_list,
        "chapters": chapters,
        "candidate_nodes": candidate_nodes,
        "path_version": path.path_version or 1,
        "goal_id": path.goal_id,
        "goal_contract": goal_contract,
        "goal_coverage": goal_coverage,
        "summary": summary,
        "created_at": path.created_at.isoformat() if path.created_at else None,
    }


def _group_nodes_by_chapter(node_list: list[dict]) -> list[dict]:
    """将节点列表按章节分组，保持原始顺序。"""
    chapters_order: list[str] = []
    chapter_nodes: dict[str, list[dict]] = {}

    for node in node_list:
        ch = node.get("chapter_name") or "未分类"
        if ch not in chapter_nodes:
            chapter_nodes[ch] = []
            chapters_order.append(ch)
        chapter_nodes[ch].append(node)

    result = []
    for i, ch_name in enumerate(chapters_order):
        ch_nodes = chapter_nodes[ch_name]
        completed = sum(
            1 for n in ch_nodes
            if n["status"] in ("passed", "completed")
        )
        result.append({
            "chapter_name": ch_name,
            "chapter_order": i,
            "nodes": ch_nodes,
            "completed_count": completed,
            "total_count": len(ch_nodes),
        })

    return result


def _build_history_summary(db: Session, user_id: int, course_id: int) -> str:
    """构建历史评估摘要文本。"""
    from app.models.assessment import FeedbackEvent

    events = db.execute(
        select(FeedbackEvent).where(
            FeedbackEvent.user_id == user_id,
            FeedbackEvent.course_id == course_id,
            FeedbackEvent.event_type.in_(["node_passed", "node_reinforced", "branch_passed"]),
        ).order_by(FeedbackEvent.created_at).limit(20)
    ).scalars().all()

    if not events:
        return "暂无历史评估数据"

    lines = []
    scores = []
    for evt in events:
        if evt.source_data_json:
            try:
                data = json.loads(evt.source_data_json)
                name = data.get("node_name", "未知")
                score = data.get("score", "N/A")
                lines.append(f"- [{evt.event_type}] {name}: 得分 {score}")
                if isinstance(score, (int, float)):
                    scores.append(score)
            except json.JSONDecodeError:
                pass

    trend = ""
    if len(scores) >= 2:
        if scores[-1] > scores[-2] + 10:
            trend = "趋势：上升 ↑"
        elif scores[-1] < scores[-2] - 10:
            trend = "趋势：下降 ↓"
        else:
            trend = "趋势：稳定 →"

    summary = "\n".join(lines[:15])
    if trend:
        summary += f"\n{trend}"
    return summary


def _update_progress(db: Session, user_id: int, course_id: int, saved_nodes: list, path: LearningPath):
    """创建/更新课程学习进度。"""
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


def _update_progress_counts(db: Session, user_id: int, path):
    """Update progress counts using goal-required nodes when a contract exists."""
    progress = db.execute(
        select(StudentCourseProgress).where(
            StudentCourseProgress.user_id == user_id,
            StudentCourseProgress.course_id == path.course_id,
        )
    ).scalar_one_or_none()

    if progress:
        all_nodes = _get_path_nodes(db, path.id)
        required_ids = _required_node_ids_for_path(path, all_nodes)
        counted_nodes = [node for node in all_nodes if node.knowledge_node_id in required_ids]
        completed_nodes = [node for node in counted_nodes if node.status in ("passed", "completed", "branch_passed")]
        progress.completed_nodes_count = len(completed_nodes)
        progress.total_nodes_count = len(counted_nodes)

        active = [node for node in counted_nodes if node.status == "active"]
        progress.current_node_id = active[0].id if active else None

        if _path_has_goal_contract(path):
            coverage = _refresh_goal_coverage(db, path, all_nodes)
            if coverage.get("goal_achieved"):
                path.status = "completed"

        if not active and path.status != "active":
            progress.status = "completed"
            progress.completed_at = datetime.now(timezone.utc).replace(tzinfo=None)
        else:
            progress.status = "in_progress"
            progress.completed_at = None
