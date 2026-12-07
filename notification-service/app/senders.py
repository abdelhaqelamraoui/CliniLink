"""Sender interface and its two implementations (CD8: Sender, EmailSender, InAppSender)."""

from email.message import EmailMessage
from typing import Protocol

import aiosmtplib

from app.config import Settings
from app.models import Channel, Notification


class SendError(Exception):
    pass


class Sender(Protocol):
    async def send(self, n: Notification) -> None: ...


class EmailSender:
    def __init__(self, settings: Settings):
        self.s = settings

    async def send(self, n: Notification) -> None:
        if not n.recipient_email:
            raise SendError("no recipient email")
        msg = EmailMessage()
        msg["From"] = self.s.mail_from
        msg["To"] = n.recipient_email
        msg["Subject"] = n.subject or "CliniLink"
        msg.set_content(n.content)
        try:
            await aiosmtplib.send(
                msg,
                hostname=self.s.smtp_host,
                port=self.s.smtp_port,
                username=self.s.smtp_user,
                password=self.s.smtp_password,
                start_tls=self.s.smtp_use_tls,
                timeout=15,
            )
        except (aiosmtplib.SMTPException, OSError) as e:
            raise SendError(str(e)) from e


class InAppSender:
    """In-app notifications are delivered by storing them: the apps read them
    through GET /notifications. Marking them SENT makes them visible."""

    async def send(self, n: Notification) -> None:
        return None


def build_senders(settings: Settings) -> dict[Channel, Sender]:
    return {Channel.EMAIL: EmailSender(settings), Channel.IN_APP: InAppSender()}
