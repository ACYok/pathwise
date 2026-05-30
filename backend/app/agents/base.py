"""Agent 基类。

所有 Agent 必须继承 BaseAgent 并实现:
- agent_id, name, description（类属性）
- run(input: AgentInput) -> AgentOutput（核心执行方法）

详见 CLAUDE.md §5.1 Agent 基类规范。
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from app.agents.messages import AgentStatus


@dataclass
class AgentInput:
    """所有 Agent 统一输入格式。"""
    task_data: dict
    context: dict | None = None


@dataclass
class AgentOutput:
    """所有 Agent 统一输出格式。"""
    status: AgentStatus = AgentStatus.DONE
    data: dict | None = None
    error: str | None = None
    summary: str = ""


class BaseAgent(ABC):
    """多智能体抽象基类。

    每个 Agent 必须定义 agent_id（英文标识）、name（中文名称）、description（功能描述）。
    run() 是唯一需要子类实现的抽象方法。
    """

    agent_id: str = ""
    name: str = ""
    description: str = ""

    def __init__(self):
        self._status = AgentStatus.IDLE

    @property
    def status(self) -> AgentStatus:
        return self._status

    @status.setter
    def status(self, value: AgentStatus):
        self._status = value
        self._notify_status_change()

    def report_progress(self, step: str, percent: float = 0.0, message: str = ""):
        """报告中间进度，发布到事件总线供前端 SSE 消费。"""
        from app.services.agent_bus import AgentEventBus

        bus = AgentEventBus()
        bus.publish({
            "agent_id": self.agent_id,
            "name": self.name,
            "description": self.description,
            "event_type": "progress",
            "status": self._status.value,
            "step": step,
            "percent": percent,
            "message": message,
        })

    def _notify_status_change(self):
        """状态变更时自动通知事件总线。"""
        from app.services.agent_bus import AgentEventBus

        bus = AgentEventBus()
        bus.publish({
            "agent_id": self.agent_id,
            "name": self.name,
            "description": self.description,
            "event_type": "status_change",
            "status": self._status.value,
        })

    @abstractmethod
    async def run(self, input: AgentInput) -> AgentOutput:
        """执行 Agent 核心逻辑，子类必须实现。"""
        ...

    def get_info(self) -> dict:
        """返回 Agent 元信息，供 Supervisor 发现和注册。"""
        return {
            "agent_id": self.agent_id,
            "name": self.name,
            "description": self.description,
            "status": self.status.value,
        }

    def reset(self):
        """重置 Agent 到空闲状态。"""
        self.status = AgentStatus.IDLE
