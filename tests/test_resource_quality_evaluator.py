import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.agents import resource_quality_evaluator as evaluator_module
from app.agents.base import AgentInput
from app.agents.resource_quality_evaluator import ResourceQualityEvaluatorAgent
from app.core.config import Settings


def test_resource_quality_evaluator_defaults_to_xfyun_x2_flash():
    settings = Settings(_env_file=None)

    assert settings.resource_eval_base_url == "https://spark-api-open.xf-yun.com/agent/v1/"
    assert settings.resource_eval_model == "spark-x"
    assert settings.resource_eval_thinking_type == "disabled"


def test_resource_quality_evaluator_calls_xfyun_with_thinking_disabled(monkeypatch):
    captured_client = {}
    captured_request = {}

    class FakeCompletions:
        async def create(self, **kwargs):
            captured_request.update(kwargs)

            class Message:
                content = (
                    '{"overall_score": 91, "verdict": "pass", '
                    '"dimensions": {"factual_grounding": 92, "knowledge_alignment": 90, '
                    '"personalization": 88, "format_validity": 95, "learning_value": 91}, '
                    '"hallucination_risks": [], "missing_points": [], '
                    '"revision_suggestions": [], "case_ready": true}'
                )

            class Choice:
                message = Message()

            class Response:
                choices = [Choice()]

            return Response()

    class FakeChat:
        completions = FakeCompletions()

    class FakeClient:
        chat = FakeChat()

        def __init__(self, **kwargs):
            captured_client.update(kwargs)

    monkeypatch.setattr(evaluator_module, "AsyncOpenAI", FakeClient)
    monkeypatch.setattr(evaluator_module.settings, "resource_eval_api_key", "test-password")
    monkeypatch.setattr(evaluator_module.settings, "resource_eval_base_url", "https://spark-api-open.xf-yun.com/agent/v1/")
    monkeypatch.setattr(evaluator_module.settings, "resource_eval_model", "spark-x")
    monkeypatch.setattr(evaluator_module.settings, "resource_eval_timeout_seconds", 12.0)

    output = asyncio.run(ResourceQualityEvaluatorAgent().run(AgentInput(task_data={
        "content": "逻辑回归用于二分类任务。",
        "resource_type": "doc",
        "title": "逻辑回归",
        "source_model": "deepseek-chat",
        "knowledge_node_id": "node-1",
        "node_name": "逻辑回归",
    })))

    assert captured_client == {
        "api_key": "test-password",
        "base_url": "https://spark-api-open.xf-yun.com/agent/v1/",
        "timeout": 12.0,
    }
    assert captured_request["model"] == "spark-x"
    assert captured_request["extra_body"] == {"thinking": {"type": "disabled"}}
    assert output.data["quality_score"] == 91
    assert output.data["quality_evaluation"]["evaluator_model"] == "spark-x"
