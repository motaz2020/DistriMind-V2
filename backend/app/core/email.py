"""Email delivery abstraction.

Secrets (reset/invitation tokens) are never written to application logs. In the
development ``console`` backend only non-sensitive metadata is logged; the token
is returned through the API only when AUTH_EXPOSE_RESET_TOKEN=true.
"""

from __future__ import annotations

import asyncio
import smtplib
from email.message import EmailMessage
from urllib.parse import quote

from app.core.config import Settings, get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class EmailService:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    async def send(self, *, to: str, subject: str, body: str) -> None:
        if self.settings.email_backend == "console":
            logger.info("email_console_backend", recipient=to, subject=subject)
            return
        await asyncio.to_thread(self._send_smtp, to, subject, body)

    def _send_smtp(self, to: str, subject: str, body: str) -> None:
        settings = self.settings
        if not settings.smtp_host:
            raise RuntimeError("SMTP_HOST is not configured")
        message = EmailMessage()
        message["From"] = settings.smtp_from
        message["To"] = to
        message["Subject"] = subject
        message.set_content(body)
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
            if settings.smtp_use_tls:
                smtp.starttls()
            if settings.smtp_username and settings.smtp_password:
                smtp.login(settings.smtp_username, settings.smtp_password)
            smtp.send_message(message)

    async def send_password_reset(self, *, to: str, token: str) -> None:
        link = f"{self.settings.frontend_url}/reset-password?token={quote(token)}"
        await self.send(
            to=to,
            subject="DistriMind password reset",
            body=(
                "A password reset was requested for your DistriMind account.\n\n"
                f"Reset link (valid for {self.settings.password_reset_expire_minutes} minutes): {link}\n\n"
                "If you did not request this, you can safely ignore this email."
            ),
        )

    async def send_invitation(self, *, to: str, token: str, role: str) -> None:
        link = f"{self.settings.frontend_url}/accept-invitation?token={quote(token)}"
        await self.send(
            to=to,
            subject="You have been invited to DistriMind",
            body=(
                f"You have been invited to DistriMind as a {role}.\n\n"
                f"Accept the invitation (valid for {self.settings.invitation_expire_hours} hours): {link}\n"
            ),
        )
