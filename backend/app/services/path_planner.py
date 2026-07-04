"""Learning path planning service."""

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
from app.services.path_personalization import build_personalized_node_plan, build_profile_resource_blueprint
from app.core.graph import query_node_detail, get_session as get_graph_session

logger = logging.getLogger(__name__)

# 
INITIAL_CONFIRMED_NODES = 4

_CANDIDATE_TEXT_LIMIT = 240

GOAL_DECISION_PENDING = "pending"
GOAL_DECISION_CONTINUE_TO_FULL = "continue_to_full"
GOAL_DECISION_FINISH_AT_THRESHOLD = "finish_at_threshold"
GOAL_COMPLETION_DECISIONS = {
    GOAL_DECISION_PENDING,
    GOAL_DECISION_CONTINUE_TO_FULL,
    GOAL_DECISION_FINISH_AT_THRESHOLD,
}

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


def _trim_candidate_text(value: object, limit: int = _CANDIDATE_TEXT_LIMIT) -> str:
    text = str(value or "")
    return text if len(text) <= limit else f"{text[:limit].rstrip()}..."


def _candidate_node_snapshot(node: dict, graph_node_map: dict[str, dict]) -> dict:
    node_id = node.get("knowledge_node_id", "")
    graph_node = graph_node_map.get(node_id, {})
    return {
        "knowledge_node_id": node_id,
        "name": graph_node.get("name", node.get("name", node_id)),
        "category": graph_node.get("category", node.get("category", "")),
        "suggested_duration_minutes": node.get("suggested_duration_minutes", 30),
        "depth": node.get("depth", "standard"),
        "reason": _trim_candidate_text(node.get("reason", "")),
        "personalization_strategy": node.get("personalization_strategy", "standard"),
        "skip_recommended": node.get("skip_recommended", False),
        "priority_score": node.get("priority_score", 50),
    }


