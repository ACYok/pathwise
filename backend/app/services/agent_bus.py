"""Agent 事件总线。

线程安全的跨线程事件传递机制，桥接 Agent 后台线程和 asyncio SSE 端点。
使用 queue.Queue 实现，无需额外的消息中间件。
"""

import queue
import threading
import time

# ==================== Agent 静态注册表 ====================

AGENT_REGISTRY = [
    {
        "agent_id": "knowledge_graph",
        "name": "知识图谱服务阶段",
        "description": "读取课程知识图谱并为路径规划 Agent 提供结构化先修关系",
        "icon": "apartment",
        "group": "planning",
        "pipeline_order": 0,
        "tools": ["course_graph_loader", "knowledge_node_indexer", "prerequisite_relation_reader"],
        "memory": ["course_knowledge_graph", "material_chunks", "knowledge_node_cache"],
    },
    {
        "agent_id": "profile_builder",
        "name": "画像构建服务阶段",
        "description": "通过对话和学习反馈构建、更新动态学生画像，为后续 Agent 提供个性化上下文",
        "icon": "user",
        "group": "planning",
        "pipeline_order": 1,
        "tools": ["profile_dialog_extractor", "profile_schema_writer", "feedback_profile_updater"],
        "memory": ["student_profile", "profile_versions", "feedback_events"],
    },
    {
        "agent_id": "path_planner",
        "name": "路径规划Agent",
        "description": "基于画像和图谱生成个性化学习路径",
        "icon": "deployment-unit",
        "group": "planning",
        "pipeline_order": 2,
        "tools": ["knowledge_graph_reader", "path_planning_policy", "personalization_blueprint"],
        "memory": ["learning_path", "candidate_nodes", "mastery_map"],
    },
    {
        "agent_id": "doc_generator",
        "name": "文档生成Agent",
        "description": "生成Markdown讲解文档",
        "icon": "file-text",
        "group": "resource",
        "pipeline_order": 3,
        "tools": ["llm_markdown_writer", "knowledge_retriever", "markdown_renderer_contract"],
        "memory": ["resource_generation_history", "student_profile", "node_resource_plan"],
    },
    {
        "agent_id": "quiz_generator",
        "name": "题库生成Agent",
        "description": "生成选择题/填空/简答题",
        "icon": "form",
        "group": "resource",
        "pipeline_order": 4,
        "tools": ["llm_quiz_builder", "quiz_schema_parser", "difficulty_adapter"],
        "memory": ["resource_generation_history", "assessment_attempts", "student_profile"],
    },
    {
        "agent_id": "mindmap_generator",
        "name": "导图生成Agent",
        "description": "生成思维导图大纲",
        "icon": "apartment",
        "group": "resource",
        "pipeline_order": 5,
        "tools": ["llm_mindmap_builder", "markmap_outline_contract", "knowledge_retriever"],
        "memory": ["resource_generation_history", "knowledge_structure", "student_profile"],
    },
    {
        "agent_id": "code_generator",
        "name": "代码生成Agent",
        "description": "生成Python代码示例",
        "icon": "code",
        "group": "resource",
        "pipeline_order": 6,
        "tools": ["llm_code_case_builder", "python_code_runner", "safety_scanner"],
        "memory": ["resource_generation_history", "code_practice_history", "student_profile"],
    },
    {
        "agent_id": "video_generator",
        "name": "视频脚本Agent",
        "description": "生成教学视频脚本",
        "icon": "video-camera",
        "group": "resource",
        "pipeline_order": 7,
        "tools": ["llm_storyboard_builder", "remotion_renderer", "video_metadata_normalizer"],
        "memory": ["resource_generation_history", "video_specs", "student_profile"],
    },
    {
        "agent_id": "resource_quality_evaluator",
        "name": "资源质量评估Agent",
        "description": "调用独立外部模型对生成资源进行质量评分和幻觉风险审查",
        "icon": "audit",
        "group": "resource",
        "pipeline_order": 8,
        "tools": ["external_llm_evaluator", "quality_rubric", "hallucination_risk_checker"],
        "memory": ["resource_generation_history", "quality_evaluation_reports", "student_profile"],
    },
    {
        "agent_id": "node_evaluator",
        "name": "节点评估Agent",
        "description": "多维评估节点学习效果",
        "icon": "audit",
        "group": "evaluation",
        "pipeline_order": 9,
        "tools": ["llm_learning_evaluator", "quiz_result_analyzer", "code_practice_analyzer"],
        "memory": ["assessment_history", "resource_learning_events", "mastery_map"],
    },
    {
        "agent_id": "reinforcer",
        "name": "补强内容Agent",
        "description": "针对薄弱点生成补强材料",
        "icon": "tool",
        "group": "evaluation",
        "pipeline_order": 9,
        "tools": ["weakness_analyzer", "branch_content_generator", "remediation_resource_selector"],
        "memory": ["learning_path_branches", "weak_points", "assessment_history"],
    },
    {
        "agent_id": "path_adjuster",
        "name": "\u8def\u5f84\u8c03\u6574Agent",
        "description": "\u6839\u636e\u8bc4\u4f30\u7ed3\u679c\u548c\u753b\u50cf\u53d8\u5316\u52a8\u6001\u8c03\u6574\u540e\u7eed\u5b66\u4e60\u8def\u5f84",
        "icon": "branches",
        "group": "assessment",
        "pipeline_order": 10,
        "tools": ["path_adjuster_llm", "rl_adjustment_policy", "path_version_writer"],
        "memory": ["learning_path", "path_adjustment_logs", "candidate_nodes"],
    },
    {
        "agent_id": "course_assessor",
        "name": "课程评估Agent",
        "description": "综合评估课程学习效果",
        "icon": "bar-chart",
        "group": "assessment",
        "pipeline_order": 11,
        "tools": ["course_assessment_llm", "timeline_aggregator", "competency_rubric"],
        "memory": ["course_assessments", "feedback_events", "assessment_history"],
    },
    {
        "agent_id": "tutor",
        "name": "智能辅导Agent",
        "description": "支持不同类型问题、多模态资源证据和苏格拉底式引导的流式辅导问答",
        "icon": "customer-service",
        "group": "assistance",
        "pipeline_order": 12,
        "tools": ["rag_retriever", "socratic_guidance_builder", "multimodal_resource_selector", "llm_tutor"],
        "memory": ["conversation_history", "student_profile", "current_learning_path", "tutoring_case_evidence"],
    },
]

