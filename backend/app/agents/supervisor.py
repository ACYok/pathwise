"""LangGraph Supervisor for real multi-agent orchestration."""

from __future__ import annotations

import inspect
import json
import logging
import operator
from collections.abc import Awaitable, Callable
from typing import Annotated, Any, TypedDict

from langgraph.graph import END, StateGraph

logger = logging.getLogger(__name__)

StageHandler = Callable[[dict[str, Any]], dict[str, Any] | Awaitable[dict[str, Any]]]


class SupervisorState(TypedDict, total=False):
    """Shared blackboard for the multi-agent workflow."""

    messages: Annotated[list[dict], operator.add]
    orchestration_trace: Annotated[list[dict], operator.add]
    user_id: int
    course_id: int
    task_type: str
    db: Any
    goal_id: int | None
    profile: dict | None
    profile_message: str | None
    profile_history: list[dict]
    path: dict | None
    resource_blueprint: dict | None
    resource_targets: list[dict]
    resource_limit: int
    quiz_results: list[dict]
    code_practice: dict | None
    study_duration_seconds: int
    assessment_mode: str | None
    question: str | None
    history: list[dict]
    path_id: int | None
    branch_id: int | None
    agent_results: dict[str, dict]
    global_status: str
    error_info: str | None
    eval_passed: bool | None
    node_id: int | None
    run_id: str | None


