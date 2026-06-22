"""Personalization helpers for learning-path nodes."""

from __future__ import annotations

from collections import defaultdict


PROJECT_KEYWORDS = ("项目", "工程", "实践", "实操", "代码", "应用", "就业")
EXAM_KEYWORDS = ("考试", "考研", "测验", "题库", "刷题", "分数")
THEORY_KEYWORDS = ("原理", "理论", "推导", "深入")


def build_personalized_node_plan(
    planned_nodes: list[dict],
    graph_data: dict,
    profile: dict,
    mastery: dict[str, dict],
) -> list[dict]:
    """Enrich planned graph nodes with strategy, resources, and personalized ranking."""
    if not planned_nodes:
        return []

    graph_node_map = {
        _node_id(node): node
        for node in graph_data.get("nodes", [])
        if _node_id(node)
    }
    original_index = {
        item.get("knowledge_node_id", ""): index
        for index, item in enumerate(planned_nodes)
    }

    enriched = []
    for index, item in enumerate(planned_nodes):
        node_id = item.get("knowledge_node_id", "")
        graph_node = graph_node_map.get(node_id, {})
        node = {**item}
        node.setdefault("order_index", index)
        node.update(_personalize_node(node, graph_node, profile, mastery.get(node_id, {})))
        enriched.append(node)

    ordered = _topological_order(enriched, graph_data, original_index)
    for index, node in enumerate(ordered):
        node["order_index"] = index
    return ordered


def _personalize_node(item: dict, graph_node: dict, profile: dict, mastery_item: dict) -> dict:
    node_id = item.get("knowledge_node_id", "")
    name = graph_node.get("name") or item.get("name") or node_id
    category = graph_node.get("category") or item.get("category") or ""
    goal = _text(profile.get("learning_goal"))
    preference = _text(profile.get("resource_preference"))
    weak_points = _text(profile.get("weak_points"))
    pace = _text(profile.get("learning_pace"))
    node_text = f"{name} {category} {graph_node.get('description', '')}"

    mastery_score = _mastery_score(mastery_item)
    mastery_status = _text(mastery_item.get("mastery_status") or mastery_item.get("status"))
    target_score = _target_match(node_text, goal)
    weak_match = _target_match(node_text, weak_points)
    preference_score = _target_match(node_text, preference)
    category_score = _category_goal_score(category, goal)

    priority = 50
    priority += int(target_score * 24)
    priority += int(weak_match * 20)
    priority += int(preference_score * 8)
    priority += int(category_score * 16)
    priority += int((1.0 - mastery_score) * 22)

    if mastery_status == "mastered" or mastery_score >= 0.85:
        strategy = "quick_review"
        depth = "basic"
        skip_recommended = True
        priority -= 35
    elif mastery_status == "weak" or weak_match > 0 or (mastery_score < 0.45 and int(mastery_item.get("attempts") or 0) > 0):
        strategy = "reinforce"
        depth = "basic"
        skip_recommended = False
        priority += 16
    elif _contains_any(goal, PROJECT_KEYWORDS) and (category in {"tool", "case", "algorithm"} or _contains_any(node_text, PROJECT_KEYWORDS)):
        strategy = "practice_heavy"
        depth = "deep"
        skip_recommended = False
        priority += 18
    elif _contains_any(goal, EXAM_KEYWORDS):
        strategy = "exam_heavy"
        depth = "standard"
        skip_recommended = False
        priority += 10
    elif _contains_any(goal, THEORY_KEYWORDS) or category in {"theory", "algorithm"}:
        strategy = "deep"
        depth = "deep"
        skip_recommended = False
        priority += 8
    else:
        strategy = "standard"
        depth = item.get("depth") or "standard"
        skip_recommended = False

    priority = max(1, min(100, priority))
    duration = _duration_for_strategy(item.get("suggested_duration_minutes", 30), strategy, pace)
    resource_plan = _resource_plan_for(strategy, preference)
    task_profile = _task_profile_for(
        strategy=strategy,
        name=name,
        depth=depth,
        resource_plan=resource_plan,
        skip_recommended=skip_recommended,
    )

    return {
        "depth": depth,
        "suggested_duration_minutes": duration,
        "personalization_strategy": strategy,
        "resource_plan": resource_plan,
        "skip_recommended": skip_recommended,
        "priority_score": priority,
        "personalization_reason": _reason_for(strategy, name, mastery_score, goal, weak_match),
        "success_criteria": _success_criteria_for(strategy),
        "remediation_strategy": _remediation_for(strategy),
        "task_profile": task_profile,
    }


