"""学习路径相关 ORM 模型。"""

from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, UniqueConstraint, func, inspect, text
from sqlalchemy.engine import Engine

from app.core.database import Base


class LearningPath(Base):
    __tablename__ = "learning_path"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, nullable=False, index=True)
    course_id = Column(Integer, nullable=False, index=True)
    knowledge_base_id = Column(Integer, nullable=True)
    status = Column(String(20), default="active")  # active / completed / archived
    candidate_nodes_json = Column(Text, nullable=True)  # 候选节点池 JSON（尚未创建为 learning_path_node 的节点）
    goal_id = Column(Integer, nullable=True, index=True)
    goal_contract_json = Column(Text, nullable=True)
    goal_coverage_json = Column(Text, nullable=True)
    goal_completion_decision = Column(String(30), default="pending")
    path_version = Column(Integer, default=1)  # 路径版本号，每次调整递增
    created_at = Column(DateTime, server_default=func.now())


def ensure_learning_path_schema(engine: Engine) -> None:
    """Add personalization and goal-contract columns for older databases."""
    inspector = inspect(engine)
    table_names = inspector.get_table_names()
    int_type = "INT" if engine.dialect.name == "mysql" else "INTEGER"

    if "learning_path" in table_names:
        inspected_path_columns = inspector.get_columns("learning_path")
        path_columns = {column["name"] for column in inspected_path_columns}
        path_statements = []
        candidate_column = next(
            (column for column in inspected_path_columns if column["name"] == "candidate_nodes_json"),
            None,
        )
        if (
            engine.dialect.name == "mysql"
            and candidate_column is not None
            and str(candidate_column["type"]).lower() == "text"
        ):
            path_statements.append("ALTER TABLE learning_path MODIFY COLUMN candidate_nodes_json MEDIUMTEXT")
        if "goal_id" not in path_columns:
            path_statements.append(f"ALTER TABLE learning_path ADD COLUMN goal_id {int_type}")
        if "goal_contract_json" not in path_columns:
            path_statements.append("ALTER TABLE learning_path ADD COLUMN goal_contract_json TEXT")
        if "goal_coverage_json" not in path_columns:
            path_statements.append("ALTER TABLE learning_path ADD COLUMN goal_coverage_json TEXT")
        if "goal_completion_decision" not in path_columns:
            path_statements.append("ALTER TABLE learning_path ADD COLUMN goal_completion_decision VARCHAR(30) DEFAULT 'pending'")
        with engine.begin() as conn:
            for statement in path_statements:
                conn.execute(text(statement))

    if "learning_path_node" not in table_names:
        return

    columns = {column["name"] for column in inspector.get_columns("learning_path_node")}
    statements = []
    if "personalization_strategy" not in columns:
        statements.append("ALTER TABLE learning_path_node ADD COLUMN personalization_strategy VARCHAR(30) DEFAULT 'standard'")
    if "resource_plan_json" not in columns:
        statements.append("ALTER TABLE learning_path_node ADD COLUMN resource_plan_json TEXT")
    if "task_profile_json" not in columns:
        statements.append("ALTER TABLE learning_path_node ADD COLUMN task_profile_json TEXT")
    if "personalization_reason" not in columns:
        statements.append("ALTER TABLE learning_path_node ADD COLUMN personalization_reason TEXT")
    if "success_criteria" not in columns:
        statements.append("ALTER TABLE learning_path_node ADD COLUMN success_criteria TEXT")
    if "remediation_strategy" not in columns:
        statements.append("ALTER TABLE learning_path_node ADD COLUMN remediation_strategy TEXT")
    if "priority_score" not in columns:
        statements.append(f"ALTER TABLE learning_path_node ADD COLUMN priority_score {int_type} DEFAULT 50")

    with engine.begin() as conn:
        for statement in statements:
            conn.execute(text(statement))


class LearningPathNode(Base):
    __tablename__ = "learning_path_node"

    id = Column(Integer, primary_key=True, autoincrement=True)
    path_id = Column(Integer, ForeignKey("learning_path.id"), nullable=False, index=True)
    knowledge_node_id = Column(String(200), nullable=False)  # Neo4j KnowledgeNode.node_id
    order_index = Column(Integer, nullable=False)
    status = Column(String(20), default="locked")  # locked/active/evaluating/branching/passed/completed
    suggested_duration_minutes = Column(Integer, default=30)
    node_source = Column(String(20), default="initial")  # initial / adjusted / reinforced
    depth = Column(String(20), default="standard")  # basic / standard / deep
    personalization_strategy = Column(String(30), default="standard")
    resource_plan_json = Column(Text, nullable=True)
    task_profile_json = Column(Text, nullable=True)
    personalization_reason = Column(Text, nullable=True)
    success_criteria = Column(Text, nullable=True)
    remediation_strategy = Column(Text, nullable=True)
    priority_score = Column(Integer, default=50)
    adjustment_reason = Column(Text, nullable=True)  # 动态调整原因
    unlocked_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)


class LearningPathBranch(Base):
    __tablename__ = "learning_path_branch"
    __table_args__ = (
        UniqueConstraint("node_id", name="uq_learning_path_branch_node"),
    )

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
