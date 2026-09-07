# 基于大模型的个性化资源生成与学习多智能体系统

> 竞赛项目：高等教育 AI Native 多智能体协同学习系统
> 试点课程：机器学习，后续扩展至多门课程
> 开发严格遵守本文件约定，如需修改规范，先更新本文件再改代码

## 对话要求

每次对话称呼用户为**兄弟**。

## 1. 项目概述

构建一个以机器学习课程为试点、基于大模型的多智能体协同学习系统。从学生对话入口开始，自动构建学习画像，搭建课程知识库与知识图谱，由路径规划 Agent 生成学习路径，并驱动文档、导图、题库、视频等资源 Agent 并行生成个性化学习资源，形成"画像-知识库-路径-资源-评估-画像更新"的闭环。

**项目目标：**
- 提升学生获取学习资源的效率
- 提高资源与学生能力、目标之间的匹配度
- 用多智能体协作替代单一问答式助手
- 支持从机器学习试点扩展到多课程学习场景

---

## 2. 技术栈

| 层级 | 方案 | 用途 |
|------|------|------|
| 前端 | Vue 3 + TypeScript + Ant Design Vue | 独立前端项目，负责页面、交互、多模态渲染 |
| 后端 | FastAPI | 业务接口、Agent 编排、知识库构建、模型调用（异步长任务用后台线程，Celery 预留） |
| 多智能体编排 | LangGraph | 多 Agent 状态流转与分支控制 |
| 大模型 | DeepSeek（主）｜讯飞星火（资源质量评估）｜通义千问（导师图片理解/生成） | 画像抽取、知识整理、路径规划、资源生成 |
| 文档解析 | MinerU API | 教材 PDF/PPT 结构化抽取（Token 在 .env）；失败或无 Token 时回退本地 PyPDF2 文本解析 |
| 向量模型 | BGE-M3 (FlagEmbedding) | 本地加载 BAAI/bge-m3，模型存放 storage/models/bge-m3 |
| 向量数据库 | Milvus Standalone (Docker) | 向量索引与语义召回，按 course_id 分区隔离 |
| 图数据库 | Neo4j | 课程知识节点与关系边存储 |
| AI 互动课堂 | OpenMAIC (Next.js 16 + React 19) | 多智能体沉浸式互动课堂，iframe 嵌入学习页面，按知识节点自动生成 |
| 关系数据库 | MySQL | 所有结构化业务数据 |
| 缓存/队列 | Redis | 会话缓存 + Celery broker（预留，当前未启用） |
| 认证 | JWT (python-jose + passlib) | 无状态认证，Access Token + Refresh Token |
| 实时通信 | SSE | 流式返回 + 任务状态推送（WebSocket 未启用） |
| 文件存储 | 本地文件系统 | 视频、图片、导出文件 |

---

## 3. 项目结构