def _topological_order(nodes: list[dict], graph_data: dict, original_index: dict[str, int]) -> list[dict]:
    node_by_id = {node.get("knowledge_node_id", ""): node for node in nodes}
    node_ids = set(node_by_id)
    incoming: dict[str, set[str]] = {node_id: set() for node_id in node_ids}
    outgoing: dict[str, set[str]] = defaultdict(set)

    for edge in graph_data.get("edges", []):
        if edge.get("relation") != "prerequisite_of":
            continue
        source = edge.get("source")
        target = edge.get("target")
        if source in node_ids and target in node_ids:
            incoming[target].add(source)
            outgoing[source].add(target)

    ready = [node_id for node_id, deps in incoming.items() if not deps]
    result = []
    while ready:
        ready.sort(key=lambda nid: (-int(node_by_id[nid].get("priority_score", 0)), original_index.get(nid, 9999)))
        current = ready.pop(0)
        result.append(node_by_id[current])
        for target in sorted(outgoing[current]):
            incoming[target].discard(current)
            if not incoming[target] and target not in {n.get("knowledge_node_id") for n in result} and target not in ready:
                ready.append(target)

    if len(result) != len(nodes):
        remaining = [
            node for node in nodes
            if node.get("knowledge_node_id") not in {item.get("knowledge_node_id") for item in result}
        ]
        remaining.sort(key=lambda node: (original_index.get(node.get("knowledge_node_id", ""), 9999)))
        result.extend(remaining)
    return result


def _resource_plan_for(strategy: str, preference: str) -> list[str]:
    plans = {
        "quick_review": ["mindmap", "quiz"],
        "reinforce": ["doc", "mindmap", "quiz"],
        "practice_heavy": ["doc", "code", "quiz"],
        "exam_heavy": ["doc", "quiz", "mindmap"],
        "deep": ["doc", "mindmap", "quiz", "code"],
        "standard": ["doc", "quiz", "mindmap"],
    }
    plan = list(plans.get(strategy, plans["standard"]))
    if _contains_any(preference, ("视频", "讲解", "课堂")):
        plan.append("video")
    if _contains_any(preference, ("代码", "实践", "实操")) and "code" not in plan:
        plan.append("code")
    return _dedupe(plan)


def _task_profile_for(
    strategy: str,
    name: str,
    depth: str,
    resource_plan: list[str],
    skip_recommended: bool,
) -> dict:
    task_type = {
        "quick_review": "diagnostic_review",
        "reinforce": "remediation",
        "practice_heavy": "project_practice",
        "exam_heavy": "exam_drill",
        "deep": "deep_dive",
        "standard": "core_learning",
    }.get(strategy, "core_learning")
    title_prefix = {
        "diagnostic_review": "诊断复习",
        "remediation": "补弱任务",
        "project_practice": "项目实践",
        "exam_drill": "刷题巩固",
        "deep_dive": "深入理解",
        "core_learning": "核心学习",
    }[task_type]
    min_score = 80 if strategy in {"practice_heavy", "exam_heavy", "deep"} else 75
    if strategy == "quick_review":
        min_score = 70
    return {
        "task_type": task_type,
        "task_title": f"{title_prefix}：{name}",
        "required": not skip_recommended,
        "learning_depth": depth,
        "resource_plan": resource_plan,
        "primary_resource": resource_plan[0] if resource_plan else "doc",
        "skip_condition": _skip_condition_for(strategy),
        "entry_criteria": _entry_criteria_for(strategy),
        "action_steps": _action_steps_for(strategy),
        "completion_gate": {
            "type": _completion_type_for(strategy),
            "min_score": min_score,
            "evidence": _completion_evidence_for(strategy),
        },
        "failure_policy": {
            "creates_branch": strategy in {"reinforce", "practice_heavy", "exam_heavy", "deep"},
            "next_action": _remediation_for(strategy),
            "resource_types": _failure_resources_for(strategy),
        },
        "adaptation_rule": _adaptation_rule_for(strategy),
    }


