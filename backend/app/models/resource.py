"""资源生成相关 ORM 模型。

resource_task：资源生成任务
resource_item：生成的资源实体
"""

from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, func, inspect, text
from sqlalchemy.dialects.mysql import JSON

from app.core.database import Base


class ResourceTask(Base):
    __tablename__ = "resource_task"

    id = Column(Integer, primary_key=True, autoincrement=True)
    knowledge_node_id = Column(String(200), nullable=False, index=True)  # Neo4j KnowledgeNode.node_id
    course_id = Column(Integer, nullable=False, default=1, index=True)
    resource_type = Column(String(20), nullable=False)  # doc/mindmap/quiz/reading/video/code
    status = Column(String(20), default="pending")  # pending/running/completed/error
    error_msg = Column(Text, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    completed_at = Column(DateTime, nullable=True)


class ResourceItem(Base):
    __tablename__ = "resource_item"

    id = Column(Integer, primary_key=True, autoincrement=True)
    task_id = Column(Integer, ForeignKey("resource_task.id"), nullable=True)
    knowledge_node_id = Column(String(200), nullable=False, index=True)
    course_id = Column(Integer, nullable=False, default=1)
    knowledge_base_id = Column(Integer, nullable=True)
    material_id = Column(Integer, nullable=True)
    chunk_id = Column(Integer, nullable=True)
    resource_type = Column(String(20), nullable=False)
    difficulty = Column(String(20), default="medium")
    title = Column(String(500), nullable=False)
    content = Column(Text, nullable=True)
    file_path = Column(String(1000), nullable=True)
    metadata_json = Column(JSON, nullable=True)
    version = Column(Integer, default=1)
    source_model = Column(String(100), default="deepseek-chat")
    status = Column(String(20), default="draft")
    created_at = Column(DateTime, server_default=func.now())


def ensure_resource_schema(engine):
    """Add resource-task course scoping for databases created before this column existed."""
    inspector = inspect(engine)
    if "resource_task" not in inspector.get_table_names():
        return

    columns = {column["name"] for column in inspector.get_columns("resource_task")}
    if "course_id" in columns:
        return

    dialect = engine.dialect.name
    column_type = "INT" if dialect == "mysql" else "INTEGER"
    with engine.begin() as conn:
        conn.execute(text(
            f"ALTER TABLE resource_task ADD COLUMN course_id {column_type} NOT NULL DEFAULT 1"
        ))
        try:
            conn.execute(text("CREATE INDEX ix_resource_task_course_id ON resource_task (course_id)"))
        except Exception:
            pass
