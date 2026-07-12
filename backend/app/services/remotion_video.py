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

_PLACEHOLDER_TEXTS = {
    "?",
    "??",
    "???",
    "todo",
    "tbd",
    "placeholder",
    "core concept",
    "concept visual",
    "title card with key points",
}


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


def _is_placeholder_text(value: str) -> bool:
    text = value.strip()
    if not text:
        return True
    return text.lower() in _PLACEHOLDER_TEXTS or set(text) <= {"?", "？"}


def _coerce_text(value: Any, fallback: str = "") -> str:
    if value is None:
        return fallback
    text = str(value).strip()
    return fallback if _is_placeholder_text(text) else text


def _coerce_duration(value: Any, fallback: int = 8) -> int:
    try:
        duration = int(float(value))
    except (TypeError, ValueError):
        duration = fallback
    return max(4, min(duration, 18))


def _default_scenes(node_name: str, description: str) -> list[dict[str, Any]]:
    return [
        {
            "heading": f"{node_name}：先看学习目标",
            "narration": description or f"在智径课堂，我们先抓住 {node_name} 的核心问题，再用例子把关键步骤串起来。",
            "visual": "智径课堂知识卡片，突出本节目标与关键路径",
            "bullets": [node_name, "核心概念", "应用场景"],
            "duration_seconds": 10,
        },
        {
            "heading": "关键概念拆解",
            "narration": f"把 {node_name} 拆成定义、条件和常见误区三部分，先建立稳定的理解框架。",
            "visual": "三栏结构图，依次展示定义、条件、误区",
            "bullets": ["定义", "条件", "误区"],
            "duration_seconds": 10,
        },
        {
            "heading": "跟着例子走一遍",
            "narration": "通过一个小例题把抽象概念落到具体步骤，帮助你判断自己是否真正会用。",
            "visual": "例题演算卡片，步骤从左到右推进",
            "bullets": ["读题", "建模", "验证"],
            "duration_seconds": 10,
        },
        {
            "heading": "本节收束",
            "narration": "最后回到学习目标，确认你需要带走的结论和下一步练习方向。",
            "visual": "智径课堂总结面板，勾选本节要点",
            "bullets": ["记住结论", "完成练习", "更新掌握度"],
            "duration_seconds": 10,
        },
    ]


def build_video_spec(llm_text: str, node_name: str, description: str = "") -> dict[str, Any]:
    """Build a safe Remotion storyboard spec from LLM output."""
    parsed = _extract_json(llm_text) or {}
    scenes = parsed.get("scenes") if isinstance(parsed.get("scenes"), list) else []
    normalized_scenes: list[dict[str, Any]] = []

    for raw_scene in scenes[:6]:
        if not isinstance(raw_scene, dict):
            continue
        bullets = raw_scene.get("bullets")
        if not isinstance(bullets, list):
            bullets = []
        clean_bullets = [_coerce_text(item) for item in bullets[:4]]
        clean_bullets = [item for item in clean_bullets if item]
        normalized_scenes.append({
            "heading": _coerce_text(raw_scene.get("heading"), f"{node_name}：先看学习目标"),
            "narration": _coerce_text(
                raw_scene.get("narration"),
                description or f"在智径课堂，我们先抓住 {node_name} 的核心问题，再用例子把关键步骤串起来。",
            ),
            "visual": _coerce_text(raw_scene.get("visual"), "智径课堂知识卡片，突出本节目标与关键路径"),
            "bullets": clean_bullets,
            "duration_seconds": _coerce_duration(raw_scene.get("duration_seconds"), 8),
        })

    if not normalized_scenes:
        normalized_scenes = _default_scenes(node_name, description)

    duration_seconds = sum(scene["duration_seconds"] for scene in normalized_scenes)
    return {
        "title": _coerce_text(parsed.get("title"), f"智径课堂：{node_name} 教学视频"),
        "subtitle": _coerce_text(parsed.get("subtitle"), f"基于知识图谱与强化学习的自适应学习系统 · {description or f'用一段短视频梳理 {node_name} 的核心脉络'}"),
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
        "title": spec.get("title"),
        "subtitle": spec.get("subtitle"),
        "node_name": spec.get("node_name"),
        "spec": spec,
    }
