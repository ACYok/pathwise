# Remotion 老师讲解型教学视频实现计划

> **面向 AI 代理的工作者：** 必需子技能：使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐任务实现此计划。步骤使用复选框（`- [ ]`）语法来跟踪进度。

**目标：** 将当前像 PPT 放映的视频资源生成链路升级为老师讲解型 Remotion 微课，支持分镜、板书步骤、例题推演和同步字幕。

**架构：** 后端 prompt 与 `build_video_spec` 生成稳定的老师讲解型 `shots` 协议，并兼容旧 `scenes`。前端 Remotion 新增纯函数层负责旧格式转换、按帧选中分镜和板书步骤，`VideoResource.tsx` 只负责渲染教学白板式画面。

**技术栈：** FastAPI 后端 Python、pytest、React + Remotion、Vitest、TypeScript。

---

## 文件结构

- 修改：`backend/app/prompts/resource_generator.py`
  - 职责：要求 LLM 输出老师讲解型微课 JSON，包含 `shots`、`board_steps`、`teacher_cue`、`emphasis`。
- 修改：`backend/app/services/remotion_video.py`
  - 职责：解析新旧 LLM 输出，规范化为稳定 `VideoSpec`，清理占位文本，生成中文 fallback。
- 修改：`backend/app/agents/resource_agents.py`
  - 职责：确认 metadata 继续写入完整 `spec`、`duration_seconds`、`title`、`subtitle`、`node_name`，如字段缺失则补齐。
- 修改：`tests/test_learning_center_backend.py`
  - 职责：覆盖新格式、旧格式兼容、fallback 和时长约束。
- 创建：`frontend/remotion/storyboard.ts`
  - 职责：定义 Remotion 视频 spec 类型，转换旧 `scenes`，计算当前 shot、当前 board step 和播放进度。
- 创建：`frontend/remotion/storyboard.test.ts`
  - 职责：用 Vitest 验证分镜转换和按帧节奏。
- 修改：`frontend/remotion/VideoResource.tsx`
  - 职责：渲染老师讲解型白板/黑板微课画面。
- 修改：`frontend/remotion/Root.tsx`
  - 职责：提供新格式 default spec，用于本地预览和 render fallback。
- 修改：`frontend/remotion/render-resource-video.test.mjs`
  - 职责：保留现有渲染命令测试；若不需要改动，只在最终验证时运行。

---

### 任务 1：后端老师讲解型 spec 规范化

**文件：**
- 修改：`tests/test_learning_center_backend.py`
- 修改：`backend/app/services/remotion_video.py`

- [ ] **步骤 1：编写失败测试：新格式 shots 被保留并清理**

在 `tests/test_learning_center_backend.py` 中现有 Remotion 测试附近加入：

```python
def test_build_video_spec_normalizes_teacher_led_shots():
    llm_text = json.dumps({
        "title": "梯度下降老师讲解",
        "subtitle": "用一次参数更新理解梯度下降",
        "teaching_goal": "理解梯度下降如何沿着损失下降方向更新参数",
        "hook": "为什么模型会自己变得更准？",
        "shots": [
            {
                "type": "concept",
                "heading": "先写出核心想法",
                "narration": "我们先把梯度下降看成沿着坡度往低处走。",
                "teacher_cue": "在白板左侧写下目标函数，在右侧标出下降方向。",
                "board_steps": [
                    {
                        "label": "目标",
                        "content": "让损失函数 J(theta) 变小",
                        "note": "每次只走一小步",
                        "kind": "definition",
                    },
                    {
                        "label": "方向",
                        "content": "沿负梯度方向更新参数",
                        "kind": "formula",
                    },
                ],
                "emphasis": ["损失函数", "负梯度"],
                "duration_seconds": 14,
            }
        ],
        "summary": "梯度下降就是按坡度信息逐步降低损失。",
        "checkpoint_question": "如果学习率太大，参数更新会发生什么？",
    }, ensure_ascii=False)

    spec = build_video_spec(llm_text, node_name="梯度下降", description="机器学习中的参数优化方法")

    assert spec["teaching_goal"] == "理解梯度下降如何沿着损失下降方向更新参数"
    assert spec["hook"] == "为什么模型会自己变得更准？"
    assert spec["summary"] == "梯度下降就是按坡度信息逐步降低损失。"
    assert spec["checkpoint_question"] == "如果学习率太大，参数更新会发生什么？"
    assert len(spec["shots"]) == 1
    shot = spec["shots"][0]
    assert shot["type"] == "concept"
    assert shot["teacher_cue"].startswith("在白板左侧")
    assert shot["emphasis"] == ["损失函数", "负梯度"]
    assert shot["board_steps"][0]["label"] == "目标"
    assert shot["board_steps"][1]["kind"] == "formula"
    assert spec["duration_seconds"] == 14
```

