#!/usr/bin/env bash
# 智径课堂 — 本地一键部署
# 本地构建镜像 → 打包 → 上传到服务器 → 服务器 load 并重启。服务器无需源码。
#
# 用法：
#   SERVER=root@1.2.3.4 ./scripts/deploy.sh
#   CONFIG_ONLY=1 SERVER=root@1.2.3.4 ./scripts/deploy.sh   # 只更新 compose/nginx/.env.prod
#
# 可选环境变量：
#   ENV_FILE=.env.prod        本地配置文件（默认 .env.prod）
#   IMAGE_TAG=...             镜像标签（默认 git短SHA-时间）
#   SSH_PORT=22               非默认 SSH 端口
#   WITH_INFRA=1              连同 mysql/neo4j（及 milvus profile）基础镜像一起打包，适合服务器拉不动公网镜像
#   COMPOSE_PROFILES=milvus   启用自建 Milvus（需 ≥4G 内存）
#   CONFIG_ONLY=1             跳过构建与镜像上传，只下发配置并重启
#   HEALTH_URL=...            部署后健康检查地址（默认 http://<服务器IP>/api/health）
#   SKIP_HEALTHCHECK=1        跳过部署后健康检查

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

SERVER="${SERVER:-${DEPLOY_SERVER:-}}"
REMOTE_DIR="${REMOTE_DIR:-/data/zhijing-classroom}"
ENV_FILE="${ENV_FILE:-.env.prod}"
CONFIG_ONLY="${CONFIG_ONLY:-0}"

if [[ -z "$SERVER" ]]; then
  echo "错误：请设置 SERVER，例如：SERVER=root@1.2.3.4 ./scripts/deploy.sh" >&2
  exit 1
fi
if [[ ! -f "$ENV_FILE" ]]; then
  echo "错误：找不到 $ENV_FILE。请先 cp .env.prod.example .env.prod 并填好配置。" >&2
  exit 1
fi
if ! command -v docker >/dev/null 2>&1; then
  echo "错误：本地未安装 Docker。" >&2
  exit 1
fi
if ! docker compose version >/dev/null 2>&1; then
  echo "错误：本地 Docker Compose v2 不可用。" >&2
  exit 1
fi

SSH_CMD=(ssh)
SCP_CMD=(scp)
if [[ -n "${SSH_PORT:-}" ]]; then
  SSH_CMD+=(-p "$SSH_PORT")
  SCP_CMD+=(-P "$SSH_PORT")
fi

GIT_SHA="$(git rev-parse --short HEAD 2>/dev/null || echo local)"

if [[ "$CONFIG_ONLY" == "1" ]]; then
  if [[ -z "${IMAGE_TAG:-}" ]]; then
    IMAGE_TAG="$("${SSH_CMD[@]}" "$SERVER" "grep '^IMAGE_TAG=' '$REMOTE_DIR/.env.prod' 2>/dev/null | cut -d= -f2" || true)"
  fi
  if [[ -z "$IMAGE_TAG" ]]; then
    echo "错误：CONFIG_ONLY=1 需要服务器已有部署，或显式指定 IMAGE_TAG。" >&2
    exit 1
  fi
else
  IMAGE_TAG="${IMAGE_TAG:-${GIT_SHA}-$(date +%Y%m%d%H%M)}"
fi

if [[ "$CONFIG_ONLY" != "1" ]]; then
  echo "==> 构建应用镜像（tag: $IMAGE_TAG）"
  IMAGE_TAG="$IMAGE_TAG" docker compose --env-file "$ENV_FILE" \
    -f docker-compose.prod.yml -f docker-compose.build.yml build

  SAVE_IMAGES=(
    "zhijing-classroom-frontend:${IMAGE_TAG}"
    "zhijing-classroom-backend:${IMAGE_TAG}"
    "nginx:1.27-alpine"
  )
  docker image inspect nginx:1.27-alpine >/dev/null 2>&1 || docker pull nginx:1.27-alpine

  if [[ "${WITH_INFRA:-0}" == "1" ]]; then
    echo "==> 准备基础设施镜像"
    INFRA_IMAGES=(mysql:8.0 neo4j:5-community)
    case ",${COMPOSE_PROFILES:-}," in
      *,milvus,*)
        INFRA_IMAGES+=(
          quay.io/coreos/etcd:v3.5.5
          milvusdb/minio:RELEASE.2025-04-08T15-41-24Z
          milvusdb/milvus:v2.4.0
        )
        ;;
    esac
    for img in "${INFRA_IMAGES[@]}"; do
      docker image inspect "$img" >/dev/null 2>&1 || docker pull "$img"
    done
    SAVE_IMAGES+=("${INFRA_IMAGES[@]}")
  fi
else
  echo "==> CONFIG_ONLY=1：跳过构建与镜像上传（沿用 tag: $IMAGE_TAG）"
fi

STAGE="$ROOT/dist/deploy"
rm -rf "$STAGE"
mkdir -p "$STAGE/deploy"
cp docker-compose.prod.yml "$STAGE/docker-compose.prod.yml"
cp deploy/nginx.conf "$STAGE/deploy/nginx.conf"
{
  grep -v '^IMAGE_TAG=' "$ENV_FILE" || true
  printf '\nIMAGE_TAG=%s\n' "$IMAGE_TAG"
} > "$STAGE/.env.prod"

if [[ "$CONFIG_ONLY" != "1" ]]; then
  echo "==> 打包镜像（$(printf '%s ' "${SAVE_IMAGES[@]}")）"
  docker save "${SAVE_IMAGES[@]}" | gzip -1 > "$STAGE/zhijing-images.tar.gz"
fi

echo "==> 上传到 $SERVER:$REMOTE_DIR"
"${SSH_CMD[@]}" "$SERVER" "mkdir -p '$REMOTE_DIR'"
"${SCP_CMD[@]}" -r "$STAGE"/. "$SERVER:$REMOTE_DIR/"

PROFILE_ARGS=()
if [[ -n "${COMPOSE_PROFILES:-}" ]]; then
  PROFILE_ARGS=(--profile "$COMPOSE_PROFILES")
fi

echo "==> 服务器加载镜像并重启服务"
if [[ "$CONFIG_ONLY" != "1" ]]; then
  "${SSH_CMD[@]}" "$SERVER" "set -e
    cd '$REMOTE_DIR'
    docker load -i zhijing-images.tar.gz
    rm -f zhijing-images.tar.gz"
fi
"${SSH_CMD[@]}" "$SERVER" "set -e
  cd '$REMOTE_DIR'
  chmod 600 .env.prod
  docker compose --env-file .env.prod -f docker-compose.prod.yml ${PROFILE_ARGS[*]:-} up -d --remove-orphans
  docker image prune -f >/dev/null 2>&1 || true
  docker compose --env-file .env.prod -f docker-compose.prod.yml ${PROFILE_ARGS[*]:-} ps"

if [[ "${SKIP_HEALTHCHECK:-0}" != "1" ]]; then
  HOST="${SERVER#*@}"
  HOST="${HOST%%:*}"
  URL="${HEALTH_URL:-http://${HOST}/api/health}"
  echo "==> 健康检查 $URL"
  for _ in $(seq 1 30); do
    if curl -fsSL "$URL" >/dev/null 2>&1; then
      echo "部署完成，健康检查通过。"
      exit 0
    fi
    sleep 2
  done
  echo "警告：健康检查未通过，请到服务器执行 docker compose logs -f backend 排查。" >&2
  exit 1
fi

echo "部署完成。"
