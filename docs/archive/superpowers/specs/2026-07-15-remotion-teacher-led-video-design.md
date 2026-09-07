# Remotion 老师讲解型教学视频设计

日期：2026-07-15

## 背景

当前视频资源已经能通过后端生成 Remotion spec，并由 `frontend/remotion` 渲染为 MP4。但现有结构主要是 `heading`、`narration`、`visual`、`bullets` 的场景卡片，Remotion 画面也是左右分栏展示文字和视觉描述。它能产出视频，但观看体验更接近 PPT 放映，不像老师在讲解一个知识点。

本次目标是把视频资源升级为“老师讲解型微课”：让脚本包含明确分镜、讲解节奏、板书步骤和例题推演；让 Remotion 渲染时呈现问题引入、逐步板书、重点圈注、过程讲解和总结自测。

## 成功标准

- 视频脚本不再只是页面文案，而是包含可渲染的讲师分镜数据。
- Remotion 输出的视频应像老师讲课：有开场问题、板书拆解、例题步骤、重点强调和收束总结。
- 新结构兼容旧的 `scenes` 输入，旧资源或 LLM 返回旧格式时仍可渲染。
- 默认 fallback 内容保持中文、智径课堂语境，不能出现英文占位或 `??`。
- 测试覆盖后端 spec 规范化和前端分镜节奏计算，避免只靠人工看视频判断。

## 范围

本设计覆盖：

- `backend/app/prompts/resource_generator.py` 的视频生成 prompt。
- `backend/app/services/remotion_video.py` 的 spec 解析、规范化和默认值。
- `backend/app/agents/resource_agents.py` 的 metadata 写入字段。
- `frontend/remotion/Root.tsx`、`frontend/remotion/VideoResource.tsx` 的模板和渲染逻辑。
- 相关后端与前端测试。

本设计不覆盖：

- 真人讲师头像、语音合成或口型同步。
- 外部素材库、图片生成或复杂 3D 动画。
- 视频播放器页面的大规模改版。

## 脚本协议

后端视频 spec 保持顶层基础字段：

- `title`
- `subtitle`
- `node_name`
- `description`
- `fps`
- `width`
- `height`
- `duration_seconds`

新增老师讲解型字段：

- `teaching_goal`：本视频要解决的学习目标。
- `hook`：开场问题或学生常见困惑。
- `shots`：可渲染分镜列表。
- `summary`：结尾总结。
- `checkpoint_question`：视频结束前给学生的自测问题。

每个 `shot` 包含：

- `type`：`hook`、`concept`、`example`、`mistake`、`summary` 之一。
- `heading`：该分镜标题。
- `narration`：老师口吻讲解文本，适合字幕呈现。
- `teacher_cue`：讲师动作或讲解提示，例如“先把定义写在左侧”。
- `board_steps`：逐步出现的板书内容。
- `emphasis`：需要圈注或高亮的关键词。
- `duration_seconds`：该分镜持续时间。

每个 `board_step` 包含：

- `label`：步骤名称。
- `content`：板书正文。
- `note`：可选补充说明。
- `kind`：`definition`、`formula`、`example`、`warning`、`check` 之一。

## Prompt 设计

`VIDEO_GENERATOR_SYSTEM_PROMPT` 应从“生成 storyboard JSON”升级为“生成老师讲解型微课分镜 JSON”。重点要求：

- 全部可见文本和旁白使用简体中文。
- 以老师讲课口吻组织内容，不写学生阅读稿。
- 必须包含 4-6 个分镜，覆盖问题引入、概念板书、例题推演、易错提醒和总结自测。
- 每个分镜必须给出 `teacher_cue`、`board_steps`、`emphasis` 和 `duration_seconds`。
- `board_steps` 应是可逐步写到屏幕上的短句，不是长段落。
- 输出严格 JSON，不返回 Markdown。

