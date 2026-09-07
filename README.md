# 智径课堂 · 基于大模型的个性化资源生成与学习多智能体系统

高等教育 AI Native 多智能体协同学习系统，以机器学习课程为试点。

## 技术栈

| 层级 | 技术 |
|------|------|
| 前端 | Vue 3 + TypeScript + Ant Design Vue + Vite |
| 后端 | FastAPI + SQLAlchemy + LangGraph |
| 大模型 | DeepSeek（主）｜讯飞星火（资源质量评估）｜通义千问（导师图片理解/配图生成） |
| 向量模型 | BGE-M3（本地加载） |
| 向量数据库 | Milvus Standalone（Docker） |
| 图数据库 | Neo4j |
| 关系数据库 | MySQL 8 |
| AI 互动课堂 | OpenMAIC（Next.js 16，独立仓库） |

## 环境要求

- Python 3.11
- Node.js 18+（推荐 20+）
- pnpm
- Docker Desktop
- MySQL 8.x
- Neo4j 5.x 社区版

## 快速开始

### 1. 克隆主仓库

```bash
git clone https://gitee.com/jiang-feng-yok/26soft.git
cd 26soft
```

### 2. 克隆 OpenMAIC（独立仓库）

AI 互动课堂独立维护，需单独 clone 到本项目目录：

```bash
git clone https://gitee.com/jiang-feng-yok/openmaic.git OpenMAIC
```

### 3. 配置后端环境变量

```bash
cd backend
cp .env.example .env
# 编辑 .env，把 CHANGE_ME 替换成真实密钥
```

### 4. 安装后端依赖

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
```

### 5. 创建数据库

```sql
CREATE DATABASE learning_profile CHARACTER SET utf8mb4;
```

> 表结构由后端启动时自动创建，无需手动建表。

### 6. 下载 BGE-M3 向量模型（约 4.3G）

```bash
pip install modelscope
python -c "from modelscope import snapshot_download; snapshot_download('BAAI/bge-m3', local_dir='backend/storage/models/bge-m3')"
```

### 7. 安装前端与 OpenMAIC 依赖

```bash
cd frontend && npm install
cd ../OpenMAIC && pnpm install
```

### 8. 配置 OpenMAIC 环境变量

```bash
cd OpenMAIC
cp .env.example .env.local
# 填写 DEEPSEEK_API_KEY 和 DEEPSEEK_MODELS=deepseek-chat
```

## 启动项目

依次启动 5 个终端：

**① Milvus（向量库）** —— 项目根目录，先启动 Docker Desktop
```bash
docker compose up -d
```

**② Neo4j（图数据库）**
```bash
neo4j console
```

**③ 后端**
```bash
cd backend
python -m uvicorn app.main:app --reload --port 8000
```

**④ 前端**
```bash
cd frontend
npm run dev
```

**⑤ OpenMAIC（可选）**
```bash
cd OpenMAIC
pnpm dev
```

启动完成后访问 **http://localhost:5173**

> 注：Redis 当前代码尚未实际使用（异步任务暂用线程池），本地开发无需单独启动。
