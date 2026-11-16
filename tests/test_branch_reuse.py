"""补强分支复用同一副本。"""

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
from app.services.assessment import evaluate_node_with_llm


def test_failed_evaluation_reuses_existing_pending_branch():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        path = LearningPath(user_id=9, course_id=2, status="active")
        db.add(path)
        db.flush()
        node = LearningPathNode(
            path_id=path.id,
            knowledge_node_id="gradient-descent",
            order_index=0,
            status="active",
        )
        db.add(node)
        db.flush()
        db.add(LearningPathBranch(
            node_id=node.id,
            status="pending",
            reason=json.dumps({
                "weak_points": ["old"],
                "recommendation": "old",
                "rounds": [{"round": 1, "score": 40, "weak_points": ["old"], "recommendation": "old"}],
            }),
        ))
        db.add(ResourceItem(
            user_id=9,
            knowledge_node_id="gradient-descent",
            course_id=2,
            resource_type="quiz",
            title="练习题",
            content=json.dumps({"questions": [{"question": "q", "answer": "a"}]}),
            status="published",
        ))
        db.commit()

        async def fake_run(self, agent_input):
            class Result:
                class Status:
                    value = "done"

                status = Status()
                data = {
                    "passed": False,
                    "score": 45,
                    "dimension_scores": {"overall_mastery": 45},
                    "understanding_summary": "继续补强",
                    "weak_points": ["learning rate"],
                    "recommendation": "review",
                }

            return Result()

        with (
            patch("app.services.assessment.NodeEvaluationAgent.run", new=fake_run),
            patch("app.services.assessment._get_node_name", return_value="Gradient Descent"),
            patch("app.services.assessment.search_knowledge", return_value=[]),
        ):
            result = evaluate_node_with_llm(
                db,
                user_id=9,
                node_id=node.id,
                quiz_results=[{"question": "q", "student_answer": "a"}],
            )

        branches = db.query(LearningPathBranch).filter_by(node_id=node.id).all()
        reason = json.loads(branches[0].reason)

    assert result["passed"] is False
    assert len(branches) == 1
    assert result["branch_id"] == branches[0].id
    assert len(reason["rounds"]) == 2