def _candidate_nodes_json(nodes: list[dict], graph_data: dict) -> str | None:
    if not nodes:
        return None
    graph_node_map = _graph_node_map(graph_data)
    snapshots = [_candidate_node_snapshot(node, graph_node_map) for node in nodes]
    return json.dumps(snapshots, ensure_ascii=False)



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
    raw_threshold = contract.get("completion_threshold")
    threshold = float(raw_threshold if raw_threshold is not None else 1)
    threshold = min(1.0, max(0.0, threshold))
    threshold_percent = round(threshold * 100)
    threshold_met = bool(required_total and coverage_percent >= threshold_percent)
    fully_completed = bool(required_total and required_completed == required_total)
    decision = getattr(path, "goal_completion_decision", None) or GOAL_DECISION_PENDING
    if decision not in GOAL_COMPLETION_DECISIONS:
        decision = GOAL_DECISION_PENDING
    goal_achieved = fully_completed or (threshold_met and decision == GOAL_DECISION_FINISH_AT_THRESHOLD)
    return {
        "required_completed_count": required_completed,
        "required_total_count": required_total,
        "target_completed_count": target_completed,
        "target_total_count": target_total,
        "coverage_percent": coverage_percent,
        "threshold_percent": threshold_percent,
        "threshold_met": threshold_met,
        "fully_completed": fully_completed,
        "remaining_required_count": max(0, required_total - required_completed),
        "completion_decision": decision,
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

def plan_path(db: Session, user_id: int, course_id: int, goal_id: int | None = None, resource_blueprint: dict | None = None) -> dict:
    """Generate a staged personalized learning path."""
    profile = db.execute(
        select(StudentProfile).where(StudentProfile.user_id == user_id)
    ).scalar_one_or_none()
    if not profile:
        return {"error": "Please complete the student profile first", "status": "no_profile"}

    if profile.status != "completed":
        return {"error": "Student profile is not completed", "status": "profile_incomplete"}

    from app.models.course_material import CourseKnowledgeBase

    kb = db.execute(
        select(CourseKnowledgeBase).where(CourseKnowledgeBase.course_id == course_id)
    ).scalar_one_or_none()
    if not kb:
        return {"error": "Course knowledge base not found", "status": "no_knowledge_base"}

    course_name = kb.name

    graph_data = get_graph_data(course_id)
    if not graph_data or not graph_data.get("nodes"):
        return {"error": "Course knowledge graph is empty", "status": "no_graph"}

    profile_data = {
        "major": profile.major,
        "grade": profile.grade,
        "knowledge_base": profile.knowledge_base,
        "learning_goal": profile.learning_goal,
        "learning_pace": profile.learning_pace,
        "cognitive_style": profile.cognitive_style,
        "weak_points": profile.weak_points,
        "resource_preference": profile.resource_preference,
        "resource_blueprint": resource_blueprint or build_profile_resource_blueprint({
            "learning_goal": profile.learning_goal,
            "learning_pace": profile.learning_pace,
            "cognitive_style": profile.cognitive_style,
            "resource_preference": profile.resource_preference,
        }),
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
            return {"error": "Learning goal not found", "status": "goal_not_found"}

    goal_text = ""
    if explicit_goal is not None:
        goal_text = " ".join(part for part in [explicit_goal.title, explicit_goal.note or ""] if part).strip()
    elif profile.learning_goal:
        goal_text = profile.learning_goal
    profile_data["learning_goal"] = goal_text or profile.learning_goal
    from app.services.mastery import get_course_mastery

    mastery_data = get_course_mastery(db, user_id, course_id)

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
        return {"error": result.error or "Path planning failed", "status": "agent_error"}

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
        return {"error": "Path planning result is empty", "status": "empty_result"}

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

    path = LearningPath(
        user_id=user_id,
        course_id=course_id,
        knowledge_base_id=kb.id,
        status="active",
        candidate_nodes_json=_candidate_nodes_json(candidate, graph_data),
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

    # 8. 
    _update_progress(db, user_id, course_id, saved_nodes, path)

    return _build_path_response(db, path, saved_nodes, result.data.get("summary", ""))


def adjust_path_after_evaluation(
    db: Session,
    user_id: int,
    path_id: int,
    node_id: int,
    eval_result: dict,
) -> dict | None:
    """?
     PathAdjusterAgent?    ?None?    """
    path = db.get(LearningPath, path_id)
    if not path or path.user_id != user_id:
        return None

    course_id = path.course_id

    # 1. 
    graph_data = get_graph_data(course_id)
    if not graph_data or not graph_data.get("nodes"):
        logger.warning("No graph data, skip path adjustment")
        return None

    # 2. 
    graph_node_map = _graph_node_map(graph_data)

    # 3. Load current path nodes.
    all_nodes = _get_path_nodes(db, path_id)

    # 4. Split completed and remaining nodes.
    completed_nodes = []
    planned_nodes = []
    for n in all_nodes:
        node_info = _node_to_dict(n, graph_node_map)
        if n.status in ("passed", "completed", "branch_passed"):
            completed_nodes.append(node_info)
        else:
            planned_nodes.append(node_info)

    # 5. 
    candidate_nodes = _parse_candidate_nodes(path.candidate_nodes_json)

    # 6. 
    history_summary = _build_history_summary(db, user_id, course_id)

    # 7. 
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

    # 8.  PathAdjusterAgent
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

    # 9. 
    new_version = path.path_version + 1
    apply_path_adjustments(db, path, adjustments, remaining_nodes, new_version)

    # 10. 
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
    """?
    - remaining_nodes ?    - adjustments 
    """
    path_id = path.id

    # 1. 
    existing_nodes = _get_path_nodes(db, path_id)
    preserved_ids = {
        n.id for n in existing_nodes
        if n.status in ("passed", "completed", "branch_passed", "active", "branching")
    }

    # 2.  locked 
    for n in existing_nodes:
        if n.status == "locked" and n.id not in preserved_ids:
            db.delete(n)
    db.flush()

    # 3. ?order_index
    max_order = 0
    for n in existing_nodes:
        if n.id in preserved_ids and n.order_index > max_order:
            max_order = n.order_index

    # 4.  knowledge_node_id
    preserved_knowledge_ids = {
        n.knowledge_node_id for n in existing_nodes
        if n.id in preserved_ids
    }

    # 5.  remaining_nodes 
    #     PROMOTE_COUNT 
    #     adjustment  skip  + 
    PROMOTE_COUNT = 4  # ?4 ?
    skipped_ids = set()
    for adj in adjustments:
        if adj.get("action") == "skip":
            skipped_ids.add(adj.get("target_node_id", ""))

    valid_remaining = [
        rn for rn in remaining_nodes
        if rn.get("knowledge_node_id", "") not in skipped_ids
        and rn.get("knowledge_node_id", "") not in preserved_knowledge_ids
    ]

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

        #  depth 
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

    path.path_version = new_version
    path.candidate_nodes_json = _candidate_nodes_json(to_keep_candidate, graph_data)
    db.flush()

    # 7. 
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
    """Promote candidate nodes into the active path."""
    path = db.get(LearningPath, path_id)
    if not path:
        return []

    candidate_nodes = _parse_candidate_nodes(path.candidate_nodes_json)
    if not candidate_nodes:
        return []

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
    try:
        from app.services.mastery import get_course_mastery

        profile = db.execute(
            select(StudentProfile).where(StudentProfile.user_id == path.user_id)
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
        to_promote = build_personalized_node_plan(
            to_promote,
            graph_data,
            profile_data,
            get_course_mastery(db, path.user_id, path.course_id),
        )
    except Exception as exc:
        logger.warning("Skip candidate personalization during promotion: %s", exc)

    # 
    path.candidate_nodes_json = _candidate_nodes_json(remaining, graph_data)

    # ?order_index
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
    """Adjust a learning path."""
    path = db.get(LearningPath, path_id)
    if not path or path.user_id != user_id:
        return {"error": "Path not found", "status": "not_found"}

    # 
    recent_node = db.execute(
        select(LearningPathNode).where(
            LearningPathNode.path_id == path_id,
            LearningPathNode.status.in_(["passed", "completed"]),
        ).order_by(LearningPathNode.completed_at.desc()).limit(1)
    ).scalar_one_or_none()

    if not recent_node:
        return {"error": "No completed node found", "status": "no_completed_node"}

    # 
    node_name = _get_node_name(recent_node.knowledge_node_id)

    eval_result = {
        "node_name": node_name,
        "score": 80,
        "dimension_scores": {},
        "weak_points": [],
        "recommendation": "",
    }

    # 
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
        return {"adjusted": False, "reason": "No adjustment generated"}

    updated_path = _build_path_response(db, path, _get_path_nodes(db, path_id), "")
    return {"adjusted": True, "adjustment": result, "path": updated_path}


def get_path_adjustments(db: Session, path_id: int) -> list[dict]:
    """Return path adjustment logs."""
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
    """Return path detail."""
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
    """Return current active path."""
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

    locked_count = sum(1 for n in nodes if n.status == "locked")
    if locked_count <= 1 and path.candidate_nodes_json and not _path_has_goal_contract(path):
        promote_candidate_to_node(db, path.id, count=3)
        nodes = _get_path_nodes(db, path_id=path.id)
        response = _build_path_response(db, path, nodes, "")

    return response


def evaluate_node(db: Session, user_id: int, node_id: int, result: str) -> dict:
    """Evaluate a learning path node."""
    node = db.get(LearningPathNode, node_id)
    if not node:
        return {"error": "Node not found", "status": "not_found"}

    path = db.get(LearningPath, node.path_id)
    if not path or path.user_id != user_id:
        return {"error": "Forbidden", "status": "forbidden"}

    if node.status != "active":
        return {"error": f"Node status is {node.status}", "status": "invalid_status"}

    if result not in ("passed", "need_reinforce"):
        return {"error": f"Invalid result: {result}", "status": "invalid_result"}

    if result == "passed":
        return _pass_node(db, user_id, node, path)
    return _reinforce_node(db, node, path)


def evaluate_branch(db: Session, user_id: int, branch_id: int, result: str) -> dict:
    """Evaluate a reinforcement branch."""
    branch = db.get(LearningPathBranch, branch_id)
    if not branch:
        return {"error": "Branch not found", "status": "not_found"}

    node = db.get(LearningPathNode, branch.node_id)
    if not node:
        return {"error": "Node not found", "status": "not_found"}

    path = db.get(LearningPath, node.path_id)
    if not path or path.user_id != user_id:
        return {"error": "Forbidden", "status": "forbidden"}

    if branch.status != "pending":
        return {"error": f"Branch status is {branch.status}", "status": "invalid_status"}

    _mark_node_branching_for_pending_branch(node)
    db.flush()

    if result not in ("passed", "need_reinforce"):
        return {"error": f"Invalid result: {result}", "status": "invalid_result"}

    if result == "passed":
        branch.status = "completed"
        db.flush()
        return _pass_node(db, user_id, node, path)

    db.commit()
    return _build_path_response(db, path, _get_path_nodes(db, path.id), "")


def set_goal_completion_decision(db: Session, user_id: int, path_id: int, decision: str) -> dict:
    """Persist the student's threshold completion decision for a goal path."""
    path = db.get(LearningPath, path_id)
    if not path or path.user_id != user_id:
        return {"error": "Path not found", "status": "not_found"}
    if decision not in {GOAL_DECISION_CONTINUE_TO_FULL, GOAL_DECISION_FINISH_AT_THRESHOLD}:
        return {"error": f"Invalid decision: {decision}", "status": "invalid_decision"}
    if not _path_has_goal_contract(path):
        return {"error": "Path has no learning goal contract", "status": "missing_goal_contract"}

    nodes = _get_path_nodes(db, path.id)
    current_coverage = _goal_coverage_for_nodes(path, nodes)
    if not current_coverage.get("threshold_met"):
        return {"error": "Learning goal threshold has not been met", "status": "threshold_not_met"}

    path.goal_completion_decision = decision
    if decision == GOAL_DECISION_FINISH_AT_THRESHOLD or current_coverage.get("fully_completed"):
        path.status = "completed"
    else:
        path.status = "active"

    _refresh_goal_coverage(db, path, nodes)
    _update_progress_counts(db, user_id, path)
    db.commit()
    return _build_path_response(db, path, _get_path_nodes(db, path.id), "")


def get_course_progress(db: Session, user_id: int, course_id: int) -> dict:
    """Return course progress."""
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


# ----  ----


def _mark_node_branching_for_pending_branch(node: LearningPathNode) -> bool:
    """Mark node as branching when a pending branch exists."""
    if node.status == "branching":
        return False
    node.status = "branching"
    node.completed_at = None
    return True


def _pass_node(db: Session, user_id: int, node: LearningPathNode, path) -> dict:
    """Mark a node as passed and unlock the next step."""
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
    if _path_has_goal_contract(path) and coverage.get("fully_completed"):
        path.status = "completed"
        db.flush()
        _update_progress_counts(db, user_id, path)
        db.commit()
        return _build_path_response(db, path, _get_path_nodes(db, path.id), "")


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
        if path.candidate_nodes_json and not _path_has_goal_contract(path):
            promoted = promote_candidate_to_node(db, path.id, count=3)
            if promoted:
                promoted[0].status = "active"
                promoted[0].unlocked_at = now
                next_node = promoted[0]

        if not next_node:
            path.status = "completed"

    db.flush()

    # 
    _update_progress_counts(db, user_id, path)

    db.commit()
    return _build_path_response(db, path, _get_path_nodes(db, path.id), "")


def _reinforce_node(db: Session, node: LearningPathNode, path, reason: str = "") -> dict:
    """Internal helper."""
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
    """Convert a path node to a response dictionary."""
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
    """Build the API response for a path."""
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

    candidate_nodes = _parse_candidate_nodes(path.candidate_nodes_json)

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
        "goal_completion_decision": getattr(path, "goal_completion_decision", None) or GOAL_DECISION_PENDING,
        "summary": summary,
        "created_at": path.created_at.isoformat() if path.created_at else None,
    }


def _group_nodes_by_chapter(node_list: list[dict]) -> list[dict]:
    """Group path nodes by chapter."""
    chapters_order: list[str] = []
    chapter_nodes: dict[str, list[dict]] = {}

    for node in node_list:
        ch = node.get("chapter_name") or "Uncategorized"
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
    """Internal helper."""
    from app.models.assessment import FeedbackEvent

    events = db.execute(
        select(FeedbackEvent).where(
            FeedbackEvent.user_id == user_id,
            FeedbackEvent.course_id == course_id,
            FeedbackEvent.event_type.in_(["node_passed", "node_reinforced", "branch_passed"]),
        ).order_by(FeedbackEvent.created_at).limit(20)
    ).scalars().all()

    if not events:
        return ""

    lines = []
    scores = []
    for evt in events:
        if evt.source_data_json:
            try:
                data = json.loads(evt.source_data_json)
                name = data.get("node_name", "")
                score = data.get("score", "N/A")
                lines.append(f"- [{evt.event_type}] {name}:  {score}")
                if isinstance(score, (int, float)):
                    scores.append(score)
            except json.JSONDecodeError:
                pass

    trend = ""
    if len(scores) >= 2:
        if scores[-1] > scores[-2] + 10:
            trend = "trend: up"
        elif scores[-1] < scores[-2] - 10:
            trend = "trend: down"
        else:
            trend = "trend: stable"
    summary = "\n".join(lines[:15])
    if trend:
        summary += f"\n{trend}"
    return summary


def _update_progress(db: Session, user_id: int, course_id: int, saved_nodes: list, path: LearningPath):
    """Update course progress."""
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

        finished_at_threshold = (
            _path_has_goal_contract(path)
            and getattr(path, "goal_completion_decision", None) == GOAL_DECISION_FINISH_AT_THRESHOLD
        )
        if finished_at_threshold:
            progress.current_node_id = None
            progress.status = "completed"
            progress.completed_at = datetime.now(timezone.utc).replace(tzinfo=None)
            return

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
