# 智径个性化互动课堂设计

## 背景

当前项目已经能在学习节点中调用本地 OpenMAIC 生成互动课堂，并把生成结果保存为 `openmaic_classroom` 资源。现有链路的主要问题是前端直接打包资源并调用 OpenMAIC，系统形态容易被理解为“外部开源项目拼接”。本设计将 OpenMAIC 收编为项目内的“智径互动课堂 Agent”能力：后端负责画像、路径、资源、补强和评估上下文的统一编排，OpenMAIC 作为底层互动课堂生成引擎。

## 目标

- 前端不再直接调用 OpenMAIC 生成接口，而是调用智径后端课堂接口。
- 后端新增 `PersonalizedClassroomAgent`，根据学生画像、当前路径节点、已生成资源、补强分支和评估历史生成个性化课堂输入。
- OpenMAIC 增加轻量适配入口，接受智径课堂协议并转为内部课堂生成任务。
- 课堂结果继续保存为一等节点资源，可在学习、回顾、资源列表和资源详情页复用。
- 课堂学习事件写回本项目，用于评估历史、画像更新和路径调整。

## 非目标

- 不重写 OpenMAIC 的核心课堂渲染系统。
- 不把 OpenMAIC React/Next 页面迁移进 Vue 项目。
- 不改变已有 `openmaic_classroom` 资源类型的基本展示方式。
- 不在第一阶段实现完整语音、摄像头或实时课堂互动数据采集，只保留可扩展事件协议。

## 架构

```mermaid
flowchart TD
    A[NodeStudyView] --> B[POST /api/classroom/generate]
    B --> C[PersonalizedClassroomAgent]
    C --> D[读取学生画像]
    C --> E[读取学习路径节点]
    C --> F[读取节点资源包]
    C --> G[读取补强/评估历史]
    C --> H[生成 PersonalizedClassroomSpec]
    H --> I[OpenMAIC zhijing-classroom 入口]
    I --> J[OpenMAIC classroom job]
    J --> K[POST /api/classroom/save-result]
    K --> L[ResourceItem: openmaic_classroom]
    L --> M[学习/回顾/资源详情复用]
    M --> N[课堂事件回流]
    N --> O[FeedbackEvent / ResourceLearningEvent]
```

## 后端接口

### `POST /api/classroom/generate`

启动课堂生成。请求只需要课程、节点和可选分支信息，个性化上下文由后端自己收集。

```json
{
  "course_id": 4,
  "path_node_id": 23,
  "branch_id": null,
  "force_regenerate": false
}
```

返回：

```json
{
  "run_id": "classroom-run-xxx",
  "status": "queued",
  "resource_id": 101,
  "classroom_url": "",
  "poll_interval_ms": 5000
}
```

如果已有可复用课堂且 `force_regenerate=false`，直接返回已保存的 `resource_id` 和 `classroom_url`。

### `GET /api/classroom/status/{run_id}`

查询课堂生成状态，隐藏 OpenMAIC job 细节，只暴露智径状态。

### `POST /api/classroom/events`

接收课堂侧或父页面回传的学习事件。

```json
{
  "resource_id": 101,
  "course_id": 4,
  "path_node_id": 23,
  "event_type": "classroom_completed",
  "progress_percent": 100,
  "duration_seconds": 480,
  "payload": {
    "quiz_score": 80,
    "interaction_count": 6,
    "confused_topics": ["交叉熵损失"]
  }
}
```

事件写入 `ResourceLearningEvent`，并同步生成 `FeedbackEvent`，供评估历史和后续路径调整使用。

## 个性化课堂协议

`PersonalizedClassroomAgent` 生成 `PersonalizedClassroomSpec`：

```json
{
  "brand": "智径互动课堂",
  "course": {
    "course_id": 4,
    "name": "机器学习"
  },
  "knowledge_node": {
    "id": "logistic-regression",
    "name": "逻辑回归",
    "description": "..."
  },
  "student_profile": {
    "major": "计算机科学与技术",
    "grade": "大二",
    "knowledge_base": "Python 熟悉，概率论较弱",
    "learning_goal": "掌握机器学习核心算法并能实现",
    "learning_pace": "稳步学习",
    "cognitive_style": "实践型",
    "weak_points": "概率解释、损失函数",
    "resource_preference": "代码、视频、练习"
  },
  "learning_context": {
    "path_node_id": 23,
    "stage": "normal",
    "personalization_strategy": "practice_first",
    "success_criteria": "能解释 sigmoid 与交叉熵并完成代码练习",
    "recent_scores": [65, 78],
    "branch_reason": ""
  },
  "resource_bundle": {
    "doc": "...",
    "mindmap": "...",
    "quiz": "...",
    "code": "...",
    "video": "Video URL: /media/videos/..."
  },
  "classroom_strategy": {
    "teacher_role": "偏实操讲解的机器学习导师",
    "peer_role": "会提出常见误区问题的学习同伴",
    "scene_order": [
      "诊断导入",
      "可视化解释",
      "代码演示",
      "即时测验",
      "补强总结"
    ],
    "must_focus_on": ["概率解释", "损失函数"],
    "avoid": ["泛泛介绍课程大纲", "脱离当前资源重新生成"]
  }
}
```

