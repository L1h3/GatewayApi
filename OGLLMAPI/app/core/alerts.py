"""告警发送模块 - 支持钉钉/飞书/企业微信"""
import logging
import httpx
from sqlalchemy import select

from app.database import async_session
from app.core.alert_events import record_notification_result
from app.models.config import SystemConfig

logger = logging.getLogger(__name__)

# 防止重复告警的简单内存缓存（进程级别）
_alert_sent: dict[str, float] = {}
ALERT_COOLDOWN = 300  # 同一告警 5 分钟内不重复发送


async def _get_alert_config() -> dict:
    try:
        async with async_session() as db:
            result = await db.execute(
                select(SystemConfig).where(
                    SystemConfig.key.in_(
                        ["alert_webhook", "alert_webhook_type", "alert_low_balance", "alert_user_low_balance", "site_name"]
                    )
                )
            )
            return {r.key: r.value for r in result.scalars().all()}
    except Exception:
        return {}


async def _record_notification(
    *,
    title: str,
    channel_type: str,
    status: str,
    dedup_key: str | None = None,
    alert_event_id: str | None = None,
    error_message: str | None = None,
    response_status: int | None = None,
):
    try:
        async with async_session() as db:
            await record_notification_result(
                db,
                alert_event_id=alert_event_id,
                title=title,
                channel_type=channel_type,
                status=status,
                dedup_key=dedup_key,
                error_message=error_message,
                response_status=response_status,
            )
            await db.commit()
    except Exception as e:
        logger.warning("Failed to record alert notification result: %s", e)


async def send_alert(
    title: str,
    content: str,
    dedup_key: str | None = None,
    alert_event_id: str | None = None,
):
    """发送告警通知。dedup_key 相同则 5 分钟内不重复发。"""
    import time

    if dedup_key:
        now = time.time()
        last = _alert_sent.get(dedup_key, 0)
        if now - last < ALERT_COOLDOWN:
            await _record_notification(
                title=title,
                channel_type="system",
                status="deduplicated",
                dedup_key=dedup_key,
                alert_event_id=alert_event_id,
            )
            return
        _alert_sent[dedup_key] = now

    webhook_type = "unknown"
    try:
        config = await _get_alert_config()
        webhook_url = config.get("alert_webhook", "")
        webhook_type = config.get("alert_webhook_type", "dingtalk")
        site_name = config.get("site_name", "OG 大模型集市")

        if not webhook_url:
            logger.debug("Alert webhook not configured, skip")
            await _record_notification(
                title=title,
                channel_type=webhook_type,
                status="not_configured",
                dedup_key=dedup_key,
                alert_event_id=alert_event_id,
            )
            return

        response_status = None
        if webhook_type == "dingtalk":
            response_status = await _send_dingtalk(webhook_url, title, content, site_name)
        elif webhook_type == "feishu":
            response_status = await _send_feishu(webhook_url, title, content, site_name)
        elif webhook_type == "wecom":
            response_status = await _send_wecom(webhook_url, title, content)

        await _record_notification(
            title=title,
            channel_type=webhook_type,
            status="sent",
            dedup_key=dedup_key,
            alert_event_id=alert_event_id,
            response_status=response_status,
        )
        logger.info(f"Alert sent [{webhook_type}]: {title}")
    except Exception as e:
        await _record_notification(
            title=title,
            channel_type=webhook_type,
            status="failed",
            dedup_key=dedup_key,
            alert_event_id=alert_event_id,
            error_message=str(e),
        )
        logger.error(f"Failed to send alert '{title}': {e}")


async def send_channel_down_alert(channel_name: str):
    await send_alert(
        title=f"渠道离线告警：{channel_name}",
        content=f"渠道 **{channel_name}** 已连续失败达上限，已标记为 **离线(down)**。\n\n请检查渠道配置或上游服务状态。",
        dedup_key=f"channel_down:{channel_name}",
    )


async def send_model_all_down_alert(model_name: str, last_error: str | None = None):
    """模型级告警: 某模型所有渠道不可用"""
    error_info = f"\n\n最后错误: {last_error}" if last_error else ""
    await send_alert(
        title=f"模型不可用告警：{model_name}",
        content=(
            f"模型 **{model_name}** 的所有已配置渠道均不可用，用户请求已失败。{error_info}\n\n"
            f"请立即检查该模型的渠道配置和上游服务状态。"
        ),
        dedup_key=f"model_all_down:{model_name}",
    )


async def send_model_degraded_alert(model_name: str, active: int, total: int):
    """模型级告警: 可用渠道数量不足"""
    await send_alert(
        title=f"模型渠道降级告警：{model_name}",
        content=(
            f"模型 **{model_name}** 仅剩 **{active}/{total}** 个渠道可用。\n\n"
            f"请检查离线渠道并尝试恢复。"
        ),
        dedup_key=f"model_degraded:{model_name}",
    )


async def send_low_balance_alert(name: str, balance: float, threshold: float, is_org: bool = True):
    entity = "组织" if is_org else "用户"
    entity_key = "org" if is_org else "user"
    await send_alert(
        title=f"{entity}余额不足告警：{name}",
        content=f"{entity} **{name}** 的余额为 ¥{balance:.2f}，低于告警阈值 ¥{threshold:.2f}。\n\n请及时充值以避免服务中断。",
        dedup_key=f"low_balance:{entity_key}:{name}",
    )


async def _send_dingtalk(url: str, title: str, content: str, site_name: str):
    payload = {
        "msgtype": "markdown",
        "markdown": {
            "title": f"[{site_name}] {title}",
            "text": f"## ⚠️ {title}\n\n{content}\n\n> 来自 {site_name}",
        },
    }
    async with httpx.AsyncClient(timeout=10) as client:
        r = await client.post(url, json=payload)
        r.raise_for_status()
        return r.status_code


async def _send_feishu(url: str, title: str, content: str, site_name: str):
    payload = {
        "msg_type": "interactive",
        "card": {
            "header": {
                "title": {"tag": "plain_text", "content": f"[{site_name}] {title}"},
                "template": "red",
            },
            "elements": [
                {"tag": "div", "text": {"tag": "lark_md", "content": content}},
            ],
        },
    }
    async with httpx.AsyncClient(timeout=10) as client:
        r = await client.post(url, json=payload)
        r.raise_for_status()
        return r.status_code


async def _send_wecom(url: str, title: str, content: str):
    payload = {
        "msgtype": "markdown",
        "markdown": {"content": f"**{title}**\n{content}"},
    }
    async with httpx.AsyncClient(timeout=10) as client:
        r = await client.post(url, json=payload)
        r.raise_for_status()
        return r.status_code
