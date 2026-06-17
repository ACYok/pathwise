import sys
from datetime import datetime
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.database import Base
from app.models.assessment import CourseLearningAssessment
from app.models.knowledge_point import CourseKnowledgePoint
from app.models.learning_path import LearningPath, StudentCourseProgress
from app.models.mastery import StudentKnowledgeMastery, ensure_mastery_schema
from app.models.student_profile import StudentProfile
from app.models.study_session import StudySession
from app.services.profile_dashboard import (
    create_goal,
    delete_goal,
    get_profile_dashboard,
    update_goal,
)


def test_profile_dashboard_uses_real_mastery_and_persists_goals():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    now = datetime(2026, 6, 12, 10, 0, 0)

    with Session(engine) as db:
        db.add(StudentProfile(
            user_id=7,
            major="计算机科学与技术",
            grade="大三",
            learning_goal="掌握机器学习核心算法",
            learning_pace="每周 10 小时",
            resource_preference="代码实践、练习题",
            status="completed",
        ))
        db.add_all([
            CourseKnowledgePoint(
                id=1,
                course_id=1,
                material_id=1,
                name="线性回归",
                category="theory",
                neo4j_node_id="linear-regression",
            ),
            CourseKnowledgePoint(
                id=2,
                course_id=1,
                material_id=1,
                name="决策树剪枝",
                category="algorithm",
                neo4j_node_id="tree-pruning",
            ),
        ])
        path = LearningPath(user_id=7, course_id=1, status="active")
        db.add(path)
        db.flush()
        db.add(StudentCourseProgress(
            user_id=7,
            course_id=1,
            completed_nodes_count=2,
            total_nodes_count=5,
            status="in_progress",
        ))
        db.add_all([
            StudentKnowledgeMastery(
                user_id=7,
                course_id=1,
                knowledge_node_id="linear-regression",
                mastery_score=0.82,
                status="mastered",
                concept_score=0.84,
                detail_score=0.76,
                application_score=0.72,
                attempts=1,
            ),
            StudentKnowledgeMastery(
                user_id=7,
                course_id=1,
                knowledge_node_id="tree-pruning",
                mastery_score=0.46,
                status="weak",
                concept_score=0.51,
                detail_score=0.42,
                application_score=0.35,
                attempts=3,
            ),
        ])
        db.add(CourseLearningAssessment(
            user_id=7,
            course_id=1,
            overall_score=68,
            dimension_scores_json='{"concept_understanding": 68}',
            strength_areas_text='["Python 基础"]',
            weakness_areas_text='["决策树剪枝"]',
            recommendation_text="先复习剪枝原理，再完成代码实验。",
            assessed_at=now,
        ))
        db.add_all([
            StudySession(
                user_id=7,
                course_id=1,
                duration_seconds=1800,
                created_at=now,
            ),
            StudySession(
                user_id=7,
                course_id=1,
                duration_seconds=1200,
                created_at=datetime(2026, 6, 11, 9, 0, 0),
            ),
        ])
        db.commit()

        created = create_goal(
            db,
            user_id=7,
            course_id=1,
            title="完成决策树专题",
            note="本周完成",
        )
        data = get_profile_dashboard(db, user_id=7, course_id=1)

        assert data["summary"]["progress_percent"] == 40
        assert data["summary"]["study_days"] == 2
        assert data["summary"]["overall_score"] == 68
        assert data["summary"]["practice_score"] == 54
        assert data["radar"]["mastery"] == [0, 82, 46, 0, 0]
        assert data["radar"]["sample_counts"] == [0, 1, 1, 0, 0]
        assert data["weaknesses"][0]["name"] == "决策树剪枝"
        assert data["weaknesses"][0]["mastery"] == 46
        assert data["weaknesses"][0]["attempts"] == 3
        pattern_map = {
            item["label"]: item["percentage"]
            for item in data["error_patterns"]
        }
        assert pattern_map["知识迁移不足"] == 50
        assert pattern_map["实践应用生疏"] == 47
        assert data["suggestion"]["summary"] == "先复习剪枝原理，再完成代码实验。"
        assert any(goal["title"] == "完成决策树专题" for goal in data["goals"])

        updated = update_goal(
            db,
            user_id=7,
            goal_id=created["id"],
            changes={"status": "completed"},
        )
        assert updated is not None
        assert updated["status"] == "completed"
        assert updated["completed_at"] is not None
        assert update_goal(
            db,
            user_id=8,
            goal_id=created["id"],
            changes={"status": "completed"},
        ) is None
        assert delete_goal(db, user_id=7, goal_id=created["id"]) is True
        assert delete_goal(db, user_id=7, goal_id=created["id"]) is False


def test_mastery_schema_check_supports_fresh_schema():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    ensure_mastery_schema(engine)