def _skip_condition_for(strategy: str) -> str:
    if strategy == "quick_review":
        return "诊断题通过且无明显错题时可跳过深入学习。"
    return "该任务为当前路径必要任务，不建议跳过。"


def _entry_criteria_for(strategy: str) -> str:
    if strategy == "reinforce":
        return "先完成薄弱点讲解资源，再进入练习。"
    if strategy == "practice_heavy":
        return "先快速阅读案例背景，再进入代码实践。"
    if strategy == "deep":
        return "先确认前置概念已掌握，再阅读推导材料。"
    return "进入任务前阅读推荐资源。"


def _action_steps_for(strategy: str) -> list[str]:
    steps = {
        "quick_review": ["查看思维导图", "完成诊断题", "根据错题决定是否深入学习"],
        "reinforce": ["阅读基础讲解", "整理薄弱概念", "完成巩固练习"],
        "practice_heavy": ["阅读案例", "完成代码实践", "通过检测"],
        "exam_heavy": ["阅读核心文档", "完成题库训练", "订正错题"],
        "deep": ["阅读原理文档", "查看图解推导", "完成应用题"],
        "standard": ["阅读讲解文档", "完成练习题", "通过检测"],
    }
    return steps.get(strategy, steps["standard"])


def _completion_type_for(strategy: str) -> str:
    if strategy == "practice_heavy":
        return "practice_and_quiz"
    if strategy == "quick_review":
        return "diagnostic_quiz"
    if strategy == "exam_heavy":
        return "quiz"
    return "resource_and_quiz"


def _completion_evidence_for(strategy: str) -> str:
    if strategy == "practice_heavy":
        return "提交代码/案例练习结果，并完成测验。"
    if strategy == "quick_review":
        return "完成诊断题并确认错题数量可接受。"
    if strategy == "deep":
        return "能解释关键原理，并完成应用题。"
    return "完成推荐资源学习和检测题。"


def _failure_resources_for(strategy: str) -> list[str]:
    resources = {
        "quick_review": ["doc"],
        "reinforce": ["doc", "mindmap"],
        "practice_heavy": ["doc", "code"],
        "exam_heavy": ["doc", "quiz"],
        "deep": ["doc", "mindmap"],
        "standard": ["doc", "quiz"],
    }
    return resources.get(strategy, resources["standard"])


def _adaptation_rule_for(strategy: str) -> str:
    if strategy == "quick_review":
        return "诊断失败时自动升级为标准学习任务。"
    if strategy == "reinforce":
        return "连续未通过时插入前置补强节点。"
    if strategy == "practice_heavy":
        return "实践失败时降低任务粒度并推送分步案例。"
    if strategy == "exam_heavy":
        return "错题集中时按错误类型重排后续练习。"
    if strategy == "deep":
        return "原理题薄弱时增加图解和基础推导任务。"
    return "测验未达标时创建补强分支。"


def _duration_for_strategy(base_minutes, strategy: str, pace: str) -> int:
    try:
        base = int(base_minutes or 30)
    except (TypeError, ValueError):
        base = 30
    multiplier = {
        "quick_review": 0.5,
        "reinforce": 1.35,
        "practice_heavy": 1.25,
        "exam_heavy": 1.15,
        "deep": 1.4,
    }.get(strategy, 1.0)
    if _contains_any(pace, ("快", "高效", "10 小时", "10小时")):
        multiplier *= 0.9
    if _contains_any(pace, ("慢", "基础", "循序")):
        multiplier *= 1.15
    return max(10, min(120, int(round(base * multiplier))))


