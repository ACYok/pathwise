"""LangGraph Supervisor — 多 Agent 编排器。

第三阶段工作流:
  START → validate_input → build_knowledge_graph → END

第四阶段工作流:
  START → validate_input → plan_path → END

第五阶段工作流:
  START → validate_input →
    evaluate_node → [passed → update_profile → END
                   | need_reinforce → generate_reinforcement → END]
    assess_course → assess_course → update_profile → adjust_path → END
    tutor → tutor_respond → END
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
    # 第五阶段扩展字段
    eval_passed: bool | None
    node_id: int | None


class Supervisor:
    """LangGraph 多 Agent 编排器。"""

    def __init__(self):
        self.graph = self._build_graph()
        self.checkpointer = MemorySaver()
        self.app = self.graph.compile(checkpointer=self.checkpointer)

    def _build_graph(self) -> StateGraph:
        workflow = StateGraph(SupervisorState)

        workflow.add_node("validate_input", self._validate_input)
        workflow.add_node("build_knowledge_graph", self._build_knowledge_graph)
        workflow.add_node("plan_path", self._plan_path)
        workflow.add_node("evaluate_node", self._evaluate_node)
        workflow.add_node("generate_reinforcement", self._generate_reinforcement)
        workflow.add_node("update_profile", self._update_profile)
        workflow.add_node("assess_course", self._assess_course)
        workflow.add_node("adjust_path", self._adjust_path)
        workflow.add_node("tutor_respond", self._tutor_respond)

        workflow.set_entry_point("validate_input")
        workflow.add_conditional_edges(
            "validate_input",
            self._route_after_validate,
            {
                "build_knowledge_graph": "build_knowledge_graph",
                "plan_path": "plan_path",
                "evaluate_node": "evaluate_node",
                "assess_course": "assess_course",
                "tutor": "tutor_respond",
                "end": END,
            },
        )
        workflow.add_edge("build_knowledge_graph", END)
        workflow.add_edge("plan_path", END)

        # 评估 → 条件路由
        workflow.add_conditional_edges(
            "evaluate_node",
            self._route_after_eval,
            {
                "update_profile": "update_profile",
                "generate_reinforcement": "generate_reinforcement",
                "end": END,
            },
        )
        workflow.add_edge("generate_reinforcement", END)
        workflow.add_edge("update_profile", "adjust_path")
        workflow.add_edge("adjust_path", END)

        # 课程评估 → 更新画像 → 路径调整
        workflow.add_edge("assess_course", "update_profile")

        workflow.add_edge("tutor_respond", END)

        return workflow

    async def _validate_input(self, state: SupervisorState) -> dict:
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
        task_type = state.get("task_type", "")
        route_map = {
            "build_knowledge_graph": "build_knowledge_graph",
            "plan_path": "plan_path",
            "evaluate_node": "evaluate_node",
            "assess_course": "assess_course",
            "tutor": "tutor_respond",
        }
        result = route_map.get(task_type, "end")
        if result == "end":
            logger.warning(f"Unknown task_type: {task_type}")
        return result

    def _route_after_eval(self, state: SupervisorState) -> str:
        if state.get("eval_passed"):
            return "update_profile"
        elif state.get("eval_passed") is False:
            return "generate_reinforcement"
        return "end"

    async def _build_knowledge_graph(self, state: SupervisorState) -> dict:
        logger.info(f"Building knowledge graph for course: {state.get('course_id')}")
        return {
            "global_status": "completed",
            "messages": [{"role": "system", "content": "Knowledge graph build completed via API"}],
        }

    async def _plan_path(self, state: SupervisorState) -> dict:
        logger.info(f"Planning learning path for user: {state.get('user_id')}, course: {state.get('course_id')}")
        return {
            "global_status": "completed",
            "messages": [{"role": "system", "content": "Learning path planned via PathPlannerAgent"}],
        }

    async def _evaluate_node(self, state: SupervisorState) -> dict:
        logger.info(f"Evaluating node {state.get('node_id')} for user: {state.get('user_id')}")
        return {
            "global_status": "completed",
            "messages": [{"role": "system", "content": "Node evaluation completed via NodeEvaluationAgent"}],
        }

    async def _generate_reinforcement(self, state: SupervisorState) -> dict:
        logger.info(f"Generating reinforcement for node {state.get('node_id')}")
        return {
            "global_status": "completed",
            "messages": [{"role": "system", "content": "Reinforcement content generated via ReinforcementAgent"}],
        }

    async def _update_profile(self, state: SupervisorState) -> dict:
        logger.info(f"Updating profile for user: {state.get('user_id')}")
        return {
            "global_status": "completed",
            "messages": [{"role": "system", "content": "Profile updated via feedback service"}],
        }

    async def _assess_course(self, state: SupervisorState) -> dict:
        logger.info(f"Assessing course {state.get('course_id')} for user: {state.get('user_id')}")
        return {
            "global_status": "completed",
            "messages": [{"role": "system", "content": "Course assessment completed via CourseAssessmentAgent"}],
        }

    async def _adjust_path(self, state: SupervisorState) -> dict:
        logger.info(f"Adjusting path for user: {state.get('user_id')}")
        return {
            "global_status": "completed",
            "messages": [{"role": "system", "content": "Path adjustment completed"}],
        }

    async def _tutor_respond(self, state: SupervisorState) -> dict:
        logger.info(f"Tutor responding for user: {state.get('user_id')}")
        return {
            "global_status": "completed",
            "messages": [{"role": "system", "content": "Tutor response generated via TutorAgent"}],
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
            "eval_passed": initial_state.get("eval_passed", None),
            "node_id": initial_state.get("node_id", None),
        }
        result = await self.app.ainvoke(state)
        return result
