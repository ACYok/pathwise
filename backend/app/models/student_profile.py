from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text, func, inspect, text
from sqlalchemy.orm import Mapped, mapped_column

from sqlalchemy.engine import Engine

from app.core.database import Base


class StudentProfile(Base):
    __tablename__ = "student_profile"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False, unique=True, index=True)
    major: Mapped[str | None] = mapped_column(String(200), nullable=True)
    grade: Mapped[str | None] = mapped_column(String(50), nullable=True)
    knowledge_base: Mapped[str | None] = mapped_column(Text, nullable=True)
    learning_goal: Mapped[str | None] = mapped_column(Text, nullable=True)
    learning_pace: Mapped[str | None] = mapped_column(String(100), nullable=True)
    cognitive_style: Mapped[str | None] = mapped_column(String(100), nullable=True)
    weak_points: Mapped[str | None] = mapped_column(Text, nullable=True)
    resource_preference: Mapped[str | None] = mapped_column(String(200), nullable=True)
    resource_blueprint_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="draft")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())


class StudentProfileVersion(Base):
    __tablename__ = "student_profile_version"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    profile_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    changes_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[str | None] = mapped_column(String(50), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Course(Base):
    __tablename__ = "course"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


def ensure_student_profile_schema(engine: Engine) -> None:
    """Add profile-stage resource blueprint storage for older databases."""
    inspector = inspect(engine)
    if "student_profile" not in inspector.get_table_names():
        return
    columns = {column["name"] for column in inspector.get_columns("student_profile")}
    if "resource_blueprint_json" in columns:
        return
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE student_profile ADD COLUMN resource_blueprint_json TEXT"))