- [ ] **步骤 2：运行测试验证失败**

运行：

```powershell
pytest tests/test_learning_center_backend.py::test_build_video_spec_normalizes_teacher_led_shots -q
```

预期：FAIL，失败原因是 `build_video_spec` 返回值还没有 `teaching_goal` 或 `shots`。

- [ ] **步骤 3：编写失败测试：旧 scenes 转换为 shots**

继续在 `tests/test_learning_center_backend.py` 中加入：

```python
def test_build_video_spec_converts_legacy_scenes_to_teacher_led_shots():
    llm_text = json.dumps({
        "title": "旧格式视频",
        "subtitle": "旧格式也要能播放",
        "scenes": [
            {
                "heading": "拆开核心概念",
                "narration": "先看定义，再看使用条件。",
                "visual": "三栏结构图",
                "bullets": ["定义", "条件", "误区"],
                "duration_seconds": 10,
            }
        ],
    }, ensure_ascii=False)

    spec = build_video_spec(llm_text, node_name="进程调度", description="操作系统调度策略")

    assert "shots" in spec
    assert spec["shots"][0]["heading"] == "拆开核心概念"
    assert spec["shots"][0]["type"] == "concept"
    assert spec["shots"][0]["teacher_cue"] == "围绕三栏结构图逐步讲解。"
    assert [step["content"] for step in spec["shots"][0]["board_steps"]] == ["定义", "条件", "误区"]
    assert spec["shots"][0]["board_steps"][0]["kind"] == "definition"
```

- [ ] **步骤 4：运行测试验证失败**

运行：

```powershell
pytest tests/test_learning_center_backend.py::test_build_video_spec_converts_legacy_scenes_to_teacher_led_shots -q
```

预期：FAIL，失败原因是旧 `scenes` 还没有转换为 `shots`。

- [ ] **步骤 5：实现最少后端规范化代码**

在 `backend/app/services/remotion_video.py` 中保留现有 public 函数签名，新增这些辅助函数：

```python
_SHOT_TYPES = {"hook", "concept", "example", "mistake", "summary"}
_BOARD_KINDS = {"definition", "formula", "example", "warning", "check"}


def _coerce_list(value: Any, limit: int) -> list[Any]:
    return value[:limit] if isinstance(value, list) else []


def _coerce_choice(value: Any, allowed: set[str], fallback: str) -> str:
    text = _coerce_text(value, fallback).lower()
    return text if text in allowed else fallback


def _coerce_board_step(raw_step: Any, index: int) -> dict[str, Any] | None:
    if isinstance(raw_step, str):
        content = _coerce_text(raw_step)
        if not content:
            return None
        return {
            "label": f"步骤 {index + 1}",
            "content": content,
            "note": "",
            "kind": "definition" if index == 0 else "example",
        }
    if not isinstance(raw_step, dict):
        return None
    content = _coerce_text(raw_step.get("content"))
    if not content:
        return None
    return {
        "label": _coerce_text(raw_step.get("label"), f"步骤 {index + 1}"),
        "content": content,
        "note": _coerce_text(raw_step.get("note"), ""),
        "kind": _coerce_choice(raw_step.get("kind"), _BOARD_KINDS, "example"),
    }


def _default_board_steps(node_name: str) -> list[dict[str, Any]]:
    return [
        {"label": "问题", "content": f"先判断 {node_name} 要解决什么问题", "note": "把学习目标写清楚", "kind": "definition"},
        {"label": "方法", "content": "再拆成定义、条件和操作步骤", "note": "每一步都对应一个判断", "kind": "example"},
    ]
```

