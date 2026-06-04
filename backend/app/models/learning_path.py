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
    candidate_nodes_json = Column(Text, nullable=True)  # 候选节点池 JSON（尚未创建为 learning_path_node 的节点）
    path_version = Column(Integer, default=1)  # 路径版本号，每次调整递增
    created_at = Column(DateTime, server_default=func.now())


class LearningPathNode(Base):
    __tablename__ = "learning_path_node"

    id = Column(Integer, primary_key=True, autoincrement=True)
    path_id = Column(Integer, ForeignKey("learning_path.id"), nullable=False, index=True)
    knowledge_node_id = Column(String(200), nullable=False)  # Neo4j KnowledgeNode.node_id
    order_index = Column(Integer, nullable=False)
    status = Column(String(20), default="locked")  # locked/active/evaluating/passed/branch_passed/completed
    suggested_duration_minutes = Column(Integer, default=30)
    node_source = Column(String(20), default="initial")  # initial / adjusted / reinforced
    depth = Column(String(20), default="standard")  # basic / standard / deep
    adjustment_reason = Column(Text, nullable=True)  # 动态调整原因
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


class PathAdjustmentLog(Base):
    """路径调整历史记录。"""
    __tablename__ = "path_adjustment_log"

    id = Column(Integer, primary_key=True, autoincrement=True)
    path_id = Column(Integer, ForeignKey("learning_path.id"), nullable=False, index=True)
    trigger_node_id = Column(Integer, nullable=True)  # 触发调整的节点评估 ID
    trigger_event = Column(String(30), nullable=False)  # node_passed / branch_passed
    adjustments_json = Column(Text, nullable=False)  # 调整内容 JSON
    summary = Column(Text, nullable=True)  # 调整摘要
    path_version = Column(Integer, nullable=False)  # 调整后的版本号
    created_at = Column(DateTime, server_default=func.now())