```
26soft/
├── frontend/                    # Vue 3 前端项目
│   ├── src/
│   │   ├── views/               # 页面视图（每个页面一个目录，路由以 router/index.ts 为准）
│   │   │   ├── login/ profile-chat/ profile-card/   # 登录、画像对话、画像卡
│   │   │   ├── dashboard/       # 首页仪表盘
│   │   │   ├── knowledge/       # 知识工作区 + 资源阅读详情
│   │   │   ├── knowledge-graph/ # 知识图谱可视化（SVG 分组画布）
│   │   │   ├── learning/        # 学习中心（LearningView 路径总览 / NodeStudyView 节点学习 / StudyCenterEntry 入口）
│   │   │   ├── assessment/      # 评估历史
│   │   │   ├── statistics/ settings/ notifications/  # 统计 / 设置 / 通知中心
│   │   │   ├── agents/          # Agent 编排可视化看板
│   │   │   └── not-found/       # 404
│   │   ├── components/          # 通用组件（跨页面复用）
│   │   │   ├── common/          # AppLayout 主布局、ErrorBoundary
│   │   │   ├── resource/        # MindMapViewer, QuizViewer, ResourceCardGrid
│   │   │   ├── assessment/      # CodePracticeCard 代码练习
│   │   │   ├── agents/          # AgentCard、PipelineCanvas 编排画布
│   │   │   └── tutor/           # TutorChatWidget 全局悬浮助手（唯一辅导入口）
│   │   ├── api/                 # API 请求封装（与后端接口一一对应）
│   │   │   ├── client.ts        # Axios 实例（自动带 JWT，401 刷新重试）
│   │   │   ├── auth.ts / chat.ts / courses.ts / dashboard.ts / feedback.ts
│   │   │   ├── knowledge.ts / knowledgeGraph.ts / mastery.ts / path.ts / profile.ts
│   │   │   ├── resource.ts / tutor.ts / assessment.ts / classroom.ts / agents.ts
│   │   │   └── openmaic.ts      # OpenMAIC 课堂 URL 解析
│   │   ├── lib/                 # 纯函数逻辑层（图谱布局、目标进度、辅导上下文、资源包打包等，单元测试就近存放）
│   │   ├── stores/              # Pinia 状态管理（auth, profile, course, chat, tutor, agents）
│   │   ├── router/              # 路由配置 + 登录守卫
│   │   ├── types/               # TypeScript 类型定义
│   │   └── utils/               # 工具函数
│   └── package.json
├── backend/                     # FastAPI 后端项目
│   ├── app/
│   │   ├── api/                 # API 路由（18 个模块，全部继承 HTTPBearer 鉴权）
│   │   │   ├── auth.py          # 认证接口（注册/登录/刷新/me）
│   │   │   ├── chat.py          # 画像对话 SSE 流式 + 对话持久化
│   │   │   ├── conversation.py  # 对话管理 CRUD
│   │   │   ├── courses.py       # 课程管理 CRUD + 级联删除
│   │   │   ├── knowledge.py     # 知识库接口（上传/检索/知识点/材料删除）
│   │   │   ├── knowledge_graph.py # 知识图谱接口（构建/查询/删除）
│   │   │   ├── path_planner.py  # 学习路径接口（规划/评价/分支/进度/补强/调整）
│   │   │   ├── profile.py       # 学生画像接口（查询/版本历史/雷达图）
│   │   │   ├── resource.py      # 资源生成接口（生成/查询/状态/学习事件）
│   │   │   ├── tutor.py         # 智能辅导接口（SSE 流式 + 图片生成 + 历史）
│   │   │   ├── assessment.py    # 评估接口（节点/分支/课程评估 + 历史）
│   │   │   ├── feedback.py      # 反馈闭环接口
│   │   │   ├── statistics.py    # 学习统计（会话/概览/趋势/日历/诊断）
│   │   │   ├── dashboard.py     # 首页仪表盘聚合 + 每日目标
│   │   │   ├── code.py          # 代码执行接口（在线运行 Python 代码）
│   │   │   ├── agents.py        # Agent 状态监控 SSE + LangGraph 编排
│   │   │   ├── classroom.py     # 个性化互动课堂（OpenMAIC 封装）
│   │   │   └── mastery.py       # 学生掌握度自评接口
│   │   ├── core/                # 核心配置
│   │   │   ├── config.py        # 配置读取（从 .env 加载）
│   │   │   ├── database.py      # MySQL 连接管理
│   │   │   ├── milvus.py        # Milvus 向量库客户端（course_chunks 集合，按 course_id 分区）
│   │   │   ├── graph.py         # Neo4j 驱动管理 + CRUD
│   │   │   ├── security.py      # JWT + bcrypt
│   │   │   └── exceptions.py    # 全局异常处理
│   │   ├── models/              # SQLAlchemy ORM 模型（10 个模块 + __init__，26 张表）
│   │   │   ├── user.py             # User（user）
│   │   │   ├── student_profile.py  # StudentProfile, StudentProfileVersion, Course
│   │   │   ├── course_material.py  # CourseKnowledgeBase, CourseMaterial, CourseMaterialChunk
│   │   │   ├── knowledge_point.py  # CourseKnowledgePoint
│   │   │   ├── learning_path.py    # LearningPath, LearningPathNode, LearningPathBranch, StudentCourseProgress, PathAdjustmentLog
│   │   │   ├── mastery.py          # StudentKnowledgeMastery（BKT 掌握度）
│   │   │   ├── resource.py         # ResourceTask, ResourceItem
│   │   │   ├── assessment.py       # ConversationLog, CourseLearningAssessment, FeedbackEvent, PathNodeResourceMap, ResourceLearningEvent
│   │   │   ├── conversation.py     # ChatConversation, ChatMessage
│   │   │   └── study_session.py    # StudySession, DailyLearningGoal, LearningGoal
│   │   ├── schemas/             # Pydantic 请求/响应模型（12 个模块 + __init__）
│   │   │   ├── auth.py / profile.py / chat.py / conversation.py
│   │   │   ├── knowledge_graph.py / path_planner.py / mastery.py
│   │   │   ├── resource.py / assessment.py / feedback.py
│   │   │   └── tutor.py / classroom.py
│   │   ├── services/            # 业务逻辑（按模块拆分，含 rl/ 强化学习子包）
│   │   │   ├── auth.py / chat.py / conversation.py   # 认证、画像对话、会话管理
│   │   │   ├── knowledge.py / knowledge_graph.py     # 教材知识库与知识图谱
│   │   │   ├── embedding.py / llm.py                 # BGE-M3 向量化 / DeepSeek 封装
│   │   │   ├── mastery.py / assessment.py / feedback.py  # 掌握度、评估、反馈闭环
│   │   │   ├── path_planner.py / path_personalization.py # 路径规划与画像个性化
│   │   │   ├── resource.py / agent_bus.py            # 资源生成调度 / Agent 事件总线
│   │   │   ├── tutor.py / tutor_guidance.py / tutor_multimodal.py / tutor_attachments.py  # 辅导与多模态
│   │   │   ├── personalized_classroom.py / openmaic_client.py  # 智径课堂对接 OpenMAIC
│   │   │   ├── dashboard.py / profile_dashboard.py / statistics.py  # 数据聚合
│   │   │   ├── remotion_video.py                      # Remotion 视频渲染
│   │   │   └── rl/                                    # DQN 路径规划（env / policy / train）
│   │   ├── prompts/             # Prompt 模板（9 个模块 + __init__）
│   │   │   ├── profile.py / knowledge_graph.py / feedback.py
│   │   │   ├── path_planner.py / path_adjuster.py     # 路径规划与动态调整
│   │   │   ├── resource_generator.py / resource_quality_evaluator.py  # 资源生成与质量评估
│   │   │   ├── tutor.py / evaluator.py
│   │   ├── agents/              # Agent 定义（10 个模块 + __init__）
│   │   │   ├── base.py / messages.py / supervisor.py  # 基类 / 消息协议 / LangGraph 编排器
│   │   │   ├── path_planner.py / path_adjuster.py     # 路径规划 / 动态调整 Agent
│   │   │   ├── resource_agents.py / resource_quality_evaluator.py  # 5 类资源 Agent + 质量评估
│   │   │   ├── evaluator.py / tutor.py / classroom_agent.py        # 评估 / 辅导 / 课堂
│   │   └── tasks/               # Celery 任务（预留，未启用；当前异步用 threading.Thread）
│   ├── storage/                 # 本地存储（不提交 git）
│   │   ├── models/bge-m3/       # BGE-M3 模型文件（4.3GB）
│   │   ├── materials/           # 上传的教材文件
│   │   └── resources/           # 生成的资源文件（文档/视频/图片）
│   ├── migrations/              # 表结构增量 SQL（00N_描述.sql，见 §6.2）
│   ├── .env                     # 环境配置（不提交 git）
│   └── requirements.txt
├── OpenMAIC/                    # AI 互动课堂（Next.js 项目，独立部署）
│   ├── app/                     # Next.js App Router（首页 + /classroom/[id] + API）
│   ├── components/              # React UI 组件（Stage, Chat, Whiteboard 等）
│   ├── lib/                     # 核心逻辑（生成管道、编排、存储、提供者配置）
│   ├── .env.local               # 环境配置（DeepSeek API Key + 端口等，不提交 git）
│   └── package.json
└── docs/                        # 文档
```

