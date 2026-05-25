"""学习路径相关 ORM 模型。"""

from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, func

from app.core.database import Base


class LearningPath(Base):
    __tablename__ = "learning_path"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, nullable=False, index=True)
    course_id = Column(Integer, nullable=False, index=True)
    knowledge_base_id = Column(Integer, nullable=True)
    status = Column(String(20), default="active")  # active / completed / archived
    created_at = Column(DateTime, server_default=func.now())


class LearningPathNode(Base):
    __tablename__ = "learning_path_node"

    id = Column(Integer, primary_key=True, autoincrement=True)
    path_id = Column(Integer, ForeignKey("learning_path.id"), nullable=False, index=True)
    knowledge_node_id = Column(String(200), nullable=False)  # Neo4j KnowledgeNode.node_id
    order_index = Column(Integer, nullable=False)
    status = Column(String(20), default="locked")  # locked/active/evaluating/passed/branch_passed/completed
    suggested_duration_minutes = Column(Integer, default=30)
    unlocked_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)


class LearningPathBranch(Base):
    __tablename__ = "learning_path_branch"

    id = Column(Integer, primary_key=True, autoincrement=True)
    node_id = Column(Integer, ForeignKey("learning_path_node.id"), nullable=False, index=True)
    reason = Column(Text, nullable=True)
    status = Column(String(20), default="pending")  # pending / completed
    created_at = Column(DateTime, server_default=func.now())


class StudentCourseProgress(Base):
    __tablename__ = "student_course_progress"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, nullable=False)
    course_id = Column(Integer, nullable=False)
    current_node_id = Column(Integer, nullable=True)
    completed_nodes_count = Column(Integer, default=0)
    total_nodes_count = Column(Integer, default=0)
    status = Column(String(20), default="not_started")  # not_started / in_progress / completed
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
