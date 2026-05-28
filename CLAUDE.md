# 基于大模型的个性化资源生成与学习多智能体系统

> 竞赛项目：高等教育 AI Native 多智能体协同学习系统
> 试点课程：机器学习，后续扩展至多门课程
> 开发严格遵守本文件约定，如需修改规范，先更新本文件再改代码

---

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
| 后端 | FastAPI + Celery + Redis | 业务接口、Agent 编排、知识库构建、模型调用 |
| 多智能体编排 | LangGraph | 多 Agent 状态流转与分支控制 |
| 大模型 | DeepSeek | 画像抽取、知识整理、路径规划、资源生成 |
| 文档解析 | MinerU API | 教材 PDF/PPT 结构化抽取（API Token 在 .env） |
| 向量模型 | BGE-M3 (FlagEmbedding) | 本地加载 BAAI/bge-m3，模型存放 storage/models/bge-m3 |
| 向量数据库 | ChromaDB | 向量索引与语义召回，进程内嵌入模式 |
| 图数据库 | Neo4j | 课程知识节点与关系边存储 |
| 多模态生成 | SeeDance / Markmap | 视频与导图生成 |
| AI 互动课堂 | OpenMAIC (Next.js 16 + React 19) | 多智能体沉浸式互动课堂，iframe 嵌入学习页面，按知识节点自动生成 |
| 关系数据库 | MySQL | 所有结构化业务数据 |
| 缓存/队列 | Redis | 会话缓存 + Celery 任务队列 |
| 认证 | JWT (python-jose + passlib) | 无状态认证，Access Token + Refresh Token |
| 实时通信 | SSE / WebSocket | 流式返回 + 状态推送 |
| 文件存储 | 本地对象存储 | 视频、图片、导出文件 |

---

## 3. 项目结构