将 `build_video_spec` 改为：

```python
def build_video_spec(llm_text: str, node_name: str, description: str = "") -> dict[str, Any]:
    """Build a safe teacher-led Remotion storyboard spec from LLM output."""
    parsed = _extract_json(llm_text) or {}
    normalized_shots = _normalize_shots(parsed, node_name, description)
    if not normalized_shots:
        normalized_shots = _default_shots(node_name, description)

    duration_seconds = sum(shot["duration_seconds"] for shot in normalized_shots)
    return {
        "title": _coerce_text(parsed.get("title"), f"智径课堂：{node_name} 教学视频"),
        "subtitle": _coerce_text(parsed.get("subtitle"), f"像老师讲课一样理解 {node_name}"),
        "node_name": node_name,
        "description": description,
        "teaching_goal": _coerce_text(parsed.get("teaching_goal"), f"掌握 {node_name} 的核心概念和基本用法"),
        "hook": _coerce_text(parsed.get("hook"), f"{node_name} 到底解决了什么问题？"),
        "summary": _coerce_text(parsed.get("summary"), f"回到 {node_name}，记住定义、步骤和常见误区。"),
        "checkpoint_question": _coerce_text(parsed.get("checkpoint_question"), f"你能用自己的话说出 {node_name} 的关键步骤吗？"),
        "fps": 30,
        "width": 1280,
        "height": 720,
        "duration_seconds": duration_seconds,
        "shots": normalized_shots,
    }
```

并新增 `_normalize_shots`、`_legacy_scene_to_shot`、`_default_shots`，实现要点：

```python
def _normalize_shots(parsed: dict[str, Any], node_name: str, description: str) -> list[dict[str, Any]]:
    raw_shots = _coerce_list(parsed.get("shots"), 6)
    if raw_shots:
        return [_normalize_shot(raw, index, node_name, description) for index, raw in enumerate(raw_shots) if isinstance(raw, dict)]
    legacy_scenes = _coerce_list(parsed.get("scenes"), 6)
    return [_legacy_scene_to_shot(scene, index, node_name, description) for index, scene in enumerate(legacy_scenes) if isinstance(scene, dict)]
```

- [ ] **步骤 6：运行后端目标测试验证通过**

运行：

```powershell
pytest tests/test_learning_center_backend.py::test_build_video_spec_normalizes_teacher_led_shots tests/test_learning_center_backend.py::test_build_video_spec_converts_legacy_scenes_to_teacher_led_shots -q
```

预期：两个测试 PASS。

- [ ] **步骤 7：Commit**

运行：

```powershell
git add backend/app/services/remotion_video.py tests/test_learning_center_backend.py
git commit -m "feat: 规范化老师讲解型视频分镜"
```

---

### 任务 2：视频 prompt 输出老师讲解型分镜

**文件：**
- 修改：`backend/app/prompts/resource_generator.py`
- 修改：`tests/test_learning_center_backend.py`

- [ ] **步骤 1：编写失败测试：prompt 要求输出老师讲解字段**

在 `tests/test_learning_center_backend.py` 中加入：

```python
def test_video_generator_prompt_requires_teacher_led_storyboard_fields():
    from app.prompts.resource_generator import VIDEO_GENERATOR_SYSTEM_PROMPT

    assert "老师讲解型" in VIDEO_GENERATOR_SYSTEM_PROMPT
    assert "shots" in VIDEO_GENERATOR_SYSTEM_PROMPT
    assert "board_steps" in VIDEO_GENERATOR_SYSTEM_PROMPT
    assert "teacher_cue" in VIDEO_GENERATOR_SYSTEM_PROMPT
    assert "checkpoint_question" in VIDEO_GENERATOR_SYSTEM_PROMPT
    assert "不要返回 Markdown" in VIDEO_GENERATOR_SYSTEM_PROMPT
```

