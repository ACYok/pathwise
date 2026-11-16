"""路径调整保留既有节点，补强分支复用同一副本。"""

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
from app.services.path_planner import apply_path_adjustments


def test_path_adjustment_keeps_locked_nodes_missing_from_remaining_plan():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        path = LearningPath(user_id=9, course_id=2, status="active")
        db.add(path)
        db.flush()
        db.add_all([
            LearningPathNode(path_id=path.id, knowledge_node_id="passed-node", order_index=0, status="passed"),
            LearningPathNode(path_id=path.id, knowledge_node_id="locked-b", order_index=1, status="locked"),
            LearningPathNode(path_id=path.id, knowledge_node_id="locked-c", order_index=2, status="locked"),
        ])
        db.commit()

        graph = {
            "nodes": [
                {"id": "locked-b", "name": "B"},
                {"id": "locked-c", "name": "C"},
                {"id": "locked-d", "name": "D"},
            ],
            "edges": [],
        }
        with patch("app.services.path_planner.get_graph_data", return_value=graph):
            apply_path_adjustments(
                db,
                path,
                adjustments=[],
                remaining_nodes=[
                    {"knowledge_node_id": "locked-d"},
                    {"knowledge_node_id": "locked-b"},
                ],
                new_version=2,
            )

        nodes = db.query(LearningPathNode).filter_by(path_id=path.id).all()
        by_id = {node.knowledge_node_id: node for node in nodes}

    assert set(by_id) == {"passed-node", "locked-b", "locked-c", "locked-d"}
    assert by_id["locked-b"].status == "locked"
    assert by_id["locked-c"].status == "locked"
