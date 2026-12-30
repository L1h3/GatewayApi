import io
import os
from functools import lru_cache
from urllib.parse import urlsplit

from minio import Minio
from minio.error import S3Error

from app.config import get_settings


def minio_enabled() -> bool:
    settings = get_settings()
    return settings.VIDEO_STORAGE_BACKEND.lower() == "minio" and bool(settings.MINIO_ENDPOINT)


def _running_in_container() -> bool:
    return os.path.exists("/.dockerenv") or bool(os.environ.get("KUBERNETES_SERVICE_HOST"))


def _endpoint_host(endpoint: str) -> str:
    if not endpoint:
        return ""
    endpoint = endpoint.strip()
    parsed = urlsplit(endpoint if "://" in endpoint else f"//{endpoint}")
    return (parsed.hostname or endpoint.split(":", 1)[0]).strip("[]").lower()


def _is_loopback_endpoint(endpoint: str) -> bool:
    return _endpoint_host(endpoint) in {"localhost", "127.0.0.1", "0.0.0.0", "::1"}


def video_storage_config_issues() -> list[str]:
    """Return actionable configuration problems for generated-video persistence."""
    settings = get_settings()
    backend = (settings.VIDEO_STORAGE_BACKEND or "").lower()
    endpoint = settings.MINIO_ENDPOINT or ""
    strict = bool(settings.REQUIRE_VIDEO_STORAGE)
    issues: list[str] = []

    if strict and backend != "minio":
        issues.append("VIDEO_STORAGE_BACKEND must be 'minio' when REQUIRE_VIDEO_STORAGE=true")

    if backend != "minio":
        if _running_in_container() and _is_loopback_endpoint(endpoint):
            issues.append(
                "API container is using a loopback MINIO_ENDPOINT; recreate the container and use the Docker service name, e.g. minio:9000"
            )
        return issues

    if not endpoint:
        if strict:
            issues.append("MINIO_ENDPOINT is empty")
    elif _running_in_container() and _is_loopback_endpoint(endpoint):
        issues.append(
            "MINIO_ENDPOINT points to the API container itself; use the Docker service name, e.g. minio:9000"
        )

    if "://" in endpoint:
        issues.append("MINIO_ENDPOINT should be host:port without http:// or https://")
    if strict and not settings.MINIO_ACCESS_KEY:
        issues.append("MINIO_ACCESS_KEY is empty")
    if strict and not settings.MINIO_SECRET_KEY:
        issues.append("MINIO_SECRET_KEY is empty")
    if strict and not settings.MINIO_BUCKET:
        issues.append("MINIO_BUCKET is empty")

    return issues


@lru_cache
def get_minio_client() -> Minio:
    settings = get_settings()
    return Minio(
        settings.MINIO_ENDPOINT,
        access_key=settings.MINIO_ACCESS_KEY,
        secret_key=settings.MINIO_SECRET_KEY,
        secure=settings.MINIO_SECURE,
    )


def ensure_video_bucket() -> None:
    issues = video_storage_config_issues()
    if issues:
        raise RuntimeError("; ".join(issues))
    if not minio_enabled():
        return
    settings = get_settings()
    client = get_minio_client()
    if not client.bucket_exists(settings.MINIO_BUCKET):
        client.make_bucket(settings.MINIO_BUCKET)


def check_video_storage() -> dict:
    settings = get_settings()
    issues = video_storage_config_issues()
    if issues:
        return {
            "status": "misconfigured",
            "backend": settings.VIDEO_STORAGE_BACKEND,
            "detail": "; ".join(issues),
        }
    if not minio_enabled():
        return {"status": "disabled", "backend": settings.VIDEO_STORAGE_BACKEND}

    try:
        ensure_video_bucket()
    except Exception as exc:
        return {
            "status": "unavailable",
            "backend": settings.VIDEO_STORAGE_BACKEND,
            "bucket": settings.MINIO_BUCKET,
            "detail": str(exc)[:500],
        }
    return {
        "status": "ok",
        "backend": settings.VIDEO_STORAGE_BACKEND,
        "bucket": settings.MINIO_BUCKET,
    }


def upload_video_object(object_name: str, content: bytes, content_type: str) -> None:
    settings = get_settings()
    ensure_video_bucket()
    if not minio_enabled():
        raise RuntimeError("Video object storage is disabled; generated video persistence requires MinIO")
    client = get_minio_client()
    client.put_object(
        settings.MINIO_BUCKET,
        object_name,
        io.BytesIO(content),
        length=len(content),
        content_type=content_type or "video/mp4",
    )


def get_video_object(object_name: str) -> tuple[bytes, str]:
    settings = get_settings()
    if not minio_enabled():
        raise RuntimeError("Video object storage is disabled")
    client = get_minio_client()
    response = client.get_object(settings.MINIO_BUCKET, object_name)
    try:
        data = response.read()
        content_type = response.headers.get("Content-Type", "video/mp4")
        return data, content_type
    finally:
        response.close()
        response.release_conn()


def object_exists(object_name: str) -> bool:
    settings = get_settings()
    client = get_minio_client()
    try:
        client.stat_object(settings.MINIO_BUCKET, object_name)
        return True
    except S3Error as exc:
        if exc.code in {"NoSuchKey", "NoSuchObject"}:
            return False
        raise
