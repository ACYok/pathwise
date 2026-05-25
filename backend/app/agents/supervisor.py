"""LangGraph Supervisor — 多 Agent 编排器。

第三阶段工作流:
  START → validate_input → build_knowledge_graph → END

第四阶段工作流:
  START → validate_input → plan_path → END

第五阶段扩展（预留）:
  START → validate_input → plan_path → [doc_gen | mindmap_gen |
    quiz_gen | reading_gen | video_gen | code_gen] (并行) → END
"""

import logging
from typing import Annotated, TypedDict
import operator

from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver

from app.agents.messages import AgentStatus

logger = logging.getLogger(__name__)


class SupervisorState(TypedDict):
    """多 Agent 工作流的共享状态。

    messages 使用 operator.add 做 append-only 累积。
    """
    messages: Annotated[list[dict], operator.add]
    user_id: int
    course_id: int
    task_type: str
    agent_results: dict[str, dict]
    global_status: str
    error_info: str | None


class Supervisor:
    """LangGraph 多 Agent 编排器。

    封装 StateGraph，使用 MemorySaver 做检查点，
    第四阶段可切换为 Redis/Postgres 持久化检查点。
    """

    def __init__(self):
        self.graph = self._build_graph()
        self.checkpointer = MemorySaver()
        self.app = self.graph.compile(checkpointer=self.checkpointer)

    def _build_graph(self) -> StateGraph:
        workflow = StateGraph(SupervisorState)

        workflow.add_node("validate_input", self._validate_input)
        workflow.add_node("build_knowledge_graph", self._build_knowledge_graph)
        workflow.add_node("plan_path", self._plan_path)

        workflow.set_entry_point("validate_input")
        workflow.add_conditional_edges(
            "validate_input",
            self._route_after_validate,
            {
                "build_knowledge_graph": "build_knowledge_graph",
                "plan_path": "plan_path",
                "end": END,
            },
        )
        workflow.add_edge("build_knowledge_graph", END)
        workflow.add_edge("plan_path", END)

        return workflow

    async def _validate_input(self, state: SupervisorState) -> dict:
        """验证输入上下文是否存在必要的资源。"""
        logger.info(f"Validating input for task: {state.get('task_type')}")
        errors = []
        if not state.get("user_id"):
            errors.append("缺少 user_id")
        if not state.get("course_id"):
            errors.append("缺少 course_id")

        if errors:
            return {
                "global_status": "error",
                "error_info": "; ".join(errors),
                "messages": [{"role": "system", "content": f"Validation failed: {errors}"}],
            }

        return {
            "global_status": "validated",
            "messages": [{"role": "system", "content": "Input validation passed"}],
        }

    def _route_after_validate(self, state: SupervisorState) -> str:
        """根据 task_type 路由到不同的处理节点。"""
        task_type = state.get("task_type", "")
        if task_type == "build_knowledge_graph":
            return "build_knowledge_graph"
        elif task_type == "plan_path":
            return "plan_path"
        else:
            logger.warning(f"Unknown task_type: {task_type}")
            return "end"

    async def _build_knowledge_graph(self, state: SupervisorState) -> dict:
        """执行知识图谱构建任务。"""
        logger.info(f"Building knowledge graph for course: {state.get('course_id')}")
        return {
            "global_status": "completed",
            "messages": [{"role": "system", "content": "Knowledge graph build completed via API"}],
        }

    async def _plan_path(self, state: SupervisorState) -> dict:
        """执行路径规划任务。"""
        logger.info(f"Planning learning path for user: {state.get('user_id')}, course: {state.get('course_id')}")
        return {
            "global_status": "completed",
            "messages": [{"role": "system", "content": "Learning path planned via PathPlannerAgent"}],
        }

    async def run(self, initial_state: dict) -> dict:
        """执行工作流并返回最终状态。"""
        state: SupervisorState = {
            "messages": [],
            "user_id": initial_state.get("user_id", 0),
            "course_id": initial_state.get("course_id", 1),
            "task_type": initial_state.get("task_type", "build_knowledge_graph"),
            "agent_results": {},
            "global_status": "running",
            "error_info": None,
        }
        result = await self.app.ainvoke(state)
        return result
