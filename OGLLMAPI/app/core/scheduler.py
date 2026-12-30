import logging
import os
import time
from datetime import datetime, timedelta, timezone

import httpx
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import case, select, func, and_, or_
from sqlalchemy.orm import selectinload

from app.database import async_session
from app.core.builtin_alert_monitor import record_component_heartbeat_with_session
from app.core.video_poller import poll_video_tasks
from app.models.channel import Channel
from app.providers import get_provider
from app.config import get_settings, now_shanghai
from app.core.user_errors import concise_model_error, is_upstream_rate_limit_error, NON_BREAKER_ERROR_PATTERNS

logger = logging.getLogger(__name__)

scheduler = AsyncIOScheduler()
_scheduler_lock_fd = None
_SCHEDULER_LOCK_PATH = os.environ.get("SCHEDULER_LOCK_PATH", "/tmp/ogllmapi_scheduler.lock")

# 健康检查间隔(秒)
HEALTH_CHECK_INTERVAL = 60
# 恢复探活间隔(秒) - down 状态的渠道用更长间隔探活
RECOVERY_CHECK_INTERVAL = 120
# 错误率检查间隔(秒)
ERROR_RATE_CHECK_INTERVAL = 120


async def check_channel_health(channel_id: str):
    """对单个渠道执行健康检查"""
    async with async_session() as db:
        result = await db.execute(
            select(Channel)
            .where(Channel.id == channel_id)
            .options(selectinload(Channel.models))
        )
        channel = result.scalar_one_or_none()
        if not channel or not channel.is_active:
            return

        if not channel.models:
            logger.debug(f"Channel {channel.name} has no models, skipping health check")
            return

        # 优先选择已知可靠的聊天模型进行健康检查，避免用图像/视频等特殊模型
        _chat_prefixes = ("gpt-4o", "gpt-3.5", "gpt-4", "gpt-5", "claude-", "gemini-2", "gemini-3",
                          "deepseek-", "qwen-", "grok-", "moonshot-", "glm-")
        active_models = [m for m in channel.models if m.is_active]
        test_model = next(
            (m for m in active_models if any(m.model_name.startswith(p) for p in _chat_prefixes)),
            active_models[0] if active_models else channel.models[0],
        )
        provider = get_provider(channel, test_model)

        start = time.time()
        try:
            await provider.chat_completions({
                "model": test_model.model_name,
                "messages": [{"role": "user", "content": "hi"}],
                # 思考模型（glm-5.3/kimi-k3 等）5 个 token 会被思考耗尽，
                # 正文为空，探活永远失败；512 足够简单问候输出正文。
                "max_tokens": 512,
            })
            latency = int((time.time() - start) * 1000)

            old_status = channel.status
            channel.consecutive_failures = 0
            channel.status = "active"
            channel.last_health_check = now_shanghai()

            if old_status != "active":
                logger.info(f"Channel {channel.name} recovered: {old_status} -> active (latency: {latency}ms)")

        except Exception as e:
            latency = int((time.time() - start) * 1000)
            channel.last_health_check = now_shanghai()

            if is_upstream_rate_limit_error(concise_model_error(e)):
                # 限流不代表渠道不可用，不计入熔断
                logger.info(f"Channel {channel.name} health check rate limited, skipped: {e}")
                await db.commit()
                return

            channel.consecutive_failures += 1

            if channel.consecutive_failures >= channel.max_failures:
                old_status = channel.status
                channel.status = "down"
                if old_status != "down":
                    logger.warning(f"Channel {channel.name} marked DOWN: {e} (latency: {latency}ms)")
                    from app.core.alerts import send_channel_down_alert
                    import asyncio
                    asyncio.create_task(send_channel_down_alert(channel.name))
            else:
                channel.status = "degraded"
                logger.info(f"Channel {channel.name} degraded: failures={channel.consecutive_failures} (latency: {latency}ms)")

        await db.commit()


