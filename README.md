# 智径课堂 · 基于大模型的个性化资源生成与学习多智能体系统

高等教育 AI Native 多智能体协同学习系统，以机器学习课程为试点。

## 技术栈

前端 Vue 3 + TS、后端 FastAPI + LangGraph、向量 Milvus + BGE-M3、图谱 Neo4j、MySQL 8、课堂 OpenMAIC。完整清单见 [docs/技术栈.md](docs/技术栈.md)。

## 获取代码

```bash
git clone https://gitee.com/jiang-feng-yok/26soft.git
cd 26soft
git clone https://gitee.com/jiang-feng-yok/openmaic.git OpenMAIC   # 互动课堂（独立仓库）
```

## 快速开始

两种启动方式任选其一，完整步骤与排错见 [docs/部署说明.md](docs/部署说明.md)。

### 方式一：Docker 一键启动（推荐，适合快速验收）

一条命令拉起应用服务（nginx + 前后端 + Neo4j 图库）；MySQL 走 RDS、向量库走 Zilliz Cloud，先在 `.env` 填好连接信息（互动课堂 OpenMAIC 默认不部署）：

```bash
cp .env.prod.example .env.local.deploy   # 把域名/IP 改成本地地址（localhost）
docker compose --env-file .env.local.deploy -f docker-compose.prod.yml up -d --build
```

启动后访问 http://localhost/（前端）。停止：`docker compose --env-file .env.local.deploy -f docker-compose.prod.yml down`。

### 方式二：源码逐个启动（适合开发调试）

**第一步：准备中间件**（只需一次）

| 中间件 | 准备方式 |
|---|---|
| Milvus 向量库 | 根目录 `docker compose up -d`（自动启动 etcd+minio+milvus，数据在 `./storage/milvus/`） |
| MySQL 8 | 本机安装，建库 `learning_profile`（utf8mb4） |
| Neo4j 5 | 本机安装（默认 `bolt://localhost:7687`） |
| 向量化 | 硅基流动 API，**无需下载 BGE 模型**，只配 key |

**第二步：配置 `backend/.env`**

```bash
cd backend && cp .env.example .env
# 关键要填的：
#   EMBEDDING_API_KEY = 硅基流动 key（向量化）
#   DEEPSEEK_API_KEY  = DeepSeek key（大模型）
#   MYSQL_PASSWORD    = 本机 MySQL 密码
#   NEO4J_PASSWORD    = 本机 Neo4j 密码
#   （MILVUS_URI 默认 http://localhost:19530，本机 Milvus 不用改）
```

**第三步：逐个启动**

```bash
docker compose up -d                        # ① Milvus 向量库
cd backend && pip install -r requirements.txt && uvicorn app.main:app --reload --port 8000   # ② 后端
cd frontend && npm install && npm run dev   # ③ 前端 → http://localhost:5173
cd OpenMAIC && pnpm install && pnpm dev     # ④ 课堂（可选）
```

## 环境要求

| 启动方式 | 需要 |
|---------|------|
| Docker 一键 | Docker Desktop（或 Engine + Compose v2） |
| 源码逐个 | Python 3.11、Node.js 18+、pnpm、Docker Desktop、MySQL 8.x、Neo4j 5.x |

## 文档

- 开发规范与约束：[CLAUDE.md](CLAUDE.md)
- 贡献与文档同步：[CONTRIBUTING.md](CONTRIBUTING.md)
- 全部文档索引：[docs/README.md](docs/README.md)

## 贡献

见 [CONTRIBUTING.md](CONTRIBUTING.md)。
