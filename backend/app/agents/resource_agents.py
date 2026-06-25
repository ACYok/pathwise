"""资源生成 Agent — 文档、题库、导图、代码、视频脚本。"""

import json
import logging
import re

from app.agents.base import AgentInput, AgentOutput, BaseAgent
from app.agents.messages import AgentStatus
from app.prompts.resource_generator import (
    DOC_GENERATOR_SYSTEM_PROMPT,
    DOC_GENERATOR_USER_PROMPT,
    QUIZ_GENERATOR_SYSTEM_PROMPT,
    QUIZ_GENERATOR_USER_PROMPT,
    MINDMAP_GENERATOR_SYSTEM_PROMPT,
    MINDMAP_GENERATOR_USER_PROMPT,
    CODE_GENERATOR_SYSTEM_PROMPT,
    CODE_GENERATOR_USER_PROMPT,
    VIDEO_GENERATOR_SYSTEM_PROMPT,
    VIDEO_GENERATOR_USER_PROMPT,
)
from app.services.llm import chat
from app.services.remotion_video import build_video_spec, render_video_resource

logger = logging.getLogger(__name__)


def _context_with_profile(chunk_context: str, profile_context: str) -> str:
    if not profile_context:
        return chunk_context
    return f"{chunk_context}\n\n---\n学生画像与节点策略：\n{profile_context}"