async def health_check_all():
    """对所有活跃渠道执行健康检查"""
    async with async_session() as db:
        result = await db.execute(
            select(Channel).where(Channel.is_active == True)
        )
        channels = result.scalars().all()

    for channel in channels:
        # down 状态的渠道也要探活，以便自动恢复
        try:
            await check_channel_health(channel.id)
        except Exception as e:
            logger.error(f"Health check error for channel {channel.name}: {e}")


async def check_error_rates():
    """检查各渠道错误率，超阈值自动禁用；冷却期后自动恢复"""
    try:
        from app.models.usage import UsageLog as UsageRecord
    except ImportError:
        # UsageRecord not available, skip
        return

    async with async_session() as db:
        result = await db.execute(
            select(Channel).where(Channel.is_active == True)
        )
        channels = result.scalars().all()

        now = now_shanghai()
        window = now - timedelta(minutes=5)
        stats_result = await db.execute(
            select(
                UsageRecord.channel_id,
                func.count(UsageRecord.id),
                func.coalesce(
                    func.sum(case((UsageRecord.status == "error", 1), else_=0)),
                    0,
                ),
            )
            .where(
                UsageRecord.channel_id.isnot(None),
                UsageRecord.created_at >= window,
                # 限流(429)与客户端主动断开不代表渠道故障，
                # 不计入错误率，避免高峰期把健康渠道打挂
                or_(
                    UsageRecord.error_message.is_(None),
                    and_(*[
                        ~UsageRecord.error_message.ilike(pattern)
                        for pattern in NON_BREAKER_ERROR_PATTERNS
                    ]),
                ),
            )
            .group_by(UsageRecord.channel_id)
        )
        usage_stats = {
            channel_id: {"total": int(total or 0), "errors": int(errors or 0)}
            for channel_id, total, errors in stats_result.all()
        }

        for channel in channels:
            # Check if channel is in cooldown and should be auto-recovered
            if channel.auto_disabled_at and channel.status == "down":
                cooldown = channel.cooldown_seconds or 300
                if (now - channel.auto_disabled_at).total_seconds() >= cooldown:
                    channel.status = "active"
                    channel.consecutive_failures = 0
                    channel.auto_disabled_at = None
                    logger.info(f"Channel {channel.name} auto-recovered after {cooldown}s cooldown")
                continue

            # Check error rate over last 5 minutes
            threshold = channel.error_rate_threshold or 0.5

            try:
                stats = usage_stats.get(channel.id) or {"total": 0, "errors": 0}
                total = stats["total"]

                if total < 5:
                    # Not enough data to evaluate
                    continue

                errors = stats["errors"]

                error_rate = errors / total
                if error_rate >= threshold:
                    channel.status = "down"
                    channel.auto_disabled_at = now
                    logger.warning(
                        f"Channel {channel.name} auto-disabled: error rate {error_rate:.1%} "
                        f"({errors}/{total}) >= threshold {threshold:.1%}"
                    )
                    from app.core.alerts import send_channel_down_alert
                    import asyncio
                    asyncio.create_task(send_channel_down_alert(channel.name))
            except Exception as e:
                logger.debug(f"Error rate check failed for {channel.name}: {e}")

        await db.commit()


async def check_model_availability():
    """检查所有已发布模型的渠道可用性，触发模型级告警"""
    from app.models.published_model import PublishedModel
    from app.core.alerts import send_model_all_down_alert, send_model_degraded_alert
    from app.core.router import ChannelRouter

    try:
        async with async_session() as db:
            # 获取所有已发布的模型名
            result = await db.execute(
                select(PublishedModel.model_id)
                .where(PublishedModel.is_published == True)
            )
            model_names = [r[0] for r in result.all()]

            for model_name in model_names:
                status = await ChannelRouter.check_model_availability(db, model_name)
                if status["status"] == "all_down" and status["total_channels"] > 0:
                    import asyncio
                    asyncio.create_task(send_model_all_down_alert(model_name))
                elif status["status"] == "degraded":
                    import asyncio
                    asyncio.create_task(send_model_degraded_alert(
                        model_name, status["active"], status["total_channels"]
                    ))
    except Exception as e:
        logger.error(f"Model availability check error: {e}")