```
26soft/
├── frontend/                    # Vue 3 前端项目
│   ├── src/
│   │   ├── views/               # 页面视图（每个页面一个目录）
│   │   │   ├── login/           # 登入/注册页面
│   │   │   ├── profile-chat/    # 画像采集对话页面
│   │   │   ├── profile-card/    # 学习画像卡片页面
│   │   │   ├── knowledge/       # 课程知识库管理页面
│   │   │   ├── knowledge-graph/ # 知识图谱页面（骨架）
│   │   │   ├── learning/        # 学习页面（骨架）
│   │   │   └── tutor/           # 智能辅导页面（骨架）
│   │   ├── components/          # 通用组件（跨页面复用）
│   │   │   ├── chat/            # 对话组件
│   │   │   ├── resource/        # 资源展示组件
│   │   │   └── common/          # 基础组件（AppLayout）
│   │   ├── api/                 # API 请求封装（auth, chat, knowledge）
│   │   ├── stores/              # Pinia 状态管理（auth, profile）
│   │   ├── router/              # 路由配置
│   │   ├── types/               # TypeScript 类型定义
│   │   └── utils/               # 工具函数
│   └── package.json
├── backend/                     # FastAPI 后端项目
│   ├── app/
│   │   ├── api/                 # API 路由
│   │   │   ├── auth.py          # 认证接口（注册/登入/刷新/me）
│   │   │   ├── chat.py          # 画像对话 SSE 流式接口
│   │   │   └── knowledge.py     # 知识库接口（上传/检索/列表）
│   │   ├── core/                # 核心配置
│   │   │   ├── config.py        # 配置读取（从 .env 加载）
│   │   │   ├── database.py      # MySQL 连接管理
│   │   │   ├── chroma.py        # ChromaDB 客户端管理
│   │   │   ├── security.py      # JWT + bcrypt
│   │   │   └── exceptions.py    # 全局异常处理
│   │   ├── models/              # SQLAlchemy ORM 模型
│   │   │   ├── user.py          # 用户表
│   │   │   ├── student_profile.py  # 画像/课程表
│   │   │   └── course_material.py  # 知识库三张表
│   │   ├── schemas/             # Pydantic 请求/响应模型
│   │   │   ├── auth.py
│   │   │   └── chat.py
│   │   ├── services/            # 业务逻辑
│   │   │   ├── auth.py          # 认证逻辑
│   │   │   ├── chat.py          # 画像对话逻辑
│   │   │   ├── knowledge.py     # 知识库逻辑（上传/解析/分块/检索）
│   │   │   ├── llm.py           # DeepSeek 调用封装
│   │   │   └── embedding.py     # BGE-M3 向量化
│   │   ├── prompts/             # Prompt 模板
│   │   │   └── profile.py       # 画像采集 Prompt
│   │   ├── agents/              # 各 Agent 定义（待实现）
│   │   └── tasks/               # Celery 异步任务（待实现）
│   ├── storage/                 # 本地存储（不提交 git）
│   │   ├── models/bge-m3/       # BGE-M3 模型文件（4.3GB）
│   │   ├── materials/           # 上传的教材文件
│   │   ├── chroma/              # ChromaDB 向量数据
│   │   └── resources/           # 生成的资源文件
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

### 文件命名规范

| 类型 | 规范 | 示例 |
|------|------|------|
| Python 文件 | `snake_case` | `knowledge_graph.py`, `student_profile.py` |
| Vue 组件 | `PascalCase` | `ChatPanel.vue`, `ResourceCard.vue` |
| TypeScript 文件 | `camelCase` | `chatApi.ts`, `profileStore.ts` |
| 数据库表名 | `snake_case` | `student_profile`, `learning_path_node` |
| API 路径 | `kebab-case` 或名词复数 | `/api/knowledge-graph`, `/api/courses` |

---

## 4. 开发实现顺序（严格按阶段推进）

### 第一阶段：基础框架 + 账号认证 + 学习画像 ✅
1. 初始化前后端项目骨架 ✅
2. 创建 MySQL 核心表（`user`, `student_profile`, `student_profile_version`, `course`） ✅
3. 实现用户注册/登入接口（JWT 认证） ✅
4. 实现对话接口 `POST /api/chat/stream`（SSE 流式） ✅
5. 实现 DeepSeek 调用层（统一封装，支持流式输出） ✅
6. 实现画像对话采集 → 特征抽取 → 画像固化全流程 ✅
7. 前端登入/注册页面 + 画像卡片展示 + 对话界面 ✅

### 第二阶段：课程知识库 ✅
1. 创建知识库相关表（`course_material`, `course_material_chunk`, `course_knowledge_base`） ✅
2. 实现教材上传 → MinerU API 解析 → 语义分块 → MySQL 存储 ✅
3. 实现 BGE-M3 向量化 → ChromaDB 索引写入 ✅
4. 实现知识检索接口（ChromaDB 语义召回 + MySQL 关键词混合） ✅
5. 前端知识库管理界面（拖拽上传 + 文件列表 + 搜索） ✅

### 第三阶段：课程知识图谱 + Agent 编排框架
1. 创建 Neo4j 节点定义（`knowledge_node`, `knowledge_edge`）
2. 实现 DeepSeek 抽取知识点与关系 → Neo4j 写入
3. 实现图谱查询接口 → 前端可视化（D3.js / ECharts）
4. 搭建 LangGraph Supervisor + Agent 基类 + 消息协议

### 第四阶段：资源生成 + 学习路径规划
1. 创建资源相关表（`resource_task`, `resource_item`, `learning_path` 等）
2. 实现路径规划 Agent → 生成学习路径节点
3. 实现文档、导图、题库、阅读材料、视频、代码案例 Agent（并行生成）
4. 实现资源与路径节点绑定（`path_node_resource_map`）
5. 前端学习页面（线性路径 + 节点解锁 + 资源展示）

### 第五阶段：智能辅导 + 评估 + 收尾
1. 实现智能辅导 Agent（RAG 召回 + 多模态答疑）
2. 实现学习效果评估（节点评估 + 课程级评估）
3. 实现反馈闭环（评估结果 → 画像更新 → 推荐策略调整）
4. 补强分支生成逻辑
5. 整体联调、测试、部署文档、演示视频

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

| Agent | 关键输入 | 关键输出 | 依赖工具 |
|-------|---------|---------|---------|
| **路径规划 Agent** | 学生画像、课程知识库、知识图谱 | `learning_path` + `learning_path_node` 列表 | DeepSeek + Neo4j |
| **文档生成 Agent** | 知识节点、chunk 上下文、画像 | Markdown 格式讲解文档 | DeepSeek |
| **导图生成 Agent** | 文档内容、知识节点关系 | 思维导图文件 | Markmap |
| **图库 Agent** | 知识节点描述 | 配图文件 | Stable Diffusion |
| **题库生成 Agent** | 知识节点、难度要求 | 多类型题目 JSON（选择/填空/编程） | DeepSeek + JSON Schema |
| **阅读材料 Agent** | 知识节点、chunk 上下文 | 拓展阅读 Markdown | DeepSeek + ChromaDB |
| **视频/动画 Agent** | 知识节点脚本 | 教学视频文件 | SeeDance |
| **代码案例 Agent** | 知识节点、编程语言 | 可运行代码 + 测试 | Claude Code |
| **智能辅导 Agent** | 学生提问、上下文 | 多模态答案（文字+图解+视频） | DeepSeek + RAG + 多模态生成 |

### 5.3 Agent 执行规则

- 所有资源生成 Agent 必须从课程知识库取数（ChromaDB 召回 + Neo4j 关联），严禁脱离知识库凭空生成
- 路径规划 Agent 先于资源 Agent 执行，产出学习节点后，资源 Agent 并行生成
- 每个资源必须携带统一元数据：`knowledge_node_id`, `course_id`, `difficulty`, `version`, `source_model`, `created_at`
- Agent 失败必须重试最多 3 次，超过后标记为 `error` 并通知前端

---

## 6. 数据设计

### 6.1 数据库分布

| 存储 | 内容 |
|------|------|
| **MySQL** | 所有结构化业务数据（画像、课程、资源、路径、反馈等） |
| **ChromaDB** | 教材 chunk 向量索引（嵌入模式，与后端同进程） |
| **Neo4j** | 课程知识节点 `knowledge_node` 和关系边 `knowledge_edge` |
| **Redis** | 会话缓存、Celery broker/backend、WebSocket 频道 |
| **本地文件系统** | 上传教材、生成资源文件、导出文件 |

### 6.2 MySQL 核心表

```sql
-- 用户认证表
user (
    id, username, hashed_password, nickname,
    avatar_url, is_active, created_at, updated_at
)

