# 智径互动课堂 OpenMAIC 个性化集成

## 定位

本项目把 OpenMAIC 作为“智径互动课堂 Agent”的互动课堂生成与播放引擎使用。学习页不再直接调用 OpenMAIC，而是统一调用本项目后端 `/api/classroom/*`。后端根据学生画像、学习路径节点、已发布资源和评估反馈组装个性化课堂规格，再映射为 OpenMAIC 原生 `/api/generate-classroom` 请求。

## 个性化输入

- 学生画像：专业、年级、知识基础、学习目标、学习节奏、认知风格、薄弱点、资源偏好。
- 学习路径：当前知识点、路径节点、学习深度、个性化策略、成功标准、补救策略。
- 资源上下文：讲义、测验、视频、思维导图、代码案例等已发布资源。
- 学习闭环：课堂浏览事件写回资源学习事件和反馈时间线，后续可用于画像更新和路径调整。

## 调用链路

```mermaid
flowchart LR
    A[NodeStudyView.vue] --> B[POST /api/classroom/generate]
    B --> C[PersonalizedClassroomAgent]
    C --> D[PersonalizedClassroomSpec]
    D --> E[OpenMAIC /api/generate-classroom]
    E --> F[OpenMAIC classroom job]
    F --> G[GET /api/classroom/status/{run_id}]
    G --> H[resource_item: openmaic_classroom]
    A --> I[POST /api/classroom/events]
    I --> J[ResourceLearningEvent + FeedbackEvent]
```

## 运行方式

```powershell
cd D:\26soft\OpenMAIC
pnpm.cmd dev
```

```powershell
cd D:\26soft\backend
uvicorn app.main:app --reload
```

```powershell
cd D:\26soft\frontend
npm.cmd run dev
```

## 许可说明

OpenMAIC 使用 AGPL-3.0 许可证。本项目保留 OpenMAIC 的原始许可证边界，并在答辩材料中说明：智径新增的是学生画像驱动的课堂规格构建、后端 Agent 编排、课堂资源持久化、权限校验和学习事件闭环；OpenMAIC 作为互动课堂生成与播放引擎被适配使用。

## 答辩表述

“智径互动课堂”不是把开源页面直接嵌入学习页，而是将 OpenMAIC 纳入本项目的后端 Agent 流程。课堂生成由本项目根据学生画像、学习路径和已生成资源先构造 `PersonalizedClassroomSpec`，再交给 OpenMAIC 生成多智能体互动课堂。生成结果以 `openmaic_classroom` 资源持久化，可在学习、复习和资源页复用，课堂浏览事件也会回流到本项目评价时间线。
