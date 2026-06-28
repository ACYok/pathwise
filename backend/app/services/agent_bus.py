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
        "agent_id": "profile_builder",
        "name": "\u753b\u50cf\u6784\u5efaAgent",
        "description": "\u901a\u8fc7\u5bf9\u8bdd\u548c\u5b66\u4e60\u53cd\u9988\u6784\u5efa\u3001\u66f4\u65b0\u52a8\u6001\u5b66\u751f\u753b\u50cf",
        "icon": "user",
        "group": "planning",
        "pipeline_order": 0,
    },
    {
        "agent_id": "path_planner",
        "name": "路径规划Agent",
        "description": "基于画像和图谱生成个性化学习路径",
        "icon": "deployment-unit",
        "group": "planning",
        "pipeline_order": 1,
    },
    {
        "agent_id": "doc_generator",
        "name": "文档生成Agent",
        "description": "生成Markdown讲解文档",
        "icon": "file-text",
        "group": "resource",
        "pipeline_order": 2,
    },
    {
        "agent_id": "quiz_generator",
        "name": "题库生成Agent",
        "description": "生成选择题/填空/简答题",
        "icon": "form",
        "group": "resource",
        "pipeline_order": 3,
    },
    {
        "agent_id": "mindmap_generator",
        "name": "导图生成Agent",
        "description": "生成思维导图大纲",
        "icon": "apartment",
        "group": "resource",
        "pipeline_order": 4,
    },
    {
        "agent_id": "code_generator",
        "name": "代码生成Agent",
        "description": "生成Python代码示例",
        "icon": "code",
        "group": "resource",
        "pipeline_order": 5,
    },
    {
        "agent_id": "video_generator",
        "name": "视频脚本Agent",
        "description": "生成教学视频脚本",
        "icon": "video-camera",
        "group": "resource",
        "pipeline_order": 6,
    },
    {
        "agent_id": "node_evaluator",
        "name": "节点评估Agent",
        "description": "多维评估节点学习效果",
        "icon": "audit",
        "group": "evaluation",
        "pipeline_order": 7,
    },
    {
        "agent_id": "reinforcer",
        "name": "补强内容Agent",
        "description": "针对薄弱点生成补强材料",
        "icon": "tool",
        "group": "evaluation",
        "pipeline_order": 8,
    },
    {
        "agent_id": "path_adjuster",
        "name": "\u8def\u5f84\u8c03\u6574Agent",
        "description": "\u6839\u636e\u8bc4\u4f30\u7ed3\u679c\u548c\u753b\u50cf\u53d8\u5316\u52a8\u6001\u8c03\u6574\u540e\u7eed\u5b66\u4e60\u8def\u5f84",
        "icon": "branches",
        "group": "assessment",
        "pipeline_order": 9,
    },
    {
        "agent_id": "course_assessor",
        "name": "课程评估Agent",
        "description": "综合评估课程学习效果",
        "icon": "bar-chart",
        "group": "assessment",
        "pipeline_order": 9,
    },
    {
        "agent_id": "tutor",
        "name": "智能辅导Agent",
        "description": "基于RAG的流式辅导问答",
        "icon": "customer-service",
        "group": "assistance",
        "pipeline_order": 10,
    },
]

# ==================== 流水线拓扑定义 ====================

PIPELINE_DEFINITION = {
    "stages": [
        {
            "id": "planning",
            "name": "路径规划",
            "color": "#1890ff",
            "agents": ["profile_builder", "path_planner"],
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
        {"from": "profile_builder", "to": "path_planner", "label": "\u5b66\u4e60\u753b\u50cf"},
        {"from": "path_planner", "to": "doc_generator", "label": "学习节点"},
        {"from": "path_planner", "to": "quiz_generator", "label": "学习节点"},
        {"from": "path_planner", "to": "mindmap_generator", "label": "学习节点"},
        {"from": "path_planner", "to": "code_generator", "label": "学习节点"},
        {"from": "path_planner", "to": "video_generator", "label": "学习节点"},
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