### OpenMAIC 集成架构

OpenMAIC（THU-MAIC 开源项目）是一个基于多智能体的 AI 互动课堂平台，作为独立 Next.js 项目部署在端口 3000，通过 iframe 嵌入 Vue 学习页面。

**嵌入方式：**
- 学生在 NodeStudyView 进入某个学习节点时，前端自动调用 `POST /openmaic-api/generate-classroom`（Vite 代理到 OpenMAIC），传入当前知识节点名称作为 `requirement`
- 后台异步生成完整课堂（1-3 分钟），前端每 5 秒轮询 `GET /openmaic-api/generate-classroom/{jobId}`
- 生成完毕后 iframe 加载 `/classroom/{id}`，学生无需手动输入主题

**代理配置（开发环境）：**
- Vite 代理 `/openmaic-api` → `http://localhost:3000/api`（[vite.config.ts](frontend/vite.config.ts)）
- OpenMAIC CSP 头 `ALLOWED_FRAME_ANCESTORS=http://localhost:5173`（[.env.local](OpenMAIC/.env.local)）
- API 封装在 [frontend/src/api/openmaic.ts](frontend/src/api/openmaic.ts)

**技术栈差异：** OpenMAIC 是 Next.js 16 + React 19 + TypeScript，与 Vue 3 前端独立运行，不共享构建系统。

### 智能辅导集成架构

智能辅导采用**全局唯一入口**（整页版已并入并停用：`/tutor` 路由重定向 `/dashboard`，`views/tutor` 已删除）：

| 入口 | 形态 | 说明 |
|------|------|------|
| **TutorChatWidget** | 登录后全站右下角可拖拽悬浮助手 | 全局唯一辅导入口，由 `AppLayout` 挂载，上下文随路由自动切换 |

**TutorChatWidget 交互方式（组件位于 [TutorChatWidget.vue](frontend/src/components/tutor/TutorChatWidget.vue)）：**
- 上下文由 `lib/tutorContext.ts` 按当前路由解析：学习节点页 → 自动带入当前节点上下文（node 模式）；课程相关页 → 当前课程（course 模式）；其余 → 全局（global 模式，无课程时提示先选择课程）
- 面板锚定悬浮胶囊展开（默认约 620×574px，随视口自适应；胶囊可拖拽，位置记忆在 localStorage）
- 面板内 SSE 流式对话 + Markdown 渲染；RAG 引用来源可折叠查看；提供文字 / 图解 / 视频三种回答模式，支持上传截图、语音、视频、代码与文档附件
- 空对话时预置快捷提问（解释概念、举例、知识关联、实际应用）
- 对话逐条落库 `ConversationLog`（`GET /api/tutor/conversations` 可查）；关闭面板不清空当前会话，但页面刷新后组件不恢复历史（恢复逻辑尚未接入组件）