MESSAGE_PROTOCOL = {
    "shared_state": "SupervisorState",
    "transport": "LangGraph shared state + AgentEventBus SSE",
    "messages": ["AgentCommand", "AgentProgress", "AgentResult", "AgentError"],
    "handoff_fields": [
        "messages",
        "agent_results",
        "orchestration_trace",
        "resource_blueprint",
        "path",
        "eval_passed",
        "error_info",
    ],
    "event_fields": [
        "run_id",
        "agent_id",
        "event_type",
        "status",
        "step",
        "percent",
        "message",
        "timestamp",
    ],
}

# ==================== 流水线拓扑定义 ====================

PIPELINE_DEFINITION = {
    "stages": [
        {
            "id": "planning",
            "name": "路径规划",
            "color": "#1890ff",
            "agents": ["knowledge_graph", "profile_builder", "path_planner"],
        },
        {
            "id": "resource",
            "name": "资源生成",
            "color": "#52c41a",
            "agents": [
                "doc_generator",
                "quiz_generator",
                "mindmap_generator",
                "code_generator",
                "video_generator",
                "resource_quality_evaluator",
            ],
        },
        {
            "id": "evaluation",
            "name": "学习评估",
            "color": "#fa8c16",
            "agents": ["node_evaluator", "reinforcer"],
        },
        {
            "id": "adjustment",
            "name": "\u8def\u5f84\u8c03\u6574",
            "color": "#13c2c2",
            "agents": ["path_adjuster"],
        },
        {
            "id": "assessment",
            "name": "课程评估",
            "color": "#722ed1",
            "agents": ["course_assessor"],
        },
        {
            "id": "assistance",
            "name": "智能辅导",
            "color": "#eb2f96",
            "agents": ["tutor"],
        },
    ],
    "edges": [
        {"from": "knowledge_graph", "to": "profile_builder", "label": "课程结构"},
        {"from": "profile_builder", "to": "path_planner", "label": "\u5b66\u4e60\u753b\u50cf"},
        {"from": "path_planner", "to": "doc_generator", "label": "学习节点"},
        {"from": "path_planner", "to": "quiz_generator", "label": "学习节点"},
        {"from": "path_planner", "to": "mindmap_generator", "label": "学习节点"},
        {"from": "path_planner", "to": "code_generator", "label": "学习节点"},
        {"from": "path_planner", "to": "video_generator", "label": "学习节点"},
        {"from": "doc_generator", "to": "resource_quality_evaluator", "label": "资源质检"},
        {"from": "quiz_generator", "to": "resource_quality_evaluator", "label": "资源质检"},
        {"from": "mindmap_generator", "to": "resource_quality_evaluator", "label": "资源质检"},
        {"from": "code_generator", "to": "resource_quality_evaluator", "label": "资源质检"},
        {"from": "video_generator", "to": "resource_quality_evaluator", "label": "资源质检"},
        {"from": "resource_quality_evaluator", "to": "node_evaluator", "label": "质量评分"},
        {"from": "doc_generator", "to": "node_evaluator", "label": "学习资源"},
        {"from": "quiz_generator", "to": "node_evaluator", "label": "评估材料"},
        {"from": "node_evaluator", "to": "reinforcer", "label": "薄弱点"},
        {"from": "reinforcer", "to": "node_evaluator", "label": "补强后重评"},
        {"from": "node_evaluator", "to": "path_adjuster", "label": "\u8bc4\u4f30\u7ed3\u679c"},
        {"from": "node_evaluator", "to": "course_assessor", "label": "节点通过"},
        {"from": "path_adjuster", "to": "tutor", "label": "\u4e0b\u4e00\u6b65\u5b66\u4e60\u5f15\u5bfc"},
        {"from": "tutor", "to": "node_evaluator", "label": "辅导记录"},
    ],
}


