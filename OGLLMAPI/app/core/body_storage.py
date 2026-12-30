"""磁盘缓存体存储 — 大请求/响应体自动溢出到磁盘，防止 OOM"""

import os
import io
import time
import asyncio
import logging
import tempfile
from pathlib import Path

logger = logging.getLogger(__name__)

# 配置
MEMORY_THRESHOLD = 1 * 1024 * 1024  # 1MB 以下存内存
DISK_CACHE_DIR = os.environ.get("BODY_CACHE_DIR", "/tmp/ogllm_body_cache")
DISK_CACHE_TTL = 3600  # 磁盘缓存 1 小时过期
DISK_CACHE_MAX_SIZE = 1 * 1024 * 1024 * 1024  # 1GB 总上限


class BodyStorage:
    """请求/响应体存储接口"""

    def __init__(self, data: bytes, on_disk: bool = False, path: str | None = None):
        self._data = data if not on_disk else None
        self._on_disk = on_disk
        self._path = path

    @property
    def is_on_disk(self) -> bool:
        return self._on_disk

    def read(self) -> bytes:
        if self._on_disk and self._path:
            try:
                return Path(self._path).read_bytes()
            except FileNotFoundError:
                return b""
        return self._data or b""

    def read_text(self, encoding: str = "utf-8") -> str:
        return self.read().decode(encoding, errors="replace")

    @property
    def size(self) -> int:
        if self._on_disk and self._path:
            try:
                return os.path.getsize(self._path)
            except OSError:
                return 0
        return len(self._data) if self._data else 0

    def cleanup(self):
        """清理磁盘文件"""
        if self._on_disk and self._path:
            try:
                os.unlink(self._path)
            except OSError:
                pass


def create_body_storage(data: bytes) -> BodyStorage:
    """根据大小决定存内存还是磁盘"""
    if len(data) <= MEMORY_THRESHOLD:
        return BodyStorage(data, on_disk=False)

    # 溢出到磁盘
    os.makedirs(DISK_CACHE_DIR, exist_ok=True)
    fd, path = tempfile.mkstemp(dir=DISK_CACHE_DIR, suffix=".body")
    try:
        os.write(fd, data)
    finally:
        os.close(fd)

    logger.debug(f"Body stored on disk: {path} ({len(data)} bytes)")
    return BodyStorage(b"", on_disk=True, path=path)


async def cleanup_disk_cache():
    """清理过期和超限的磁盘缓存"""
    if not os.path.isdir(DISK_CACHE_DIR):
        return

    now = time.time()
    total_size = 0
    files = []

    for fname in os.listdir(DISK_CACHE_DIR):
        fpath = os.path.join(DISK_CACHE_DIR, fname)
        if not os.path.isfile(fpath):
            continue
        stat = os.stat(fpath)
        files.append((fpath, stat.st_mtime, stat.st_size))
        total_size += stat.st_size

    removed = 0

    # 1. 删除过期文件
    for fpath, mtime, size in files:
        if now - mtime > DISK_CACHE_TTL:
            try:
                os.unlink(fpath)
                total_size -= size
                removed += 1
            except OSError:
                pass

    # 2. 如果总大小仍超限，按时间删除最旧的
    if total_size > DISK_CACHE_MAX_SIZE:
        remaining = [(p, m, s) for p, m, s in files if os.path.exists(p)]
        remaining.sort(key=lambda x: x[1])  # 按时间升序
        for fpath, _, size in remaining:
            if total_size <= DISK_CACHE_MAX_SIZE:
                break
            try:
                os.unlink(fpath)
                total_size -= size
                removed += 1
            except OSError:
                pass

    if removed:
        logger.info(f"Disk cache cleanup: removed {removed} files, remaining {total_size / 1024 / 1024:.1f}MB")
