"""智能辅导 Agent — 基于 RAG 的知识库问答。"""

import logging

from app.agents.base import AgentInput, AgentOutput, BaseAgent
from app.agents.messages import AgentStatus
from app.prompts.tutor import TUTOR_SYSTEM_PROMPT, TUTOR_USER_PROMPT
from app.services.llm import chat

logger = logging.getLogger(__name__)


class TutorAgent(BaseAgent):
    agent_id = "tutor"
    name = "智能辅导Agent"
    description = "基于RAG的知识库问答，支持多轮对话，根据学生画像和当前学习节点提供辅导"

    async def run(self, input: AgentInput) -> AgentOutput:
        self.status = AgentStatus.RUNNING

        try:
            question = input.task_data.get("question", "")
            history = input.task_data.get("history", [])
            node_name = input.task_data.get("node_name", "")
            profile_context = input.task_data.get("profile_context", "")
            chunk_context = input.task_data.get("chunk_context", "")

            if not question:
                return AgentOutput(status=AgentStatus.ERROR, error="缺少问题内容")

            self.report_progress("rag_retrieving", 15, "正在检索知识库...")
            node_context = f"正在学习：{node_name}" if node_name else "未指定具体学习节点"

            user_prompt = TUTOR_USER_PROMPT.format(
                profile_context=profile_context or "暂无画像信息",
                node_context=node_context,
                chunk_context=chunk_context[:8000] if chunk_context else "暂无相关教材内容",
                question=question,
            )

            messages = [
                {"role": "system", "content": TUTOR_SYSTEM_PROMPT},
            ]
            for h in history[-10:]:
                messages.append({"role": h.get("role", "user"), "content": h.get("content", "")})
            messages.append({"role": "user", "content": user_prompt})

            answer = await chat(messages, temperature=0.4, max_tokens=2048)
            self.report_progress("done", 100, f"辅导回答完成 ({len(answer)}字)")

            sources = []
            if chunk_context:
                sources = self._extract_sources(chunk_context)

            self.status = AgentStatus.DONE
            return AgentOutput(
                status=AgentStatus.DONE,
                data={"answer": answer, "sources": sources},
                summary=f"已回答问题: {question[:50]}",
            )

        except Exception as e:
            logger.error(f"TutorAgent error: {e}")
            self.status = AgentStatus.ERROR
            return AgentOutput(status=AgentStatus.ERROR, error=str(e))

    def _extract_sources(self, chunk_context: str) -> list[dict]:
        sources = []
        for i, line in enumerate(chunk_context.split("\n\n")[:3]):
            text = line.strip()[:200]
            if text:
                sources.append({"index": i + 1, "content": text})
        return sources
