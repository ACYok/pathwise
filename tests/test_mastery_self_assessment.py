import sys
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.database import Base
from app.models.mastery import StudentKnowledgeMastery
from app.services.mastery import get_self_assessment_status, save_self_assessment


def test_save_self_assessment_updates_mastery_before_path_planning():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        result = save_self_assessment(
            db,
            user_id=7,
            course_id=3,
            items=[
                {
                    "knowledge_node_id": "logistic-regression",
                    "level": "mastered",
                    "confidence": 4,
                },
                {
                    "knowledge_node_id": "gradient-descent",
                    "level": "weak",
                    "confidence": 2,
                },
            ],
        )

        rows = db.query(StudentKnowledgeMastery).order_by(StudentKnowledgeMastery.knowledge_node_id).all()

    assert result["assessed_count"] == 2
    assert result["status"] == "ready_for_path_planning"
    assert [(row.knowledge_node_id, row.status, row.source) for row in rows] == [
        ("gradient-descent", "weak", "self_assessment"),
        ("logistic-regression", "mastered", "self_assessment"),
    ]
    assert rows[0].mastery_score == 0.35
    assert rows[1].mastery_score == 0.9
    assert rows[1].evidence == "Self assessment: mastered; confidence=4"


def test_self_assessment_status_reports_missing_graph_nodes():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    graph_data = {
        "nodes": [
            {"id": "logistic-regression", "name": "逻辑回归", "category": "algorithm"},
            {"id": "gradient-descent", "name": "梯度下降", "category": "algorithm"},
        ],
        "edges": [],
    }

    with Session(engine) as db:
        save_self_assessment(
            db,
            user_id=7,
            course_id=3,
            items=[{"knowledge_node_id": "logistic-regression", "level": "basic"}],
        )
        status = get_self_assessment_status(db, user_id=7, course_id=3, graph_data=graph_data)

    assert status["assessed_count"] == 1
    assert status["total_count"] == 2
    assert status["complete"] is False
    assert [item["knowledge_node_id"] for item in status["missing_items"]] == ["gradient-descent"]