def _reason_for(strategy: str, name: str, mastery_score: float, goal: str, weak_match: float) -> str:
    if strategy == "quick_review":
        return f"你对「{name}」掌握度较高，建议快速复习后进入后续内容。"
    if strategy == "reinforce":
        return f"「{name}」与当前薄弱点相关，先补齐基础再推进路径。"
    if strategy == "practice_heavy":
        return f"你的学习目标偏实践应用，「{name}」适合通过代码和案例加深掌握。"
    if strategy == "exam_heavy":
        return f"你的目标偏测试与巩固，「{name}」安排更多题目训练。"
    if strategy == "deep":
        return f"「{name}」对目标学习有支撑作用，建议深入理解原理。"
    if weak_match > 0:
        return f"「{name}」与薄弱点有关，建议按标准节奏学习并完成检测。"
    if mastery_score > 0:
        return f"根据当前掌握度 {mastery_score:.0%} 为「{name}」安排标准学习。"
    return f"「{name}」是当前课程路径中的必要知识点。"


def _success_criteria_for(strategy: str) -> str:
    if strategy == "quick_review":
        return "完成快速复习并通过 1 轮检测题。"
    if strategy == "practice_heavy":
        return "完成代码/案例练习，测验达到 80 分。"
    if strategy == "exam_heavy":
        return "完成题库练习，错题订正后测验达到 80 分。"
    if strategy == "reinforce":
        return "补齐薄弱概念，测验达到 75 分后继续。"
    if strategy == "deep":
        return "能解释核心原理并完成应用题，测验达到 80 分。"
    return "完成学习资源和练习题，测验达到 75 分。"


def _remediation_for(strategy: str) -> str:
    if strategy == "quick_review":
        return "检测未通过时切换为标准学习并推送讲解文档。"
    if strategy == "practice_heavy":
        return "代码练习未通过时推送分步案例和前置概念复习。"
    if strategy == "exam_heavy":
        return "错题较多时推送概念辨析和同类题巩固。"
    if strategy == "reinforce":
        return "仍未掌握时创建补强分支并降低后续节点难度。"
    if strategy == "deep":
        return "原理题薄弱时推送图解导图和基础推导材料。"
    return "评估未通过时创建个性化补强分支。"


def _mastery_score(item: dict) -> float:
    for key in ("mastery_score", "bkt_p_known"):
        value = item.get(key)
        if isinstance(value, (int, float)):
            return max(0.0, min(1.0, float(value)))
    return 0.0


def _target_match(text: str, target: str) -> float:
    if not target:
        return 0.0
    text = text.lower()
    tokens = [token for token in target.replace("、", " ").replace("，", " ").replace(",", " ").split() if token]
    if not tokens:
        return 0.0
    hits = sum(1 for token in tokens if token.lower() in text)
    return min(1.0, hits / max(1, min(3, len(tokens))))


def _category_goal_score(category: str, goal: str) -> float:
    if category in {"tool", "case"} and _contains_any(goal, PROJECT_KEYWORDS):
        return 1.0
    if category in {"theory", "algorithm"} and _contains_any(goal, THEORY_KEYWORDS + EXAM_KEYWORDS):
        return 0.8
    return 0.0


def _contains_any(text: str, keywords: tuple[str, ...]) -> bool:
    lowered = _text(text).lower()
    return any(keyword.lower() in lowered for keyword in keywords)


def _node_id(node: dict) -> str:
    return node.get("id") or node.get("node_id") or node.get("knowledge_node_id") or ""


def _text(value) -> str:
    return str(value or "")


def _dedupe(items: list[str]) -> list[str]:
    result = []
    for item in items:
        if item not in result:
            result.append(item)
    return result