**后端链路（`services/tutor.py` 直接实现，不经 LangGraph；`agents/tutor.py` 的 TutorAgent 仅被 Agent 编排复用）：**
`/api/tutor/stream` 单接口串联：查画像 → 查节点上下文（Neo4j）→ 附件视觉理解（通义千问，`services/tutor_multimodal.py`）→ RAG 召回 Milvus 教材片段（top 3）→ 苏格拉底式引导包（guidance / 资源卡片 / 验收用例，`services/tutor_guidance.py`）→ DeepSeek 流式生成。SSE 事件顺序：`sources` → `guidance` → `multimodal_cards` → `case_evidence` → `token`* → `done`。另有 `POST /api/tutor/image` 配图生成、`GET /api/tutor/cases` 校验用例。

### 文件命名规范

| 类型 | 规范 | 示例 |
|------|------|------|
| Python 文件 | `snake_case` | `knowledge_graph.py`, `student_profile.py` |
| Vue 组件 | `PascalCase` | `LearningView.vue`, `NodeStudyView.vue` |
| TypeScript 文件 | `camelCase` | `chatApi.ts`, `profileStore.ts` |
| 数据库表名 | `snake_case` | `student_profile`, `learning_path_node` |
| API 路径 | `kebab-case` 或名词复数 | `/api/knowledge-graph`, `/api/courses` |

---

## 4. 开发状态与开发流程

### 4.1 项目现状

主体功能已全部完成：画像构建、课程知识库、知识图谱、Agent 编排、学习路径、资源生成、AI 互动课堂、智能辅导、评估与反馈闭环、统计仪表盘。当前处于**功能维护与完善阶段**，不再按阶段推进。

### 4.2 标准开发流程（每次改动必须遵循）

1. **动手前**：先定位涉及的后端模型/接口与前端页面，读懂现有代码，确认改动不重复已有能力
2. **后端改动**：改 SQLAlchemy 模型 → 同步建表 SQL → 改 API 路由 → 补对应测试
3. **前端改动**：遵循 §9 规范 → 跑 `npm run typecheck` 无错误
4. **收尾**：按 §15 验收标准自查 → 影响目录树/接口清单时同步本文档对应章节 → 按 §14 提交

> 本章只记录流程规范，不记录已完成功能明细；新增功能不需要也不应该更新本章。

---

## 5. 核心 Agent 详细定义

### 5.1 Agent 基类规范

所有 Agent 必须继承统一的基类，包含：
- `agent_id: str` — 唯一标识
- `name: str` — 中文名称
- `description: str` — 功能描述
- `run(input: AgentInput) -> AgentOutput` — 统一执行入口
- `status: AgentStatus` — 运行状态（idle / running / done / error）

### 5.2 Agent 清单

#### 已实现

| Agent | agent_id | 关键输入 | 关键输出 | 文件 |
|-------|----------|---------|---------|------|
| **路径规划 Agent** | `path_planner` | 学生画像、Neo4j 知识图谱 | `learning_path` + 有序 `learning_path_node` | [path_planner.py](backend/app/agents/path_planner.py) |
| **文档生成 Agent** | `doc_generator` | 知识节点、Milvus 向量片段、画像 | Markdown 讲解文档 | [resource_agents.py](backend/app/agents/resource_agents.py) |
| **题库生成 Agent** | `quiz_generator` | 知识节点、向量片段 | JSON 题目（选择/填空/简答） | [resource_agents.py](backend/app/agents/resource_agents.py) |
| **导图生成 Agent** | `mindmap_generator` | 知识节点、向量片段 | Markdown 思维导图大纲 | [resource_agents.py](backend/app/agents/resource_agents.py) |
| **代码生成 Agent** | `code_generator` | 知识节点、向量片段 | Python 代码示例+注释 | [resource_agents.py](backend/app/agents/resource_agents.py) |
| **视频脚本 Agent** | `video_generator` | 知识节点、向量片段 | 教学视频脚本（Markdown/Remotion 渲染） | [resource_agents.py](backend/app/agents/resource_agents.py) |
| **智能辅导 Agent** | `tutor` | 问题、Milvus 向量片段、画像、节点上下文 | RAG 辅导回答+来源引用 | [tutor.py](backend/app/agents/tutor.py) |
| **节点评估 Agent** | `node_evaluator` | 答题记录 + 代码练习、向量片段、画像 | 多维评分（概念/细节/应用）+薄弱点+建议 | [evaluator.py](backend/app/agents/evaluator.py) |
| **补强生成 Agent** | `reinforcer` | 薄弱点、向量片段 | Markdown 补强学习材料 | [evaluator.py](backend/app/agents/evaluator.py) |
| **课程评估 Agent** | `course_assessor` | 各节点评估汇总、画像 | 课程综合评分+强项/弱项+建议 | [evaluator.py](backend/app/agents/evaluator.py) |