-- 学生画像主表
student_profile (
    id, user_id, major, grade, knowledge_base,
    learning_goal, learning_pace, cognitive_style,
    weak_points, resource_preference, status, created_at, updated_at
)

-- 画像版本历史
student_profile_version (
    id, profile_id, version, changes_json, source, created_at
)

-- 课程主表
course (id, name, description, status, created_at)

-- 学生课程进度
student_course_progress (
    id, user_id, course_id, completed_nodes,
    current_node_id, status, started_at, completed_at
)

-- 课程级学习评估
course_learning_assessment (
    id, user_id, course_id, assessment_json, score, created_at
)

-- 教材材料
course_material (id, course_id, file_name, file_path, file_type, status, uploaded_at)
course_material_chunk (id, material_id, chunk_index, content, page_range, token_count, vector_id)

-- 课程知识库
course_knowledge_base (id, course_id, name, status, created_at)

-- 资源
resource_task (id, knowledge_node_id, resource_type, status, created_at, completed_at)
resource_item (id, task_id, knowledge_node_id, course_id, resource_type,
    difficulty, title, content, file_path, metadata_json, version, created_at)

-- 学习路径
learning_path (id, user_id, course_id, created_at)
learning_path_node (id, path_id, knowledge_node_id, order_index, status,
    suggested_duration, unlocked_at, completed_at)
learning_path_branch (id, node_id, reason, status, created_at)

-- 节点资源绑定
path_node_resource_map (id, path_node_id, resource_item_id)

-- 反馈
feedback_event (id, user_id, course_id, node_id, event_type,
    event_data_json, created_at)