该协议是智径项目自己的课堂生成契约。OpenMAIC 只接收此契约的转换结果。

## OpenMAIC 轻量改造

在 `D:\26soft\OpenMAIC` 中新增或扩展一个入口：

- `app/api/zhijing-classroom/route.ts`
- 复用现有 `runClassroomGenerationJob`
- 接收 `PersonalizedClassroomSpec`
- 构造更强约束的 `GenerateClassroomInput`

生成要求：

- 课堂标题使用“智径互动课堂 - 知识点名称”。
- AI 老师和同伴角色从 `classroom_strategy` 中生成。
- 场景必须围绕 `resource_bundle` 和 `must_focus_on`。
- 测验、互动演示和总结必须对应当前节点的 `success_criteria`。
- 输出结果中保留 `zhijing_context` 元数据，便于后端保存和追踪。

保留 OpenMAIC 的 AGPL-3.0 来源声明，在项目提交文档中说明“基于 OpenMAIC 互动课堂生成引擎进行个性化学习场景改造”。

## 前端变化

`NodeStudyView.vue` 的课堂阶段只负责：

- 请求 `/api/classroom/generate`
- 轮询 `/api/classroom/status/{run_id}`
- 展示已保存课堂 iframe
- 发送课堂完成事件

移除前端直接调用 `generateClassroom`、`pollClassroomJob` 和前端资源打包作为主路径。`openmaicResourceBundle.ts` 可保留为兼容或测试辅助，但业务主链路迁移到后端。

资源详情页和资源列表继续按 `openmaic_classroom` 展示，不做大改。

## 数据存储

`ResourceItem.metadata_json` 对 `openmaic_classroom` 增加智径字段：

```json
{
  "engine": "OpenMAIC",
  "engine_license": "AGPL-3.0",
  "adapter": "ZhijingPersonalizedClassroomAgent",
  "personalization_version": "v1",
  "classroom_id": "J7h-iwOiFX",
  "classroom_url": "http://localhost:3000/classroom/J7h-iwOiFX",
  "openmaic_job_id": "xxx",
  "path_node_id": 23,
  "branch_id": null,
  "profile_version_id": 8,
  "source_resource_ids": [11, 12, 13],
  "focus_weak_points": ["概率解释", "损失函数"],
  "strategy": "practice_first",
  "status": "succeeded"
}
```

已有 `save_openmaic_classroom_resource()` 更新同一节点同一用户的一条已发布课堂资源的规则保持不变。

## 错误处理

- OpenMAIC 不可用：返回可解释错误，前端允许继续实践练习，不阻断学习。
- 节点资源不足：后端用知识点详情、画像和补强内容生成最小课堂输入，并在 metadata 中标记 `source_quality=minimal`。
- 课堂生成失败：保存失败状态到任务记录，不创建 published 资源。
- 旧课堂存在：默认复用；只有用户显式重新生成或资源包变化明显时才覆盖。
- 事件回流失败：不影响课堂观看，前端可重试一次，后端保证幂等。

## 测试

后端：

- `PersonalizedClassroomSpec` 组装测试：画像、路径节点、资源、补强内容都能进入协议。
- 复用测试：已有课堂资源时不重复调用 OpenMAIC。
- 保存测试：二次生成会更新同一 published `openmaic_classroom` 行。
- 事件回流测试：课堂完成事件写入 `ResourceLearningEvent` 和 `FeedbackEvent`。

前端：

- `NodeStudyView` 课堂阶段调用智径后端接口，不直接调用 OpenMAIC。
- 已保存课堂在学习和回顾模式中复用。
- 课堂完成事件能触发资源完成状态。

验证命令：

```powershell
python -m py_compile backend/app/services/resource.py backend/app/api/resource.py
pytest tests/test_learning_center_backend.py tests/test_resource_learning_events.py -q
npx.cmd vitest --run --cache=false src/api/openmaic.test.ts src/lib/openmaicResourceBundle.test.ts
npm.cmd run build
```

## 实施顺序

1. 新增后端 `classroom` API、schema、service 和 agent。
2. 实现 `PersonalizedClassroomSpec` 组装和复用逻辑。
3. 为 OpenMAIC 增加 `zhijing-classroom` 适配入口。
4. 改造 `NodeStudyView.vue`，将生成和轮询切到智径后端。
5. 增加课堂事件回流。
6. 补测试和部署说明。

## 答辩表述

本项目没有简单嵌入 OpenMAIC，而是将其作为互动课堂生成引擎，外层由智径多智能体系统进行个性化编排。智径系统基于学生画像、学习路径、薄弱点、已有资源和评估历史生成课堂协议，再交由 OpenMAIC 渲染互动课堂。课堂生成结果作为项目内一等资源沉淀，并将学习事件回流到评估与路径调整闭环。