#### 待实现

> 注：阅读材料、多模态配图、教师讲解视频等能力已并入上表对应的资源生成 Agent（Remotion/多模态渲染链路），按需作为扩展能力补充。

### 5.3 Agent 执行规则

- 所有资源生成 Agent 必须从课程知识库取数（Milvus 语义召回），严禁脱离知识库凭空生成
- 路径规划 Agent 先于资源 Agent 执行，产出学习节点后，资源 Agent 并行生成
- 每个资源必须携带统一元数据：`knowledge_node_id`, `course_id`, `difficulty`, `version`, `source_model`, `created_at`
- Agent 失败必须重试最多 3 次，超过后标记为 `error` 并通知前端

---

## 6. 数据设计

### 6.1 数据库分布

| 存储 | 内容 |
|------|------|
| **MySQL** | 所有结构化业务数据（画像、课程、资源、路径、掌握度、进度等，26 张表） |
| **Milvus Standalone** | 教材 chunk 向量索引（Docker 部署，按 course_id 分区隔离） |
| **Neo4j** | 课程知识节点 `KnowledgeNode` 和关系边 `RELATION` |
| **Redis** | 会话缓存、Celery broker（预留，当前未启用） |
| **本地文件系统** | 上传教材、生成资源文件、导出文件 |

### 6.2 MySQL 表结构权威源

全部 26 张业务表以 **SQLAlchemy 模型为唯一真相**，位于 `backend/app/models/`（10 个模型模块），表清单见 §3 目录树。

**表结构变更流程（增表/改表，三步缺一不可）：**
1. 改对应模型文件（`backend/app/models/*.py`）
2. 新增模型类必须被 `app/main.py` 顶部 import 注册（建表以 `main.py` 的 `create_all` + `ensure_*_schema` 为准，不依赖 `models/__init__.py` 导出）
3. 在 `backend/migrations/` 追加增量 SQL（文件名按编号递增：`00N_描述.sql`）

- 字段级细节以模型类属性为准，本文档不维护字段副本；跨模块引用以模型外键/relationship 为准

### 6.3 资源元数据（每个 resource_item 必须包含）

`knowledge_node_id`, `knowledge_base_id`, `course_id`, `material_id`, `chunk_id`, `resource_type`, `difficulty`, `title`, `content`, `file_path`, `metadata_json`, `version`, `source_model`, `status`

---

## 7. 学习节点状态机

```
locked → active → [评估: 掌握] → passed → 解锁下一个 → ... → completed
                   ↓ [评估: 不牢固]
                branching → [分支评估: 通过] → passed（直接解锁下一个）
                            ↓ [分支评估: 不通过]
                            branching（同一副本节点，刷新个性化学习内容）
```

| 状态 | 说明 | 可执行操作 |
|------|------|-----------|
| `locked` | 未解锁，不可学习 | 无 |
| `active` | 当前正在学习 | 进入学习页，阅读资源，代码练习 + 答题评估 |
| `branching` | 评价未达标，补强中 | 进入分支学习页（副本节点），学习个性化巩固材料后评估 |
| `passed` | 评估达标 | 解锁下一个节点 |
| `completed` | 路径全部完成 | 无 |

**规则：**
- 主路径线性推进，当前节点未变为 `passed` 时，禁止解锁下一个节点
- 补强分支（副本节点）在节点评价不达标时自动创建
- 副本节点拥有独立评估流程（代码练习 + 答题），评估通过直接解锁下一个节点，不再回到原始节点
- 副本节点评估不通过时复用同一副本，根据最新薄弱点刷新个性化学习内容
- 补强内容在进入副本时懒加载生成（`POST /api/path/branch/{id}/generate-content`），不在评估时生成
- 不限补强轮次，直到达标为止

---

## 8. 接口规范

### 8.1 接口权威源

- 接口实现位于 `backend/app/api/`，各模块职责与路径前缀见 §3 目录树；**完整端点清单以运行时 FastAPI 文档为准**（启动后端后访问 `http://localhost:8000/docs`），本文档不维护端点明细
- 核心调用链（跨模块联调按此约定）：
  - 画像对话 `POST /api/chat/stream`（SSE）；智能辅导 `POST /api/tutor/stream`（SSE，RAG 问答）
  - 资源生成：`POST /api/resource/generate` 触发后台生成 → 前端轮询 `GET /api/resource/status/{knowledge_node_id}`
  - 补强内容懒加载：`POST /api/path/branch/{id}/generate-content`（见 §7）

### 8.2 接口协议（所有接口必须遵守）