-- 对话记录
conversation_log (id, user_id, session_id, role, content, created_at)
```

### 6.3 资源元数据（每个 resource_item 必须包含）

`knowledge_node_id`, `knowledge_base_id`, `course_id`, `material_id`, `chunk_id`, `resource_type`, `difficulty`, `title`, `content`, `file_path`, `metadata_json`, `version`, `source_model`, `status`

---

## 7. 学习节点状态机

```
locked → active → evaluating → passed → completed
                    ↓
                branching → branch_passed → (回到 evaluating)
```

| 状态 | 说明 | 可执行操作 |
|------|------|-----------|
| `locked` | 未解锁，不可学习 | 无 |
| `active` | 当前正在学习 | 阅读资源、做练习 |
| `evaluating` | 学习完成，评估中 | 等待评估结果 |
| `passed` | 评估达标 | 解锁下一个节点 |
| `branching` | 评估未达标，补强中 | 学习补强资源 |
| `branch_passed` | 补强完成 | 返回主路径 |
| `completed` | 全部完成 | 无 |

**规则：**
- 主路径线性推进，当前节点状态不是 `passed` 或 `completed` 时，禁止解锁下一个节点
- 补强分支在节点评估不达标时自动创建，补强完成后回到原节点重新评估
- 不限补强次数，直到达标为止

---

## 8. 关键接口

| 方法 | 路径 | 说明 | 通信方式 |
|------|------|------|---------|
| POST | `/api/auth/register` | 用户注册 | REST |
| POST | `/api/auth/login` | 用户登入，返回 JWT | REST |
| POST | `/api/auth/refresh` | 刷新 Access Token | REST |
| GET | `/api/auth/me` | 获取当前用户信息 | REST（需认证） |
| POST | `/api/chat/stream` | 对话入口（画像采集 + 答疑） | SSE 流式（需认证） |
| GET | `/api/profile/me` | 查询当前学生画像 | REST（需认证） |
| POST | `/api/profile/update` | 更新画像 | REST |
| POST | `/api/knowledge/upload` | 上传教材 PDF | REST（需认证），后台异步处理 |
| GET | `/api/knowledge/search?q=&top_k=` | 知识检索（语义+关键词） | REST（需认证） |
| GET | `/api/knowledge/materials` | 查询材料列表 | REST（需认证） |
| POST | `/api/knowledge-base/build` | 构建课程知识库 | REST，返回 task_id |
| GET | `/api/knowledge-base` | 查询知识库概览 | REST |
| GET | `/api/knowledge-graph` | 获取课程知识图谱数据 | REST |
| GET | `/api/knowledge-graph/node/{id}` | 查询知识点详情 | REST |
| POST | `/api/path/plan` | 生成学习路径 | REST |
| GET | `/api/path/{path_id}` | 查询学习路径详情 | REST |
| POST | `/api/resource/generate` | 触发资源生成任务 | REST，返回 task_id |
| GET | `/api/resource/{node_id}` | 获取节点绑定的资源列表 | REST |
| GET | `/api/task/{id}` | 查询异步任务状态 | REST |
| POST | `/api/tutor/ask` | 智能辅导问答 | SSE 流式 |
| POST | `/api/feedback` | 写入学习反馈 | REST |
| POST | `/api/course/{id}/assessment` | 生成课程级评估 | REST |
| GET | `/api/courses` | 查询课程列表 | REST |
| GET | `/api/courses/{id}/progress` | 查询学习进度 | REST |

### 8.1 认证设计

**方案：** JWT 无状态认证，Access Token（30 分钟）+ Refresh Token（7 天）

**流程：**
1. 用户注册 → 密码 bcrypt 哈希存入 `user` 表
2. 用户登入 → 验证密码 → 返回 `access_token` + `refresh_token`
3. 前端将 token 存入 localStorage，请求时附加 `Authorization: Bearer <token>`
4. Access Token 过期 → 前端调用 `/api/auth/refresh` 用 refresh_token 换取新 token
5. 需要认证的接口依赖 `get_current_user` 注入，未认证返回 401

**密码要求：** 至少 6 位，注册时前端做长度校验，后端使用 bcrypt 哈希后存储

**接口规范：**
- **REST 响应统一格式：**
  ```json
  { "code": 0, "message": "ok", "data": {} }
  ```
- **SSE 事件类型：** `profile_update` | `knowledge_chunk` | `resource_progress` | `agent_status` | `done` | `error`
- **WebSocket 事件：** `agent_status_change` | `task_progress` | `node_unlocked`
- 长耗时操作（资源生成、知识库构建）返回 `task_id`，前端轮询 `GET /api/task/{id}`
- 所有日期时间使用 ISO 8601 格式
- 分页参数：`page`（从 1 开始）, `page_size`（默认 20，最大 100）

---

## 9. 前端开发规范

### 9.1 技术约束
- 使用 Vue 3 Composition API（`<script setup lang="ts">`）
- 状态管理统一用 Pinia
- API 请求封装在 `api/` 目录下，禁止在组件中直接调用 `fetch`/`axios`
- 类型定义集中在 `types/` 目录，禁止在组件内重复定义接口类型
- 所有后端返回数据必须做类型校验，不允许使用 `any`

### 9.2 组件规范
- 页面组件放在 `views/`，通用组件放在 `components/`
- 组件 Props 必须定义 TypeScript 类型
- 异步数据加载必须处理 loading / error / empty 三种状态
- 大模型流式输出使用 EventSource 或 fetch + ReadableStream，逐字渲染
- Markdown 渲染使用 `markdown-it` + `highlight.js`，思维导图使用 Markmap

### 9.3 路由设计
- `/login` — 登入/注册页面
- `/profile/chat` — 画像采集对话（需登入）
- `/profile/card` — 学习画像卡片（需登入）
- `/knowledge` — 课程知识库管理（需登入）
- `/knowledge-graph` — 课程知识图谱浏览（需登入）
- `/learning/:courseId` — 学习主页面（路径 + 节点 + 资源）（需登入）
- `/tutor` — 智能辅导问答（需登入）

### 9.4 路由守卫
- 未登入用户访问任何页面均重定向到 `/login`
- 登入后自动跳转到 `/profile/chat`
- 在 Pinia store 中维护 `user` 和 `token` 状态，页面刷新时从 localStorage 恢复

### 9.4 前端禁止行为
- 直接访问 MySQL、ChromaDB、Neo4j、Redis
- 直接调用 DeepSeek、MinerU、BGE-M3 等模型 API
- 在前端代码中硬编码 API Key 或密钥
- 使用 `any` 类型

---

## 10. 后端开发规范

### 10.1 技术约束
- 所有函数必须添加类型注解（Python type hints）
- API 参数和返回值使用 Pydantic 模型校验
- 数据库操作使用 SQLAlchemy ORM，禁止拼接 SQL 字符串
- 异步任务统一走 Celery，不在 API 请求中做长时间阻塞操作
- 环境变量通过 `app/core/config.py` 统一读取，禁止在其他文件中直接 `os.getenv`

### 10.2 代码组织
- `api/` 只处理请求参数校验和响应组装，不写业务逻辑
- `services/` 承载核心业务逻辑
- `agents/` 每个 Agent 一个文件，包含该 Agent 的 LangGraph 节点定义
- `tasks/` 只放 Celery 任务定义，实际逻辑调用 services

### 10.3 错误处理
- 所有异常必须被 FastAPI exception handler 统一捕获
- 自定义异常类放在 `app/core/exceptions.py`
- 日志使用 Python logging 模块，不同环境不同级别（dev=DEBUG, prod=WARNING）
- 禁止裸 except，至少 catch `Exception`

### 10.4 后端禁止行为
- 在 Agent 生成资源时不从知识库取数，直接让大模型凭空生成
- API 接口阻塞超过 5 秒
- 硬编码配置信息
- 在 commits 中提交 `.env` 或密钥文件

---

## 11. 大模型调用规范

### 11.1 DeepSeek 调用封装
- 统一封装在 `app/services/llm.py`，提供统一接口：
  - `chat_stream(messages, **kwargs)` — 流式对话
  - `chat(messages, **kwargs)` — 同步对话
  - `extract_json(prompt, schema)` — 结构化抽取
- 所有 Agent 必须通过该封装调用大模型，禁止直接调用 openai 库
- 必须设置 `temperature` 和 `max_tokens`
- 资源生成类调用使用较低 temperature（0.3-0.5），保证一致性
- 画像抽取和路径规划使用较低 temperature（0.1-0.3），保证准确性

### 11.2 Prompt 管理
- 所有 Prompt 模板集中放在 `backend/app/prompts/` 目录
- 每个 Agent 对应一个 prompt 文件（如 `doc_generator.py`）
- Prompt 中必须包含：角色设定、输入上下文、输出格式要求、约束条件
- 禁止在业务代码中硬编码长 Prompt

---

## 12. 本地开发环境

所有服务直接本地安装运行，不使用 Docker。

| 服务 | 版本 | 端口 | 说明 |
|------|------|------|------|
| MySQL | 8.x | 3306 | 数据库名 `learning_profile` |
| Redis | 7.x | 6379 | 缓存 + Celery broker |
| ChromaDB | pip 包 | 进程内 | `pip install chromadb` |
| Neo4j | 5.x 社区版 | 7687(Bolt) / 7474(HTTP) | 图数据库 |
| OpenMAIC | Next.js 16 | 3000 | AI 互动课堂，iframe 嵌入学习页面 |

配置通过 `backend/.env` 管理，模板如下：

```env
MYSQL_HOST=localhost
MYSQL_PORT=3306
MYSQL_USER=root
MYSQL_PASSWORD=
MYSQL_DATABASE=learning_profile
REDIS_HOST=localhost
REDIS_PORT=6379
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=
DEEPSEEK_API_KEY=REDACTED_DEEPSEEK_KEY
DEEPSEEK_BASE_URL=https://api.deepseek.com
MINERU_API_TOKEN=<your-mineru-token>
MINERU_BASE_URL=https://mineru.net
HF_ENDPOINT=https://hf-mirror.com
CELERY_BROKER_URL=redis://localhost:6379/0
CELERY_RESULT_BACKEND=redis://localhost:6379/0
```

BGE-M3 模型存放于 `backend/storage/models/bge-m3/`（约 4.3GB），首次需通过 ModelScope 下载：
```python
from modelscope import snapshot_download
snapshot_download('BAAI/bge-m3', local_dir='backend/storage/models/bge-m3')
```

---

## 13. 常用命令

```bash
# 后端
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
celery -A app.tasks worker --loglevel=info -P solo

