"""画像二次采集必须保留抽取缺失的字段。"""

import sys
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.database import Base
from app.models.student_profile import StudentProfile
from app.services.chat import _save_profile


def _seed_profile(db: Session) -> StudentProfile:
    profile = StudentProfile(
        user_id=9,
        major="计算机科学",
        grade="大二",
        knowledge_base="Python 与线性代数",
        learning_goal="掌握机器学习基础",
        learning_pace="medium",
        cognitive_style="visual",
        weak_points="梯度下降",
        resource_preference="偏好视频",
        status="completed",
    )
    db.add(profile)
    db.commit()
    db.refresh(profile)
    return profile


def test_partial_profile_update_preserves_existing_fields():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        profile = _seed_profile(db)

        _save_profile(db, user_id=9, data={"major": "软件工程"})
        db.refresh(profile)

        assert profile.major == "软件工程"
        assert profile.grade == "大二"
        assert profile.knowledge_base == "Python 与线性代数"
        assert profile.learning_goal == "掌握机器学习基础"
        assert profile.weak_points == "梯度下降"
        assert profile.resource_preference == "偏好视频"


def test_empty_extraction_values_do_not_erase_existing_fields():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        profile = _seed_profile(db)

        _save_profile(db, user_id=9, data={"major": "", "weak_points": None})
        db.refresh(profile)

        assert profile.major == "计算机科学"
        assert profile.weak_points == "梯度下降"


def test_complete_profile_update_overwrites_all_provided_fields():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        profile = _seed_profile(db)

        _save_profile(db, user_id=9, data={
            "major": "人工智能",
            "grade": "研一",
            "knowledge_base": "概率论与优化",
            "learning_goal": "完成课程项目",
            "learning_pace": "fast",
            "cognitive_style": "textual",
            "weak_points": "贝叶斯推断",
            "resource_preference": "偏好文档",
        })
        db.refresh(profile)

        assert profile.major == "人工智能"
        assert profile.grade == "研一"
        assert profile.knowledge_base == "概率论与优化"
        assert profile.learning_goal == "完成课程项目"
        assert profile.weak_points == "贝叶斯推断"