- [ ] **步骤 2：运行测试验证失败**

运行：

```powershell
pytest tests/test_learning_center_backend.py::test_video_generator_prompt_requires_teacher_led_storyboard_fields -q
```

预期：FAIL，失败原因是现有 prompt 仍是英文 storyboard 格式，缺少中文老师讲解型字段。

- [ ] **步骤 3：更新系统 prompt**

将 `backend/app/prompts/resource_generator.py` 中 `VIDEO_GENERATOR_SYSTEM_PROMPT` 替换为中文要求，核心内容：

```python
VIDEO_GENERATOR_SYSTEM_PROMPT = """你是一位老师讲解型微课导演和 Remotion 分镜设计师。
你的任务是把一个知识点转换成可渲染的教学视频 JSON。视频要像老师在白板前讲课，而不是 PPT 页面轮播。

要求：
1. 全部可见文本、旁白、标题、板书和问题都使用简体中文。
2. 视频总长控制在 45-90 秒。
3. 使用 4-6 个 shots，覆盖问题引入、概念板书、例题推演、易错提醒和总结自测。
4. 每个 shot 必须包含 type、heading、narration、teacher_cue、board_steps、emphasis、duration_seconds。
5. board_steps 必须是适合逐步写到白板上的短句，每个 step 包含 label、content、note、kind。
6. kind 只能使用 definition、formula、example、warning、check。
7. 输出严格 JSON，不要返回 Markdown，不要返回解释文字。

JSON shape:
{
  "title": "中文视频标题",
  "subtitle": "一句中文学习目标",
  "teaching_goal": "本视频要解决的学习目标",
  "hook": "开场问题或学生常见困惑",
  "shots": [
    {
      "type": "hook",
      "heading": "分镜标题",
      "narration": "老师口吻旁白，1-3 句",
      "teacher_cue": "讲师动作或讲解提示",
      "board_steps": [
        {
          "label": "步骤名称",
          "content": "白板上逐步出现的短句",
          "note": "补充说明",
          "kind": "definition"
        }
      ],
      "emphasis": ["关键词1", "关键词2"],
      "duration_seconds": 10
    }
  ],
  "summary": "结尾总结",
  "checkpoint_question": "自测问题"
}
"""
```

- [ ] **步骤 4：更新用户 prompt**

将 `VIDEO_GENERATOR_USER_PROMPT` 改为中文任务说明：

```python
VIDEO_GENERATOR_USER_PROMPT = """请为下面的知识点生成老师讲解型 Remotion 微课分镜 JSON。

知识点：
{node_name}

知识点描述：
{description}

教材内容、检索片段和学生画像：
{chunk_context}

请根据学生画像决定讲解侧重点：如果前置知识薄弱，先补定义和条件；如果掌握度较高，多给例题推演和易错提醒。
只返回严格 JSON，不要返回 Markdown。"""
```

- [ ] **步骤 5：运行 prompt 测试验证通过**

运行：

```powershell
pytest tests/test_learning_center_backend.py::test_video_generator_prompt_requires_teacher_led_storyboard_fields -q
```

预期：PASS。

- [ ] **步骤 6：Commit**

运行：

```powershell
git add backend/app/prompts/resource_generator.py tests/test_learning_center_backend.py
git commit -m "feat: 引导生成老师讲解型视频脚本"
```

---

### 任务 3：Remotion 分镜纯函数和测试

**文件：**
- 创建：`frontend/remotion/storyboard.ts`
- 创建：`frontend/remotion/storyboard.test.ts`

- [ ] **步骤 1：编写失败测试：旧 scenes 转换为 shots**

创建 `frontend/remotion/storyboard.test.ts`：

