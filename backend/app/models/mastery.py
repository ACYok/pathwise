from datetime import datetime

from sqlalchemy import DateTime, Float, Integer, String, Text, UniqueConstraint, func, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class StudentKnowledgeMastery(Base):
    __tablename__ = "student_knowledge_mastery"
    __table_args__ = (
        UniqueConstraint("user_id", "knowledge_node_id", name="uq_student_knowledge_mastery_user_node"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    course_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    knowledge_node_id: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    mastery_score: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(String(20), default="not_started")
    mastery_level: Mapped[str] = mapped_column(String(20), default="not_started")
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    source: Mapped[str] = mapped_column(String(30), default="assessment")
    evidence: Mapped[str | None] = mapped_column(Text, nullable=True)
    concept_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    detail_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    application_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    bkt_p_known: Mapped[float] = mapped_column(Float, default=0.3)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())


def ensure_mastery_schema(engine: Engine) -> None:
    inspector = inspect(engine)
    if "student_knowledge_mastery" not in inspector.get_table_names():
        return

    existing = {column["name"] for column in inspector.get_columns("student_knowledge_mastery")}
    dialect = engine.dialect.name
    statements = []
    if "mastery_score" not in existing:
        statements.append(("ALTER TABLE student_knowledge_mastery ADD COLUMN mastery_score FLOAT", None))
    if "status" not in existing:
        statements.append(("ALTER TABLE student_knowledge_mastery ADD COLUMN status VARCHAR(20)", None))
    if "mastery_level" not in existing:
        statements.append(("ALTER TABLE student_knowledge_mastery ADD COLUMN mastery_level VARCHAR(20) NOT NULL DEFAULT 'not_started'", None))
    if "score" not in existing:
        statements.append(("ALTER TABLE student_knowledge_mastery ADD COLUMN score FLOAT", None))
    if "source" not in existing:
        statements.append(("ALTER TABLE student_knowledge_mastery ADD COLUMN source VARCHAR(30) NOT NULL DEFAULT 'assessment'", None))
    if "evidence" not in existing:
        statements.append(("ALTER TABLE student_knowledge_mastery ADD COLUMN evidence TEXT", None))
    if "concept_score" not in existing:
        statements.append(("ALTER TABLE student_knowledge_mastery ADD COLUMN concept_score FLOAT", None))
    if "detail_score" not in existing:
        statements.append(("ALTER TABLE student_knowledge_mastery ADD COLUMN detail_score FLOAT", None))
    if "application_score" not in existing:
        statements.append(("ALTER TABLE student_knowledge_mastery ADD COLUMN application_score FLOAT", None))
    if "attempts" not in existing:
        statements.append(("ALTER TABLE student_knowledge_mastery ADD COLUMN attempts INTEGER", None))
    if "last_score" not in existing:
        statements.append(("ALTER TABLE student_knowledge_mastery ADD COLUMN last_score INTEGER", None))
    if "bkt_p_known" not in existing:
        statements.append(("ALTER TABLE student_knowledge_mastery ADD COLUMN bkt_p_known FLOAT", None))
    if "created_at" not in existing:
        if dialect == "mysql":
            statements.append(("ALTER TABLE student_knowledge_mastery ADD COLUMN created_at DATETIME DEFAULT CURRENT_TIMESTAMP", None))
        else:
            statements.append(("ALTER TABLE student_knowledge_mastery ADD COLUMN created_at DATETIME", None))

    if dialect == "mysql":
        if "mastery_level" in existing:
            statements.append(("ALTER TABLE student_knowledge_mastery MODIFY COLUMN mastery_level VARCHAR(20) NOT NULL DEFAULT 'not_started'", None))
        if "source" in existing:
            statements.append(("ALTER TABLE student_knowledge_mastery MODIFY COLUMN source VARCHAR(30) NOT NULL DEFAULT 'assessment'", None))

    with engine.begin() as conn:
        for sql, params in statements:
            conn.execute(text(sql), params or {})
        if "score" in existing:
            conn.execute(text("""
                UPDATE student_knowledge_mastery
                SET mastery_score = COALESCE(mastery_score, score, 0)
            """))
        else:
            conn.execute(text("""
                UPDATE student_knowledge_mastery
                SET mastery_score = COALESCE(mastery_score, 0)
            """))
        if "mastery_level" in existing:
            conn.execute(text("""
                UPDATE student_knowledge_mastery
                SET status = COALESCE(status, mastery_level, 'not_started'),
                    mastery_level = COALESCE(mastery_level, status, 'not_started')
            """))
        else:
            conn.execute(text("""
                UPDATE student_knowledge_mastery
                SET status = COALESCE(status, 'not_started')
            """))
        conn.execute(text("""
            UPDATE student_knowledge_mastery
            SET attempts = COALESCE(attempts, 0)
        """))
        conn.execute(text("""
            UPDATE student_knowledge_mastery
            SET bkt_p_known = COALESCE(bkt_p_known, 0.3)
        """))
        if "source" in existing:
            conn.execute(text("""
                UPDATE student_knowledge_mastery
                SET source = COALESCE(source, 'assessment')
            """))
        if "score" in existing:
            conn.execute(text("""
                UPDATE student_knowledge_mastery
                SET score = COALESCE(score, mastery_score, 0)
            """))
        if "created_at" not in existing:
            conn.execute(text("""
                UPDATE student_knowledge_mastery
                SET created_at = COALESCE(created_at, updated_at)
            """))
