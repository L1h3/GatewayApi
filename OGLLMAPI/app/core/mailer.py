import asyncio
import smtplib
from email.message import EmailMessage

from app.config import get_settings


def _send_email_sync(to_email: str, subject: str, text_body: str) -> None:
    settings = get_settings()
    host = settings.SMTP_HOST.strip()
    username = settings.SMTP_USERNAME.strip()
    password = settings.SMTP_PASSWORD
    from_email = (settings.SMTP_FROM_EMAIL or username).strip()

    if not host or not username or not password or not from_email:
        raise RuntimeError("邮箱验证码服务未配置")

    msg = EmailMessage()
    msg["From"] = from_email
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(text_body)

    if settings.SMTP_USE_SSL:
        with smtplib.SMTP_SSL(host, settings.SMTP_PORT, timeout=20) as smtp:
            smtp.login(username, password)
            smtp.send_message(msg)
        return

    with smtplib.SMTP(host, settings.SMTP_PORT, timeout=20) as smtp:
        smtp.starttls()
        smtp.login(username, password)
        smtp.send_message(msg)


async def send_email(to_email: str, subject: str, text_body: str) -> None:
    await asyncio.to_thread(_send_email_sync, to_email, subject, text_body)
