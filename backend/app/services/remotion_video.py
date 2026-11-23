"""Render generated learning-video resources with Remotion."""

from __future__ import annotations

import hashlib
import json
import math
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[3]
BACKEND_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_STORAGE_ROOT = BACKEND_ROOT / "storage"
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

_SHOT_TYPES = {"hook", "concept", "example", "practice", "summary"}
_BOARD_KINDS = {"definition", "formula", "example", "warning", "check"}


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
        numeric = float(value)
        if not math.isfinite(numeric):
            raise ValueError
        duration = int(numeric)
    except (TypeError, ValueError, OverflowError):
        duration = fallback
    return max(6, min(duration, 22))


def _coerce_list(value: Any) -> list[Any]:
    if isinstance(value, list):
        return value
    if value is None:
        return []
    return [value]


def _coerce_choice(value: Any, choices: set[str], fallback: str) -> str:
    text = _coerce_text(value).lower()
    return text if text in choices else fallback


def _coerce_board_step(raw_step: Any, fallback_label: str, fallback_kind: str = "step") -> dict[str, str] | None:
    if isinstance(raw_step, dict):
        label = _coerce_text(raw_step.get("label"), fallback_label)
        content = _coerce_text(raw_step.get("content"), label)
        note = _coerce_text(raw_step.get("note"))
        kind = _coerce_choice(raw_step.get("kind"), _BOARD_KINDS, fallback_kind)
    else:
        content = _coerce_text(raw_step)
        if not content:
            return None
        label = fallback_label
        note = ""
        kind = fallback_kind

    if not content:
        return None

    step = {
        "label": label,
        "content": content,
        "kind": kind,
    }
    if note:
        step["note"] = note
    return step


def _default_board_steps(node_name: str, description: str = "") -> list[dict[str, str]]:
    return [
        {
            "label": "核心",
            "content": description or f"抓住 {node_name} 的核心概念",
            "kind": "definition",
        },
        {
            "label": "方法",
            "content": "把定义、条件和使用步骤串成可复述的理解",
            "kind": "step",
        },
        {
            "label": "检查",
            "content": "用一个小问题确认是否真正会用",
            "kind": "example",
        },
    ]


def _normalize_shots(raw_shots: Any, node_name: str, description: str) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    for index, raw_shot in enumerate(_coerce_list(raw_shots)[:6]):
        shot = _normalize_shot(raw_shot, node_name, description, index)
        if shot:
            normalized.append(shot)
    return normalized


def _normalize_shot(raw_shot: Any, node_name: str, description: str, index: int = 0) -> dict[str, Any] | None:
    if not isinstance(raw_shot, dict):
        return None

    heading_fallbacks = [
        f"{node_name}：先看学习目标",
        "关键概念拆解",
        "跟着例子走一遍",
        "本节收束",
    ]
    narration_fallbacks = [
        description or f"我们先抓住 {node_name} 的核心问题，再把关键步骤串起来。",
        f"把 {node_name} 拆成定义、条件和常见误区三部分，建立稳定的理解框架。",
        "通过一个小例题把抽象概念落到具体步骤，判断自己是否真正会用。",
        "最后回到学习目标，确认你需要带走的结论和下一步练习方向。",
    ]
    fallback_heading = heading_fallbacks[min(index, len(heading_fallbacks) - 1)]
    fallback_narration = narration_fallbacks[min(index, len(narration_fallbacks) - 1)]

    board_steps: list[dict[str, str]] = []
    for step_index, raw_step in enumerate(_coerce_list(raw_shot.get("board_steps"))[:5]):
        step = _coerce_board_step(raw_step, f"步骤 {step_index + 1}", "step")
        if step:
            board_steps.append(step)
    if not board_steps:
        board_steps = _default_board_steps(node_name, description)

    emphasis = [_coerce_text(item) for item in _coerce_list(raw_shot.get("emphasis"))[:4]]
    emphasis = [item for item in emphasis if item]

    return {
        "type": _coerce_choice(raw_shot.get("type"), _SHOT_TYPES, "concept"),
        "heading": _coerce_text(raw_shot.get("heading"), fallback_heading),
        "narration": _coerce_text(raw_shot.get("narration"), fallback_narration),
        "teacher_cue": _coerce_text(raw_shot.get("teacher_cue"), "在白板上逐步写出关键概念，并用箭头串联推理过程。"),
        "board_steps": board_steps,
        "emphasis": emphasis,
        "duration_seconds": _coerce_duration(raw_shot.get("duration_seconds"), 10),
    }


