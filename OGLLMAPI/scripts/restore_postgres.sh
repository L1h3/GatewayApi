#!/usr/bin/env bash
set -euo pipefail

# ============================================================
# PostgreSQL 数据库恢复脚本
# 使用 docker compose exec 调用 pg_restore 进行恢复
# ============================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

# 检查参数
if [ $# -lt 1 ]; then
    echo "用法: $0 <备份文件路径>"
    echo ""
    echo "示例:"
    echo "  $0 ./backups/backup_20260309_030000.dump"
    echo ""
    echo "可用备份:"
    ls -lh "${PROJECT_DIR}/backups/"backup_*.dump 2>/dev/null || echo "  (无备份文件)"
    exit 1
fi

BACKUP_FILE="$1"

# 检查备份文件是否存在
if [ ! -f "$BACKUP_FILE" ]; then
    echo "错误: 备份文件不存在: ${BACKUP_FILE}"
    exit 1
fi

echo "============================================"
echo "  数据库恢复操作"
echo "============================================"
echo "备份文件: ${BACKUP_FILE}"
echo "文件大小: $(du -h "$BACKUP_FILE" | cut -f1)"
echo "文件时间: $(stat -f '%Sm' "$BACKUP_FILE" 2>/dev/null || stat -c '%y' "$BACKUP_FILE" 2>/dev/null)"
echo "目标数据库: ogllmapi"
echo "============================================"
echo ""
echo "警告: 此操作将覆盖当前数据库中的数据！"
read -rp "确认恢复？输入 yes 继续: " CONFIRM

if [ "$CONFIRM" != "yes" ]; then
    echo "已取消恢复操作"
    exit 0
fi

echo ""
echo "[$(date '+%Y-%m-%d %H:%M:%S')] 开始恢复数据库..."

docker compose -f "${PROJECT_DIR}/docker-compose.yml" \
    exec -T postgres \
    pg_restore -U postgres -d ogllmapi --clean --if-exists \
    < "$BACKUP_FILE"

echo "[$(date '+%Y-%m-%d %H:%M:%S')] 数据库恢复完成"
