#!/usr/bin/env bash
set -euo pipefail

# ============================================================
# 生成 .env.production 配置文件
# 自动为敏感字段生成强随机密码
# ============================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
ENV_FILE="${PROJECT_DIR}/.env.production"

if [ -f "$ENV_FILE" ]; then
    echo "警告: ${ENV_FILE} 已存在"
    read -rp "是否覆盖？输入 yes 继续: " CONFIRM
    if [ "$CONFIRM" != "yes" ]; then
        echo "已取消"
        exit 0
    fi
fi

echo "正在生成随机密码..."

# 生成强随机密码
POSTGRES_PASSWORD=$(python3 -c "import secrets; print(secrets.token_urlsafe(32))")
JWT_SECRET_KEY=$(python3 -c "import secrets; print(secrets.token_urlsafe(32))")
ADMIN_PASSWORD=$(python3 -c "import secrets; print(secrets.token_urlsafe(32))")
GRAFANA_ADMIN_PASSWORD=$(python3 -c "import secrets; print(secrets.token_urlsafe(32))")
REDIS_PASSWORD=$(python3 -c "import secrets; print(secrets.token_urlsafe(32))")
MINIO_SECRET_KEY=$(python3 -c "import secrets; print(secrets.token_urlsafe(32))")
PUBLIC_BASE_URL="${PUBLIC_BASE_URL:-https://force.og.tech}"
CORS_ORIGINS="${CORS_ORIGINS:-${PUBLIC_BASE_URL}}"

cat > "$ENV_FILE" <<EOF
# ============================================================
# OGLLMAPI 生产环境配置
# 由 generate_env.sh 自动生成于 $(date '+%Y-%m-%d %H:%M:%S')
# ============================================================

# ---------- 环境标识 ----------
ENVIRONMENT=production

# ---------- 日志配置 ----------
LOG_FORMAT=json
LOG_LEVEL=INFO
LOG_FILE=storage/logs/ogllmapi.log
LOG_FILE_MAX_BYTES=104857600
LOG_FILE_BACKUP_COUNT=10
ERROR_LOG_FILE=storage/logs/ogllmapi-error.log
ERROR_LOG_FILE_MAX_BYTES=104857600
ERROR_LOG_FILE_BACKUP_COUNT=10

# ---------- 数据库配置 ----------
# PostgreSQL 连接字符串（请与 docker-compose.yml 中的配置保持一致）
DATABASE_URL=postgresql+asyncpg://postgres:${POSTGRES_PASSWORD}@postgres:5432/ogllmapi
POSTGRES_PASSWORD=${POSTGRES_PASSWORD}

# ---------- Redis 配置 ----------
# Redis 连接地址
REDIS_URL=redis://:${REDIS_PASSWORD}@redis:6379/0
REDIS_PASSWORD=${REDIS_PASSWORD}

# ---------- JWT 认证配置 ----------
# JWT 签名密钥（务必保密，更换后所有已签发 token 失效）
JWT_SECRET_KEY=${JWT_SECRET_KEY}
# JWT 签名算法
JWT_ALGORITHM=HS256
# Access Token 过期时间（分钟），默认 1440 = 24 小时
ACCESS_TOKEN_EXPIRE_MINUTES=1440

# ---------- 管理员账号 ----------
# 初始管理员用户名
ADMIN_USERNAME=admin
# 初始管理员密码
ADMIN_PASSWORD=${ADMIN_PASSWORD}

# ---------- 服务配置 ----------
# 监听地址
SERVER_HOST=0.0.0.0
# 监听端口
SERVER_PORT=8000
# 公网访问根地址。测试广场上传的参考图会拼成此域名下的公开 URL，供 Seedance 等上游模型拉取。
PUBLIC_BASE_URL=${PUBLIC_BASE_URL}
ENABLE_REALTIME_API=false
VIDEO_STORAGE_DIR=/app/storage/videos
PLAYGROUND_MEDIA_DIR=storage/playground-media
VIDEO_STORAGE_BACKEND=minio
REQUIRE_VIDEO_STORAGE=true
MINIO_ENDPOINT=minio:9000
MINIO_ACCESS_KEY=ogllmapi
MINIO_SECRET_KEY=${MINIO_SECRET_KEY}
MINIO_BUCKET=ogllmapi-videos
MINIO_SECURE=false

# ---------- 速率限制 ----------
# 全局速率限制（每分钟请求数）
GLOBAL_RATE_LIMIT=1000
# 单个 API Key 默认速率限制（每分钟请求数）
DEFAULT_KEY_RATE_LIMIT=60

# ---------- 可信代理 ----------
# 可信代理 IP（逗号分隔），仅这些 IP 的 X-Forwarded-For 头被信任
TRUSTED_PROXIES=127.0.0.1,172.17.0.1

# ---------- CORS 配置 ----------
# 允许的跨域来源（逗号分隔，* 表示允许全部）
# 生产环境建议设置为具体域名，例如: https://example.com,https://app.example.com
CORS_ORIGINS=${CORS_ORIGINS}

# ---------- 价格倍率 ----------
# 定价倍率，用于调整最终价格
PRICING_MULTIPLIER=1.3

# ---------- Grafana 配置 ----------
# Grafana 管理员密码（如使用监控面板）
GRAFANA_ADMIN_PASSWORD=${GRAFANA_ADMIN_PASSWORD}
EOF

echo "已生成配置文件: ${ENV_FILE}"
echo ""
echo "请注意:"
echo "  1. 此文件包含敏感密码，切勿提交到版本控制"
echo "  2. 请根据实际环境修改 DATABASE_URL、REDIS_URL 等地址"
echo "  3. 请确认 PUBLIC_BASE_URL 和 CORS_ORIGINS 为你的线上域名"
echo "  4. 部署时使用: docker compose --env-file .env.production up -d"