- **REST 响应统一格式：** `{ "code": 0, "message": "ok", "data": {} }`
- **SSE 流式接口**：事件类型以各端点实现为准（前端解析逻辑见 `api/*.ts`）；示例 `/api/tutor/stream` 顺序输出 `sources` → `guidance` → `multimodal_cards` → `case_evidence` → `token`* → `done`，异常统一 `error` 事件
- 长耗时操作返回后台执行状态，前端轮询，禁止同步阻塞等待
- 所有日期时间使用 ISO 8601 格式
- 所有接口（除注册/登入/刷新）需 JWT 认证

---

## 9. 前端开发规范

### 9.1 设计系统
- 品牌色：Academic Green `#2d8c5e`，参考中国大学 MOOC 风格
- 背景：`#f5f6f7` 浅灰白，卡片：`#ffffff`
- 字体：PingFang SC / Microsoft YaHei 系统字体栈
- **单一颜色来源**：`styles/tokens.css`（CSS 自定义属性）→ `styles/antdTokens.ts`（读取 CSS 变量生成 Ant Design 主题 token）→ `App.vue` 的 `<a-config-provider :theme="getAntdThemeTokens()">`
- 暗色模式通过 `[data-theme="dark"]` 覆盖 CSS 变量，修改颜色只改 `tokens.css`

### 9.2 组件规范
- 页面组件放在 `views/`，通用组件放在 `components/`
- 异步数据加载必须处理 loading / error / empty 三种状态

### 9.3 路由设计（真实路由以 router/index.ts 为准）
- `/login` — 登入/注册
- `/dashboard` — 首页仪表盘（`/` 与已废弃的 `/tutor` 均重定向至此）
- `/profile/chat` / `/profile/card` — 画像采集对话 / 画像卡片
- `/knowledge` / `/knowledge/resource/:resourceId` — 知识工作区 / 资源阅读详情
- `/knowledge-graph` — 知识图谱浏览
- `/learning/:courseId` / `/learning/:courseId/node/:nodeId` / `/study-center` — 学习中心
- `/assessments` — 评估历史
- `/agents/workflow` — Agent 编排看板
- `/statistics` / `/settings` / `/notifications` — 学习统计 / 设置 / 通知中心
- 新增页面 = 在 `views/` 建页面目录 + 到 `router/index.ts` 注册路由，两处缺一不可

### 9.4 路由守卫
- 守卫逻辑在 `router/index.ts` 的 `beforeEach`：无 token 访问受保护页 → `/login`；已登录访问 `/login` → `/dashboard`
- 登录成功后由 `LoginView` 跳转 `/`（重定向到 `/dashboard`），落地页逻辑以该文件为准
- `user` / `token` 由 Pinia store 维护，页面刷新时从 localStorage 恢复（读写入口 `utils/token.ts`）

### 9.5 前端架构要点
- **全局课程上下文**：`stores/course.ts` 维护 `activeCourseId`，替换所有硬编码 `courseId=1`
- **错误处理**：用户操作 catch 块使用 `utils/notify.ts` 的 `notifyError`；后台加载 catch 块用 `console.warn`
- **错误边界**：`components/common/ErrorBoundary.vue` 全局注册，渲染错误时显示友好卡片+重试
- **API 客户端**：`api/client.ts` Axios 拦截器自动附加 JWT，401 自动刷新 token
- **SSE 流式**：`api/chat.ts`、`api/tutor.ts`、`api/agents.ts` 使用 fetch + ReadableStream 实现 SSE

### 9.6 前端禁止行为
- 直接访问 MySQL、Milvus、Neo4j、Redis
- 直接调用 DeepSeek、MinerU、BGE-M3 等模型 API
- 在前端代码中硬编码 API Key 或密钥
- 使用 `any` 类型

---

## 10. 后端开发规范

### 10.1 技术约束
- 所有函数必须添加类型注解（Python type hints）
- API 参数和返回值使用 Pydantic 模型校验
- 数据库操作使用 SQLAlchemy ORM，禁止拼接 SQL 字符串
- 长耗时操作使用后台线程（`threading.Thread`），Celery 任务队列待后续接入
- 环境变量通过 `app/core/config.py` 统一读取，禁止在其他文件中直接 `os.getenv`
- 静态检查使用 ruff（配置见根 `pyproject.toml`，行宽 120），提交前 `ruff check` 无错误

### 10.2 代码组织
- `api/` 只处理请求参数校验和响应组装，不写业务逻辑
- `services/` 承载核心业务逻辑
- `agents/` 每个 Agent 一个文件（或按类别聚合），继承 BaseAgent
- `tasks/` 只放 Celery 任务定义，实际逻辑调用 services

### 10.3 错误处理
- 所有异常必须被 FastAPI exception handler 统一捕获
- 自定义异常类放在 `app/core/exceptions.py`
- 日志使用 Python logging 模块，不同环境不同级别（dev=DEBUG, prod=WARNING）
- 禁止裸 except，至少 catch `Exception`

