"""HTTP client for the local OpenMAIC classroom generator."""

from __future__ import annotations

import json
from urllib import error, request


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

        if not body:
            return {}
        return json.loads(body)

    def start_zhijing_classroom(self, spec: dict) -> dict:
        return self._request_json("POST", "/api/zhijing-classroom", spec)

    def get_generation_status(self, job_id: str) -> dict:
        return self._request_json("GET", f"/api/generate-classroom/{job_id}")