class DocGeneratorAgent(BaseAgent):
    agent_id = "doc_generator"
    name = "文档生成Agent"
    description = "基于知识点和教材内容，生成 Markdown 讲解文档"

    async def run(self, input: AgentInput) -> AgentOutput:
        self.status = AgentStatus.RUNNING

        try:
            node_name = input.task_data.get("node_name", "")
            category = input.task_data.get("category", "")
            description = input.task_data.get("description", "")
            chunk_context = input.task_data.get("chunk_context", "")
            difficulty = input.task_data.get("difficulty", "medium")
            profile_context = input.task_data.get("profile_context", "")

            if not node_name:
                return AgentOutput(status=AgentStatus.ERROR, error="缺少知识点名称")

            self.report_progress("preparing", 10, "正在准备知识数据...")
            user_prompt = DOC_GENERATOR_USER_PROMPT.format(
                node_name=node_name,
                category=category,
                description=description,
                chunk_context=chunk_context[:8000],
                difficulty=difficulty,
                profile_context=profile_context[:500],
            )

            messages = [
                {"role": "system", "content": DOC_GENERATOR_SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ]

            self.report_progress("llm_calling", 50, "正在调用大语言模型生成文档...")
            text = await chat(messages, temperature=0.4, max_tokens=4096)
            self.report_progress("done", 100, f"文档生成完成 ({len(text)}字)")

            self.status = AgentStatus.DONE
            return AgentOutput(
                status=AgentStatus.DONE,
                data={"title": f"{node_name} 讲解文档", "content": text, "resource_type": "doc"},
                summary=f"已生成 {node_name} 讲解文档",
            )

        except Exception as e:
            logger.error(f"DocGenerator error: {e}")
            self.status = AgentStatus.ERROR
            return AgentOutput(status=AgentStatus.ERROR, error=str(e))


class QuizGeneratorAgent(BaseAgent):
    agent_id = "quiz_generator"
    name = "题库生成Agent"
    description = "基于知识点生成练习题（选择/填空/简答）"

    async def run(self, input: AgentInput) -> AgentOutput:
        self.status = AgentStatus.RUNNING

        try:
            node_name = input.task_data.get("node_name", "")
            description = input.task_data.get("description", "")
            chunk_context = input.task_data.get("chunk_context", "")
            profile_context = input.task_data.get("profile_context", "")

            if not node_name:
                return AgentOutput(status=AgentStatus.ERROR, error="缺少知识点名称")

            self.report_progress("preparing", 10, "正在准备题库数据...")
            user_prompt = QUIZ_GENERATOR_USER_PROMPT.format(
                node_name=node_name,
                description=description,
                chunk_context=_context_with_profile(chunk_context, profile_context)[:8000],
            )

            messages = [
                {"role": "system", "content": QUIZ_GENERATOR_SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ]

            self.report_progress("llm_calling", 50, "正在调用大语言模型生成题目...")
            text = await chat(messages, temperature=0.4, max_tokens=4096)

            # 解析 JSON
            json_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
            if json_match:
                text = json_match.group(1)
            self.report_progress("parsing", 80, "正在解析题目JSON...")
            quiz_data = json.loads(text)

            self.status = AgentStatus.DONE
            return AgentOutput(
                status=AgentStatus.DONE,
                data={
                    "title": f"{node_name} 练习题",
                    "content": json.dumps(quiz_data, ensure_ascii=False),
                    "resource_type": "quiz",
                    "questions": quiz_data.get("questions", []),
                },
                summary=f"已生成 {len(quiz_data.get('questions', []))} 道题",
            )

        except json.JSONDecodeError as e:
            logger.error(f"QuizGenerator JSON parse error: {e}")
            self.status = AgentStatus.ERROR
            return AgentOutput(status=AgentStatus.ERROR, error=f"题目 JSON 解析失败: {e}")
        except Exception as e:
            logger.error(f"QuizGenerator error: {e}")
            self.status = AgentStatus.ERROR
            return AgentOutput(status=AgentStatus.ERROR, error=str(e))


class MindmapGeneratorAgent(BaseAgent):
    agent_id = "mindmap_generator"
    name = "导图生成Agent"
    description = "基于知识点生成思维导图大纲"

    async def run(self, input: AgentInput) -> AgentOutput:
        self.status = AgentStatus.RUNNING
        try:
            node_name = input.task_data.get("node_name", "")
            description = input.task_data.get("description", "")
            chunk_context = input.task_data.get("chunk_context", "")
            profile_context = input.task_data.get("profile_context", "")
            if not node_name:
                return AgentOutput(status=AgentStatus.ERROR, error="缺少知识点名称")
            self.report_progress("preparing", 10, "正在准备导图数据...")
            user_prompt = MINDMAP_GENERATOR_USER_PROMPT.format(
                node_name=node_name, description=description, chunk_context=_context_with_profile(chunk_context, profile_context)[:8000],
            )
            messages = [
                {"role": "system", "content": MINDMAP_GENERATOR_SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ]
            self.report_progress("llm_calling", 50, "正在调用大语言模型生成导图...")
            text = await chat(messages, temperature=0.4, max_tokens=2048)
            self.report_progress("done", 100, "导图生成完成")
            self.status = AgentStatus.DONE
            return AgentOutput(
                status=AgentStatus.DONE,
                data={"title": f"{node_name} 思维导图", "content": text, "resource_type": "mindmap"},
                summary=f"已生成 {node_name} 思维导图",
            )
        except Exception as e:
            logger.error(f"MindmapGenerator error: {e}")
            self.status = AgentStatus.ERROR
            return AgentOutput(status=AgentStatus.ERROR, error=str(e))


class CodeGeneratorAgent(BaseAgent):
    agent_id = "code_generator"
    name = "代码生成Agent"
    description = "基于知识点生成 Python 代码示例"

    async def run(self, input: AgentInput) -> AgentOutput:
        self.status = AgentStatus.RUNNING
        try:
            node_name = input.task_data.get("node_name", "")
            description = input.task_data.get("description", "")
            chunk_context = input.task_data.get("chunk_context", "")
            profile_context = input.task_data.get("profile_context", "")
            if not node_name:
                return AgentOutput(status=AgentStatus.ERROR, error="缺少知识点名称")
            self.report_progress("preparing", 10, "正在准备代码数据...")
            user_prompt = CODE_GENERATOR_USER_PROMPT.format(
                node_name=node_name, description=description, chunk_context=_context_with_profile(chunk_context, profile_context)[:8000],
            )
            messages = [
                {"role": "system", "content": CODE_GENERATOR_SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ]
            text = await chat(messages, temperature=0.4, max_tokens=4096)
            self.report_progress("done", 100, "代码示例生成完成")
            self.status = AgentStatus.DONE
            return AgentOutput(
                status=AgentStatus.DONE,
                data={"title": f"{node_name} 代码示例", "content": text, "resource_type": "code"},
                summary=f"已生成 {node_name} 代码示例",
            )
        except Exception as e:
            logger.error(f"CodeGenerator error: {e}")
            self.status = AgentStatus.ERROR
            return AgentOutput(status=AgentStatus.ERROR, error=str(e))


class VideoGeneratorAgent(BaseAgent):
    agent_id = "video_generator"
    name = "\u89c6\u9891\u751f\u6210Agent"
    description = "\u57fa\u4e8e\u77e5\u8bc6\u70b9\u751f\u6210\u5e76\u6e32\u67d3 Remotion \u6559\u5b66\u89c6\u9891"

    async def run(self, input: AgentInput) -> AgentOutput:
        self.status = AgentStatus.RUNNING
        try:
            node_name = input.task_data.get("node_name", "")
            description = input.task_data.get("description", "")
            chunk_context = input.task_data.get("chunk_context", "")
            profile_context = input.task_data.get("profile_context", "")
            knowledge_node_id = input.context.get("knowledge_node_id", node_name) if input.context else node_name
            course_id = input.context.get("course_id", 1) if input.context else 1
            if not node_name:
                return AgentOutput(status=AgentStatus.ERROR, error="\u7f3a\u5c11\u77e5\u8bc6\u70b9\u540d\u79f0")

            self.report_progress("preparing", 10, "\u6b63\u5728\u51c6\u5907\u6559\u5b66\u89c6\u9891\u5206\u955c\u6570\u636e...")
            user_prompt = VIDEO_GENERATOR_USER_PROMPT.format(
                node_name=node_name,
                description=description,
                chunk_context=_context_with_profile(chunk_context, profile_context)[:8000],
            )
            messages = [
                {"role": "system", "content": VIDEO_GENERATOR_SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ]
            self.report_progress("llm_calling", 45, "\u6b63\u5728\u751f\u6210 Remotion \u89c6\u9891\u5206\u955c...")
            storyboard_text = await chat(messages, temperature=0.45, max_tokens=3072)
            video_spec = build_video_spec(storyboard_text, node_name=node_name, description=description)

            self.report_progress("rendering", 75, "\u6b63\u5728\u4f7f\u7528 Remotion \u6e32\u67d3\u6559\u5b66\u89c6\u9891...")
            render_result = render_video_resource(
                video_spec,
                knowledge_node_id=str(knowledge_node_id),
                course_id=int(course_id or 1),
            )
            self.report_progress("done", 100, "\u6559\u5b66\u89c6\u9891\u6e32\u67d3\u5b8c\u6210")
            self.status = AgentStatus.DONE
            return AgentOutput(
                status=AgentStatus.DONE,
                data={
                    "title": render_result.get("title") or f"{node_name} \u6559\u5b66\u89c6\u9891",
                    "content": render_result["video_url"],
                    "resource_type": "video",
                    "file_path": render_result["file_path"],
                    "metadata": {
                        "renderer": "remotion",
                        "video_url": render_result["video_url"],
                        "duration_seconds": render_result["duration_seconds"],
                        "title": render_result.get("title"),
                        "subtitle": render_result.get("subtitle"),
                        "node_name": render_result.get("node_name"),
                        "spec_path": render_result["spec_path"],
                        "spec": video_spec,
                    },
                    "source_model": "deepseek-chat+remotion",
                },
                summary=f"\u5df2\u751f\u6210 {node_name} Remotion \u6559\u5b66\u89c6\u9891",
            )
        except Exception as e:
            logger.error(f"VideoGenerator error: {e}")
            self.status = AgentStatus.ERROR
            return AgentOutput(status=AgentStatus.ERROR, error=str(e))
