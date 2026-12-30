"""视频存储服务 - 下载并缓存上游视频到对象存储。

由于豆包/Seedance 等视频 URL 有过期时间限制，
需要在生成完成后立即下载保存到平台对象存储。
"""

import hashlib
import logging
import mimetypes
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import now_shanghai
from app.core.object_storage import upload_video_object
from app.models.task import AsyncTask

logger = logging.getLogger(__name__)

# 视频访问路径前缀
VIDEO_PUBLIC_PATH = "/videos"


def build_cache_failure_metadata(result_data: dict | None, error: str) -> dict:
    metadata = dict(result_data or {})
    metadata["cache_last_status"] = "failed"
    metadata["cache_last_attempt_at"] = now_shanghai().isoformat()
    metadata["cache_last_error"] = error[:500]
    return metadata


async def _record_cache_failure(task: AsyncTask, db: AsyncSession, error: str) -> None:
    task.result_data = build_cache_failure_metadata(task.result_data, error)
    await db.flush()


def _guess_video_extension(url: str, content_type: str) -> str:
    """根据响应头和 URL 推断视频扩展名，避免将 webm/mov 错存为 mp4。"""
    content_type = (content_type or "").split(";")[0].strip().lower()
    type_map = {
        "video/mp4": ".mp4",
        "video/webm": ".webm",
        "video/quicktime": ".mov",
        "video/x-matroska": ".mkv",
        "video/ogg": ".ogv",
        "application/octet-stream": "",
    }
    if content_type in type_map and type_map[content_type]:
        return type_map[content_type]

    suffix = Path(urlparse(url).path).suffix.lower()
    if suffix in {".mp4", ".webm", ".mov", ".mkv", ".avi", ".ogv", ".m4v"}:
        return suffix

    guessed = mimetypes.guess_extension(content_type) or ""
    if guessed in {".mp4", ".webm", ".mov", ".mkv", ".avi", ".ogv", ".m4v"}:
        return guessed

    return ".mp4"


def _looks_like_video_bytes(content: bytes, content_type: str) -> bool:
    """做一层轻量校验，避免把 HTML/JSON 错误页保存成视频。"""
    if not content:
        return False

    head = content[:64]
    if content_type.startswith("video/"):
        return True
    if content_type.startswith("application/octet-stream"):
        if b"ftyp" in head:
            return True
        if head.startswith(b"\x1a\x45\xdf\xa3"):  # webm/mkv
            return True
        if head.startswith(b"RIFF") and b"AVI " in content[:16]:
            return True
    if head.lstrip().startswith((b"<", b"{", b"[")):
        return False
    return b"ftyp" in head or head.startswith(b"\x1a\x45\xdf\xa3")


def _generate_video_filename(task_id: str, url: str, content_type: str) -> str:
    """生成视频文件名"""
    url_hash = hashlib.md5(url.encode()).hexdigest()[:8]
    timestamp = now_shanghai().strftime("%Y%m%d_%H%M%S")
    ext = _guess_video_extension(url, content_type)
    return f"{task_id}_{timestamp}_{url_hash}{ext}"


async def download_video(task: AsyncTask, db: AsyncSession) -> str | None:
    """下载视频到对象存储

    Args:
        task: 视频任务对象
        db: 数据库会话

    Returns:
        平台视频 URL，如果下载失败返回 None
    """
    local_url, metadata, _error = await cache_video_url(task.id, task.result_url, task.result_data)
    if metadata is not None:
        task.result_data = metadata
    if local_url:
        task.result_url = local_url
    await db.flush()
    return local_url


async def cache_video_url(
    task_id: str,
    result_url: str | None,
    result_data: dict | None = None,
) -> tuple[str | None, dict | None, str | None]:
    """下载视频并返回需要写回任务表的数据。

    这个函数不持有数据库会话，方便后台任务先释放 DB 连接，再等待上游下载/对象存储。
    """
    if not result_url:
        return None, result_data, "任务没有视频 URL"

    # 检查是否已经是平台 URL (必须以 /videos/ 开头)
    if result_url.startswith("/videos/"):
        logger.debug(f"Task {task_id} video already cached by platform: {result_url}")
        return result_url, result_data, None

    try:
        async with httpx.AsyncClient(timeout=60.0, follow_redirects=True) as client:
            logger.info(f"Downloading video for task {task_id} from {result_url[:60]}...")
            resp = await client.get(result_url)

            if resp.status_code != 200:
                error = f"上游视频下载失败: HTTP {resp.status_code}"
                logger.warning(f"Failed to download video for task {task_id}: HTTP {resp.status_code}")
                return None, build_cache_failure_metadata(result_data, error), error

            content_type = resp.headers.get("content-type", "")
            if not _looks_like_video_bytes(resp.content, content_type):
                error = f"上游返回内容不是视频: content_type={content_type or 'unknown'}"
                body_preview = ""
                if len(resp.content) < 1000:
                    try:
                        body_preview = resp.text[:200]
                    except Exception:
                        body_preview = "<binary>"
                logger.warning(
                    f"Unexpected non-video response for task {task_id}: content_type={content_type}, body={body_preview}"
                )
                return None, build_cache_failure_metadata(result_data, error), error

            # 生成对象名并上传
            filename = _generate_video_filename(task_id, result_url, content_type)
            upload_video_object(filename, resp.content, content_type)

            file_size = len(resp.content)
            logger.info(
                "Video saved for task %s: %s (%s bytes)",
                task_id,
                f"minio://{filename}",
                file_size,
            )

            # 更新任务记录
            original_url = result_url
            local_url = f"{VIDEO_PUBLIC_PATH}/{filename}"
            metadata = {**(result_data or {})}
            metadata.pop("cache_retry_exhausted", None)
            metadata.pop("cache_last_error", None)
            metadata["cache_last_status"] = "success"
            metadata["cache_cached_at"] = now_shanghai().isoformat()
            metadata = {
                **metadata,
                "original_url": original_url,
                "storage_backend": "minio",
                "object_key": filename,
            }

            return local_url, metadata, None

    except httpx.TimeoutException:
        error = "上游视频下载超时"
        logger.warning(f"Timeout downloading video for task {task_id}")
        return None, build_cache_failure_metadata(result_data, error), error
    except Exception as e:
        error = f"视频写入对象存储失败: {e}"
        logger.error(f"Error downloading video for task {task_id}: {e}")
        return None, build_cache_failure_metadata(result_data, error), error