```typescript
import { describe, expect, it } from "vitest";
import {
  getActiveBoardStepIndex,
  getShotAtFrame,
  normalizeVideoShots,
  type VideoSpec,
} from "./storyboard";

describe("teacher-led storyboard helpers", () => {
  it("converts legacy scenes into teacher-led shots", () => {
    const spec: VideoSpec = {
      title: "旧格式",
      subtitle: "旧格式也可渲染",
      node_name: "进程调度",
      description: "操作系统调度策略",
      fps: 30,
      width: 1280,
      height: 720,
      duration_seconds: 10,
      scenes: [
        {
          heading: "拆开核心概念",
          narration: "先看定义，再看条件。",
          visual: "三栏结构图",
          bullets: ["定义", "条件"],
          duration_seconds: 10,
        },
      ],
    };

    const shots = normalizeVideoShots(spec);

    expect(shots).toHaveLength(1);
    expect(shots[0].heading).toBe("拆开核心概念");
    expect(shots[0].teacher_cue).toBe("围绕三栏结构图逐步讲解。");
    expect(shots[0].board_steps.map((step) => step.content)).toEqual(["定义", "条件"]);
  });
});
```

- [ ] **步骤 2：运行测试验证失败**

运行：

```powershell
cd frontend
npm.cmd test -- --run --cache=false remotion/storyboard.test.ts
```

预期：FAIL，失败原因是 `frontend/remotion/storyboard.ts` 不存在。

- [ ] **步骤 3：创建 `storyboard.ts` 的类型和转换函数**

创建 `frontend/remotion/storyboard.ts`：

```typescript
export interface VideoScene {
  heading: string;
  narration: string;
  visual: string;
  bullets: string[];
  duration_seconds: number;
}

export interface BoardStep {
  label: string;
  content: string;
  note?: string;
  kind: "definition" | "formula" | "example" | "warning" | "check";
}

export interface VideoShot {
  type: "hook" | "concept" | "example" | "mistake" | "summary";
  heading: string;
  narration: string;
  teacher_cue: string;
  board_steps: BoardStep[];
  emphasis: string[];
  duration_seconds: number;
}

export interface VideoSpec {
  title: string;
  subtitle: string;
  node_name: string;
  description: string;
  teaching_goal?: string;
  hook?: string;
  summary?: string;
  checkpoint_question?: string;
  fps: number;
  width: number;
  height: number;
  duration_seconds: number;
  shots?: VideoShot[];
  scenes?: VideoScene[];
}

const fallbackShot: VideoShot = {
  type: "hook",
  heading: "先提出问题",
  narration: "我们先看这个知识点要解决什么问题，再一步步写出关键结论。",
  teacher_cue: "在白板上写出本节问题。",
  board_steps: [
    { label: "问题", content: "这个知识点解决什么问题？", note: "先建立学习目标", kind: "definition" },
    { label: "路径", content: "定义 -> 方法 -> 例题 -> 自测", note: "按老师讲解顺序推进", kind: "example" },
  ],
  emphasis: ["问题", "路径"],
  duration_seconds: 10,
};

function sceneToShot(scene: VideoScene, index: number): VideoShot {
  return {
    type: index === 0 ? "concept" : "example",
    heading: scene.heading,
    narration: scene.narration,
    teacher_cue: `围绕${scene.visual || "白板内容"}逐步讲解。`,
    board_steps: (scene.bullets || []).map((bullet, bulletIndex) => ({
      label: bulletIndex === 0 ? "要点" : `步骤 ${bulletIndex + 1}`,
      content: bullet,
      note: "",
      kind: bulletIndex === 0 ? "definition" : "example",
    })),
    emphasis: (scene.bullets || []).slice(0, 2),
    duration_seconds: scene.duration_seconds || 10,
  };
}

export function normalizeVideoShots(spec: VideoSpec): VideoShot[] {
  if (spec.shots?.length) return spec.shots;
  if (spec.scenes?.length) return spec.scenes.map(sceneToShot);
  return [fallbackShot];
}
```

- [ ] **步骤 4：运行转换测试验证通过**

运行：

