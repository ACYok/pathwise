"""学习任务契约与评估通过线统一为总分 70、各维 60。"""

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.path_personalization import (
    _success_criteria_for,
    _task_profile_for,
    build_personalized_node_plan,
)

STRATEGIES = ("quick_review", "reinforce", "practice_heavy", "exam_heavy", "deep", "standard")


def test_every_task_profile_uses_the_same_completion_threshold():
    for strategy in STRATEGIES:
        profile = _task_profile_for(strategy, "Gradient Descent", "standard", ["doc"], {}, False)

        assert profile["completion_gate"]["min_score"] == 70
        assert profile["completion_gate"]["min_dimension_score"] == 60


def test_success_criteria_describe_the_same_threshold():
    for strategy in STRATEGIES:
        criteria = _success_criteria_for(strategy)

        assert "70" in criteria
        assert "60" in criteria


def _personalized_strategy(mastery_score: float) -> str:
    graph = {
        "nodes": [{"id": "n1", "name": "Gradient Descent", "category": "algorithm", "description": ""}],
        "edges": [],
    }
    plan = build_personalized_node_plan(
        [{"knowledge_node_id": "n1", "order_index": 0}],
        graph,
        {},
        {"n1": {"mastery_score": mastery_score}},
    )
    return plan[0]["personalization_strategy"]


def test_quick_review_triggers_at_the_unified_mastery_threshold():
    assert _personalized_strategy(0.7) == "quick_review"
    assert _personalized_strategy(0.69) != "quick_review"
