import sys
from datetime import datetime, timedelta
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.database import Base
from app.models.assessment import CourseLearningAssessment
from app.models.course_material import CourseMaterial
from app.models.knowledge_point import CourseKnowledgePoint
from app.models.learning_path import LearningPath, LearningPathNode, StudentCourseProgress
from app.models.mastery import StudentKnowledgeMastery
from app.models.student_profile import Course, StudentProfile
from app.models.study_session import StudySession
from app.services.dashboard import get_dashboard, save_daily_goal


def test_dashboard_aggregates_real_learning_data_and_persists_goal():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    now = datetime(2026, 6, 12, 12, 0, 0)

    with Session(engine) as db:
        db.add(Course(id=1, name="机器学习", status="active"))
        db.add(StudentProfile(user_id=7, status="completed", learning_pace="40 分钟"))
        db.add(CourseMaterial(
            course_id=1,
            file_name="ml.pdf",
            file_path="/tmp/ml.pdf",
            file_type="pdf",
            file_size=100,
            status="completed",
        ))
        db.add(CourseKnowledgePoint(
            id=11,
            course_id=1,
            material_id=1,
            name="线性回归",
            neo4j_node_id="node-linear",
            status="linked",
        ))
        path = LearningPath(user_id=7, course_id=1, status="active")
        db.add(path)
        db.flush()
        db.add_all([
            LearningPathNode(
                path_id=path.id,
                knowledge_node_id="node-linear",
                order_index=1,
                status="passed",
                completed_at=now - timedelta(hours=1),
            ),
            LearningPathNode(
                path_id=path.id,
                knowledge_node_id="node-tree",
                order_index=2,
                status="active",
            ),
        ])
        db.add(StudentCourseProgress(
            user_id=7,
            course_id=1,
            current_node_id=2,
            completed_nodes_count=1,
            total_nodes_count=2,
            status="in_progress",
        ))
        db.add(CourseLearningAssessment(
            user_id=7,
            course_id=1,
            overall_score=82,
            weakness_areas_text='["决策树剪枝"]',
            recommendation_text="继续练习",
            assessed_at=now,
        ))
        db.add(StudentKnowledgeMastery(
            user_id=7,
            course_id=1,
            knowledge_node_id="node-linear",
            mastery_score=0.82,
            status="mastered",
            attempts=1,
        ))
        db.add_all([
            StudySession(
                user_id=7,
                course_id=1,
                duration_seconds=1800,
                created_at=now - timedelta(minutes=40),
            ),
            StudySession(
                user_id=7,
                course_id=1,
                duration_seconds=1200,
                created_at=now - timedelta(days=1),
            ),
        ])
        db.commit()

        data = get_dashboard(db, user_id=7, course_id=1, now=now)

        assert data["course"]["name"] == "机器学习"
        assert data["onboarding"] == {
            "profile_complete": True,
            "material_uploaded": True,
            "graph_built": True,
            "path_planned": True,
        }
        assert data["progress"]["completed_nodes_count"] == 1
        assert data["active_node"]["knowledge_node_name"] == "node-tree"
        assert data["assessment"]["overall_score"] == 82
        assert data["statistics"]["today_seconds"] == 1800
        assert data["statistics"]["week_seconds"] == 3000
        assert data["statistics"]["streak_days"] == 2
        assert data["daily_goal"] == {"target_nodes": 3, "completed_nodes": 1}
        assert any(
            activity["title"] == "完成「线性回归」节点"
            for activity in data["recent_activities"]
        )

        saved = save_daily_goal(db, user_id=7, course_id=1, target_nodes=5)
        refreshed = get_dashboard(db, user_id=7, course_id=1, now=now)

        assert saved["target_nodes"] == 5
        assert refreshed["daily_goal"]["target_nodes"] == 5


def test_dashboard_mastery_counts_are_scoped_to_current_path_nodes():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    now = datetime(2026, 6, 25, 20, 0, 0)

    with Session(engine) as db:
        db.add(Course(id=1, name="Machine Learning", status="active"))
        path = LearningPath(user_id=7, course_id=1, status="active")
        db.add(path)
        db.flush()
        db.add_all([
            LearningPathNode(path_id=path.id, knowledge_node_id="node-1", order_index=1, status="passed", completed_at=now),
            LearningPathNode(path_id=path.id, knowledge_node_id="node-2", order_index=2, status="passed", completed_at=now),
            LearningPathNode(path_id=path.id, knowledge_node_id="node-3", order_index=3, status="passed", completed_at=now),
            LearningPathNode(path_id=path.id, knowledge_node_id="node-4", order_index=4, status="active"),
            LearningPathNode(path_id=path.id, knowledge_node_id="node-5", order_index=5, status="locked"),
            StudentCourseProgress(
                user_id=7,
                course_id=1,
                current_node_id=4,
                completed_nodes_count=3,
                total_nodes_count=5,
                status="in_progress",
            ),
        ])
        db.add_all([
            StudentKnowledgeMastery(user_id=7, course_id=1, knowledge_node_id="node-4", status="weak", mastery_score=0.2),
            StudentKnowledgeMastery(user_id=7, course_id=1, knowledge_node_id="extra-1", status="mastered", mastery_score=0.9),
            StudentKnowledgeMastery(user_id=7, course_id=1, knowledge_node_id="extra-2", status="mastered", mastery_score=0.9),
            StudentKnowledgeMastery(user_id=7, course_id=1, knowledge_node_id="extra-3", status="mastered", mastery_score=0.9),
            StudentKnowledgeMastery(user_id=7, course_id=1, knowledge_node_id="extra-4", status="mastered", mastery_score=0.9),
            StudentKnowledgeMastery(user_id=7, course_id=1, knowledge_node_id="extra-5", status="mastered", mastery_score=0.9),
            StudentKnowledgeMastery(user_id=7, course_id=1, knowledge_node_id="extra-6", status="mastered", mastery_score=0.9),
        ])
        db.commit()

        data = get_dashboard(db, user_id=7, course_id=1, now=now)

        assert data["progress"]["completed_nodes_count"] == 3
        assert data["progress"]["total_nodes_count"] == 5
        assert data["mastery"]["mastered"] == 3
        assert data["mastery"]["weak"] == 1
        assert data["mastery"]["learning"] == 1