```powershell
cd frontend
npm.cmd test -- --run --cache=false remotion/storyboard.test.ts
```

预期：PASS。

- [ ] **步骤 5：编写失败测试：按帧选择 shot 和 board step**

在同一测试文件中追加：

```typescript
it("selects the active shot and board step by frame", () => {
  const shots = [
    {
      type: "hook" as const,
      heading: "开场",
      narration: "先提出问题。",
      teacher_cue: "写下问题。",
      board_steps: [
        { label: "问题", content: "为什么要学它？", kind: "definition" as const },
        { label: "目标", content: "找到学习目标", kind: "check" as const },
      ],
      emphasis: ["问题"],
      duration_seconds: 10,
    },
    {
      type: "summary" as const,
      heading: "总结",
      narration: "收束本节。",
      teacher_cue: "勾选总结。",
      board_steps: [{ label: "结论", content: "记住关键步骤", kind: "check" as const }],
      emphasis: ["结论"],
      duration_seconds: 8,
    },
  ];

  expect(getShotAtFrame(shots, 0, 30).sceneIndex).toBe(0);
  expect(getShotAtFrame(shots, 330, 30).sceneIndex).toBe(1);
  expect(getActiveBoardStepIndex(shots[0], 0, 30)).toBe(0);
  expect(getActiveBoardStepIndex(shots[0], 180, 30)).toBe(1);
});
```

- [ ] **步骤 6：实现节奏函数**

在 `storyboard.ts` 中追加：

```typescript
export function getShotAtFrame(shots: VideoShot[], frame: number, fps: number) {
  let cursor = 0;
  const safeShots = shots.length ? shots : [fallbackShot];
  for (let index = 0; index < safeShots.length; index += 1) {
    const shot = safeShots[index];
    const frames = Math.max(1, Math.round((shot.duration_seconds || 10) * fps));
    if (frame < cursor + frames) {
      return { shot, localFrame: frame - cursor, sceneFrames: frames, sceneIndex: index };
    }
    cursor += frames;
  }
  const lastIndex = safeShots.length - 1;
  const shot = safeShots[lastIndex];
  return {
    shot,
    localFrame: Math.max(0, Math.round((shot.duration_seconds || 10) * fps) - 1),
    sceneFrames: Math.max(1, Math.round((shot.duration_seconds || 10) * fps)),
    sceneIndex: lastIndex,
  };
}

export function getActiveBoardStepIndex(shot: VideoShot, localFrame: number, fps: number): number {
  const steps = shot.board_steps?.length ? shot.board_steps : fallbackShot.board_steps;
  const totalFrames = Math.max(1, Math.round((shot.duration_seconds || 10) * fps));
  const stepFrames = Math.max(1, Math.floor(totalFrames / steps.length));
  return Math.min(steps.length - 1, Math.max(0, Math.floor(localFrame / stepFrames)));
}
```

- [ ] **步骤 7：运行 Remotion helper 测试验证通过**

运行：

```powershell
cd frontend
npm.cmd test -- --run --cache=false remotion/storyboard.test.ts
```

预期：PASS。

- [ ] **步骤 8：Commit**

运行：

```powershell
git add frontend/remotion/storyboard.ts frontend/remotion/storyboard.test.ts
git commit -m "feat: 添加 Remotion 分镜节奏工具"
```

---

### 任务 4：老师讲解型 Remotion 模板

**文件：**
- 修改：`frontend/remotion/VideoResource.tsx`
- 修改：`frontend/remotion/Root.tsx`
- 修改：`frontend/remotion/storyboard.test.ts`

- [ ] **步骤 1：编写失败测试：default spec 使用 shots**

在 `frontend/remotion/storyboard.test.ts` 中追加一个不依赖 React 渲染的默认 spec 形状测试：

