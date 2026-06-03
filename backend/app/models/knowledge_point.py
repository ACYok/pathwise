"""结构化知识点模型。"""

from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class CourseKnowledgePoint(Base):
    """从教材中 LLM 提取的结构化知识点。"""
    __tablename__ = "course_knowledge_point"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    course_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    material_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    chapter_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    name: Mapped[str] = mapped_column(String(300), nullable=False)
    category: Mapped[str | None] = mapped_column(String(50), nullable=True)  # concept/technique/algorithm/theory/tool
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)  # LLM 聚合的 Markdown 摘要
    key_concepts: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON 数组：核心概念
    prerequisites: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON 数组：前置知识
    page_range: Mapped[str | None] = mapped_column(String(50), nullable=True)
    order_index: Mapped[int] = mapped_column(Integer, default=0)
    neo4j_node_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="parsed")  # parsed | linked
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
