"""资源难度元数据应反映路径节点深度。"""

import sys
from pathlib import Path
from unittest.mock import AsyncMock, patch

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.agents.base import AgentOutput
from app.agents.messages import AgentStatus
from app.core.database import Base
from app.models.learning_path import LearningPath, LearningPathNode
from app.models.resource import ResourceItem, ResourceTask
from app.services.resource import generate_resources_background


def test_generated_resource_difficulty_reflects_node_depth():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    class DummyDocAgent:
        difficulty = ""

        async def run(self, agent_input):
            DummyDocAgent.difficulty = agent_input.task_data.get("difficulty", "")
            return AgentOutput(
                status=AgentStatus.DONE,
                data={
                    "title": "梯度下降讲解",
                    "content": "# 梯度下降\n\n按负梯度方向更新参数。",
                    "resource_type": "doc",
                    "metadata": {},
                    "source_model": "deepseek-chat",
                },
            )

    quality_report = {
        "quality_score": 86,
        "quality_level": "good",
        "quality_evaluation": {"overall_score": 86, "verdict": "pass", "dimensions": {}, "case_ready": True},
    }

    with Session(engine) as db:
        path = LearningPath(user_id=9, course_id=2, status="active")
        db.add(path)
        db.flush()
        db.add(LearningPathNode(
            path_id=path.id,
            knowledge_node_id="gradient-descent",
            order_index=0,
            status="active",
            depth="deep",
        ))
        db.add(ResourceTask(
            user_id=9,
            knowledge_node_id="gradient-descent",
            course_id=2,
            resource_type="doc",
            status="pending",
        ))
        db.commit()

        with patch("app.services.resource.SessionLocal", return_value=db), patch(
            "app.services.resource.search_knowledge",
            return_value=[{"content": "梯度下降是一种迭代优化算法。"}],
        ), patch("app.services.resource.AGENT_CLASSES", {"doc": DummyDocAgent}), patch(
            "app.services.resource.evaluate_resource_quality",
            new=AsyncMock(return_value=quality_report),
            create=True,
        ):
            generate_resources_background(
                knowledge_node_id="gradient-descent",
                course_id=2,
                node_name="梯度下降",
                category="algorithm",
                description="",
                resource_types=["doc"],
                user_id=9,
            )

        item = db.query(ResourceItem).filter_by(
            user_id=9,
            knowledge_node_id="gradient-descent",
            course_id=2,
            resource_type="doc",
        ).one()

    assert DummyDocAgent.difficulty == "hard"
    assert item.difficulty == "hard"
