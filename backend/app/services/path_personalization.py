"""Personalization helpers for learning-path nodes."""

from __future__ import annotations

from collections import defaultdict


PROJECT_KEYWORDS = ("项目", "工程", "实践", "实操", "代码", "应用", "案例", "项目实践", "project", "case", "practice")
EXAM_KEYWORDS = ("考试", "考研", "测验", "题库", "刷题", "分数", "exam", "quiz", "test", "drill")
RESOURCE_TYPE_ORDER = ["doc", "video", "mindmap", "quiz", "code"]
RESOURCE_TYPE_SIGNALS = {
    "doc": {
        "positive": (
            "doc", "document", "reading", "text", "article", "文档", "文字", "阅读", "资料", "文章",
        ),
        "negative": (
            "do not like text", "do not like documents", "not like text", "not like documents",
            "avoid text", "avoid documents", "no text", "no documents", "without documents",
            "hate reading", "不喜欢文字", "不看文字", "不爱看文字", "不喜欢文档", "不要文档",
            "少看文字", "不喜欢阅读", "不爱阅读", "不要文字",
        ),
    },
    "video": {
        "positive": (
            "video", "lecture", "visual", "watch", "视频", "讲解", "课堂", "网课", "可视化", "图解",
        ),
        "negative": (
            "do not like video", "not like video", "avoid video", "no video", "without video",
            "不喜欢视频", "不看视频", "不要视频", "少看视频", "不爱看视频", "不喜欢网课",
        ),
    },
    "mindmap": {
        "positive": (
            "mindmap", "diagram", "map", "visual map", "导图", "思维导图", "图表", "图解", "结构图",
        ),
        "negative": (
            "do not like mindmap", "not like mindmap", "avoid diagram", "no diagram", "no mindmap",
            "不喜欢导图", "不要导图", "不看导图", "不喜欢图表", "不要图表", "不喜欢思维导图",
        ),
    },
    "quiz": {
        "positive": (
            "quiz", "exercise", "exam", "test", "question", "drill", "题库", "练习", "刷题", "考试", "测验", "习题",
        ),
        "negative": (
            "do not like quiz", "not like quiz", "avoid quiz", "avoid exercise", "no quiz", "no exercises",
            "不喜欢题", "不想刷题", "不要题库", "不喜欢题库", "不喜欢练习", "不要练习", "不爱刷题",
        ),
    },
    "code": {
        "positive": (
            "code", "coding", "practice", "hands-on", "project", "case", "代码", "编程", "实操", "实践", "案例", "项目",
        ),
        "negative": (
            "do not like code", "not like code", "avoid code", "no code", "without coding",
            "不喜欢代码", "不要代码", "不想写代码", "不喜欢编程", "不要实操", "不喜欢实操", "不想做项目",
        ),
    },
}
THEORY_KEYWORDS = ("原理", "理论", "推导", "深入", "机制", "principle", "theory", "derivation")