### 10.4 后端禁止行为
- 在 Agent 生成资源时不从知识库取数，直接让大模型凭空生成
- API 接口阻塞超过 5 秒（长耗时操作走后台线程或 Celery）
- 硬编码配置信息
- 在 commits 中提交 `.env` 或密钥文件

---

## 11. 大模型调用规范

### 11.1 DeepSeek 调用封装
- 统一封装在 `app/services/llm.py`，提供统一接口：
  - `chat_stream(messages, **kwargs)` — 流式对话
  - `chat(messages, **kwargs)` — 同步对话
  - `extract_json(prompt)` — 结构化抽取
- 所有 Agent 必须通过该封装调用大模型，禁止直接调用 openai 库
- 必须设置 `temperature` 和 `max_tokens`
- 资源生成类调用使用较低 temperature（0.3-0.5），保证一致性
- 画像抽取和路径规划使用较低 temperature（0.1-0.3），保证准确性

### 11.2 Prompt 管理
- 所有 Prompt 模板集中放在 `backend/app/prompts/` 目录
- 每个 Prompt 文件对应一类任务（如 `resource_generator.py` 包含 5 种资源类型的 Prompt）
- Prompt 中必须包含：角色设定、输入上下文、输出格式要求、约束条件
- 禁止在业务代码中硬编码长 Prompt

---

## 12. 本地开发环境

中间件混合部署：**MySQL / Redis / Neo4j 本地直接安装运行**；**Milvus 用根目录 `docker compose up -d` 启动**（etcd + minio + milvus 三个容器，`docker compose down` 停止）。

| 服务 | 端口 | 用途 | 启动方式 |
|------|------|------|----------|
| MySQL 8.x | 3306 | 主业务库 `learning_profile` | 本地服务 |
| Redis 7.x | 6379 | 预留（当前代码未实际连接） | 本地服务 |
| Neo4j 5.x | 7687 / 7474 | 知识图谱 | 本地服务 |
| Milvus v2.4.0 | 19530 | 向量索引与语义召回 | 根目录 `docker compose up -d` |
| OpenMAIC (Next.js 16) | 3000 | AI 互动课堂（可选） | 见 §13 |

配置全部从 `backend/.env` 读取，以 `backend/.env.example` 为**唯一权威源**（含每项用途注释）：复制为 `.env` 并替换 `CHANGE_ME` 即可。新增配置项必须同步 `.env.example`，禁止硬编码。

BGE-M3 向量模型存放于 `backend/storage/models/bge-m3/`（约 4.3GB，不入库），首次需手动下载：
```python
from modelscope import snapshot_download
snapshot_download('BAAI/bge-m3', local_dir='backend/storage/models/bge-m3')
```

---

## 13. 常用命令

```bash
# 基础设施（Milvus：etcd + minio + milvus 三个容器）
docker compose up -d          # 停止用 docker compose down

# 后端（先复制 backend/.env.example → backend/.env 并替换 CHANGE_ME）
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# 前端
cd frontend
npm install
npm run dev

# AI 互动课堂 (OpenMAIC) — 可选
cd OpenMAIC
pnpm install
pnpm dev

# 测试与静态检查（在仓库根目录执行，测试用例位于根 tests/）
pytest -v
ruff check
cd frontend && npm run test
cd frontend && npm run typecheck
```

---

## 14. Git 规范

- 主分支：`master`
- 提交信息格式：`<type>: <简短描述>`
  - `feat:` 新功能 | `fix:` 修复 | `refactor:` 重构 | `docs:` 文档 | `chore:` 杂项
- 禁止提交 `.env`、`node_modules/`、`__pycache__/`、`storage/`、`.venv/`
- 提交前确保代码能正常运行

---

## 15. 任务完成验收标准（每次改动必查）

每次开发任务完成后，对照**本次改动范围**逐条自查（不检查无关功能，避免清单随功能膨胀）：

1. 本次改动的后端接口已跑通（本地请求或对应测试），前端已过 `npm run typecheck`
2. 后端改动通过根目录 `pytest` 与 `ruff check`，符合 §8 接口规范 / §10 错误处理
3. 无硬编码配置、无密钥入库；新增配置项已同步 `backend/.env.example`
4. 表结构变更已按 §6.2 流程同步（模型 + `main.py` 注册 + migrations SQL）
5. 影响目录树/接口清单/资源元数据时，已同步本文档 §3/§6 对应内容
6. 只提交本任务相关改动，commit 符合 §14 Git 规范

> 本清单为范围无关的固定验收项；是否覆盖某项由"本次是否触及"决定，不需要把全部功能逐一验证。

---

## 16. 相关文档索引

