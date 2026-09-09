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

无需手动安装数据库，一条命令拉起全部服务（nginx + 前后端 + OpenMAIC + MySQL + Neo4j + Milvus）：

```bash
cp .env.prod.example .env.local.deploy   # 把域名/IP 改成本地地址（localhost）
docker compose --env-file .env.local.deploy -f docker-compose.prod.yml up -d --build
```

启动后访问 http://localhost/（前端）、http://localhost:3000/（课堂）。停止：`docker compose --env-file .env.local.deploy -f docker-compose.prod.yml down`。

### 方式二：源码逐个启动（适合开发调试）

需本机已装 MySQL 8 与 Neo4j 5（Redis 当前未启用，可跳过）。首次准备：

```bash
cd backend && cp .env.example .env        # 替换 CHANGE_ME
# 建库（仅首次）：CREATE DATABASE learning_profile CHARACTER SET utf8mb4;
# 下载 BGE-M3 向量模型（约 4.3G，仅首次）：
# pip install modelscope && python -c "from modelscope import snapshot_download; snapshot_download('BAAI/bge-m3', local_dir='backend/storage/models/bge-m3')"
```

逐个启动：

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
