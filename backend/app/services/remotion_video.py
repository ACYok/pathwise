"""Render generated learning-video resources with Remotion."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_STORAGE_ROOT = PROJECT_ROOT / "storage"
DEFAULT_FRONTEND_DIR = PROJECT_ROOT / "frontend"

RunCommand = Callable[..., Any]


def _extract_json(text: str) -> dict[str, Any] | None:
    content = (text or "").strip()
    fenced = re.search(r"```(?:json)?\s*([\s\S]*?)```", content, re.IGNORECASE)
    if fenced:
        content = fenced.group(1).strip()
    try:
        parsed = json.loads(content)
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) else None


def _coerce_text(value: Any, fallback: str = "") -> str:
    if value is None:
        return fallback
    text = str(value).strip()
    return text or fallback


def _coerce_duration(value: Any, fallback: int = 8) -> int:
    try:
        duration = int(float(value))
    except (TypeError, ValueError):
        duration = fallback
    return max(4, min(duration, 18))


def build_video_spec(llm_text: str, node_name: str, description: str = "") -> dict[str, Any]:
    """Build a safe Remotion storyboard spec from LLM output."""
    parsed = _extract_json(llm_text) or {}
    scenes = parsed.get("scenes") if isinstance(parsed.get("scenes"), list) else []
    normalized_scenes: list[dict[str, Any]] = []

    for index, raw_scene in enumerate(scenes[:6], start=1):
        if not isinstance(raw_scene, dict):
            continue
        bullets = raw_scene.get("bullets")
        if not isinstance(bullets, list):
            bullets = []
        normalized_scenes.append({
            "heading": _coerce_text(raw_scene.get("heading"), f"?? {index}"),
            "narration": _coerce_text(raw_scene.get("narration"), description or node_name),
            "visual": _coerce_text(raw_scene.get("visual"), "concept visual"),
            "bullets": [_coerce_text(item) for item in bullets[:4] if _coerce_text(item)],
            "duration_seconds": _coerce_duration(raw_scene.get("duration_seconds"), 8),
        })

    if not normalized_scenes:
        normalized_scenes = [{
            "heading": "Core concept",
            "narration": description or f"This video explains the key ideas of {node_name}.",
            "visual": "title card with key points",
            "bullets": [node_name, "concept", "example"],
            "duration_seconds": 10,
        }]

    duration_seconds = sum(scene["duration_seconds"] for scene in normalized_scenes)
    return {
        "title": _coerce_text(parsed.get("title"), f"{node_name} teaching video"),
        "subtitle": _coerce_text(parsed.get("subtitle"), description or "personalized learning resource"),
        "node_name": node_name,
        "description": description,
        "fps": 30,
        "width": 1280,
        "height": 720,
        "duration_seconds": duration_seconds,
        "scenes": normalized_scenes,
    }


def _safe_slug(value: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9_-]+", "-", value).strip("-").lower()
    return slug[:80] or "learning-video"


def _default_npm_command() -> str:
    return "npm.cmd" if sys.platform.startswith("win") else "npm"


def render_video_resource(
    spec: dict[str, Any],
    knowledge_node_id: str,
    course_id: int,
    *,
    storage_root: str | Path = DEFAULT_STORAGE_ROOT,
    frontend_dir: str | Path = DEFAULT_FRONTEND_DIR,
    run_command: RunCommand = subprocess.run,
    npm_command: str | None = None,
    timeout_seconds: int = 300,
) -> dict[str, Any]:
    """Render a Remotion storyboard to an MP4 and return resource metadata."""
    storage_root = Path(storage_root)
    frontend_dir = Path(frontend_dir)
    videos_dir = storage_root / "videos"
    specs_dir = storage_root / "video_specs"
    videos_dir.mkdir(parents=True, exist_ok=True)
    specs_dir.mkdir(parents=True, exist_ok=True)

    spec_json = json.dumps(spec, ensure_ascii=False, sort_keys=True, indent=2)
    digest = hashlib.sha1(spec_json.encode("utf-8")).hexdigest()[:10]
    file_stem = f"course-{course_id}-{_safe_slug(knowledge_node_id)}-{digest}"
    spec_path = specs_dir / f"{file_stem}.json"
    output_path = videos_dir / f"{file_stem}.mp4"
    spec_path.write_text(spec_json, encoding="utf-8")

    if not output_path.exists():
        cmd = [
            npm_command or _default_npm_command(),
            "run",
            "render:resource-video",
            "--",
            "--spec",
            str(spec_path),
            "--out",
            str(output_path),
        ]
        run_command(
            cmd,
            cwd=str(frontend_dir),
            timeout=timeout_seconds,
            check=True,
            capture_output=True,
            text=True,
        )

    if not output_path.exists():
        raise RuntimeError("Remotion did not create the expected video file")

    return {
        "video_url": f"/media/videos/{output_path.name}",
        "file_path": str(output_path),
        "spec_path": str(spec_path),
        "duration_seconds": spec.get("duration_seconds", 0),
        "renderer": "remotion",
        "spec": spec,
    }