| 文档 | 用途 | 位置 |
|------|------|------|
| 部署说明 | 服务器/云部署操作 | `docs/部署说明.md`、`docs/cloud-docker-deployment.md` |
| 测试说明 | 测试环境与用例说明 | `docs/测试说明.md` |
| OpenMAIC 课堂 | 课堂集成细节与代理配置 | `docs/openmaic-personalized-classroom.md` |
| 需求与赛题 | 竞赛要求与验收口径 | `赛题解读.md` |

> 上表只做索引，部署/测试细节不写入本文档；被问及对应主题时先读取相关文档再回答。

<!-- superpowers-zh:begin (do not edit between these markers) -->
# Superpowers-ZH 中文增强版

本项目已安装 superpowers-zh 技能框架（20 个 skills）。

## 核心规则

1. **收到任务时，先检查是否有匹配的 skill** — 哪怕只有 1% 的可能性也要检查
2. **设计先于编码** — 收到功能需求时，先用 brainstorming skill 做需求分析
3. **测试先于实现** — 写代码前先写测试（TDD）
4. **验证先于完成** — 声称完成前必须运行验证命令

## 可用 Skills

Skills 位于 `.claude/skills/` 目录，每个 skill 有独立的 `SKILL.md` 文件。

- **brainstorming**: 在任何创造性工作之前必须使用此技能——创建功能、构建组件、添加功能或修改行为。在实现之前先探索用户意图、需求和设计。
- **chinese-code-review**: 中文 review 沟通参考——话术模板、分级标注（必须修复/建议修改/仅供参考）、国内团队常见反模式应对。仅在用户显式 /chinese-code-review 时调用，不要根据上下文自动触发。
- **chinese-commit-conventions**: 中文 commit 与 changelog 配置参考——Conventional Commits 中文适配、commitlint/husky/commitizen 中文模板、conventional-changelog 中文配置。仅在用户显式 /chinese-commit-conventions 时调用，不要根据上下文自动触发。
- **chinese-documentation**: 中文文档排版参考——中英文空格、全半角标点、术语保留、链接格式、中文文案排版指北约定。仅在用户显式 /chinese-documentation 时调用，不要根据上下文自动触发。
- **chinese-git-workflow**: 国内 Git 平台配置参考——Gitee、Coding.net、极狐 GitLab、CNB 的 SSH/HTTPS/凭据/CI 接入差异与镜像同步配置。仅在用户显式 /chinese-git-workflow 时调用，不要根据上下文自动触发。
- **dispatching-parallel-agents**: 当面对 2 个以上可以独立进行、无共享状态或顺序依赖的任务时使用
- **executing-plans**: 当你有一份书面实现计划需要在单独的会话中执行，并设有审查检查点时使用
- **finishing-a-development-branch**: 当实现完成、所有测试通过、需要决定如何集成工作时使用——通过提供合并、PR 或清理等结构化选项来引导开发工作的收尾
- **mcp-builder**: MCP 服务器构建方法论 — 系统化构建生产级 MCP 工具，让 AI 助手连接外部能力
- **receiving-code-review**: 收到代码审查反馈后、实施建议之前使用，尤其当反馈不明确或技术上有疑问时——需要技术严谨性和验证，而非敷衍附和或盲目执行
- **requesting-code-review**: 完成任务、实现重要功能或合并前使用，用于验证工作成果是否符合要求
- **subagent-driven-development**: 当在当前会话中执行包含独立任务的实现计划时使用
- **systematic-debugging**: 遇到任何 bug、测试失败或异常行为时使用，在提出修复方案之前执行
- **test-driven-development**: 在实现任何功能或修复 bug 时使用，在编写实现代码之前
- **using-git-worktrees**: 当需要开始与当前工作区隔离的功能开发，或在执行实现计划之前使用——通过原生工具或 git worktree 回退机制确保隔离工作区存在
- **using-superpowers**: 在开始任何对话时使用——确立如何查找和使用技能，要求在任何响应（包括澄清性问题）之前调用 Skill 工具
- **verification-before-completion**: 在宣称工作完成、已修复或测试通过之前使用，在提交或创建 PR 之前——必须运行验证命令并确认输出后才能声称成功；始终用证据支撑断言
- **workflow-runner**: 在 Claude Code / OpenClaw / Cursor 中直接运行 agency-orchestrator YAML 工作流——无需 API key，使用当前会话的 LLM 作为执行引擎。当用户提供 .yaml 工作流文件或要求多角色协作完成任务时触发。
- **writing-plans**: 当你有规格说明或需求用于多步骤任务时使用，在动手写代码之前
- **writing-skills**: 当创建新技能、编辑现有技能或在部署前验证技能是否有效时使用

## 如何使用

当任务匹配某个 skill 时，使用 `Skill` 工具加载对应 skill 并严格遵循其流程。绝不要用 Read 工具读取 SKILL.md 文件。

如果你认为哪怕只有 1% 的可能性某个 skill 适用于你正在做的事情，你必须调用该 skill 检查。
<!-- superpowers-zh:end -->
