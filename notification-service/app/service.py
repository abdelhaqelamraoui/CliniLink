"""NotificationService (CD8): turns domain events into notifications, schedules
reminders, sends due notifications and retries failed ones (NFR3)."""

import logging
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app import messages
from app.config import Settings
from app.events import AppointmentEvent, AppointmentEventType as T, DoctorAbsenceRecorded
from app.models import Channel, Notification, NotificationStatus, NotificationType, ProcessedEvent
from app.senders import Sender

log = logging.getLogger(__name__)

_CANCELLED = {T.CANCELLED, T.AUTO_CANCELLED_LATE, T.CANCELLED_DOCTOR_ABSENT}
_ENDS_REMINDERS = _CANCELLED | {T.RESCHEDULED, T.CHECKED_IN, T.COMPLETED}


def _now() -> datetime:
    return datetime.now(timezone.utc)


class NotificationService:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession], settings: Settings,
                 senders: dict[Channel, Sender]):
        self.sessions = session_factory
        self.settings = settings
        self.senders = senders

    # ------------------------------------------------------------------ events
    async def on_appointment_event(self, ev: AppointmentEvent) -> bool:
        """Returns False if the event was already processed (duplicate delivery)."""
        async with self.sessions() as s, s.begin():
            if not await self._claim(s, ev.event_id):
                return False

            if ev.event_type in _ENDS_REMINDERS:
                await self._cancel_reminders(s, ev.appointment_id)

            if ev.event_type == T.BOOKED:
                self._notify(s, ev, NotificationType.BOOKING_CONFIRMATION, *messages.booking_confirmation(ev))
            elif ev.event_type == T.CANCELLED_DOCTOR_ABSENT:
                self._notify(s, ev, NotificationType.ABSENCE_ALERT, *messages.absence_alert_patient(ev))
            elif ev.event_type in _CANCELLED or ev.event_type == T.RESCHEDULED:
                self._notify(s, ev, NotificationType.CHANGE_ALERT, *messages.change_alert(ev))

            if ev.event_type in (T.BOOKED, T.RESCHEDULED):
                for hours in self.settings.reminder_offsets:
                    at = ev.start_time - timedelta(hours=hours)
                    if at > _now():
                        self.schedule_reminder(s, ev, at, hours)
        return True

    async def on_doctor_absence(self, ev: DoctorAbsenceRecorded) -> bool:
        # Patients are alerted through the AppointmentEvent(CANCELLED_DOCTOR_ABSENT) that the
        # Appointment Service publishes for each affected appointment; here we confirm to the doctor.
        async with self.sessions() as s, s.begin():
            if not await self._claim(s, ev.event_id):
                return False
            subject, body = messages.absence_alert_doctor(ev)
            self._add(s, ev.doctor_id, ev.doctor_email, None, NotificationType.ABSENCE_ALERT, subject, body)
        return True

    def schedule_reminder(self, s: AsyncSession, ev: AppointmentEvent, at: datetime, hours_before: int) -> None:
        subject, body = messages.reminder(ev, hours_before)
        self._add(s, ev.patient_id, ev.patient_email, ev.appointment_id,
                  NotificationType.APPOINTMENT_REMINDER, subject, body, at)

    # ---------------------------------------------------------------- dispatch
    async def dispatch_pending(self) -> int:
        """Send PENDING notifications whose scheduledAt has passed."""
        return await self._process(Notification.status == NotificationStatus.PENDING)

    async def retry_failed(self) -> int:
        """Retry FAILED notifications that still have attempts left and whose backoff has elapsed."""
        return await self._process(
            Notification.status == NotificationStatus.FAILED,
            Notification.retry_count < self.settings.max_retries,
        )

    async def _process(self, *where) -> int:
        async with self.sessions() as s, s.begin():
            rows = (await s.scalars(
                select(Notification)
                .where(*where, Notification.scheduled_at <= _now())
                .order_by(Notification.scheduled_at)
                .limit(self.settings.dispatch_batch_size)
                .with_for_update(skip_locked=True)   # safe with several replicas
            )).all()
            for n in rows:
                await self._deliver(n)
        return len(rows)

    async def _deliver(self, n: Notification) -> None:
        try:
            await self.senders[n.channel].send(n)
        except Exception as e:  # any sender error counts as a failed attempt
            n.retry_count += 1
            n.status = NotificationStatus.FAILED
            n.last_error = str(e)[:1000]
            delay = self.settings.retry_base_delay_seconds * 2 ** (n.retry_count - 1)
            n.scheduled_at = _now() + timedelta(seconds=delay)
            log.warning("notification %s failed (attempt %s): %s", n.id, n.retry_count, e)
        else:
            n.status = NotificationStatus.SENT
            n.sent_at = _now()
            n.last_error = None

    # ----------------------------------------------------------------- helpers
    async def _claim(self, s: AsyncSession, event_id: uuid.UUID) -> bool:
        if await s.get(ProcessedEvent, event_id):
            log.info("duplicate event %s ignored", event_id)
            return False
        s.add(ProcessedEvent(event_id=event_id))
        return True

    async def _cancel_reminders(self, s: AsyncSession, appointment_id: uuid.UUID) -> None:
        await s.execute(delete(Notification).where(
            Notification.appointment_id == appointment_id,
            Notification.type == NotificationType.APPOINTMENT_REMINDER,
            or_(Notification.status == NotificationStatus.PENDING,
                Notification.status == NotificationStatus.FAILED),
        ))

    def _notify(self, s: AsyncSession, ev: AppointmentEvent, type_: NotificationType,
                subject: str, body: str) -> None:
        self._add(s, ev.patient_id, ev.patient_email, ev.appointment_id, type_, subject, body)

    def _add(self, s: AsyncSession, recipient_id: uuid.UUID, email: str | None,
             appointment_id: uuid.UUID | None, type_: NotificationType, subject: str, body: str,
             at: datetime | None = None) -> None:
        """One notification per channel: always in-app, plus email when an address is known."""
        channels = [Channel.IN_APP] + ([Channel.EMAIL] if email else [])
        for ch in channels:
            s.add(Notification(
                recipient_id=recipient_id, recipient_email=email if ch == Channel.EMAIL else None,
                appointment_id=appointment_id, type=type_, channel=ch, subject=subject,
                content=body, scheduled_at=at or _now(), status=NotificationStatus.PENDING, retry_count=0,
            ))
