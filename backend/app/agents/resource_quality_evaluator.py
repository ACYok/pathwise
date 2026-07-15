"""Resource quality evaluator Agent."""

from __future__ import annotations

import json
import re
from typing import Any

from openai import AsyncOpenAI

from app.agents.base import AgentInput, AgentOutput, BaseAgent
from app.agents.messages import AgentStatus
from app.core.config import settings
from app.prompts.resource_quality_evaluator import (
    RESOURCE_QUALITY_EVALUATOR_SYSTEM_PROMPT,
    RESOURCE_QUALITY_EVALUATOR_USER_PROMPT,
)


DIMENSION_KEYS = (
    "factual_grounding",
    "knowledge_alignment",
    "personalization",
    "format_validity",
    "learning_value",
)


def quality_level_for_score(score: int) -> str:
    if score >= 90:
        return "excellent"
    if score >= 75:
        return "good"
    if score >= 60:
        return "needs_review"
    return "poor"


def _extract_json_object(text: str) -> dict[str, Any]:
    match = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if match:
        text = match.group(1)
    return json.loads(text.strip())


def _score(value: Any, default: int = 0) -> int:
    try:
        numeric = int(round(float(value)))
    except (TypeError, ValueError):
        numeric = default
    return max(0, min(100, numeric))


def _string_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item) for item in value if str(item).strip()]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def normalize_quality_evaluation(raw: dict[str, Any], evaluator_model: str) -> dict[str, Any]:
    dimensions_raw = raw.get("dimensions") if isinstance(raw.get("dimensions"), dict) else {}
    dimensions = {
        key: _score(dimensions_raw.get(key), 0)
        for key in DIMENSION_KEYS
    }
    if any(dimensions.values()):
        default_overall = round(sum(dimensions.values()) / len(dimensions))
    else:
        default_overall = 0
    overall = _score(raw.get("overall_score"), default_overall)
    verdict = str(raw.get("verdict") or "").strip()
    if verdict not in {"pass", "needs_revision", "fail"}:
        verdict = "pass" if overall >= 75 else "needs_revision" if overall >= 60 else "fail"
    evaluation = {
        "overall_score": overall,
        "verdict": verdict,
        "dimensions": dimensions,
        "hallucination_risks": _string_list(raw.get("hallucination_risks")),
        "missing_points": _string_list(raw.get("missing_points")),
        "revision_suggestions": _string_list(raw.get("revision_suggestions")),
        "case_ready": bool(raw.get("case_ready")) and verdict == "pass" and overall >= 75,
        "evaluator_model": evaluator_model,
    }
    return {
        "quality_score": overall,
        "quality_level": quality_level_for_score(overall),
        "quality_evaluation": evaluation,
    }


def fallback_quality_evaluation(reason: str, content: str | None = None) -> dict[str, Any]:
    has_content = bool((content or "").strip())
    score = 60 if has_content else 30
    raw = {
        "overall_score": score,
        "verdict": "needs_revision" if has_content else "fail",
        "dimensions": {
            "factual_grounding": score,
            "knowledge_alignment": score,
            "personalization": 50 if has_content else 20,
            "format_validity": score,
            "learning_value": score,
        },
        "hallucination_risks": [reason],
        "missing_points": [],
        "revision_suggestions": ["配置外部资源质量评估模型后重新评估该资源。"],
        "case_ready": False,
    }
    return normalize_quality_evaluation(raw, "local-fallback")


class ResourceQualityEvaluatorAgent(BaseAgent):
    agent_id = "resource_quality_evaluator"
    name = "资源质量评估Agent"
    description = "使用独立外部模型对生成资源进行质量评分和幻觉风险审查"

    async def run(self, input: AgentInput) -> AgentOutput:
        self.status = AgentStatus.RUNNING
        data = input.task_data
        content = data.get("content", "")
        if not settings.resource_eval_api_key:
            report = fallback_quality_evaluation("External resource evaluator API key is not configured.", content)
            self.status = AgentStatus.DONE
            return AgentOutput(status=AgentStatus.DONE, data=report, summary="Resource quality fallback evaluation completed.")

        prompt = RESOURCE_QUALITY_EVALUATOR_USER_PROMPT.format(
            knowledge_node_id=data.get("knowledge_node_id", ""),
            node_name=data.get("node_name", ""),
            category=data.get("category", ""),
            description=data.get("description", ""),
            profile_context=(data.get("profile_context") or "暂无画像信息")[:2000],
            chunk_context=(data.get("chunk_context") or "暂无教材内容")[:6000],
            resource_type=data.get("resource_type", ""),
            title=data.get("title", ""),
            source_model=data.get("source_model", ""),
            content=(content or "")[:10000],
        )
        try:
            client = AsyncOpenAI(
                api_key=settings.resource_eval_api_key,
                base_url=settings.resource_eval_base_url,
                timeout=settings.resource_eval_timeout_seconds,
            )
            response = await client.chat.completions.create(
                model=settings.resource_eval_model,
                messages=[
                    {"role": "system", "content": RESOURCE_QUALITY_EVALUATOR_SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.1,
                max_tokens=2048,
                stream=False,
                extra_body={"thinking": {"type": settings.resource_eval_thinking_type}},
            )
            text = response.choices[0].message.content or "{}"
            report = normalize_quality_evaluation(_extract_json_object(text), settings.resource_eval_model)
            self.status = AgentStatus.DONE
            return AgentOutput(status=AgentStatus.DONE, data=report, summary=f"Resource quality score: {report['quality_score']}")
        except Exception as exc:
            report = fallback_quality_evaluation(f"External resource evaluator failed: {exc}", content)
            self.status = AgentStatus.DONE
            return AgentOutput(status=AgentStatus.DONE, data=report, summary="Resource quality fallback evaluation completed.")