```typescript
it("accepts a teacher-led default spec with shots", () => {
  const spec: VideoSpec = {
    title: "智径课堂：进程调度",
    subtitle: "像老师讲课一样理解调度策略",
    node_name: "进程调度",
    description: "操作系统中的 CPU 分配策略",
    teaching_goal: "理解调度为什么需要权衡等待时间和响应时间",
    hook: "为什么有的程序会一直等不到 CPU？",
    summary: "调度算法是在公平、效率和响应之间做权衡。",
    checkpoint_question: "短作业优先可能造成什么问题？",
    fps: 30,
    width: 1280,
    height: 720,
    duration_seconds: 48,
    shots: [
      {
        type: "hook",
        heading: "先看一个排队问题",
        narration: "把 CPU 想象成一个只能服务一个人的窗口。",
        teacher_cue: "在白板左侧画出等待队列。",
        board_steps: [
          { label: "场景", content: "多个进程同时等待 CPU", kind: "definition" },
          { label: "问题", content: "先服务谁会影响整体体验", kind: "warning" },
        ],
        emphasis: ["等待", "先服务谁"],
        duration_seconds: 12,
      },
    ],
  };

  expect(normalizeVideoShots(spec)[0].teacher_cue).toContain("白板");
});
```

- [ ] **步骤 2：运行测试验证通过**

运行：

```powershell
cd frontend
npm.cmd test -- --run --cache=false remotion/storyboard.test.ts
```

预期：PASS。这个测试验证新 default spec 结构可被 helper 接受。

- [ ] **步骤 3：重写 `VideoResource.tsx` 使用 helper**

将 `VideoResource.tsx` 中本地类型和 `getSceneAtFrame` 替换为从 `./storyboard` 导入：

```typescript
import {
  getActiveBoardStepIndex,
  getShotAtFrame,
  normalizeVideoShots,
  type BoardStep,
  type VideoSpec,
} from "./storyboard";
```

组件内部使用：

```typescript
const shots = normalizeVideoShots(spec);
const { shot, localFrame, sceneFrames, sceneIndex } = getShotAtFrame(shots, frame, fps);
const activeStepIndex = getActiveBoardStepIndex(shot, localFrame, fps);
const visibleSteps = shot.board_steps.slice(0, activeStepIndex + 1);
```

渲染结构改为：

```tsx
<AbsoluteFill style={{ background: "#eef1ea", fontFamily: "Microsoft YaHei, Noto Sans SC, sans-serif", color: "#182018" }}>
  <div className="topbar">课程进度和知识点</div>
  <aside className="teacherPanel">教学目标、讲师提示、分镜列表</aside>
  <main className="board">逐步板书 board_steps</main>
  <footer className="subtitle">narration 字幕</footer>
</AbsoluteFill>
```

实现时使用 inline style，保持现有 Remotion 文件风格；不要引入 CSS 文件。画面必须包含：

- 当前知识点 `spec.node_name`
- 教学目标 `spec.teaching_goal`
- 讲师提示 `shot.teacher_cue`
- 已出现的 `visibleSteps`
- 当前字幕 `shot.narration`
- 总结分镜时显示 `spec.checkpoint_question`

- [ ] **步骤 4：更新 `Root.tsx` default spec**

把 `defaultSpec` 从旧 `scenes` 改为新 `shots`，使用进程调度或当前知识点通用中文内容：

```typescript
const defaultSpec: VideoSpec = {
  title: "智径课堂：学习节点导学视频",
  subtitle: "像老师讲课一样拆解目标、概念、例题和自测",
  node_name: "当前知识点",
  description: "智径课堂根据知识图谱与学习路径生成的个性化教学视频。",
  teaching_goal: "理解当前知识点的核心问题、关键步骤和常见误区",
  hook: "这个知识点到底解决什么问题？",
  summary: "先抓问题，再写定义，最后用例题检查是否真正会用。",
  checkpoint_question: "你能用自己的话复述本节的关键步骤吗？",
  fps: 30,
  width: 1280,
  height: 720,
  duration_seconds: 52,
  shots: [
    {
      type: "hook",
      heading: "先提出问题",
      narration: "学习一个新知识点，不要先背定义，先看它要解决的问题。",
      teacher_cue: "在白板中央写下本节问题，并圈出关键词。",
      board_steps: [
        { label: "问题", content: "这个知识点解决什么问题？", note: "先建立学习目标", kind: "definition" },
        { label: "线索", content: "从问题出发，再进入定义和例题", note: "避免直接背结论", kind: "check" },
      ],
      emphasis: ["问题", "定义", "例题"],
      duration_seconds: 10,
    }
  ],
};
```

