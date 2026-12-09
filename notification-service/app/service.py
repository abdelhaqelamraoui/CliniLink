"""NotificationService (CD8): turns domain events into notifications, schedules
reminders, sends due notifications and retries failed ones (NFR3)."""

import logging
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app import messages
from app.config import Settings
from app.contacts import Contact, ContactDirectory
from app.events import (
    AppointmentPayload,
    DoctorAbsencePayload,
    EventEnvelope,
    Kind,
    ReportCreatedPayload,
)
from app.models import (
    AggregateVersion,
    Channel,
    Notification,
    NotificationStatus,
    NotificationType,
    ProcessedEvent,
)
from app.senders import Sender

log = logging.getLogger(__name__)

# Every appointment event after the booking ends the reminders already scheduled.
_ENDS_REMINDERS = {k for k in Kind if k.is_appointment} - {Kind.BOOKED}
_SCHEDULES_REMINDERS = {Kind.BOOKED, Kind.RESCHEDULED}


def _now() -> datetime:
    return datetime.now(timezone.utc)


class NotificationService:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession], settings: Settings,
                 senders: dict[Channel, Sender], contacts: ContactDirectory):
        self.sessions = session_factory
        self.settings = settings
        self.senders = senders
        self.contacts = contacts

    # ------------------------------------------------------------------ events
    async def handle(self, kind: Kind, env: EventEnvelope) -> bool:
        """Apply one event. Returns False if it was a duplicate or arrived out of order.

        Raises pydantic.ValidationError for a malformed payload (permanent) and
        ContactUnavailable when user-auth-service cannot answer (transient)."""
        if kind.is_appointment:
            return await self._on_appointment(kind, env, AppointmentPayload.model_validate(env.payload))
        if kind is Kind.DOCTOR_ABSENCE_RECORDED:
            return await self._on_doctor_absence(env, DoctorAbsencePayload.model_validate(env.payload))
        return await self._on_report_created(env, ReportCreatedPayload.model_validate(env.payload))

    async def _on_appointment(self, kind: Kind, env: EventEnvelope, p: AppointmentPayload) -> bool:
        appointment_id = env.aggregate_id
        start = self._local(p.appointment_date, p.start_time)
        notice = None
        if kind in (Kind.BOOKED, Kind.RESCHEDULED, Kind.CANCELLED, Kind.AUTO_CANCELLED_LATE,
                    Kind.CANCELLED_DOCTOR_ABSENT):
            # Look the people up before opening the transaction: these are network calls.
            patient, doctor = await self.contacts.get(p.patient_id), await self.contacts.get(p.doctor_id)
            notice = self._appointment_notice(kind, p, start, patient, doctor)
        else:
            patient = doctor = None

        async with self.sessions() as s, s.begin():
            if not await self._claim(s, env):
                return False
            if kind in _ENDS_REMINDERS:
                await self._cancel_reminders(s, appointment_id)
            if notice:
                type_, subject, body = notice
                self._add(s, p.patient_id, patient, appointment_id, type_, subject, body)
            if kind in _SCHEDULES_REMINDERS:
                for hours in self.settings.reminder_offsets:
                    at = start - timedelta(hours=hours)
                    if at > _now():
                        subject, body = messages.reminder(patient, doctor, start, hours)
                        self._add(s, p.patient_id, patient, appointment_id,
                                  NotificationType.APPOINTMENT_REMINDER, subject, body, at)
        return True

    def _appointment_notice(self, kind: Kind, p: AppointmentPayload, start: datetime,
                            patient: Contact | None, doctor: Contact | None
                            ) -> tuple[NotificationType, str, str]:
        if kind is Kind.BOOKED:
            return NotificationType.BOOKING_CONFIRMATION, *messages.booking_confirmation(patient, doctor, start)
        if kind is Kind.RESCHEDULED:
            previous = (self._local(p.previous_appointment_date, p.previous_start_time)
                        if p.previous_appointment_date and p.previous_start_time else None)
            return NotificationType.CHANGE_ALERT, *messages.rescheduled(patient, doctor, start, previous)
        if kind is Kind.AUTO_CANCELLED_LATE:
            return NotificationType.CHANGE_ALERT, *messages.auto_cancelled_late(patient, doctor, start)
        if kind is Kind.CANCELLED_DOCTOR_ABSENT:
            return NotificationType.ABSENCE_ALERT, *messages.absence_alert_patient(patient, doctor, start)
        return NotificationType.CHANGE_ALERT, *messages.cancelled(patient, doctor, start)

    async def _on_doctor_absence(self, env: EventEnvelope, p: DoctorAbsencePayload) -> bool:
        # Patients are alerted through the appointment.cancelled_doctor_absent event that
        # appointment-service publishes for each affected appointment; here we confirm to the doctor.
        doctor = await self.contacts.get(p.doctor_id)
        subject, body = messages.absence_alert_doctor(doctor, p.from_date, p.to_date)
        async with self.sessions() as s, s.begin():
            if not await self._claim(s, env):
                return False
            self._add(s, p.doctor_id, doctor, None, NotificationType.ABSENCE_ALERT, subject, body)
        return True

    async def _on_report_created(self, env: EventEnvelope, p: ReportCreatedPayload) -> bool:
        patient, doctor = await self.contacts.get(p.patient_id), await self.contacts.get(p.doctor_id)
        subject, body = messages.report_available(patient, doctor)
        async with self.sessions() as s, s.begin():
            if not await self._claim(s, env):
                return False
            self._add(s, p.patient_id, patient, p.appointment_id,
                      NotificationType.REPORT_AVAILABLE, subject, body)
        return True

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
    def _local(self, d, t) -> datetime:
        return datetime.combine(d, t, tzinfo=self.settings.clinic_tz)

    async def _claim(self, s: AsyncSession, env: EventEnvelope) -> bool:
        """Idempotency (event_id) and ordering (aggregate_version) checks, in the caller's transaction."""
        if await s.get(ProcessedEvent, env.event_id):
            log.info("duplicate event %s ignored", env.event_id)
            return False
        s.add(ProcessedEvent(event_id=env.event_id))
        last = await s.get(AggregateVersion, env.aggregate_id)
        if last is not None and last.version >= env.aggregate_version:
            log.info("event %s (version %s) is older than version %s of %s: ignored",
                     env.event_id, env.aggregate_version, last.version, env.aggregate_id)
            return False
        if last is None:
            s.add(AggregateVersion(aggregate_id=env.aggregate_id, version=env.aggregate_version))
        else:
            last.version = env.aggregate_version
        return True

    async def _cancel_reminders(self, s: AsyncSession, appointment_id: uuid.UUID) -> None:
        await s.execute(delete(Notification).where(
            Notification.appointment_id == appointment_id,
            Notification.type == NotificationType.APPOINTMENT_REMINDER,
            or_(Notification.status == NotificationStatus.PENDING,
                Notification.status == NotificationStatus.FAILED),
        ))

    def _add(self, s: AsyncSession, recipient_id: uuid.UUID, contact: Contact | None,
             appointment_id: uuid.UUID | None, type_: NotificationType, subject: str, body: str,
             at: datetime | None = None) -> None:
        """One notification per channel: always in-app, plus email when an address is known."""
        email = contact.email if contact else None
        channels = [Channel.IN_APP] + ([Channel.EMAIL] if email else [])
        for ch in channels:
            s.add(Notification(
                recipient_id=recipient_id, recipient_email=email if ch == Channel.EMAIL else None,
                appointment_id=appointment_id, type=type_, channel=ch, subject=subject,
                content=body, scheduled_at=(at or _now()).astimezone(timezone.utc),
                status=NotificationStatus.PENDING, retry_count=0,
            ))
