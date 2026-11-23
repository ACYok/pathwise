"""每个学习节点最多一条补强分支。"""

"""路径状态与资源元数据的一致性。"""

import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.database import Base
from app.models.learning_path import LearningPath, LearningPathBranch, LearningPathNode


def test_branch_table_rejects_duplicate_branch_per_node():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        path = LearningPath(user_id=9, course_id=2, status="active")
        db.add(path)
        db.flush()
        node = LearningPathNode(
            path_id=path.id,
            knowledge_node_id="a",
            order_index=0,
            status="branching",
        )
        db.add(node)
        db.flush()
        db.add(LearningPathBranch(node_id=node.id, status="completed"))
        db.commit()

        db.add(LearningPathBranch(node_id=node.id, status="pending"))
        with pytest.raises(IntegrityError):
            db.commit()
