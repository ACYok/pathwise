from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text, func, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Mapped, mapped_column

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
    owner_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    visibility: Mapped[str] = mapped_column(String(20), default="private", server_default="private")  # private / public
    status: Mapped[str] = mapped_column(String(20), default="draft", server_default="draft")  # draft / published / archived
    # 归档时保存归档前的可见性与状态，恢复时读回并清空；可重复归档/恢复
    previous_visibility: Mapped[str | None] = mapped_column(String(20), nullable=True)
    previous_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())


def ensure_course_schema(engine: Engine) -> None:
    """Add multi-course ownership/visibility columns for older databases."""
    inspector = inspect(engine)
    if "course" not in inspector.get_table_names():
        return

    columns = {column["name"] for column in inspector.get_columns("course")}
    dialect = engine.dialect.name
    int_type = "INT" if dialect == "mysql" else "INTEGER"
    statements = []
    if "owner_user_id" not in columns:
        statements.append(f"ALTER TABLE course ADD COLUMN owner_user_id {int_type} NULL")
    if "visibility" not in columns:
        statements.append("ALTER TABLE course ADD COLUMN visibility VARCHAR(20) NOT NULL DEFAULT 'private'")
    if "updated_at" not in columns:
        if dialect == "mysql":
            statements.append(
                "ALTER TABLE course ADD COLUMN updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"
            )
        else:
            statements.append("ALTER TABLE course ADD COLUMN updated_at DATETIME")
    if "previous_visibility" not in columns:
        statements.append("ALTER TABLE course ADD COLUMN previous_visibility VARCHAR(20) NULL")
    if "previous_status" not in columns:
        statements.append("ALTER TABLE course ADD COLUMN previous_status VARCHAR(20) NULL")

    with engine.begin() as conn:
        for statement in statements:
            conn.execute(text(statement))

    refreshed = inspect(engine)
    index_names = {index["name"] for index in refreshed.get_indexes("course")}
    with engine.begin() as conn:
        if "ix_course_owner_user_id" not in index_names:
            conn.execute(text("CREATE INDEX ix_course_owner_user_id ON course (owner_user_id)"))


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