"""资源生成复用最新的待执行任务。"""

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
from app.models.resource import ResourceTask
from app.services.resource import generate_resources_background


class DummyDocAgent:
    async def run(self, _input):
        return AgentOutput(
            status=AgentStatus.DONE,
            data={
                "title": "梯度下降讲解",
                "content": "content",
                "resource_type": "doc",
                "metadata": {},
                "source_model": "deepseek-chat",
            },
        )


def test_generation_picks_the_latest_pending_task():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    quality_report = {
        "quality_score": 86,
        "quality_level": "good",
        "quality_evaluation": {"overall_score": 86, "verdict": "pass", "dimensions": {}, "case_ready": True},
    }

    with Session(engine) as db:
        db.add(ResourceTask(
            user_id=9,
            knowledge_node_id="gradient-descent",
            course_id=2,
            resource_type="doc",
            status="pending",
        ))
        db.commit()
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

        tasks = db.query(ResourceTask).order_by(ResourceTask.id).all()

    assert tasks[0].status == "pending"
    assert tasks[-1].status == "completed"