class Supervisor:
    """LangGraph supervisor that passes real outputs between learning agents.

    stage_handlers is intentionally injectable so tests and future API endpoints can
    orchestrate the same pipeline without calling external LLM or database services.
    In production, omitted handlers fall back to the existing backend services.
    """

    def __init__(
        self,
        stage_handlers: dict[str, StageHandler] | None = None,
        event_bus: Any | None = None,
    ):
        self.stage_handlers = stage_handlers or {}
        self.event_bus = event_bus
        self.graph = self._build_graph()
        self.app = self.graph.compile()

    def _build_graph(self) -> StateGraph:
        workflow = StateGraph(SupervisorState)

        workflow.add_node("validate_input", self._validate_input)
        workflow.add_node("build_profile", self._build_profile)
        workflow.add_node("build_knowledge_graph", self._build_knowledge_graph)
        workflow.add_node("profile_resources", self._generate_profile_resources)
        workflow.add_node("plan_path", self._plan_path)
        workflow.add_node("generate_resources", self._generate_resources)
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
                "build_profile": "build_profile",
                "build_knowledge_graph": "build_knowledge_graph",
                "plan_path": "plan_path",
                "evaluate_node": "evaluate_node",
                "assess_course": "assess_course",
                "tutor": "tutor_respond",
                "end": END,
            },
        )
        workflow.add_edge("build_profile", "profile_resources")
        workflow.add_edge("profile_resources", "plan_path")
        workflow.add_edge("build_knowledge_graph", END)
        workflow.add_conditional_edges(
            "plan_path",
            self._route_after_plan,
            {"generate_resources": "generate_resources", "end": END},
        )
        workflow.add_edge("generate_resources", "evaluate_node")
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
        workflow.add_conditional_edges(
            "adjust_path",
            self._route_after_adjust,
            {"tutor": "tutor_respond", "end": END},
        )
        workflow.add_edge("assess_course", "update_profile")
        workflow.add_edge("tutor_respond", END)

        return workflow

    async def _validate_input(self, state: SupervisorState) -> dict:
        logger.info("Validating supervisor task: %s", state.get("task_type"))
        errors = []
        if not state.get("user_id"):
            errors.append("missing user_id")
        if not state.get("course_id"):
            errors.append("missing course_id")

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
        if state.get("global_status") == "error":
            return "end"
        route_map = {
            "full_learning_cycle": "build_profile",
            "build_knowledge_graph": "build_knowledge_graph",
            "plan_path": "plan_path",
            "evaluate_node": "evaluate_node",
            "assess_course": "assess_course",
            "tutor": "tutor",
        }
        result = route_map.get(state.get("task_type", ""), "end")
        if result == "end":
            logger.warning("Unknown supervisor task_type: %s", state.get("task_type"))
        return result

    def _route_after_plan(self, state: SupervisorState) -> str:
        if state.get("global_status") == "error":
            return "end"
        return "generate_resources" if state.get("task_type") == "full_learning_cycle" else "end"

    def _route_after_eval(self, state: SupervisorState) -> str:
        if state.get("global_status") == "error":
            return "end"
        if state.get("task_type") == "full_learning_cycle":
            return "update_profile"
        if state.get("eval_passed"):
            return "update_profile"
        if state.get("eval_passed") is False:
            return "generate_reinforcement"
        return "end"

    def _route_after_adjust(self, state: SupervisorState) -> str:
        if state.get("global_status") == "error":
            return "end"
        return "tutor" if state.get("task_type") == "full_learning_cycle" else "end"

    async def _build_profile(self, state: SupervisorState) -> dict:
        return await self._run_stage("profile", "profile_builder", state, self._default_profile_stage)

    async def _build_knowledge_graph(self, state: SupervisorState) -> dict:
        return await self._run_stage("knowledge_graph", "knowledge_graph", state, self._default_knowledge_graph_stage)

    async def _generate_profile_resources(self, state: SupervisorState) -> dict:
        return await self._run_stage("profile_resources", "resource_generators", state, self._default_profile_resource_stage)

    async def _plan_path(self, state: SupervisorState) -> dict:
        return await self._run_stage("path_planner", "path_planner", state, self._default_path_stage)

    async def _generate_resources(self, state: SupervisorState) -> dict:
        return await self._run_stage(
            "resource_generators",
            "doc_generator",
            state,
            self._default_resource_stage,
        )

    async def _evaluate_node(self, state: SupervisorState) -> dict:
        return await self._run_stage("evaluator", "node_evaluator", state, self._default_evaluation_stage)

    async def _generate_reinforcement(self, state: SupervisorState) -> dict:
        return await self._run_stage("reinforcer", "reinforcer", state, self._default_reinforcement_stage)

    async def _update_profile(self, state: SupervisorState) -> dict:
        return await self._run_stage("profile_update", "profile_builder", state, self._default_profile_update_stage)

    async def _assess_course(self, state: SupervisorState) -> dict:
        return await self._run_stage("course_assessor", "course_assessor", state, self._default_course_assessment_stage)

    async def _adjust_path(self, state: SupervisorState) -> dict:
        return await self._run_stage("path_adjuster", "path_adjuster", state, self._default_path_adjustment_stage)

    async def _tutor_respond(self, state: SupervisorState) -> dict:
        return await self._run_stage("tutor", "tutor", state, self._default_tutor_stage)

    async def _run_stage(
        self,
        stage: str,
        agent_id: str,
        state: SupervisorState,
        default_handler: StageHandler,
    ) -> dict:
        self._publish(agent_id, "running", stage, 0, f"{stage} started", state.get("run_id"))
        handler = self.stage_handlers.get(stage, default_handler)
        try:
            payload = handler(dict(state))
            if inspect.isawaitable(payload):
                payload = await payload
            if payload is None:
                payload = {}
            if not isinstance(payload, dict):
                payload = {"result": payload}

            has_error = bool(payload.get("error"))
            agent_results = dict(state.get("agent_results") or {})
            agent_results[stage] = payload
            trace_item = {
                "stage": stage,
                "agent_id": agent_id,
                "status": "error" if has_error else "completed",
                "summary": payload.get("summary") or payload.get("message") or "",
            }
            self._publish(
                agent_id,
                "error" if has_error else "done",
                stage,
                100,
                payload.get("error") or payload.get("message") or f"{stage} completed",
                state.get("run_id"),
            )
            update = {
                "agent_results": agent_results,
                "global_status": "error" if has_error else "completed",
                "error_info": payload.get("error") if has_error else state.get("error_info"),
                "orchestration_trace": [trace_item],
                "messages": [{"role": "system", "content": f"{stage}: {trace_item['status']}"}],
            }
            if stage == "evaluator":
                evaluation = payload.get("evaluation") if isinstance(payload.get("evaluation"), dict) else payload
                if isinstance(evaluation, dict) and "passed" in evaluation:
                    update["eval_passed"] = bool(evaluation["passed"])
            return update
        except Exception as exc:
            logger.exception("Supervisor stage failed: %s", stage)
            self._publish(agent_id, "error", stage, 100, str(exc), state.get("run_id"))
            agent_results = dict(state.get("agent_results") or {})
            agent_results[stage] = {"error": str(exc)}
            return {
                "agent_results": agent_results,
                "global_status": "error",
                "error_info": str(exc),
                "orchestration_trace": [{"stage": stage, "agent_id": agent_id, "status": "error", "summary": str(exc)}],
                "messages": [{"role": "system", "content": f"{stage}: error: {exc}"}],
            }

    def _publish(
        self,
        agent_id: str,
        status: str,
        step: str,
        percent: float,
        message: str,
        run_id: str | None = None,
    ) -> None:
        try:
            bus = self.event_bus
            if bus is None:
                from app.services.agent_bus import AgentEventBus

                bus = AgentEventBus()
            bus.publish({
                "run_id": run_id,
                "agent_id": agent_id,
                "event_type": "supervisor_stage",
                "status": status,
                "step": step,
                "percent": percent,
                "message": message,
            })
        except Exception:
            logger.debug("Failed to publish supervisor event", exc_info=True)

    def _db(self, state: SupervisorState) -> Any | None:
        return state.get("db")

    async def _default_profile_stage(self, state: dict[str, Any]) -> dict[str, Any]:
        if state.get("profile"):
            return {"profile": state["profile"], "summary": "Profile provided by caller."}

        db = self._db(state)
        if db is None:
            return {"skipped": True, "reason": "No db or profile input for profile stage."}

        if state.get("profile_message"):
            from app.services.chat import profile_chat_stream

            profile_event = None
            async for event in profile_chat_stream(
                db,
                int(state["user_id"]),
                state.get("profile_history") or [],
                state["profile_message"],
            ):
                if event.get("event") == "profile":
                    profile_event = event.get("data")
            if profile_event:
                return {"profile": profile_event, "summary": "Profile extracted from dialog."}

        from sqlalchemy import select

        from app.models.student_profile import StudentProfile

        profile = db.execute(
            select(StudentProfile).where(StudentProfile.user_id == int(state["user_id"]))
        ).scalar_one_or_none()
        if not profile:
            return {"skipped": True, "reason": "Student profile has not been built yet."}
        return {
            "profile": {
                "id": profile.id,
                "user_id": profile.user_id,
                "major": profile.major,
                "grade": profile.grade,
                "knowledge_base": profile.knowledge_base,
                "learning_goal": profile.learning_goal,
                "learning_pace": profile.learning_pace,
                "cognitive_style": profile.cognitive_style,
                "weak_points": profile.weak_points,
                "resource_preference": profile.resource_preference,
                "resource_blueprint": json.loads(profile.resource_blueprint_json or "{}"),
                "status": profile.status,
            },
            "summary": "Profile loaded from database.",
        }

    async def _default_knowledge_graph_stage(self, state: dict[str, Any]) -> dict[str, Any]:
        from app.services.knowledge_graph import get_graph_data

        graph = get_graph_data(int(state["course_id"]))
        return {"graph": graph, "summary": f"Loaded {len(graph.get('nodes', [])) if graph else 0} graph nodes."}

    async def _default_profile_resource_stage(self, state: dict[str, Any]) -> dict[str, Any]:
        from app.services.path_personalization import build_profile_resource_blueprint

        profile = (
            (state.get("agent_results") or {}).get("profile", {}).get("profile")
            or state.get("profile")
            or {}
        )
        if not profile:
            return {"skipped": True, "reason": "No profile for resource blueprint stage."}
        blueprint = build_profile_resource_blueprint(profile)
        return {
            "resource_blueprint": blueprint,
            "summary": "Generated profile-stage resource blueprint.",
        }
    async def _default_path_stage(self, state: dict[str, Any]) -> dict[str, Any]:
        if state.get("path"):
            return {"path": state["path"], "summary": "Path provided by caller."}
        db = self._db(state)
        if db is None:
            return {"skipped": True, "reason": "No db for path planning stage."}

        from app.services import path_planner as path_service

        agent_results = state.get("agent_results") or {}
        resource_blueprint = (
            agent_results.get("profile_resources", {}).get("resource_blueprint")
            or state.get("resource_blueprint")
        )
        result = path_service.plan_path(
            db,
            int(state["user_id"]),
            int(state["course_id"]),
            state.get("goal_id"),
            resource_blueprint=resource_blueprint,
        )
        if result.get("error"):
            return result
        return {"path": result, "summary": result.get("summary", "Learning path planned.")}

    async def _default_resource_stage(self, state: dict[str, Any]) -> dict[str, Any]:
        db = self._db(state)
        if db is None:
            return {"skipped": True, "reason": "No db for resource generation stage."}

        from app.services import resource as resource_service

        targets = list(state.get("resource_targets") or [])
        if not targets:
            path_result = (state.get("agent_results") or {}).get("path_planner", {}).get("path") or state.get("path") or {}
            targets = path_result.get("nodes", [])
        limit = int(state.get("resource_limit") or 3)
        results = []
        for node in targets[:limit]:
            knowledge_node_id = node.get("knowledge_node_id")
            if not knowledge_node_id:
                continue
            results.append(resource_service.trigger_resource_generation(
                db,
                knowledge_node_id,
                int(state["course_id"]),
                int(state["user_id"]),
                node.get("knowledge_node_name") or node.get("name") or knowledge_node_id,
                node.get("category", ""),
                node.get("description", ""),
            ))
        return {"resources": results, "summary": f"Triggered {len(results)} resource generation target(s)."}

    async def _default_evaluation_stage(self, state: dict[str, Any]) -> dict[str, Any]:
        db = self._db(state)
        if db is None:
            return {"skipped": True, "reason": "No db for evaluation stage."}

        from app.services import assessment as assessment_service

        node_id = state.get("node_id")
        if node_id and (state.get("quiz_results") is not None or state.get("code_practice") is not None):
            result = assessment_service.evaluate_node_with_llm(
                db,
                int(state["user_id"]),
                int(node_id),
                state.get("quiz_results") or [],
                int(state.get("study_duration_seconds") or 0),
                state.get("code_practice"),
            )
            return {"evaluation": result, "summary": "Node evaluation completed."}
        if state.get("assessment_mode") == "course":
            result = assessment_service.assess_course(db, int(state["user_id"]), int(state["course_id"]))
            return {"evaluation": result, "summary": "Course assessment completed."}
        return {"skipped": True, "reason": "No node evaluation evidence supplied yet."}

    async def _default_reinforcement_stage(self, state: dict[str, Any]) -> dict[str, Any]:
        db = self._db(state)
        branch_id = state.get("branch_id")
        if db is not None and branch_id:
            from app.services import assessment as assessment_service

            result = assessment_service.generate_branch_content(db, int(branch_id), int(state["user_id"]))
            return {"reinforcement": result, "summary": "Generated branch reinforcement content."}
        return {"skipped": True, "reason": "No branch id for reinforcement stage."}

    async def _default_profile_update_stage(self, state: dict[str, Any]) -> dict[str, Any]:
        db = self._db(state)
        if db is None:
            return {"skipped": True, "reason": "No db for profile update stage."}

        from app.services import feedback as feedback_service

        result = feedback_service.apply_feedback_to_profile(db, int(state["user_id"]), int(state["course_id"]))
        return {"profile_update": result or {"updated": False}, "summary": "Profile feedback update evaluated."}

    async def _default_course_assessment_stage(self, state: dict[str, Any]) -> dict[str, Any]:
        db = self._db(state)
        if db is None:
            return {"skipped": True, "reason": "No db for course assessment stage."}

        from app.services import assessment as assessment_service

        result = assessment_service.assess_course(db, int(state["user_id"]), int(state["course_id"]))
        if result.get("error"):
            return result
        return {"course_assessment": result, "summary": "Course assessment completed."}

    async def _default_path_adjustment_stage(self, state: dict[str, Any]) -> dict[str, Any]:
        db = self._db(state)
        if db is None:
            return {"skipped": True, "reason": "No db for path adjustment stage."}

        from app.services import feedback as feedback_service
        from app.services import path_planner as path_service

        agent_results = state.get("agent_results") or {}
        evaluation = agent_results.get("evaluator", {}).get("evaluation") or {}
        path_result = agent_results.get("path_planner", {}).get("path") or state.get("path") or {}
        path_id = state.get("path_id") or path_result.get("id")
        node_id = state.get("node_id") or evaluation.get("node_id")

        if path_id and node_id and evaluation:
            result = path_service.adjust_path_after_evaluation(
                db,
                int(state["user_id"]),
                int(path_id),
                int(node_id),
                evaluation,
            )
            return {"path_adjustment": result or {"adjusted": False}, "summary": "Path adjusted from latest evaluation."}
        if path_id:
            result = path_service.adjust_path(db, int(state["user_id"]), int(path_id))
            return {"path_adjustment": result, "summary": "Path adjustment requested."}
        result = feedback_service.adjust_learning_path(db, int(state["user_id"]), int(state["course_id"]))
        return {"path_adjustment": result or {"adjusted": False}, "summary": "Path feedback adjustment evaluated."}

    async def _default_tutor_stage(self, state: dict[str, Any]) -> dict[str, Any]:
        question = state.get("question")
        if not question:
            return {"skipped": True, "reason": "No tutor question supplied."}

        from app.agents.base import AgentInput
        from app.agents.tutor import TutorAgent

        profile = (state.get("agent_results") or {}).get("profile", {}).get("profile") or state.get("profile") or {}
        path_result = (state.get("agent_results") or {}).get("path_planner", {}).get("path") or state.get("path") or {}
        first_node = (path_result.get("nodes") or [{}])[0]
        profile_context = "\n".join(f"{key}: {value}" for key, value in profile.items() if value)
        agent = TutorAgent()
        output = await agent.run(AgentInput(
            task_data={
                "question": question,
                "history": state.get("history") or [],
                "node_name": first_node.get("knowledge_node_name") or first_node.get("name") or "",
                "profile_context": profile_context,
                "chunk_context": state.get("chunk_context", ""),
            },
            context={"user_id": state.get("user_id"), "course_id": state.get("course_id")},
        ))
        if output.status.value == "error":
            return {"error": output.error or "Tutor failed."}
        return {"tutor": output.data or {}, "summary": output.summary}

    async def run(self, initial_state: dict) -> dict:
        """Run the selected workflow and return the final shared state."""
        state: SupervisorState = {
            "messages": [],
            "orchestration_trace": [],
            "user_id": initial_state.get("user_id", 0),
            "course_id": initial_state.get("course_id", 1),
            "task_type": initial_state.get("task_type", "build_knowledge_graph"),
            "db": initial_state.get("db"),
            "goal_id": initial_state.get("goal_id"),
            "profile": initial_state.get("profile"),
            "profile_message": initial_state.get("profile_message"),
            "profile_history": initial_state.get("profile_history", []),
            "path": initial_state.get("path"),
            "resource_blueprint": initial_state.get("resource_blueprint"),
            "resource_targets": initial_state.get("resource_targets", []),
            "resource_limit": initial_state.get("resource_limit", 3),
            "quiz_results": initial_state.get("quiz_results", []),
            "code_practice": initial_state.get("code_practice"),
            "study_duration_seconds": initial_state.get("study_duration_seconds", 0),
            "assessment_mode": initial_state.get("assessment_mode"),
            "question": initial_state.get("question"),
            "history": initial_state.get("history", []),
            "path_id": initial_state.get("path_id"),
            "branch_id": initial_state.get("branch_id"),
            "agent_results": {},
            "global_status": "running",
            "error_info": None,
            "eval_passed": initial_state.get("eval_passed"),
            "node_id": initial_state.get("node_id"),
            "run_id": initial_state.get("run_id"),
        }
        return await self.app.ainvoke(state)
