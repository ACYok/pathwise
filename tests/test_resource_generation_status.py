"""资源生成状态必须等到所有生成任务结束才收敛。"""

import sys
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.database import Base
from app.models.resource import ResourceTask
from app.services.resource import get_generation_status


def test_status_stays_generating_while_another_resource_type_is_running():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        db.add_all([
            ResourceTask(
                knowledge_node_id="gradient-descent",
                course_id=2,
                resource_type="doc",
                status="error",
                error_msg="doc failed",
            ),
            ResourceTask(
                knowledge_node_id="gradient-descent",
                course_id=2,
                resource_type="quiz",
                status="running",
            ),
        ])
        db.commit()

        status = get_generation_status(db, "gradient-descent", 2)

    assert status["status"] == "generating"
    assert status["task_errors"] == {"doc": "doc failed"}
