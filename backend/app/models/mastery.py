from datetime import datetime

from sqlalchemy import DateTime, Float, Integer, String, UniqueConstraint, func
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
    concept_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    detail_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    application_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    bkt_p_known: Mapped[float] = mapped_column(Float, default=0.3)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())
