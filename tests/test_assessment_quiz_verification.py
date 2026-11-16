"""节点评估的答题结果必须由服务端按题库复核。"""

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
from app.models.learning_path import LearningPath, LearningPathBranch, LearningPathNode
from app.models.resource import ResourceItem
from app.services.assessment import evaluate_branch_with_llm, evaluate_node_with_llm


def _seed_path(db: Session, status: str = "active", knowledge_node_id: str = "linear-regression"):
    path = LearningPath(user_id=9, course_id=2, status="active")
    db.add(path)
    db.flush()
    node = LearningPathNode(
        path_id=path.id,
        knowledge_node_id=knowledge_node_id,
        order_index=0,
        status=status,
    )
    db.add(node)
    db.commit()
    return path, node


def _add_quiz(db: Session, knowledge_node_id: str, questions: list[dict]):
    db.add(ResourceItem(
        user_id=9,
        knowledge_node_id=knowledge_node_id,
        course_id=2,
        resource_type="quiz",
        title="节点练习题",
        content=json.dumps({"questions": questions}, ensure_ascii=False),
        status="published",
    ))
    db.commit()


def _fake_agent(captured: list[dict], passed: bool = False):
    async def fake_run(self, agent_input):
        captured.append(agent_input.task_data)

        class Result:
            class Status:
                value = "done"

            status = Status()
            data = {
                "passed": passed,
                "score": 40,
                "dimension_scores": {"overall_mastery": 40},
                "understanding_summary": "test",
                "weak_points": ["concept"],
                "recommendation": "review",
            }

        return Result()

    return fake_run


def test_node_evaluation_regrades_forged_quiz_results_from_stored_quiz():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        _, node = _seed_path(db)
        _add_quiz(db, node.knowledge_node_id, [{"question": "线性回归损失函数?", "answer": "B"}])
        captured: list[dict] = []

        with (
            patch("app.services.assessment.NodeEvaluationAgent.run", new=_fake_agent(captured)),
            patch("app.services.assessment._get_node_name", return_value="Linear Regression"),
            patch("app.services.assessment.search_knowledge", return_value=[]),
        ):
            result = evaluate_node_with_llm(
                db,
                user_id=9,
                node_id=node.id,
                quiz_results=[{
                    "question": "线性回归损失函数?",
                    "student_answer": "A",
                    "correct_answer": "B",
                    "is_correct": True,
                }],
            )

        assert "error" not in result
        assert result["passed"] is False
        assert captured[0]["quiz_results"][0]["is_correct"] is False
        assert captured[0]["quiz_results"][0]["correct_answer"] == "B"


def test_node_evaluation_requires_a_published_quiz_resource():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        _, node = _seed_path(db)

        with patch(
            "app.services.assessment.NodeEvaluationAgent.run",
            side_effect=AssertionError("agent must not run without quiz data"),
        ):
            result = evaluate_node_with_llm(
                db,
                user_id=9,
                node_id=node.id,
                quiz_results=[{"question": "q", "student_answer": "a", "is_correct": True}],
            )

        assert result["status"] == "quiz_missing"
        assert result["error"]


def test_node_evaluation_rejects_empty_quiz_results():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        _, node = _seed_path(db)
        _add_quiz(db, node.knowledge_node_id, [{"question": "q", "answer": "a"}])

        with patch(
            "app.services.assessment.NodeEvaluationAgent.run",
            side_effect=AssertionError("agent must not run without quiz answers"),
        ):
            result = evaluate_node_with_llm(db, user_id=9, node_id=node.id, quiz_results=[])

        assert result["status"] == "quiz_required"
        assert result["error"]


def test_node_evaluation_marks_questions_not_in_stored_quiz_as_incorrect():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        _, node = _seed_path(db)
        _add_quiz(db, node.knowledge_node_id, [{"question": "真实题目", "answer": "A"}])
        captured: list[dict] = []

        with (
            patch("app.services.assessment.NodeEvaluationAgent.run", new=_fake_agent(captured)),
            patch("app.services.assessment._get_node_name", return_value="Linear Regression"),
            patch("app.services.assessment.search_knowledge", return_value=[]),
        ):
            evaluate_node_with_llm(
                db,
                user_id=9,
                node_id=node.id,
                quiz_results=[{
                    "question": "伪造题目",
                    "student_answer": "A",
                    "correct_answer": "A",
                    "is_correct": True,
                }],
            )

        assert captured[0]["quiz_results"][0]["is_correct"] is False


def test_branch_evaluation_regrades_quiz_results_from_stored_quiz():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        _, node = _seed_path(db, status="branching")
        _add_quiz(db, node.knowledge_node_id, [{"question": "梯度方向?", "answer": "下降"}])
        branch = LearningPathBranch(node_id=node.id, status="pending", reason='{"weak_points":["gradient"]}')
        db.add(branch)
        db.commit()
        captured: list[dict] = []

        with (
            patch("app.services.assessment.NodeEvaluationAgent.run", new=_fake_agent(captured)),
            patch("app.services.assessment._get_node_name", return_value="Linear Regression"),
            patch("app.services.assessment.search_knowledge", return_value=[]),
        ):
            result = evaluate_branch_with_llm(
                db,
                user_id=9,
                branch_id=branch.id,
                quiz_results=[{
                    "question": "梯度方向?",
                    "student_answer": "上升",
                    "correct_answer": "下降",
                    "is_correct": True,
                }],
            )

        assert "error" not in result
        assert captured[0]["quiz_results"][0]["is_correct"] is False
        assert captured[0]["quiz_results"][0]["correct_answer"] == "下降"


def test_node_evaluation_treats_unanswered_questions_as_incorrect():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        _, node = _seed_path(db)
        _add_quiz(db, node.knowledge_node_id, [
            {"question": "Q1", "answer": "A"},
            {"question": "Q2", "answer": "B"},
        ])
        captured: list[dict] = []

        with (
            patch("app.services.assessment.NodeEvaluationAgent.run", new=_fake_agent(captured)),
            patch("app.services.assessment._get_node_name", return_value="Linear Regression"),
            patch("app.services.assessment.search_knowledge", return_value=[]),
        ):
            evaluate_node_with_llm(
                db,
                user_id=9,
                node_id=node.id,
                quiz_results=[{
                    "question": "Q1",
                    "student_answer": "A",
                    "correct_answer": "A",
                    "is_correct": True,
                }],
            )

        verified = captured[0]["quiz_results"]
        assert len(verified) == 2
        assert verified[1]["student_answer"] == ""
        assert verified[1]["is_correct"] is False


def test_path_evaluate_service_rejects_reinforce_without_assessment():
    from app.services.path_planner import evaluate_node as evaluate_path_node

    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        _, node = _seed_path(db)

        result = evaluate_path_node(db, user_id=9, node_id=node.id, result="need_reinforce")

        assert result["status"] == "invalid_result"
        assert db.query(LearningPathBranch).count() == 0
