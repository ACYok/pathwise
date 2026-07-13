"""HTTP client for the local OpenMAIC classroom generator."""

from __future__ import annotations

import json
from urllib import error, request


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


class OpenmaicClient:
    def __init__(self, base_url: str = "http://localhost:3000", timeout: float = 30.0):
        self.base_url = base_url.rstrip("/")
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
        return self._request_json("POST", "/api/zhijing-classroom", spec)

    def get_generation_status(self, job_id: str) -> dict:
        return self._request_json("GET", f"/api/generate-classroom/{job_id}")
