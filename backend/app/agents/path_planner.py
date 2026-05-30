"""路径规划 Agent — 基于学生画像和知识图谱生成个性化学习路径。"""

import json
import logging
import re

from app.agents.base import AgentInput, AgentOutput, BaseAgent
from app.agents.messages import AgentStatus
from app.prompts.path_planner import PATH_PLANNER_SYSTEM_PROMPT, PATH_PLANNER_USER_PROMPT
from app.services.llm import chat

logger = logging.getLogger(__name__)


class PathPlannerAgent(BaseAgent):
    agent_id = "path_planner"
    name = "路径规划Agent"
    description = "基于学生画像和知识图谱，生成个性化学习路径"

    async def run(self, input: AgentInput) -> AgentOutput:
        self.status = AgentStatus.RUNNING

        try:
            profile = input.task_data.get("profile")
            graph_data = input.task_data.get("graph_data")
            course_name = input.task_data.get("course_name", "机器学习")

            if not profile:
                return AgentOutput(status=AgentStatus.ERROR, error="缺少学生画像数据")
            if not graph_data or not graph_data.get("nodes"):
                return AgentOutput(status=AgentStatus.ERROR, error="知识图谱为空，请先构建课程知识图谱")

            self.report_progress("loading_profile", 10, "正在加载学生画像...")
            # 构建有效 node_id 集合用于验证
            valid_ids = {n.get("id", "") for n in graph_data["nodes"]}

            # 构建 prompt
            self.report_progress("loading_graph", 30, f"正在加载知识图谱 ({len(graph_data['nodes'])}个节点)...")
            profile_json = json.dumps(profile, ensure_ascii=False, indent=2)
            graph_json = json.dumps(graph_data, ensure_ascii=False, indent=2)
            user_prompt = PATH_PLANNER_USER_PROMPT.format(
                course_name=course_name,
                profile_json=profile_json,
                graph_json=graph_json,
            )

            messages = [
                {"role": "system", "content": PATH_PLANNER_SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ]

            text = await chat(messages, temperature=0.2, max_tokens=8192)
            logger.info(f"LLM response length: {len(text)}, first 100 chars: {text[:100]}")

            # 解析 JSON
            self.report_progress("parsing", 80, "正在解析学习路径...")
            json_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
            if json_match:
                text = json_match.group(1)
                logger.info(f"Extracted JSON from code block, length: {len(text)}")
            else:
                logger.warning(f"No code block found in response")
            result = json.loads(text)

            nodes = result.get("nodes", [])
            if not nodes:
                return AgentOutput(status=AgentStatus.ERROR, error="路径规划结果为空")

            # 验证 knowledge_node_id 有效
            for node in nodes:
                nid = node.get("knowledge_node_id", "")
                if nid not in valid_ids:
                    logger.warning(f"Unknown knowledge_node_id: {nid}, skipping")

            valid_nodes = [n for n in nodes if n.get("knowledge_node_id", "") in valid_ids]

            self.status = AgentStatus.DONE
            return AgentOutput(
                status=AgentStatus.DONE,
                data={
                    "nodes": valid_nodes,
                    "summary": result.get("summary", ""),
                },
                summary=f"已生成 {len(valid_nodes)} 个学习节点",
            )

        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse path plan JSON: {e}")
            self.status = AgentStatus.ERROR
            return AgentOutput(status=AgentStatus.ERROR, error=f"路径规划结果解析失败: {e}")
        except Exception as e:
            logger.error(f"PathPlannerAgent error: {e}")
            self.status = AgentStatus.ERROR
            return AgentOutput(status=AgentStatus.ERROR, error=str(e))
