"""CD8: the Sender interface and its two implementations, EmailSender and InAppSender."""

from email.message import EmailMessage
from typing import Protocol

import aiosmtplib

from app.config import Settings
from app.contacts import UserAuthContacts
from app.messages import SUBJECTS
from app.models import Notification


class SendError(Exception):
    pass


class Sender(Protocol):
    async def send(self, n: Notification) -> None: ...


class EmailSender:
    """Sends through the email provider (SMTP). The address is looked up at send time."""

    def __init__(self, settings: Settings, contacts: UserAuthContacts):
        self.s = settings
        self.contacts = contacts

    async def send(self, n: Notification) -> None:
        contact = await self.contacts.get(n.recipient_id)
        if not contact or not contact.email:
            raise SendError("no email address for this recipient")
        msg = EmailMessage()
        msg["From"] = self.s.mail_from
        msg["To"] = contact.email
        msg["Subject"] = SUBJECTS[n.type]
        msg.set_content(n.content)
        await aiosmtplib.send(
            msg,
            hostname=self.s.smtp_host,
            port=self.s.smtp_port,
            username=self.s.smtp_user,
            password=self.s.smtp_password,
            start_tls=self.s.smtp_use_tls,
            timeout=15,
        )


class InAppSender:
    """An in-app notification is delivered by storing it: once SENT, the apps read it
    through GET /notifications."""

    async def send(self, n: Notification) -> None:
        return None
