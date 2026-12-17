import asyncio
import smtplib
import ssl
from email.message import EmailMessage

from app.config import settings


class EmailDeliveryService:
    """Delivers security messages through explicitly configured SMTP credentials."""

    @staticmethod
    def is_configured() -> bool:
        return bool(
            settings.SMTP_HOST
            and settings.SMTP_FROM_EMAIL
            and (bool(settings.SMTP_USERNAME) == bool(settings.SMTP_PASSWORD))
            and (settings.SMTP_PORT == 465 or settings.SMTP_USE_STARTTLS)
        )

    @classmethod
    async def send_security_email(cls, recipient: str, subject: str, body: str) -> None:
        if not cls.is_configured():
            raise RuntimeError("Email delivery is not configured.")
        await asyncio.to_thread(cls._send_sync, recipient, subject, body)

    @staticmethod
    def _send_sync(recipient: str, subject: str, body: str) -> None:
        message = EmailMessage()
        message["From"] = settings.SMTP_FROM_EMAIL
        message["To"] = recipient
        message["Subject"] = subject
        message.set_content(body)

        try:
            if settings.SMTP_PORT == 465:
                with smtplib.SMTP_SSL(
                    settings.SMTP_HOST,
                    settings.SMTP_PORT,
                    timeout=10,
                    context=ssl.create_default_context(),
                ) as server:
                    EmailDeliveryService._authenticate(server)
                    server.send_message(message)
                return

            with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as server:
                server.ehlo()
                if settings.SMTP_USE_STARTTLS:
                    server.starttls(context=ssl.create_default_context())
                    server.ehlo()
                EmailDeliveryService._authenticate(server)
                server.send_message(message)
        except Exception as exc:
            raise RuntimeError("Email delivery failed.") from exc

    @staticmethod
    def _authenticate(server: smtplib.SMTP) -> None:
        if settings.SMTP_USERNAME and settings.SMTP_PASSWORD:
            server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