def build_profile_resource_blueprint(profile: dict) -> dict:
    """Create the profile-stage resource blueprint used later by path planning."""
    preference = _text(profile.get("resource_preference"))
    cognitive_style = _text(profile.get("cognitive_style"))
    goal = _text(profile.get("learning_goal"))
    signal_text = f"{preference} {cognitive_style} {goal}"

    excluded = [
        resource_type
        for resource_type in RESOURCE_TYPE_ORDER
        if _contains_any(signal_text, RESOURCE_TYPE_SIGNALS[resource_type]["negative"])
    ]
    allowed = [resource_type for resource_type in RESOURCE_TYPE_ORDER if resource_type not in excluded]

    preferred: list[str] = []
    for resource_type in RESOURCE_TYPE_ORDER:
        if resource_type in excluded:
            continue
        if _contains_any(signal_text, RESOURCE_TYPE_SIGNALS[resource_type]["positive"]):
            preferred.append(resource_type)

    if "video" in preferred and "mindmap" not in preferred and "mindmap" in allowed:
        preferred.append("mindmap")
    if "code" in preferred and "quiz" not in preferred and "quiz" in allowed:
        preferred.append("quiz")

    if not preferred:
        preferred = [item for item in ["doc", "quiz", "mindmap"] if item in allowed]
    if not preferred:
        preferred = allowed[:]

    return {
        "preferred_resource_types": _dedupe(preferred),
        "excluded_resource_types": excluded,
        "allowed_resource_types": allowed,
        "rationale": "Generated during profile analysis from learning preference, cognitive style, and goal.",
    }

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

    if mastery_status == "mastered" or mastery_score >= 0.7:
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
    resource_blueprint = _normalize_resource_blueprint(
        profile.get("resource_blueprint")
    ) or build_profile_resource_blueprint({"resource_preference": preference})
    resource_plan = _resource_plan_for(strategy, preference, resource_blueprint)
    task_profile = _task_profile_for(
        strategy=strategy,
        name=name,
        depth=depth,
        resource_plan=resource_plan,
        resource_blueprint=resource_blueprint,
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


def _resource_plan_for(strategy: str, preference: str, resource_blueprint: dict | str | None = None) -> list[str]:
    plans = {
        "quick_review": ["mindmap", "quiz"],
        "reinforce": ["doc", "mindmap", "quiz"],
        "practice_heavy": ["doc", "code", "quiz"],
        "exam_heavy": ["doc", "quiz", "mindmap"],
        "deep": ["doc", "mindmap", "quiz", "code"],
        "standard": ["doc", "quiz", "mindmap"],
    }
    blueprint = _normalize_resource_blueprint(resource_blueprint) or build_profile_resource_blueprint(
        {"resource_preference": preference}
    )
    excluded = set(blueprint.get("excluded_resource_types") or [])
    allowed = set(blueprint.get("allowed_resource_types") or RESOURCE_TYPE_ORDER)
    preferred = [item for item in blueprint.get("preferred_resource_types") or [] if item in allowed]

    plan = [item for item in list(plans.get(strategy, plans["standard"])) if item in allowed and item not in excluded]
    for resource_type in preferred:
        if resource_type not in plan and resource_type not in excluded:
            plan.append(resource_type)
    if _contains_any(preference, ("视频", "讲解", "课堂", "video", "lecture", "visual")) and "video" not in plan and "video" not in excluded:
        plan.append("video")
    if _contains_any(preference, ("代码", "实践", "实操", "code", "practice", "hands-on")) and "code" not in plan and "code" not in excluded:
        plan.append("code")

    plan = [item for item in _dedupe(plan) if item in allowed and item not in excluded]
    if not plan:
        plan = [item for item in preferred if item not in excluded] or [item for item in ["quiz", "mindmap", "video", "code", "doc"] if item in allowed]
    return _dedupe(plan)


def build_resource_filter_summary(
    resource_plan: list[str],
    resource_blueprint: dict | str | None,
    strategy: str = "standard",
) -> dict:
    """Explain how profile preferences affected the resource plan."""
    blueprint = _normalize_resource_blueprint(resource_blueprint)
    preferred = [
        item
        for item in blueprint.get("preferred_resource_types", [])
        if item in RESOURCE_TYPE_ORDER
    ]
    skipped = [
        item
        for item in blueprint.get("excluded_resource_types", [])
        if item in RESOURCE_TYPE_ORDER
    ]
    allowed = [
        item
        for item in (blueprint.get("allowed_resource_types") or RESOURCE_TYPE_ORDER)
        if item in RESOURCE_TYPE_ORDER
    ]
    recommended = [item for item in _dedupe(resource_plan) if item in RESOURCE_TYPE_ORDER]
    weakened = [
        item
        for item in allowed
        if item not in recommended and item not in skipped
    ]

    type_reasons: dict[str, str] = {}
    for index, resource_type in enumerate(recommended, start=1):
        type_reasons[resource_type] = (
            f"Ranked #{index} by the node resource plan for {strategy}."
        )
    for resource_type in weakened:
        type_reasons[resource_type] = (
            f"Allowed by profile but not in this node's resource plan for {strategy}."
        )
    for resource_type in skipped:
        type_reasons[resource_type] = (
            "Skipped by profile preference before resource generation."
        )

    return {
        "recommended_resource_types": recommended,
        "preferred_resource_types": preferred,
        "weakened_resource_types": weakened,
        "skipped_resource_types": skipped,
        "type_reasons": type_reasons,
        "rationale": blueprint.get("rationale", ""),
    }


def _normalize_resource_blueprint(resource_blueprint: dict | str | None) -> dict:
    if not resource_blueprint:
        return {}
    if isinstance(resource_blueprint, str):
        try:
            import json

            parsed = json.loads(resource_blueprint)
        except json.JSONDecodeError:
            return {}
        resource_blueprint = parsed
    if not isinstance(resource_blueprint, dict):
        return {}
    return {
        "preferred_resource_types": _normalize_resource_types(resource_blueprint.get("preferred_resource_types")),
        "excluded_resource_types": _normalize_resource_types(resource_blueprint.get("excluded_resource_types")),
        "allowed_resource_types": _normalize_resource_types(resource_blueprint.get("allowed_resource_types")) or RESOURCE_TYPE_ORDER,
        "rationale": resource_blueprint.get("rationale", ""),
    }


def _normalize_resource_types(value) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item for item in _dedupe([str(item) for item in value]) if item in RESOURCE_TYPE_ORDER]


