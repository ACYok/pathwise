"""评估与反馈相关 ORM 模型。

ConversationLog：辅导对话记录
CourseLearningAssessment：课程级评估
FeedbackEvent：反馈事件审计
PathNodeResourceMap：节点-资源绑定
"""

from sqlalchemy import Column, Integer, String, Text, DateTime, func

from app.core.database import Base


class ConversationLog(Base):
    __tablename__ = "conversation_log"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, nullable=False, index=True)
    course_id = Column(Integer, nullable=False, default=1)
    node_id = Column(Integer, nullable=True)
    role = Column(String(20), nullable=False)
    content = Column(Text, nullable=False)
    context_json = Column(Text, nullable=True)
    source_model = Column(String(100), default="deepseek-chat")
    created_at = Column(DateTime, server_default=func.now())


class CourseLearningAssessment(Base):
    __tablename__ = "course_learning_assessment"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, nullable=False, index=True)
    course_id = Column(Integer, nullable=False)
    path_id = Column(Integer, nullable=True)
    overall_score = Column(Integer, nullable=True)
    dimension_scores_json = Column(Text, nullable=True)
    strength_areas_text = Column(Text, nullable=True)
    weakness_areas_text = Column(Text, nullable=True)
    recommendation_text = Column(Text, nullable=True)
    assessed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, server_default=func.now())


class FeedbackEvent(Base):
    __tablename__ = "feedback_event"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, nullable=False, index=True)
    course_id = Column(Integer, nullable=False)
    event_type = Column(String(30), nullable=False)
    node_id = Column(Integer, nullable=True)
    source_data_json = Column(Text, nullable=True)
    result_data_json = Column(Text, nullable=True)
    created_at = Column(DateTime, server_default=func.now())


class PathNodeResourceMap(Base):
    __tablename__ = "path_node_resource_map"

    id = Column(Integer, primary_key=True, autoincrement=True)
    path_node_id = Column(Integer, nullable=False, index=True)
    resource_item_id = Column(Integer, nullable=False, index=True)
    resource_type = Column(String(20), nullable=False)
    created_at = Column(DateTime, server_default=func.now())



class ResourceLearningEvent(Base):
    __tablename__ = "resource_learning_event"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, nullable=False, index=True)
    course_id = Column(Integer, nullable=False, index=True)
    resource_item_id = Column(Integer, nullable=False, index=True)
    knowledge_node_id = Column(String(200), nullable=False, index=True)
    resource_type = Column(String(20), nullable=False)
    event_type = Column(String(30), nullable=False)
    progress_percent = Column(Integer, nullable=True)
    duration_seconds = Column(Integer, nullable=True)
    rating = Column(Integer, nullable=True)
    note = Column(Text, nullable=True)
    occurred_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