async def evaluate_alert_rules_job():
    """定时评估所有告警规则"""
    try:
        from app.core.alert_evaluator import evaluate_all_rules
        triggered = await evaluate_all_rules()
        if triggered > 0:
            logger.info(f"Alert evaluation completed: {triggered} rules triggered")
    except Exception as e:
        logger.error(f"Alert evaluation error: {e}")


async def alert_monitor_heartbeat_job():
    """Record that the scheduler loop is alive."""
    try:
        await record_component_heartbeat_with_session("scheduler")
    except Exception as e:
        logger.warning("Scheduler heartbeat record failed: %s", e)


async def media_worker_poll_job():
    """Record worker heartbeat before polling media tasks."""
    try:
        await record_component_heartbeat_with_session("worker")
    except Exception as e:
        logger.warning("Media worker heartbeat record failed: %s", e)
    await poll_video_tasks()


# 告警规则评估间隔(秒) - 每5分钟
ALERT_EVAL_INTERVAL = 300
ALERT_HEARTBEAT_INTERVAL = 60


async def subscription_maintenance_job():
    """订阅到期处理 & 额度重置"""
    try:
        from app.core.subscription_service import expire_due_subscriptions
        async with async_session() as db:
            count = await expire_due_subscriptions(db)
            await db.commit()
            if count > 0:
                logger.info(f"Subscription maintenance: {count} expired/renewed")
    except Exception as e:
        logger.error(f"Subscription maintenance error: {e}")


async def disk_cache_cleanup_job():
    """磁盘缓存清理"""
    try:
        from app.core.body_storage import cleanup_disk_cache
        await cleanup_disk_cache()
    except Exception as e:
        logger.error(f"Disk cache cleanup error: {e}")


async def model_auto_recovery_job():
    """Recover channels behind currently unavailable marketplace models."""
    try:
        from app.core.model_recovery import recover_unavailable_market_models

        settings = get_settings()
        if not settings.MODEL_AUTO_RECOVERY_ENABLED:
            return

        async with async_session() as db:
            result = await recover_unavailable_market_models(
                db,
                batch_size=settings.MODEL_AUTO_RECOVERY_BATCH_SIZE,
                concurrency=settings.MODEL_AUTO_RECOVERY_CONCURRENCY,
                exact_media_probe=settings.MODEL_AUTO_RECOVERY_EXACT_MEDIA_PROBE,
            )
            await db.commit()

        if result.get("checked", 0) > 0 or result.get("unavailable", 0) > 0:
            logger.info(
                "Model auto recovery completed: unavailable=%s checked=%s recovered=%s failed=%s skipped=%s",
                result.get("unavailable", 0),
                result.get("checked", 0),
                result.get("recovered", 0),
                result.get("failed", 0),
                result.get("skipped", 0),
            )
    except Exception as e:
        logger.error(f"Model auto recovery error: {e}")


# 订阅检查间隔(秒) - 每 10 分钟
SUBSCRIPTION_CHECK_INTERVAL = 600
# 磁盘清理间隔(秒) - 每 30 分钟
DISK_CLEANUP_INTERVAL = 1800
# 余额同步任务检查间隔（每个渠道仍按自身配置的同步间隔执行）
BALANCE_SYNC_CHECK_INTERVAL = 300

async def balance_sync_job():
    """只同步已明确启用且已适配官方余额 API 的第三方渠道。"""
    try:
        from app.core.channel_balance_sync import sync_due_channel_balances

        result = await sync_due_channel_balances()
        if result["checked"] > 0:
            logger.info(
                "Channel balance sync completed: checked=%s synced=%s failed=%s skipped=%s",
                result["checked"],
                result["synced"],
                result["failed"],
                result["skipped"],
            )
    except Exception as e:
        logger.error("Channel balance sync error: %s", e)


