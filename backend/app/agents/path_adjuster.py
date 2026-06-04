"""动态路径调整 Agent — 根据评估结果调整后续学习路径。"""

import json
import logging
import re

from app.agents.base import AgentInput, AgentOutput, BaseAgent
from app.agents.messages import AgentStatus
from app.prompts.path_adjuster import PATH_ADJUSTER_SYSTEM_PROMPT, PATH_ADJUSTER_USER_PROMPT
from app.services.llm import chat

logger = logging.getLogger(__name__)


class PathAdjusterAgent(BaseAgent):
    agent_id = "path_adjuster"
    name = "路径动态调整Agent"
    description = "根据节点评估结果，智能调整后续学习路径（增删改排序和深度）"

    async def run(self, input: AgentInput) -> AgentOutput:
        self.status = AgentStatus.RUNNING

        try:
            graph_data = input.task_data.get("graph_data")
            completed_nodes = input.task_data.get("completed_nodes", [])
            planned_nodes = input.task_data.get("planned_nodes", [])
            candidate_nodes = input.task_data.get("candidate_nodes", [])
            latest_eval = input.task_data.get("latest_eval", {})
            history_summary = input.task_data.get("history_summary", "暂无历史评估")
            profile = input.task_data.get("profile", {})

            if not graph_data or not graph_data.get("nodes"):
                return AgentOutput(status=AgentStatus.ERROR, error="知识图谱为空")

            self.report_progress("formatting", 10, "正在整理路径状态...")

            # 格式化各输入段
            graph_json = json.dumps(graph_data, ensure_ascii=False, indent=2)
            completed_text = self._format_nodes(completed_nodes)
            planned_text = self._format_nodes(planned_nodes)
            candidate_text = self._format_nodes(candidate_nodes)
            profile_text = self._format_profile(profile)

            node_name = latest_eval.get("node_name", "未知节点")
            score = latest_eval.get("score", 0)
            dimension_scores = json.dumps(latest_eval.get("dimension_scores", {}), ensure_ascii=False)
            weak_points = json.dumps(latest_eval.get("weak_points", []), ensure_ascii=False)
            recommendation = latest_eval.get("recommendation", "")

            self.report_progress("calling_llm", 50, "正在分析评估结果并调整路径...")

            user_prompt = PATH_ADJUSTER_USER_PROMPT.format(
                graph_json=graph_json,
                completed_nodes_text=completed_text or "暂无",
                planned_nodes_text=planned_text or "暂无",
                candidate_nodes_text=candidate_text or "暂无",
                node_name=node_name,
                score=score,
                dimension_scores=dimension_scores,
                weak_points=weak_points,
                recommendation=recommendation,
                history_summary=history_summary,
                profile_text=profile_text,
            )

            messages = [
                {"role": "system", "content": PATH_ADJUSTER_SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ]

            text = await chat(messages, temperature=0.2, max_tokens=4096)
            logger.info(f"PathAdjuster response length: {len(text)}")

            # 解析 JSON
            self.report_progress("parsing", 85, "正在解析调整结果...")
            json_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
            if json_match:
                text = json_match.group(1)
            result = json.loads(text)

            adjustments = result.get("adjustments", [])
            remaining_nodes = result.get("remaining_nodes", [])
            summary = result.get("summary", "")
            next_suggestion = result.get("next_node_suggestion", "")

            # 验证 knowledge_node_id 有效性
            valid_ids = {n.get("id", "") for n in graph_data["nodes"]}
            valid_remaining = [
                n for n in remaining_nodes
                if n.get("knowledge_node_id", "") in valid_ids
            ]

            self.status = AgentStatus.DONE
            return AgentOutput(
                status=AgentStatus.DONE,
                data={
                    "adjustments": adjustments,
                    "remaining_nodes": valid_remaining,
                    "summary": summary,
                    "next_node_suggestion": next_suggestion,
                },
                summary=summary or f"路径已调整，{len(adjustments)} 项变更",
            )

        except json.JSONDecodeError as e:
            logger.error(f"PathAdjuster parse error: {e}, text: {text[:500]}")
            self.status = AgentStatus.ERROR
            return AgentOutput(status=AgentStatus.ERROR, error=f"调整结果解析失败: {e}")
        except Exception as e:
            logger.error(f"PathAdjuster error: {e}")
            self.status = AgentStatus.ERROR
            return AgentOutput(status=AgentStatus.ERROR, error=str(e))

    def _format_nodes(self, nodes: list[dict]) -> str:
        """格式化节点列表为文本。"""
        if not nodes:
            return "（无）"
        lines = []
        for i, n in enumerate(nodes):
            nid = n.get("knowledge_node_id", n.get("id", "?"))
            name = n.get("name", n.get("knowledge_node_name", nid))
            category = n.get("category", "")
            depth = n.get("depth", "standard")
            status = n.get("status", "")
            lines.append(
                f"{i + 1}. {name} (id={nid}, category={category}, "
                f"depth={depth}{', status=' + status if status else ''})"
            )
        return "\n".join(lines)

    def _format_profile(self, profile: dict) -> str:
        """格式化学生画像为文本。"""
        if not profile:
            return "暂无画像信息"
        parts = []
        for key, label in [
            ("major", "专业"), ("grade", "年级"),
            ("knowledge_base", "知识基础"), ("learning_goal", "学习目标"),
            ("learning_pace", "学习节奏"), ("weak_points", "薄弱点"),
            ("cognitive_style", "认知风格"),
        ]:
            val = profile.get(key, "")
            if val:
                parts.append(f"- {label}: {val}")
        return "\n".join(parts) if parts else "暂无画像信息"
