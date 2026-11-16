"""评估与反馈必须把薄弱点写回学生画像。"""

import json
import sys
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.database import Base
from app.models.assessment import FeedbackEvent
from app.models.learning_path import LearningPath, LearningPathBranch, LearningPathNode
from app.models.resource import ResourceItem
from app.models.student_profile import StudentProfile
from app.services.assessment import evaluate_branch_with_llm, evaluate_node_with_llm
from app.services.feedback import apply_feedback_to_profile


def _seed_path(db: Session, status: str = "active"):
    path = LearningPath(user_id=9, course_id=2, status="active")
    db.add(path)
    db.flush()
    node = LearningPathNode(
        path_id=path.id,
        knowledge_node_id="gradient-descent",
        order_index=0,
        status=status,
    )
    db.add(node)
    db.add(ResourceItem(
        user_id=9,
        knowledge_node_id="gradient-descent",
        course_id=2,
        resource_type="quiz",
        title="节点练习题",
        content=json.dumps({"questions": [{"question": "学习率过大?", "answer": "震荡"}]}),
        status="published",
    ))
    db.commit()
    return path, node


def _fake_agent(weak_points: list[str]):
    async def fake_run(self, agent_input):
        class Result:
            class Status:
                value = "done"

            status = Status()
            data = {
                "passed": False,
                "score": 55,
                "dimension_scores": {"overall_mastery": 55},
                "understanding_summary": "需要补强",
                "weak_points": weak_points,
                "recommendation": "复习",
            }

        return Result()

    return fake_run


def test_feedback_prompt_includes_weak_points_and_dimension_scores():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        profile = StudentProfile(user_id=9, knowledge_base="Python", weak_points="过拟合", status="completed")
        db.add(profile)
        db.add(FeedbackEvent(
            user_id=9,
            course_id=2,
            event_type="node_reinforced",
            source_data_json=json.dumps({
                "node_name": "梯度下降",
                "score": 55,
                "weak_points": ["学习率选择"],
                "dimension_scores": {"overall_mastery": 55},
            }, ensure_ascii=False),
        ))
        db.commit()

        captured: dict = {}

        async def fake_chat(messages, **kwargs):
            captured["prompt"] = messages[-1]["content"]
            return '```json\n{"knowledge_base": "Python", "weak_points": "过拟合、学习率选择"}\n```'

        with patch("app.services.feedback.chat", new=fake_chat):
            result = apply_feedback_to_profile(db, user_id=9, course_id=2)

        assert result is not None
        assert "学习率选择" in captured["prompt"]
        assert "overall_mastery" in captured["prompt"]
        db.refresh(profile)
        assert "学习率选择" in profile.weak_points


def test_failed_node_evaluation_appends_weak_points_to_profile():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        profile = StudentProfile(user_id=9, knowledge_base="Python", weak_points="过拟合", status="completed")
        db.add(profile)
        db.commit()
        _, node = _seed_path(db)

        with (
            patch("app.services.assessment.NodeEvaluationAgent.run", new=_fake_agent(["学习率选择"])),
            patch("app.services.assessment._get_node_name", return_value="Gradient Descent"),
            patch("app.services.assessment.search_knowledge", return_value=[]),
        ):
            result = evaluate_node_with_llm(
                db,
                user_id=9,
                node_id=node.id,
                quiz_results=[{"question": "学习率过大?", "student_answer": "震荡"}],
            )

        assert result["passed"] is False
        db.refresh(profile)
        assert "过拟合" in profile.weak_points
        assert "学习率选择" in profile.weak_points


def test_failed_branch_evaluation_appends_weak_points_to_profile():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        profile = StudentProfile(user_id=9, knowledge_base="Python", status="completed")
        db.add(profile)
        db.commit()
        _, node = _seed_path(db, status="branching")
        branch = LearningPathBranch(node_id=node.id, status="pending", reason='{"rounds": []}')
        db.add(branch)
        db.commit()

        with (
            patch("app.services.assessment.NodeEvaluationAgent.run", new=_fake_agent(["正则化"])),
            patch("app.services.assessment._get_node_name", return_value="Gradient Descent"),
            patch("app.services.assessment.search_knowledge", return_value=[]),
        ):
            result = evaluate_branch_with_llm(
                db,
                user_id=9,
                branch_id=branch.id,
                quiz_results=[{"question": "学习率过大?", "student_answer": "震荡"}],
            )

        assert result["passed"] is False
        db.refresh(profile)
        assert "正则化" in profile.weak_points