# 前端
cd frontend
npm install
npm run dev

# AI 互动课堂 (OpenMAIC)
cd OpenMAIC
pnpm install
pnpm dev

# 测试
cd backend && pytest -v
cd frontend && npm run test
```

---

## 14. Git 规范

- 主分支：`master`
- 提交信息格式：`<type>: <简短描述>`
  - `feat:` 新功能 | `fix:` 修复 | `refactor:` 重构 | `docs:` 文档 | `chore:` 杂项
- 禁止提交 `.env`、`node_modules/`、`__pycache__/`、`storage/`、`.venv/`
- 提交前确保代码能正常运行

---

## 15. 开发检查清单

每个阶段完成后必须确认：

- [ ] 画像维度 ≥ 6，首次画像完成即固化
- [ ] 资源类型 ≥ 5（文档、导图、题目、阅读材料、视频/动画、代码案例）
- [ ] Agent 数量 ≥ 5，通过 LangGraph Supervisor 编排
- [ ] 所有资源从课程知识库取数生成
- [ ] 学习路径线性推进，节点状态机正确流转
- [ ] 前端不直接访问数据库、模型 API、向量库、图数据库
- [ ] 流式输出可用（SSE），长任务有进度提示
- [ ] 异步任务走 Celery，不阻塞 API 请求
- [ ] 所有接口返回统一 JSON 格式
- [ ] 无硬编码配置，密钥不提交 git