def start_scheduler():
    """启动定时任务

    注意: 已移除自动健康检查(health_check_all)和自动模型可用性检测(check_model_availability)，
    避免定时发送请求消耗上游 token。渠道和模型的可用性检测改为手动触发。
    """
    global _scheduler_lock_fd

    if scheduler.running:
        logger.info("Scheduler already running in pid=%s, skip duplicate start", os.getpid())
        return

    try:
        import fcntl

        _scheduler_lock_fd = open(_SCHEDULER_LOCK_PATH, "w")
        fcntl.flock(_scheduler_lock_fd.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        _scheduler_lock_fd.write(str(os.getpid()))
        _scheduler_lock_fd.flush()
    except OSError:
        logger.info(
            "Scheduler lock already held by another worker, skip start in pid=%s",
            os.getpid(),
        )
        if _scheduler_lock_fd:
            _scheduler_lock_fd.close()
            _scheduler_lock_fd = None
        return

    scheduler.add_job(
        evaluate_alert_rules_job,
        "interval",
        seconds=ALERT_EVAL_INTERVAL,
        id="evaluate_alert_rules",
        replace_existing=True,
        max_instances=1,
    )
    scheduler.add_job(
        alert_monitor_heartbeat_job,
        "interval",
        seconds=ALERT_HEARTBEAT_INTERVAL,
        id="alert_monitor_heartbeat",
        replace_existing=True,
        max_instances=1,
    )
    scheduler.add_job(
        check_error_rates,
        "interval",
        seconds=ERROR_RATE_CHECK_INTERVAL,
        id="check_error_rates",
        replace_existing=True,
        max_instances=1,
    )
    # 订阅到期处理
    scheduler.add_job(
        subscription_maintenance_job,
        "interval",
        seconds=SUBSCRIPTION_CHECK_INTERVAL,
        id="subscription_maintenance",
        replace_existing=True,
        max_instances=1,
    )
    # 磁盘缓存清理
    scheduler.add_job(
        disk_cache_cleanup_job,
        "interval",
        seconds=DISK_CLEANUP_INTERVAL,
        id="disk_cache_cleanup",
        replace_existing=True,
        max_instances=1,
    )
    # 渠道余额同步：只读取明确支持的官方余额接口，不在页面访问时请求上游。
    scheduler.add_job(
        balance_sync_job,
        "interval",
        seconds=BALANCE_SYNC_CHECK_INTERVAL,
        id="channel_balance_sync",
        replace_existing=True,
        max_instances=1,
    )
    # 模型市场不可用模型后台自愈：只探活当前所有绑定渠道均 down 的已发布模型。
    settings = get_settings()
    if settings.MODEL_AUTO_RECOVERY_ENABLED:
        recovery_interval = max(60, settings.MODEL_AUTO_RECOVERY_INTERVAL_SECONDS)
        scheduler.add_job(
            model_auto_recovery_job,
            "interval",
            seconds=recovery_interval,
            id="model_auto_recovery",
            replace_existing=True,
            max_instances=1,
        )
    # 视频任务后台轮询
    scheduler.add_job(
        media_worker_poll_job,
        "interval",
        seconds=15,
        id="video_poller",
        replace_existing=True,
        max_instances=1,
    )
    scheduler.start()
    logger.info(
        f"Scheduler started in pid={os.getpid()}: "
        f"alert eval every {ALERT_EVAL_INTERVAL}s, "
        f"error rate check every {ERROR_RATE_CHECK_INTERVAL}s, "
        f"subscription check every {SUBSCRIPTION_CHECK_INTERVAL}s, "
        f"disk cleanup every {DISK_CLEANUP_INTERVAL}s, "
        f"balance sync check every {BALANCE_SYNC_CHECK_INTERVAL}s, "
        f"model auto recovery {'enabled' if settings.MODEL_AUTO_RECOVERY_ENABLED else 'disabled'}, "
        f"video poller every 15s"
    )


def stop_scheduler():
    """停止定时任务"""
    global _scheduler_lock_fd

    if scheduler.running:
        scheduler.shutdown(wait=False)
        logger.info("Scheduler stopped")

    if _scheduler_lock_fd:
        try:
            import fcntl
            fcntl.flock(_scheduler_lock_fd.fileno(), fcntl.LOCK_UN)
        except OSError:
            pass
        _scheduler_lock_fd.close()
        _scheduler_lock_fd = None
