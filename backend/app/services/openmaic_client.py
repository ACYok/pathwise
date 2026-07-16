"""HTTP client for the local OpenMAIC classroom generator."""

from __future__ import annotations

import json
from urllib import error, request

from app.core.config import settings


def _openmaic_error_message(result: dict) -> str:
    for key in ("error", "message", "details"):
        value = result.get(key)
        if value:
            return str(value)
    return "OpenMAIC request failed."


def _parse_response_body(body: str) -> dict:
    if not body.strip():
        raise RuntimeError("OpenMAIC returned empty response.")
    try:
        result = json.loads(body)
    except json.JSONDecodeError as exc:
        raise RuntimeError("OpenMAIC returned invalid JSON.") from exc
    if not isinstance(result, dict):
        raise RuntimeError("OpenMAIC returned invalid response.")
    if result.get("success") is False:
        raise RuntimeError(_openmaic_error_message(result))
    return result


def _string(value: object, fallback: str) -> str:
    if isinstance(value, str) and value.strip():
        return value.strip()
    return fallback


def _dict(value: object) -> dict:
    return value if isinstance(value, dict) else {}


def _list_text(value: object, fallback: str) -> str:
    if not isinstance(value, list):
        return fallback
    normalized = [str(item).strip() for item in value if str(item).strip()]
    return "、".join(normalized) if normalized else fallback


def _build_generate_classroom_payload(spec: dict) -> dict:
    brand = _dict(spec.get("brand"))
    course = _dict(spec.get("course"))
    knowledge_node = _dict(spec.get("knowledge_node"))
    student_profile = _dict(spec.get("student_profile"))
    learning_context = _dict(spec.get("learning_context"))
    classroom_strategy = _dict(spec.get("classroom_strategy"))
    resource_bundle = _dict(spec.get("resource_bundle"))

    product_name = _string(brand.get("product_name"), "智径互动课堂")
    course_name = _string(course.get("name"), "未命名课程")
    course_description = _string(course.get("description"), "暂无课程描述")
    knowledge_node_name = _string(knowledge_node.get("name"), "未命名知识点")
    learning_goal = _string(student_profile.get("learning_goal"), "完成本知识点学习")
    cognitive_style = _string(student_profile.get("cognitive_style"), "未指定")
    resource_preference = _string(student_profile.get("resource_preference"), "未指定")
    personalization_strategy = _string(learning_context.get("personalization_strategy"), "standard")
    depth = _string(learning_context.get("depth"), "standard")
    focus_weak_points = _list_text(
        classroom_strategy.get("must_focus_on") or student_profile.get("weak_points"),
        "暂无明确薄弱点",
    )
    remediation_strategy = _string(learning_context.get("remediation_strategy"), "根据学生反馈动态补救")
    success_criteria = _string(learning_context.get("success_criteria"), "能够准确解释核心概念并完成课堂练习")
    source_resource_ids = resource_bundle.get("source_resource_ids")
    source_resource_ids_text = (
        ", ".join(str(item) for item in source_resource_ids)
        if isinstance(source_resource_ids, list) and source_resource_ids
        else "none"
    )
    resource_text = _string(resource_bundle.get("text"), "暂无已发布学习资源正文")

    base_context = "\n".join(
        [
            "智径个性化课堂上下文",
            f"课程：{course_name}",
            f"课程说明：{course_description}",
            f"知识点：{knowledge_node_name}",
            f"学生目标：{learning_goal}",
            f"认知风格：{cognitive_style}",
            f"资源偏好：{resource_preference}",
            f"个性化策略：{personalization_strategy}",
            f"学习深度：{depth}",
            f"必须聚焦薄弱点：{focus_weak_points}",
            f"补救策略：{remediation_strategy}",
            f"达成标准：{success_criteria}",
            f"source resource ids: {source_resource_ids_text}",
        ]
    )
    requirement = "\n".join(
        [
            f"{product_name} - {knowledge_node_name}",
            f"课程：{course_name}",
            f"知识点：{knowledge_node_name}",
            f"学生目标：{learning_goal}",
            f"认知风格：{cognitive_style}",
            f"资源偏好：{resource_preference}",
            f"个性化策略：{personalization_strategy}",
            f"学习深度：{depth}",
            f"必须聚焦薄弱点：{focus_weak_points}",
            f"补救策略：{remediation_strategy}",
            f"达成标准：{success_criteria}",
            "请生成中文多智能体课堂，包含教师、助教、互动提问、练习反馈与面向薄弱点的补救讲解。",
        ]
    )
    return {
        "requirement": requirement,
        "pdfContent": {
            "text": f"{base_context}\n\n资源正文：\n{resource_text}",
            "images": [],
        },
        "enableWebSearch": True,
        "enableImageGeneration": False,
        "enableVideoGeneration": False,
        "enableTTS": False,
        "agentMode": "generate",
    }


class OpenmaicClient:
    def __init__(self, base_url: str | None = None, timeout: float = 30.0):
        self.base_url = (base_url or settings.openmaic_base_url).rstrip("/")
        self.timeout = timeout

    def _request_json(self, method: str, path: str, payload: dict | None = None) -> dict:
        data = None
        headers = {"Accept": "application/json"}
        if payload is not None:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"

        req = request.Request(
            f"{self.base_url}{path}",
            data=data,
            headers=headers,
            method=method,
        )
        try:
            with request.urlopen(req, timeout=self.timeout) as response:
                body = response.read().decode("utf-8")
        except error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"OpenMAIC request failed: {exc.code} {body}") from exc
        except error.URLError as exc:
            raise RuntimeError(f"OpenMAIC request failed: {exc.reason}") from exc

        return _parse_response_body(body)

    def start_zhijing_classroom(self, spec: dict) -> dict:
        return self._request_json("POST", "/api/generate-classroom", _build_generate_classroom_payload(spec))

    def get_generation_status(self, job_id: str) -> dict:
        return self._request_json("GET", f"/api/generate-classroom/{job_id}")
