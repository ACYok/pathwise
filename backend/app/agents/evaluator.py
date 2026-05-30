"""评估相关 Agent — 节点评估、补强生成、课程评估。"""

import json
import logging
import re

from app.agents.base import AgentInput, AgentOutput, BaseAgent
from app.agents.messages import AgentStatus
from app.prompts.evaluator import (
    NODE_EVALUATION_SYSTEM_PROMPT,
    NODE_EVALUATION_USER_PROMPT,
    REINFORCEMENT_SYSTEM_PROMPT,
    REINFORCEMENT_USER_PROMPT,
    COURSE_ASSESSMENT_SYSTEM_PROMPT,
    COURSE_ASSESSMENT_USER_PROMPT,
)
from app.services.llm import chat

logger = logging.getLogger(__name__)


def _extract_json(text: str) -> dict:
    """从 LLM 回复中提取 JSON 对象。"""
    match = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if match:
        return json.loads(match.group(1).strip())
    return json.loads(text.strip())


class NodeEvaluationAgent(BaseAgent):
    agent_id = "node_evaluator"
    name = "节点评估Agent"
    description = "基于LLM对学习节点进行多维评估，替代简单的二元判定"

    async def run(self, input: AgentInput) -> AgentOutput:
        self.status = AgentStatus.RUNNING

        try:
            node_name = input.task_data.get("node_name", "")
            node_description = input.task_data.get("node_description", "")
            quiz_results = input.task_data.get("quiz_results", [])
            chunk_context = input.task_data.get("chunk_context", "")
            profile_context = input.task_data.get("profile_context", "")
            code_practice = input.task_data.get("code_practice")

            if not node_name:
                return AgentOutput(status=AgentStatus.ERROR, error="缺少知识点名称")

            self.report_progress("formatting", 10, "正在整理答题记录...")
            quiz_text = self._format_quiz_results(quiz_results)
            code_text = self._format_code_practice(code_practice) if code_practice else ""
            code_section = f"\n## 代码练习结果\n{code_text}" if code_text else ""

            user_prompt = NODE_EVALUATION_USER_PROMPT.format(
                node_name=node_name,
                node_description=node_description or "暂无描述",
                quiz_results=quiz_text,
                code_practice_section=code_section,
                chunk_context=chunk_context[:6000] if chunk_context else "暂无教材内容",
                profile_context=profile_context or "暂无画像信息",
            )

            messages = [
                {"role": "system", "content": NODE_EVALUATION_SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ]

            text = await chat(messages, temperature=0.2, max_tokens=2048)
            self.report_progress("done", 95, "正在生成评估建议...")
            result = _extract_json(text)

            self.status = AgentStatus.DONE
            return AgentOutput(
                status=AgentStatus.DONE,
                data={
                    "passed": result.get("passed", False),
                    "score": result.get("score", 0),
                    "dimension_scores": result.get("dimension_scores", {}),
                    "understanding_summary": result.get("understanding_summary", ""),
                    "weak_points": result.get("weak_points", []),
                    "recommendation": result.get("recommendation", ""),
                },
                summary=f"评估完成: {node_name}, 得分 {result.get('score', 0)}, {'通过' if result.get('passed') else '需补强'}",
            )

        except (json.JSONDecodeError, KeyError) as e:
            logger.error(f"NodeEvaluationAgent parse error: {e}")
            self.status = AgentStatus.ERROR
            return AgentOutput(status=AgentStatus.ERROR, error=f"评估结果解析失败: {str(e)}")
        except Exception as e:
            logger.error(f"NodeEvaluationAgent error: {e}")
            self.status = AgentStatus.ERROR
            return AgentOutput(status=AgentStatus.ERROR, error=str(e))

    def _format_quiz_results(self, quiz_results: list[dict]) -> str:
        if not quiz_results:
            return "（学生未提交答题记录，请根据教材内容覆盖范围进行大致的掌握度评估）"

        lines = []
        for i, qr in enumerate(quiz_results, 1):
            lines.append(
                f"第{i}题: {qr.get('question', '')}\n"
                f"  学生答案: {qr.get('student_answer', '未作答')}\n"
                f"  正确答案: {qr.get('correct_answer', '')}\n"
                f"  是否正确: {'是' if qr.get('is_correct') else '否'}"
            )
        return "\n".join(lines)

    def _format_code_practice(self, code_practice: dict) -> str:
        """格式化代码练习结果。"""
        if not code_practice:
            return ""
        code = code_practice.get("code", "")
        output = code_practice.get("output", "")
        passed = code_practice.get("passed", False)
        lines = [
            "学生提交了代码练习：",
            f"```python\n{code[:2000]}\n```",
            f"运行结果: {'通过' if passed else '未通过或未运行'}",
        ]
        if output:
            lines.append(f"输出:\n```\n{output[:1000]}\n```")
        return "\n".join(lines)


class ReinforcementAgent(BaseAgent):
    agent_id = "reinforcer"
    name = "补强内容Agent"
    description = "为未通过的节点自动生成补强学习内容"

    async def run(self, input: AgentInput) -> AgentOutput:
        self.status = AgentStatus.RUNNING

        try:
            node_name = input.task_data.get("node_name", "")
            weak_points = input.task_data.get("weak_points", [])
            recommendation = input.task_data.get("recommendation", "")
            chunk_context = input.task_data.get("chunk_context", "")

            if not node_name:
                return AgentOutput(status=AgentStatus.ERROR, error="缺少知识点名称")

            self.report_progress("preparing", 10, "正在分析薄弱点...")
            weak_text = "\n".join(f"- {wp}" for wp in weak_points) if weak_points else "未具体指出"

            user_prompt = REINFORCEMENT_USER_PROMPT.format(
                node_name=node_name,
                weak_points=weak_text,
                recommendation=recommendation or "请针对性进行巩固学习",
                chunk_context=chunk_context[:6000] if chunk_context else "暂无教材内容",
            )

            messages = [
                {"role": "system", "content": REINFORCEMENT_SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ]

            content = await chat(messages, temperature=0.4, max_tokens=2048)

            self.report_progress("done", 100, "补强内容生成完成")
            self.status = AgentStatus.DONE
            return AgentOutput(
                status=AgentStatus.DONE,
                data={
                    "title": f"{node_name} 补强学习材料",
                    "content": content,
                    "focus_points": weak_points if isinstance(weak_points, list) else [weak_points],
                },
                summary=f"已生成 {node_name} 补强内容",
            )

        except Exception as e:
            logger.error(f"ReinforcementAgent error: {e}")
            self.status = AgentStatus.ERROR
            return AgentOutput(status=AgentStatus.ERROR, error=str(e))


class CourseAssessmentAgent(BaseAgent):
    agent_id = "course_assessor"
    name = "课程评估Agent"
    description = "对整个课程的学习效果进行综合评估"

    async def run(self, input: AgentInput) -> AgentOutput:
        self.status = AgentStatus.RUNNING

        try:
            profile = input.task_data.get("profile", {})
            node_results = input.task_data.get("node_results", [])
            course_name = input.task_data.get("course_name", "")

            self.report_progress("formatting", 10, "正在汇总各节点评估结果...")
            node_summary = self._format_node_results(node_results)

            user_prompt = COURSE_ASSESSMENT_USER_PROMPT.format(
                course_name=course_name or "机器学习",
                profile=json.dumps(profile, ensure_ascii=False, indent=2),
                node_results=node_summary,
            )

            messages = [
                {"role": "system", "content": COURSE_ASSESSMENT_SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ]

            text = await chat(messages, temperature=0.3, max_tokens=2048)
            self.report_progress("done", 95, "正在生成课程综合报告...")
            result = _extract_json(text)

            self.status = AgentStatus.DONE
            return AgentOutput(
                status=AgentStatus.DONE,
                data={
                    "overall_score": result.get("overall_score", 0),
                    "dimension_scores": result.get("dimension_scores", {}),
                    "strength_areas": result.get("strength_areas", []),
                    "weakness_areas": result.get("weakness_areas", []),
                    "recommendation": result.get("recommendation", ""),
                },
                summary=f"课程评估完成，综合得分: {result.get('overall_score', 0)}",
            )

        except (json.JSONDecodeError, KeyError) as e:
            logger.error(f"CourseAssessmentAgent parse error: {e}")
            self.status = AgentStatus.ERROR
            return AgentOutput(status=AgentStatus.ERROR, error=f"评估结果解析失败: {str(e)}")
        except Exception as e:
            logger.error(f"CourseAssessmentAgent error: {e}")
            self.status = AgentStatus.ERROR
            return AgentOutput(status=AgentStatus.ERROR, error=str(e))

    def _format_node_results(self, node_results: list[dict]) -> str:
        if not node_results:
            return "（暂无节点评估数据）"

        lines = []
        for nr in node_results:
            lines.append(
                f"- {nr.get('node_name', '未知节点')}: "
                f"得分 {nr.get('score', 'N/A')}, "
                f"{'通过' if nr.get('passed') else '未通过'}, "
                f"薄弱点: {nr.get('weak_points', [])}"
            )
        return "\n".join(lines)