def _task_profile_for(
    strategy: str,
    name: str,
    depth: str,
    resource_plan: list[str],
    resource_blueprint: dict | str | None,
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
        "exam_drill": "题库训练",
        "deep_dive": "深度学习",
        "core_learning": "核心学习",
    }[task_type]
    min_score = 70
    min_dimension_score = 60
    return {
        "task_type": task_type,
        "task_title": f"{title_prefix}: {name}",
        "required": not skip_recommended,
        "learning_depth": depth,
        "resource_plan": resource_plan,
        "resource_filter": build_resource_filter_summary(resource_plan, resource_blueprint, strategy),
        "primary_resource": resource_plan[0] if resource_plan else "doc",
        "skip_condition": _skip_condition_for(strategy),
        "entry_criteria": _entry_criteria_for(strategy),
        "action_steps": _action_steps_for(strategy),
        "completion_gate": {
            "type": _completion_type_for(strategy),
            "min_score": min_score,
            "min_dimension_score": min_dimension_score,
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
        return "诊断测验通过且无明显错误时，可跳过深度学习。"
    return "该节点是当前路径的必学步骤，不建议跳过。"


def _entry_criteria_for(strategy: str) -> str:
    if strategy == "reinforce":
        return "Complete weak-point explanation resources before practice."
    if strategy == "practice_heavy":
        return "Review the case context first, then start hands-on coding practice."
    if strategy == "deep":
        return "Confirm prerequisite concepts before reading derivation material."
    return "Review recommended resources before entering the task."


def _action_steps_for(strategy: str) -> list[str]:
    steps = {
        "quick_review": ["Review mindmap", "Complete diagnostic quiz", "Decide whether to continue deep learning"],
        "reinforce": ["Study basic explanation", "Organize weak concepts", "Complete reinforcement practice"],
        "practice_heavy": ["Read case", "Complete coding practice", "Pass check"],
        "exam_heavy": ["Review core material", "Complete question bank", "Correct mistakes"],
        "deep": ["Read principle material", "Review visual derivation", "Complete application task"],
        "standard": ["Study explanation resource", "Complete practice quiz", "Pass check"],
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
        return "Submit code or case-practice result and complete the quiz."
    if strategy == "quick_review":
        return "Complete the diagnostic quiz and confirm mistake count is acceptable."
    if strategy == "deep":
        return "Explain key principles and complete an application task."
    return "Complete recommended resources and assessment quiz."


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
        return "Upgrade to standard learning when diagnostic review fails."
    if strategy == "reinforce":
        return "Insert prerequisite reinforcement nodes after repeated failures."
    if strategy == "practice_heavy":
        return "Reduce task granularity and push step-by-step cases after practice failure."
    if strategy == "exam_heavy":
        return "Reorder follow-up exercises by mistake type."
    if strategy == "deep":
        return "Add visual explanations and prerequisite derivation when principle tasks are weak."
    return "Create a reinforcement branch when assessment fails."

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
    if _contains_any(pace, ("fast", "efficient", "10 hours", "10h", "快", "高效", "节奏较快")):
        multiplier *= 0.9
    if _contains_any(pace, ("slow", "basic", "step by step", "慢", "基础", "循序")):
        multiplier *= 1.15
    return max(10, min(120, int(round(base * multiplier))))

def _reason_for(strategy: str, name: str, mastery_score: float, goal: str, weak_match: float) -> str:
    if strategy == "quick_review":
        return f"{name} appears mostly mastered; use a quick review before moving on."
    if strategy == "reinforce":
        return f"{name} relates to current weak points, so reinforce basics first."
    if strategy == "practice_heavy":
        return f"Your goal favors practical application, so learn {name} through cases and code."
    if strategy == "exam_heavy":
        return f"Your goal favors assessment, so {name} includes more question practice."
    if strategy == "deep":
        return f"{name} supports the learning goal and needs deeper principle understanding."
    if weak_match > 0:
        return f"{name} matches weak points; follow the standard task and assessment."
    if mastery_score > 0:
        return f"Current mastery is {mastery_score:.0%}; arrange {name} as standard learning."
    return f"{name} is required in the current course path."


def _success_criteria_for(strategy: str) -> str:
    if strategy == "quick_review":
        return "Complete quick review and pass one diagnostic quiz with at least 70 overall and every dimension at least 60."
    if strategy == "practice_heavy":
        return "Complete code or case practice and reach 70 overall with every dimension at least 60."
    if strategy == "exam_heavy":
        return "Complete question-bank practice, correct mistakes, and reach 70 overall with every dimension at least 60."
    if strategy == "reinforce":
        return "Repair weak concepts and reach 70 overall with every dimension at least 60 before continuing."
    if strategy == "deep":
        return "Explain core principles, complete application work, and reach 70 overall with every dimension at least 60."
    return "Complete recommended resources and practice quiz, reaching 70 overall with every dimension at least 60."


def _remediation_for(strategy: str) -> str:
    if strategy == "quick_review":
        return "Switch to standard learning and push explanation resources when diagnostic review fails."
    if strategy == "practice_heavy":
        return "Push step-by-step cases and prerequisite review after coding practice failure."
    if strategy == "exam_heavy":
        return "Push concept analysis and similar-question drills when mistakes cluster."
    if strategy == "reinforce":
        return "Create a reinforcement branch and reduce later difficulty if mastery is still weak."
    if strategy == "deep":
        return "Push visual explanations and basic derivation material when principle tasks are weak."
    return "Create a personalized reinforcement branch when assessment fails."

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
    normalized = target.replace("、", " ").replace("，", " ").replace(",", " ")
    tokens = [token for token in normalized.split() if token]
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