实际 default spec 至少写 4 个 shots：`hook`、`concept`、`example`、`summary`。

- [ ] **步骤 5：运行前端测试**

运行：

```powershell
cd frontend
npm.cmd test -- --run --cache=false remotion/storyboard.test.ts remotion/render-resource-video.test.mjs
```

预期：PASS。

- [ ] **步骤 6：运行构建**

运行：

```powershell
cd frontend
npm.cmd run build
```

预期：构建成功；如果只出现 Vite large chunk warning，可以接受并在最终说明。

- [ ] **步骤 7：Commit**

运行：

```powershell
git add frontend/remotion/VideoResource.tsx frontend/remotion/Root.tsx frontend/remotion/storyboard.ts frontend/remotion/storyboard.test.ts
git commit -m "feat: 渲染老师讲解型 Remotion 微课"
```

---

### 任务 5：端到端验证和收尾

**文件：**
- 可能修改：`backend/app/agents/resource_agents.py`
- 可能修改：`tests/test_learning_center_backend.py`

- [ ] **步骤 1：检查 agent metadata 是否已经保留新 spec**

查看 `backend/app/agents/resource_agents.py` 中 `VideoGeneratorAgent.run` 返回 data 的 `metadata`。确认它至少包含：

```python
"metadata": {
    "renderer": "remotion",
    "video_url": render_result["video_url"],
    "duration_seconds": render_result["duration_seconds"],
    "title": render_result.get("title"),
    "subtitle": render_result.get("subtitle"),
    "node_name": render_result.get("node_name"),
    "spec_path": render_result["spec_path"],
    "spec": video_spec,
}
```

如果当前代码已经一致，不修改此文件。

- [ ] **步骤 2：运行后端 Remotion 相关测试**

运行：

```powershell
pytest tests/test_learning_center_backend.py::test_remotion_video_resource_renders_to_playable_media tests/test_learning_center_backend.py::test_build_video_spec_uses_defaults_without_placeholders tests/test_learning_center_backend.py::test_build_video_spec_normalizes_teacher_led_shots tests/test_learning_center_backend.py::test_build_video_spec_converts_legacy_scenes_to_teacher_led_shots tests/test_learning_center_backend.py::test_video_generator_prompt_requires_teacher_led_storyboard_fields -q
```

预期：全部 PASS。

- [ ] **步骤 3：运行前端 Remotion 测试**

运行：

```powershell
cd frontend
npm.cmd test -- --run --cache=false remotion/storyboard.test.ts remotion/render-resource-video.test.mjs
```

预期：全部 PASS。

- [ ] **步骤 4：运行前端构建**

运行：

```powershell
cd frontend
npm.cmd run build
```

预期：构建成功。

- [ ] **步骤 5：检查工作区只包含本任务变更**

运行：

```powershell
git status --short
git diff --stat
```

预期：只看到本任务涉及的视频链路文件，或看到用户原本的无关未跟踪文档。不要 stage 无关文件。

- [ ] **步骤 6：最终提交剩余修改**

如果任务 5 中确实修改了 `resource_agents.py` 或测试文件，运行：

```powershell
git add backend/app/agents/resource_agents.py tests/test_learning_center_backend.py
git commit -m "test: 验证老师讲解型视频资源链路"
```

如果没有剩余修改，跳过此提交。

- [ ] **步骤 7：最终汇报**

最终回复必须包含：

- 改了哪些视频链路文件。
- 新 spec 如何从 `shots` 和 `board_steps` 表达老师讲解。
- 验证命令和结果。
- 是否有可接受的构建 warning。
- 是否保留了无关工作区改动。
