"""已通过的下游节点不能被回退为进行中。"""

"""路径状态与资源元数据的一致性。"""

import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.database import Base
from app.models.learning_path import LearningPath, LearningPathBranch, LearningPathNode
from app.services.path_planner import _pass_node

def _seed_path(db: Session, statuses: list[str]):
    path = LearningPath(user_id=9, course_id=2, status="active")
    db.add(path)
    db.flush()
    nodes = [
        LearningPathNode(
            path_id=path.id,
            knowledge_node_id=node_id,
            order_index=index,
            status=status,
        )
        for index, (node_id, status) in enumerate(zip(("a", "b", "c"), statuses, strict=True))
    ]
    db.add_all(nodes)
    db.commit()
    return path, nodes


def test_passing_node_does_not_reactivate_already_passed_downstream_node():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        path, nodes = _seed_path(db, ["passed", "passed", "locked"])
        graph = {"nodes": [{"id": "a"}, {"id": "b"}, {"id": "c"}], "edges": []}

        with (
            patch("app.services.path_planner.get_graph_data", return_value=graph),
            patch("app.services.path_planner._refresh_goal_coverage", return_value={}),
        ):
            _pass_node(db, user_id=9, node=nodes[0], path=path)

        db.refresh(nodes[1])
        db.refresh(nodes[2])

    assert nodes[1].status == "passed"
    assert nodes[2].status == "active"


def test_passing_node_does_not_reactivate_already_passed_downstream_node():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        path, nodes = _seed_path(db, ["passed", "passed", "locked"])
        graph = {"nodes": [{"id": "a"}, {"id": "b"}, {"id": "c"}], "edges": []}

        with (
            patch("app.services.path_planner.get_graph_data", return_value=graph),
            patch("app.services.path_planner._refresh_goal_coverage", return_value={}),
        ):
            _pass_node(db, user_id=9, node=nodes[0], path=path)

        db.refresh(nodes[1])
        db.refresh(nodes[2])

    assert nodes[1].status == "passed"
    assert nodes[2].status == "active"
