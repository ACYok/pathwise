"""多 Agent 消息协议。

消息类型:
- AgentCommand: Supervisor -> Agent（任务指令）
- AgentResult: Agent -> Supervisor（完成报告）
- AgentProgress: Agent -> Supervisor（进度更新，用于 SSE 推送）
- AgentError: Agent -> Supervisor（错误报告）
"""

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum


class AgentStatus(StrEnum):
    IDLE = "idle"
    RUNNING = "running"
    DONE = "done"
    ERROR = "error"


@dataclass
class AgentCommand:
    """Supervisor 发往 Agent 的任务指令。"""
    agent_id: str
    task_type: str
    payload: dict = field(default_factory=dict)
    priority: int = 0
    command_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())


@dataclass
class AgentResult:
    """Agent 完成任务后向 Supervisor 提交的结果。"""
    command_id: str
    agent_id: str
    status: AgentStatus = AgentStatus.DONE
    result: dict | None = None
    summary: str = ""
    duration_ms: int = 0
    completed_at: str = field(default_factory=lambda: datetime.now().isoformat())


@dataclass
class AgentProgress:
    """Agent 执行过程中的实时进度（用于 SSE 推送）。"""
    command_id: str
    agent_id: str
    step: str
    percent: float = 0.0
    message: str = ""


@dataclass
class AgentError:
    """Agent 执行失败时向 Supervisor 提交的错误报告。"""
    command_id: str
    agent_id: str
    error_type: str
    error_message: str
    retry_count: int = 0
    max_retries: int = 3
