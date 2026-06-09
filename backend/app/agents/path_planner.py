import json
import logging
import re

from app.agents.base import AgentInput, AgentOutput, BaseAgent
from app.agents.messages import AgentStatus
from app.prompts.path_planner import PATH_PLANNER_SYSTEM_PROMPT, PATH_PLANNER_USER_PROMPT
from app.services.llm import chat
from app.services.rl.policy import RLPlanner

logger = logging.getLogger(__name__)


class PathPlannerAgent(BaseAgent):
    agent_id = "path_planner"
    name = "Path Planner Agent"
    description = "Generate personalized learning paths from profile, graph, and mastery state."

    async def run(self, input: AgentInput) -> AgentOutput:
        self.status = AgentStatus.RUNNING
        try:
            profile = input.task_data.get("profile") or {}
            graph_data = input.task_data.get("graph_data") or {}
            course_name = input.task_data.get("course_name", "Course")
            course_id = (input.context or {}).get("course_id") or input.task_data.get("course_id")
            mastery = input.task_data.get("mastery") or {}

            if not profile:
                return AgentOutput(status=AgentStatus.ERROR, error="Missing student profile.")
            if not graph_data.get("nodes"):
                return AgentOutput(status=AgentStatus.ERROR, error="Knowledge graph is empty.")

            if course_id is not None:
                planner = RLPlanner(int(course_id))
                if planner.available:
                    self.report_progress("rl_planning", 60, "Planning path with RL policy...")
                    sequence = planner.recommend_sequence(
                        graph_data,
                        mastery=mastery,
                        profile=profile,
                        top_k=len(graph_data.get("nodes", [])),
                    )
                    nodes = self._sequence_to_nodes(sequence, graph_data)
                    self.status = AgentStatus.DONE
                    return AgentOutput(
                        status=AgentStatus.DONE,
                        data={"nodes": nodes, "summary": "RL policy generated the learning sequence."},
                        summary=f"Generated {len(nodes)} nodes with RL policy.",
                    )

            self.report_progress("llm_fallback", 30, "RL weights unavailable; using LLM fallback...")
            result = await self._run_llm_fallback(profile, graph_data, course_name)
            self.status = result.status
            return result
        except Exception as exc:
            logger.error("PathPlannerAgent error: %s", exc)
            self.status = AgentStatus.ERROR
            return AgentOutput(status=AgentStatus.ERROR, error=str(exc))

    def _sequence_to_nodes(self, sequence: list[str], graph_data: dict) -> list[dict]:
        graph_node_map = {node.get("id"): node for node in graph_data.get("nodes", [])}
        result = []
        for index, node_id in enumerate(sequence):
            node = graph_node_map.get(node_id, {})
            result.append({
                "knowledge_node_id": node_id,
                "order_index": index,
                "reason": self._reason_for(node),
                "suggested_duration_minutes": self._duration_for(node),
            })
        return result

    def _reason_for(self, node: dict) -> str:
        chapter = node.get("chapter_name") or ""
        name = node.get("name") or node.get("id") or "this knowledge point"
        if chapter:
            return f"Prioritized by prerequisite readiness and mastery state; belongs to {chapter}: {name}."
        return f"Prioritized by prerequisite readiness and mastery state: {name}."

    def _duration_for(self, node: dict) -> int:
        category = node.get("category")
        if category in {"algorithm", "theory"}:
            return 45
        if category == "tool":
            return 25
        return 30

    async def _run_llm_fallback(self, profile: dict, graph_data: dict, course_name: str) -> AgentOutput:
        valid_ids = {node.get("id", "") for node in graph_data.get("nodes", [])}
        user_prompt = PATH_PLANNER_USER_PROMPT.format(
            course_name=course_name,
            profile_json=json.dumps(profile, ensure_ascii=False, indent=2),
            graph_json=json.dumps(graph_data, ensure_ascii=False, indent=2),
        )
        text = await chat(
            [
                {"role": "system", "content": PATH_PLANNER_SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.2,
            max_tokens=8192,
        )
        match = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
        if match:
            text = match.group(1)
        try:
            payload = json.loads(text)
        except json.JSONDecodeError as exc:
            return AgentOutput(status=AgentStatus.ERROR, error=f"Failed to parse path plan JSON: {exc}")

        nodes = [
            node for node in payload.get("nodes", [])
            if node.get("knowledge_node_id", "") in valid_ids
        ]
        if not nodes:
            return AgentOutput(status=AgentStatus.ERROR, error="Path planning result is empty.")
        return AgentOutput(
            status=AgentStatus.DONE,
            data={"nodes": nodes, "summary": payload.get("summary", "")},
            summary=f"Generated {len(nodes)} nodes with LLM fallback.",
        )
