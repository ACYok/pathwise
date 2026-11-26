# 智径课堂 · 基于大模型的个性化资源生成与学习多智能体系统

> 高等教育 AI Native 多智能体协同学习系统，以机器学习课程为试点，形成「画像 → 知识库 → 路径 → 资源 → 评估 → 画像更新」闭环。

前端 Vue 3 + TypeScript、后端 FastAPI + LangGraph、向量库 Milvus、图数据库 Neo4j、关系库 MySQL 8，可选接入互动课堂 OpenMAIC。

## 核心特性

- **学生画像**：对话式采集基础、目标、偏好、薄弱点，支持版本历史与雷达图
- **多课程与社区**：私有课程 + 社区公开课程；课程中心支持发现、选课、发布、撤回与归档，首次登录按引导状态分流；课程内容按课程共享，学习数据按用户隔离
- **知识增强**：教材 PDF/PPT 结构化解析，构建课程知识库与知识图谱
- **个性化路径**：基于画像与知识点生成学习路径，未达标自动触发补强分支（不限轮次）
- **多智能体资源生成**：13 个 Agent 协同，生成文档、题目、导图、代码、视频脚本等多类资源，并附质量评估
- **智能辅导**：全局悬浮助手，RAG 召回教材片段 + 图文多模态理解，苏格拉底式引导
- **学习评估**：记录节点/分支/课程评估结果，展示掌握度、薄弱点与补强建议

## 快速开始

两种方式二选一，配置 Key 见 [docs/配置说明.md](docs/配置说明.md)。

### 生产 / 演示：本地构建 + 镜像包上传

```bash
cp .env.prod.example .env.prod                      # 本地填写配置
SERVER=root@<服务器IP> ./scripts/deploy.sh          # 构建、上传、启动
```

服务器只需 Docker + SSH，**不需要克隆源码**，配置由本地 `.env.prod` 上传。默认 Milvus 使用 Zilliz Cloud；服务器内存 ≥4G 时可加 `COMPOSE_PROFILES=milvus` 全容器化部署。详见 [docs/部署.md](docs/部署.md)。

### 本地开发：源码运行

```bash
docker compose up -d                                    # 本地 Milvus + Neo4j

cd backend                                              # 后端
python -m venv .venv                                    # 虚拟环境位于 backend/.venv
# Windows: .\.venv\Scripts\activate   Linux/macOS: source .venv/bin/activate
cp .env.example .env && pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

cd frontend && npm install && npm run dev               # 前端 → http://localhost:5173
```

互动课堂 OpenMAIC 独立仓库维护，需单独克隆到项目根目录（可选）：

```bash
git clone https://gitee.com/jiang-feng-yok/openmaic.git OpenMAIC
```

详见 [docs/本地开发.md](docs/本地开发.md)。

## 文档

| 文档 | 用途 |
|------|------|
| [docs/部署.md](docs/部署.md) | 生产部署（本地构建 + 镜像包上传） |
| [docs/本地开发.md](docs/本地开发.md) | 本地开发环境搭建与调试 |
| [docs/配置说明.md](docs/配置说明.md) | 环境变量与第三方 API 清单 |
| [docs/技术栈.md](docs/技术栈.md) | 技术选型与数据存储 |
| [docs/项目结构.md](docs/项目结构.md) | 目录树、集成架构、前端路由 |
| [CLAUDE.md](CLAUDE.md) | 开发规范与约束 |
| [CONTRIBUTING.md](CONTRIBUTING.md) | 贡献与文档同步约定 |
| [docs/README.md](docs/README.md) | 全部文档索引 |

## 贡献

见 [CONTRIBUTING.md](CONTRIBUTING.md)。