# ==================== 事件总线 ====================


class AgentEventBus:
    """线程安全的 Agent 事件总线单例。

    后台线程通过 publish() 发布事件, SSE 端点通过 consume() 消费事件。
    """

    _instance = None
    _lock = threading.Lock()

    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    obj = super().__new__(cls)
                    obj._events = queue.Queue(maxsize=500)
                    obj._snapshot = {}
                    obj._snapshot_lock = threading.Lock()
                    cls._instance = obj
        return cls._instance

    def publish(self, event: dict):
        """发布事件（线程安全）。"""
        event["timestamp"] = time.time()
        with self._snapshot_lock:
            self._snapshot[event["agent_id"]] = event
        try:
            self._events.put_nowait(event)
        except queue.Full:
            try:
                self._events.get_nowait()
            except queue.Empty:
                pass
            self._events.put_nowait(event)

    def get_snapshot(self) -> dict:
        """获取所有 Agent 的最新状态快照（线程安全）。"""
        with self._snapshot_lock:
            return dict(self._snapshot)

    def consume(self, timeout: float = 1.0) -> list:
        """阻塞消费事件，超时返回空列表。由 asyncio executor 调用。"""
        events = []
        try:
            events.append(self._events.get(timeout=timeout))
            while True:
                events.append(self._events.get_nowait())
        except queue.Empty:
            pass
        return events


def get_agent_registry() -> list:
    return AGENT_REGISTRY


def get_pipeline_definition() -> dict:
    return PIPELINE_DEFINITION


def get_message_protocol() -> dict:
    return MESSAGE_PROTOCOL