用户 prompt 继续传入知识点、描述、教材片段和学生画像，但要明确要求利用学生画像决定讲解侧重点，例如前置知识薄弱时先补定义，掌握度较高时多给例题推演。

## 后端规范化

`build_video_spec` 负责把 LLM 输出规范化为稳定可渲染结构：

- 优先读取新格式 `shots`。
- 如果只有旧格式 `scenes`，将每个 scene 转换为一个 shot，并把 bullets 转成 board steps。
- 如果 LLM 输出缺少 shots 或字段为空，使用老师讲解型中文 fallback。
- 清理占位文本，例如空字符串、`?`、`??`、`todo`、`placeholder`、`core concept`。
- 限制每个 shot 时长在 6-22 秒，总时长控制在 45-90 秒；fallback 至少包含 4 个 shots。
- 返回 metadata 时保留 `spec`，并继续写入 `video_url`、`duration_seconds`、`title`、`subtitle`、`node_name`。

## Remotion 渲染设计

模板从“左右信息卡”改成“老师板书型微课”：

- 顶部：课程名、知识点、当前分镜进度。
- 左侧窄栏：本节目标、讲师提示、分镜目录。
- 主区域：白板或黑板式板书区，逐步显示 `board_steps`。
- 底部：同步字幕，显示当前 shot 的 narration。
- 重点强调：根据 `emphasis` 对关键词做圈注、下划线或高亮色块。
- 例题分镜：使用步骤列表和演算区，按时间依次展开。
- 总结分镜：以勾选清单收束，并展示 `checkpoint_question`。

动画节奏以“老师写板书”为主，不追求大量装饰：

- shot 进入时标题轻微推进。
- board step 逐条出现，当前步骤高亮。
- emphasis 在讲到对应阶段时出现圈注。
- 结尾总结用勾选动画，而不是大面积卡片切换。

## 兼容策略

- `VideoScene` 旧类型保留，新增 `VideoShot` 和 `BoardStep` 类型。
- `VideoSpec` 同时允许 `scenes` 和 `shots`，渲染时优先使用 `shots`。
- 旧 spec 在前端也可通过转换函数渲染，避免历史资源无法播放。
- `Root.tsx` 的 default spec 使用新格式，作为开发和手动预览基准。

## 测试计划

后端测试：

- 新格式 LLM JSON 可生成 `shots`、`board_steps`、`teaching_goal`。
- 旧格式 `scenes` 可转换为老师讲解型 shots。
- 占位文本会被清理，并落到中文 fallback。
- 总时长限制在预期范围内。

前端测试：

- 抽出纯函数计算当前 shot、当前 board step 和进度。
- 测试不同 frame 下 step 的切换边界。
- 测试旧 `scenes` 转换为 `shots` 后可正常渲染所需字段。

验证命令：

- `pytest tests/test_learning_center_backend.py -q`
- `npm.cmd test -- --run --cache=false remotion/render-resource-video.test.mjs`
- `npm.cmd run build`

## 风险与取舍

- 只靠 Remotion 文本和形状动画，不能达到真人授课或真实手写效果；但能明显脱离 PPT 翻页感。
- LLM 可能仍输出长段落，因此后端需要截断和 fallback，prompt 不能作为唯一保障。
- 如果一次性加入太多镜头类型，模板复杂度会快速上升；首版只支持 hook、concept、example、mistake、summary 五类。
- 当前工作区已有其他未提交改动，实现时需要只触碰视频链路相关文件，避免混入无关变更。

## 实施顺序

1. 先用 TDD 补后端 spec 规范化测试，覆盖新格式、旧格式和 fallback。
2. 更新视频 prompt 与 `build_video_spec`。
3. 抽出 Remotion 分镜节奏纯函数并补测试。
4. 重做 `VideoResource.tsx` 老师板书型模板。
5. 更新 `Root.tsx` default spec。
6. 运行后端测试、前端 Remotion 测试和构建验证。