def _legacy_scene_to_shot(scene: dict[str, Any], node_name: str, description: str, index: int = 0) -> dict[str, Any]:
    visual = _coerce_text(scene.get("visual"), "智径课堂知识卡片，突出本节目标与关键路径")
    bullets = [_coerce_text(item) for item in _coerce_list(scene.get("bullets"))[:5]]
    bullets = [item for item in bullets if item]
    board_steps: list[dict[str, str]] = []
    for bullet_index, bullet in enumerate(bullets):
        step = _coerce_board_step(
            {"label": f"要点 {bullet_index + 1}", "content": bullet, "kind": "definition" if bullet_index == 0 else "step"},
            f"要点 {bullet_index + 1}",
            "definition" if bullet_index == 0 else "step",
        )
        if step:
            board_steps.append(step)

    return {
        "type": "concept",
        "heading": _coerce_text(scene.get("heading"), f"{node_name}：先看学习目标"),
        "narration": _coerce_text(
            scene.get("narration"),
            description or f"在智径课堂，我们先抓住 {node_name} 的核心问题，再用例子把关键步骤串起来。",
        ),
        "teacher_cue": f"围绕{visual}逐步讲解。",
        "board_steps": board_steps or _default_board_steps(node_name, description),
        "emphasis": bullets[:2],
        "duration_seconds": _coerce_duration(scene.get("duration_seconds"), 10),
    }


def _default_shots(node_name: str, description: str) -> list[dict[str, Any]]:
    return [
        {
            "type": "hook",
            "heading": f"{node_name}：先看学习目标",
            "narration": description or f"在智径课堂，我们先抓住 {node_name} 的核心问题，再用例子把关键步骤串起来。",
            "teacher_cue": "在白板中央写下学习目标，并标出本节的关键路径。",
            "board_steps": _default_board_steps(node_name, description),
            "emphasis": [node_name, "学习目标"],
            "duration_seconds": 10,
        },
        {
            "type": "concept",
            "heading": "关键概念拆解",
            "narration": f"把 {node_name} 拆成定义、条件和常见误区三部分，先建立稳定的理解框架。",
            "teacher_cue": "用三栏白板依次写出定义、条件和误区。",
            "board_steps": [
                {"label": "定义", "content": "先说清它是什么", "kind": "definition"},
                {"label": "条件", "content": "再说明什么时候使用", "kind": "step"},
                {"label": "误区", "content": "最后提醒容易混淆的地方", "kind": "warning"},
            ],
            "emphasis": ["定义", "条件", "误区"],
            "duration_seconds": 10,
        },
        {
            "type": "example",
            "heading": "跟着例子走一遍",
            "narration": "通过一个小例题把抽象概念落到具体步骤，帮助你判断自己是否真正会用。",
            "teacher_cue": "从左到右演算例题步骤，并在关键转折处停顿强调。",
            "board_steps": [
                {"label": "读题", "content": "找出已知条件和目标", "kind": "step"},
                {"label": "建模", "content": "把概念对应到解题步骤", "kind": "example"},
                {"label": "验证", "content": "检查结果是否满足题意", "kind": "step"},
            ],
            "emphasis": ["读题", "建模", "验证"],
            "duration_seconds": 10,
        },
        {
            "type": "summary",
            "heading": "本节收束",
            "narration": "最后回到学习目标，确认你需要带走的结论和下一步练习方向。",
            "teacher_cue": "勾选本节要点，并在右下角写下检查问题。",
            "board_steps": [
                {"label": "结论", "content": "复述本节最重要的结论", "kind": "summary"},
                {"label": "练习", "content": "完成一道对应练习题", "kind": "step"},
                {"label": "掌握度", "content": "根据结果更新学习路径", "kind": "step"},
            ],
            "emphasis": ["结论", "练习", "掌握度"],
            "duration_seconds": 10,
        },
    ]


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
    shots = _normalize_shots(parsed.get("shots"), node_name, description)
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

    if not shots and normalized_scenes:
        shots = [
            _legacy_scene_to_shot(scene, node_name, description, index)
            for index, scene in enumerate(normalized_scenes)
        ]

    if not shots:
        shots = _default_shots(node_name, description)

    if not normalized_scenes:
        normalized_scenes = _default_scenes(node_name, description)
        if parsed.get("shots"):
            normalized_scenes = [
                {
                    "heading": shot["heading"],
                    "narration": shot["narration"],
                    "visual": shot["teacher_cue"],
                    "bullets": [step["content"] for step in shot["board_steps"]],
                    "duration_seconds": shot["duration_seconds"],
                }
                for shot in shots
            ]

    duration_seconds = sum(shot["duration_seconds"] for shot in shots)
    return {
        "title": _coerce_text(parsed.get("title"), f"智径课堂：{node_name} 教学视频"),
        "subtitle": _coerce_text(parsed.get("subtitle"), f"基于知识图谱与强化学习的自适应学习系统 · {description or f'用一段短视频梳理 {node_name} 的核心脉络'}"),
        "teaching_goal": _coerce_text(parsed.get("teaching_goal"), f"理解 {node_name} 的核心概念、关键步骤与应用方式"),
        "hook": _coerce_text(parsed.get("hook"), f"{node_name} 为什么值得现在掌握？"),
        "summary": _coerce_text(parsed.get("summary"), f"回顾 {node_name} 的关键结论，并把它连接到下一步练习。"),
        "checkpoint_question": _coerce_text(parsed.get("checkpoint_question"), f"你能用自己的话说明 {node_name} 的关键步骤吗？"),
        "node_name": node_name,
        "description": description,
        "fps": 30,
        "width": 1280,
        "height": 720,
        "duration_seconds": duration_seconds,
        "shots": shots,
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
