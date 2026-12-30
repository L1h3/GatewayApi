#!/usr/bin/env bash
set -euo pipefail

# ============================================================
# PostgreSQL 数据库备份脚本
# 使用 docker compose exec 调用 pg_dump 进行备份
# ============================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
BACKUP_DIR="${PROJECT_DIR}/backups"
RETENTION_DAYS=7
TIMESTAMP="$(date +%Y%m%d_%H%M%S)"
BACKUP_FILE="${BACKUP_DIR}/backup_${TIMESTAMP}.dump"

# 创建备份目录
mkdir -p "$BACKUP_DIR"

echo "[$(date '+%Y-%m-%d %H:%M:%S')] 开始数据库备份..."
echo "[$(date '+%Y-%m-%d %H:%M:%S')] 备份文件: ${BACKUP_FILE}"

# 执行 pg_dump 导出
docker compose -f "${PROJECT_DIR}/docker-compose.yml" \
    exec -T postgres \
    pg_dump -U postgres -Fc ogllmapi \
    > "$BACKUP_FILE"

# 检查备份文件
FILESIZE=$(wc -c < "$BACKUP_FILE" | tr -d ' ')
if [ "$FILESIZE" -eq 0 ]; then
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] 错误: 备份文件为空，备份可能失败"
    rm -f "$BACKUP_FILE"
    exit 1
fi

echo "[$(date '+%Y-%m-%d %H:%M:%S')] 备份完成，文件大小: $(du -h "$BACKUP_FILE" | cut -f1)"

# 清理过期备份（保留最近 N 天）
echo "[$(date '+%Y-%m-%d %H:%M:%S')] 清理 ${RETENTION_DAYS} 天前的备份..."
DELETED_COUNT=0
while IFS= read -r old_file; do
    echo "  删除: $(basename "$old_file")"
    rm -f "$old_file"
    DELETED_COUNT=$((DELETED_COUNT + 1))
done < <(find "$BACKUP_DIR" -name "backup_*.dump" -type f -mtime +${RETENTION_DAYS} 2>/dev/null)

echo "[$(date '+%Y-%m-%d %H:%M:%S')] 已删除 ${DELETED_COUNT} 个过期备份"

# 列出当前备份
echo "[$(date '+%Y-%m-%d %H:%M:%S')] 当前备份列表:"
ls -lh "$BACKUP_DIR"/backup_*.dump 2>/dev/null || echo "  (无备份文件)"

echo "[$(date '+%Y-%m-%d %H:%M:%S')] 备份任务完成"

# ============================================================
# Crontab 示例（每天凌晨 3 点执行备份）:
#   0 3 * * * /path/to/scripts/backup_postgres.sh >> /var/log/ogllmapi_backup.log 2>&1
#
# 每 12 小时执行一次:
#   0 */12 * * * /path/to/scripts/backup_postgres.sh >> /var/log/ogllmapi_backup.log 2>&1
# ============================================================
