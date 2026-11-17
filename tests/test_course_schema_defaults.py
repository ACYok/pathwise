"""模型列默认值必须同时存在于数据库侧（server_default）。

MySQL 迁移以 NOT NULL DEFAULT 建列，绕过 ORM 的写入（脚本、手工 SQL）依赖数据库默认值；
模型只写 Python 侧 default 会在 create_all 后留下无默认值的 NOT NULL 列。
"""

import sys
from pathlib import Path

from sqlalchemy import create_engine, text

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.database import Base  # noqa: E402  先插 sys.path 再导入 app 模块


def test_model_server_defaults_allow_raw_insert():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO course (name) VALUES ('X')"))
        course_row = conn.execute(text("SELECT visibility, status FROM course")).one()
        conn.execute(
            text("INSERT INTO user (username, hashed_password, is_active) VALUES ('u', 'x', 1)")
        )
        user_row = conn.execute(text("SELECT id, role FROM user WHERE username = 'u'")).one()
        course_id = conn.execute(text("SELECT id FROM course WHERE name = 'X'")).scalar_one()
        conn.execute(
            text(
                "INSERT INTO student_course_enrollment (user_id, course_id) "
                "VALUES (:user_id, :course_id)"
            ),
            {"user_id": user_row.id, "course_id": course_id},
        )
        enrollment_row = conn.execute(
            text("SELECT role, status FROM student_course_enrollment")
        ).one()

    assert tuple(course_row) == ("private", "draft")
    assert user_row.role == "student"
    assert tuple(enrollment_row) == ("learner", "active")
