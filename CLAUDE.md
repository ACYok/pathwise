# 基于大模型的个性化资源生成与学习多智能体系统

> 项目简称：**智径课堂**
> 竞赛项目：高等教育 AI Native 多智能体协同学习系统
> 试点课程：机器学习，后续扩展至多门课程
> 开发严格遵守本文件约定，如需修改规范，先更新本文件再改代码

## 对话要求

每次对话称呼用户为**兄弟**。

## 1. 项目概述

「智径课堂」——高等教育 AI Native 多智能体协同学习系统，以机器学习课程为试点，形成"画像-知识库-路径-资源-评估-画像更新"闭环。项目背景、技术栈与快速开始见 [README.md](README.md)。

---

## 2. 技术栈

技术栈与数据存储分布详见 [docs/技术栈.md](docs/技术栈.md)。

## 3. 项目结构

完整目录树、OpenMAIC / 智能辅导集成架构详见 [docs/项目结构.md](docs/项目结构.md)。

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


### 4.1 标准开发流程（每次改动必须遵循）

1. **动手前**：先定位涉及的后端模型/接口与前端页面，读懂现有代码，确认改动不重复已有能力
2. **后端改动**：改 SQLAlchemy 模型 → 同步建表 SQL → 改 API 路由 → 补对应测试
3. **前端改动**：遵循 §9 规范 → 跑 `npm run typecheck` 无错误
4. **收尾**：按 §15 验收标准自查 → 影响目录树/接口清单时同步本文档对应章节 → 按 §14 提交


---

## 5. 核心 Agent 详细定义

13 个 Agent 的清单（agent_id / 名称 / 职责 / 文件）详见 [docs/agents.md](docs/agents.md)。

### 5.1 Agent 基类规范

所有 Agent 必须继承统一的基类，包含：
- `agent_id: str` — 唯一标识
- `name: str` — 中文名称
- `description: str` — 功能描述
- `run(input: AgentInput) -> AgentOutput` — 统一执行入口
- `status: AgentStatus` — 运行状态（idle / running / done / error）



### 5.2 Agent 执行规则

- 所有资源生成 Agent 必须从课程知识库取数（Milvus 语义召回），严禁脱离知识库凭空生成
- 路径规划 Agent 先于资源 Agent 执行，产出学习节点后，资源 Agent 并行生成
- 每个资源必须携带统一元数据：`knowledge_node_id`, `course_id`, `difficulty`, `version`, `source_model`, `created_at`
- Agent 失败必须重试最多 3 次，超过后标记为 `error` 并通知前端

---

## 6. 数据设计

### 6.1 数据库分布

数据存储分布详见 [docs/技术栈.md](docs/技术栈.md)。

### 6.2 MySQL 表结构权威源

全部 27 张业务表以 **SQLAlchemy 模型为唯一真相**，位于 `backend/app/models/`（11 个模型模块），表清单见 [docs/项目结构.md](docs/项目结构.md)。

**表结构变更流程（增表/改表，三步缺一不可）：**
1. 改对应模型文件（`backend/app/models/*.py`）
2. 新增模型类必须被 `app/main.py` 顶部 import 注册（建表以 `main.py` 的 `create_all` + `ensure_*_schema` 为准，不依赖 `models/__init__.py` 导出）
3. 在 `backend/migrations/` 追加增量 SQL（文件名按编号递增：`00N_描述.sql`）

- 字段级细节以模型类属性为准，本文档不维护字段副本；跨模块引用以模型外键/relationship 为准；资源字段以 `models/resource.py` 的 `ResourceItem` 为准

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
- 品牌色：Academic Green `#2d8c5e`
- 背景：`#f5f6f7` 浅灰白，卡片：`#ffffff`
- 字体：PingFang SC / Microsoft YaHei 系统字体栈
- **单一颜色来源**：`styles/tokens.css`（CSS 自定义属性）→ `styles/antdTokens.ts`（读取 CSS 变量生成 Ant Design 主题 token）→ `App.vue` 的 `<a-config-provider :theme="getAntdThemeTokens()">`；仅浅色主题，不提供深色/浅色切换，修改颜色只改 `tokens.css`

### 9.2 组件规范
- 页面组件放在 `views/`，通用组件放在 `components/`
- 异步数据加载必须处理 loading / error / empty 三种状态

### 9.3 路由设计（真实路由以 router/index.ts 为准）
- 完整路由清单详见 [docs/项目结构.md](docs/项目结构.md)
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

