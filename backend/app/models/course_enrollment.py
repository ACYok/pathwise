"""课程选课关系模型。"""

from datetime import datetime

from sqlalchemy import DateTime, Integer, String, UniqueConstraint, func, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class StudentCourseEnrollment(Base):
    __tablename__ = "student_course_enrollment"
    __table_args__ = (
        UniqueConstraint("user_id", "course_id", name="uq_student_course_enrollment_user_course"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    course_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    role: Mapped[str] = mapped_column(String(20), default="learner", server_default="learner")  # owner / learner
    status: Mapped[str] = mapped_column(String(20), default="active", server_default="active")  # active / left
    enrolled_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    last_accessed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


def ensure_course_enrollment_schema(engine: Engine) -> None:
    """Create the enrollment table and patch missing columns for older databases."""
    inspector = inspect(engine)
    if "student_course_enrollment" not in inspector.get_table_names():
        StudentCourseEnrollment.__table__.create(bind=engine, checkfirst=True)
        return

    columns = {column["name"] for column in inspector.get_columns("student_course_enrollment")}
    dialect = engine.dialect.name
    int_type = "INT" if dialect == "mysql" else "INTEGER"
    statements = []
    if "user_id" not in columns:
        statements.append(f"ALTER TABLE student_course_enrollment ADD COLUMN user_id {int_type} NOT NULL")
    if "course_id" not in columns:
        statements.append(f"ALTER TABLE student_course_enrollment ADD COLUMN course_id {int_type} NOT NULL")
    if "role" not in columns:
        statements.append("ALTER TABLE student_course_enrollment ADD COLUMN role VARCHAR(20) NOT NULL DEFAULT 'learner'")
    if "status" not in columns:
        statements.append("ALTER TABLE student_course_enrollment ADD COLUMN status VARCHAR(20) NOT NULL DEFAULT 'active'")
    if "enrolled_at" not in columns:
        statements.append("ALTER TABLE student_course_enrollment ADD COLUMN enrolled_at DATETIME")
    if "last_accessed_at" not in columns:
        statements.append("ALTER TABLE student_course_enrollment ADD COLUMN last_accessed_at DATETIME")

    with engine.begin() as conn:
        for statement in statements:
            conn.execute(text(statement))
