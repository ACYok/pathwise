# 云端 Docker 部署说明

本项目的线上形态是多服务部署：Vue 前端、FastAPI 后端、OpenMAIC 课堂服务、MySQL、Redis、Neo4j、Milvus/etcd/MinIO，并由 Nginx 对外暴露。

## 服务器准备

1. 准备一台 Linux 云服务器，建议 4 核 16GB 起步；如果要稳定生成 Remotion 视频，建议更高内存和更大的系统盘。
2. 安装 Docker Engine 和 Docker Compose v2。
3. 准备两个域名：
   - `app.example.com`：主学习系统。
   - `classroom.example.com`：OpenMAIC 互动课堂。
4. 将两个域名解析到服务器公网 IP。

## 配置文件

1. 复制生产环境变量：

```bash
cp .env.prod.example .env.prod
```

2. 修改 `.env.prod`：
   - 把 `app.example.com` 改成主应用域名。
   - 把 `classroom.example.com` 改成课堂域名。
   - 替换 `APP_SECRET_KEY`、`JWT_SECRET_KEY`、MySQL、Neo4j、MinIO 密码。
   - 填入 `DEEPSEEK_API_KEY`，如需资源质量评估再填 `RESOURCE_EVAL_API_KEY`。
   - OpenMAIC 千问 TTS 填 `OPENMAIC_TTS_QWEN_API_KEY`，默认模型由 OpenMAIC 内置为 `qwen3-tts-flash`。
   - 智能辅导图文识别填 `TUTOR_VISION_API_KEY`，默认 `TUTOR_VISION_MODEL=qwen3.7-plus`。
   - 智能辅导图片生成填 `TUTOR_IMAGE_API_KEY`，默认 `TUTOR_IMAGE_MODEL=qwen-image-2.0-pro`。
   - `OPENMAIC_BASE_URL` 保持容器内地址 `http://openmaic:3000`。
   - `OPENMAIC_PUBLIC_BASE_URL` 填浏览器可访问的课堂地址，例如 `http://服务器IP:3000` 或 `https://classroom.example.com`。
   - `OPENMAIC_ALLOWED_FRAME_ANCESTORS` 填主学习系统地址，例如 `http://服务器IP` 或 `https://app.example.com`，用于允许主应用 iframe 嵌入课堂。

3. 修改 `deploy/nginx.conf`：
   - 将两个 `server_name` 改成真实域名。
   - 如果用 HTTPS，可以在服务器上用 Caddy 或 certbot 给 Nginx 加证书。

## 启动

```bash
docker compose -f docker-compose.prod.yml --env-file .env.prod up -d --build
```

查看状态：

```bash
docker compose -f docker-compose.prod.yml --env-file .env.prod ps
docker compose -f docker-compose.prod.yml --env-file .env.prod logs -f backend
```

## 验证

```bash
curl http://app.example.com/api/health
curl http://classroom.example.com
```

浏览器访问：

- `http://app.example.com`
- `http://classroom.example.com`

## 重新部署范围

修复前后端或 OpenMAIC 代码后，优先只重建业务服务：

```bash
docker compose -f docker-compose.prod.yml --env-file .env.prod up -d --build frontend backend openmaic nginx
```

一般不用重新部署或重建这些基础服务：`mysql`、`redis`、`neo4j`、`etcd`、`minio`、`milvus`。也不要删除这些持久化卷：`mysql-data`、`redis-data`、`neo4j-data`、`neo4j-logs`、`etcd-data`、`minio-data`、`milvus-data`、`backend-storage`、`openmaic-data`。

部署前先在服务器查询当前状态：

```bash
docker compose -f docker-compose.prod.yml --env-file .env.prod ps
docker compose -f docker-compose.prod.yml --env-file .env.prod config --services
docker volume ls
```

## 生产注意事项

- 不要把本地 `backend/.env` 上传到服务器直接使用；它可能包含本地密钥。
- 首次启动后端会自动建表，并尝试连接 Milvus、Neo4j、MySQL。
- OpenMAIC 使用独立子域名部署，避免 Next.js 静态资源在路径前缀下失效。
- 如果要上 HTTPS，推荐把 80/443 都交给 Caddy，或用 certbot 为 Nginx 签发证书。
- `docker-compose.prod.yml` 是单机部署方案；多人高并发或生产长期运行时，应拆分数据库、对象存储和模型服务。