## 12. 配置与本地开发环境

- 本地开发配置从 `backend/.env` 读取，以 `backend/.env.example` 为权威源
- 生产配置在根目录 `.env.prod`（由 `.env.prod.example` 复制，本地维护），由 `scripts/deploy.sh` 上传并注入容器，服务器不编辑
- 新增配置项必须同时同步 `backend/.env.example`、`.env.prod.example` 与 `docker-compose.prod.yml` 的 `backend.environment`，禁止硬编码
- 环境搭建、中间件启动与硅基流动 API 配置见 [docs/本地开发.md](docs/本地开发.md)；生产服务器部署见 [docs/部署.md](docs/部署.md)

---

## 13. 常用命令

```bash
# 本地基础设施（Milvus：etcd + minio + milvus；Neo4j：neo4j，共 4 个容器）
docker compose up -d          # 停止用 docker compose down

# 生产部署（推荐：本地构建 + 镜像包上传，服务器无需源码；先准备 .env.prod）
SERVER=root@<服务器IP> ./scripts/deploy.sh
# 只更新 compose/nginx/.env.prod，不重建镜像
CONFIG_ONLY=1 SERVER=root@<服务器IP> ./scripts/deploy.sh
# 可选全容器化：自建 Milvus（需 ≥4G 内存）
COMPOSE_PROFILES=milvus WITH_INFRA=1 SERVER=root@<服务器IP> ./scripts/deploy.sh
# 备选：服务器源码构建
docker compose --env-file .env.prod -f docker-compose.prod.yml -f docker-compose.build.yml up -d --build

# 后端（先复制 backend/.env.example → backend/.env 并替换 CHANGE_ME）
cd backend
python -m venv .venv                                    # 虚拟环境位于 backend/.venv
# Windows: .\.venv\Scripts\activate   Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# 示例社区课程（配置 DEMO_ACCOUNT_PASSWORD 后启动自动生成；--force 手动清理重建）
cd backend
python ../scripts/seed_demo_course.py --force  # 示例课程已存在时幂等跳过；--force 清理重建

# 前端
cd frontend
npm install
npm run dev

# AI 互动课堂 (OpenMAIC) — 可选，独立仓库，首次克隆到项目根目录
git clone https://gitee.com/jiang-feng-yok/openmaic.git OpenMAIC
cd OpenMAIC
pnpm install
pnpm dev

# 测试与静态检查（在仓库根目录执行，测试用例位于根 tests/）
pip install ruff        # 首次需安装 ruff
pytest -v
ruff check
python scripts/check_docs.py   # 文档一致性检查
cd frontend && npm run test
cd frontend && npm run typecheck
```

---

## 14. Git 规范

- 主分支：`master`
- 提交信息格式：`<type>: <简短描述>`
  - `feat:` 新功能 | `fix:` 修复 | `refactor:` 重构 | `docs:` 文档 | `chore:` 杂项
- 禁止提交 `.env`、`.env.prod`、`node_modules/`、`__pycache__/`、`storage/`、`.venv/`
- 提交前确保代码能正常运行

---

## 15. 任务完成验收标准（每次改动必查）

每次开发任务完成后，对照**本次改动范围**逐条自查（不检查无关功能，避免清单随功能膨胀）：

1. 本次改动的后端接口已跑通（本地请求或对应测试），前端已过 `npm run typecheck`
2. 后端改动通过根目录 `pytest` 与 `ruff check`，符合 §8 接口规范 / §10 错误处理
3. 无硬编码配置、无密钥入库；新增配置项已同步 `backend/.env.example`、`.env.prod.example` 与 `docker-compose.prod.yml` 的 `backend.environment`
4. 表结构变更已按 §6.2 流程同步（模型 + `main.py` 注册 + migrations SQL）
5. 影响目录树/接口清单/资源元数据时，已同步本文档 §3/§6 对应内容
6. 只提交本任务相关改动，commit 符合 §14 Git 规范
7. 新增/删除目录、接口、模型、表、Agent、配置项或部署方式时，已同步 §2/§3/§6/§12/§13 与 [docs/部署.md](docs/部署.md) 对应内容，并跑 `python scripts/check_docs.py` 通过（防文档漂移）

> 本清单为范围无关的固定验收项；是否覆盖某项由"本次是否触及"决定，不需要把全部功能逐一验证。
