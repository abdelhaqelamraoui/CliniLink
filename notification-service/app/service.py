"""CD8 NotificationService: turns events into notifications, schedules reminders, sends the
due notifications and retries the failed ones (NFR3)."""

import logging
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app import messages
from app.config import Settings
from app.contacts import Contact, UserAuthContacts
from app.events import AppointmentPayload, DoctorAbsencePayload, EventEnvelope, Kind
from app.models import Channel, Notification, NotificationStatus, NotificationType, ProcessedEvent
from app.senders import Sender

log = logging.getLogger(__name__)


def _now() -> datetime:
    return datetime.now(timezone.utc)


class NotificationService:
    def __init__(self, sessions: async_sessionmaker[AsyncSession], settings: Settings,
                 senders: dict[Channel, Sender], contacts: UserAuthContacts):
        self.sessions = sessions
        self.settings = settings
        self.senders = senders
        self.contacts = contacts

    async def handle(self, kind: Kind, env: EventEnvelope) -> bool:
        """Returns False for a duplicate event. Raises pydantic.ValidationError for a bad
        payload and ContactUnavailable when user-auth-service cannot answer."""
        if kind is Kind.DOCTOR_ABSENCE_RECORDED:
            return await self.on_doctor_absence(env)
        return await self.on_appointment_event(kind, env)

    # ------------------------------------------------------------------ events
    async def on_appointment_event(self, kind: Kind, env: EventEnvelope) -> bool:
        """CD8 onAppointmentEvent(event)."""
        p = AppointmentPayload.model_validate(env.payload)
        appointment_id = env.aggregate_id
        start = self._local(p.appointment_date, p.start_time)
        patient, doctor = await self.contacts.get(p.patient_id), await self.contacts.get(p.doctor_id)

        doctor_body = None  # the doctor is told when a patient's appointment moves or is cancelled
        if kind is Kind.BOOKED:
            type_, body = NotificationType.BOOKING_CONFIRMATION, messages.booking_confirmation(patient, doctor, start)
        elif kind is Kind.RESCHEDULED:
            previous = (self._local(p.previous_appointment_date, p.previous_start_time)
                        if p.previous_appointment_date and p.previous_start_time else None)
            type_, body = NotificationType.CHANGE_ALERT, messages.rescheduled(patient, doctor, start, previous)
            doctor_body = messages.doctor_rescheduled(doctor, patient, start, previous)
        elif kind is Kind.CANCELLED_DOCTOR_ABSENT:
            type_, body = NotificationType.ABSENCE_ALERT, messages.absence_alert_patient(patient, doctor, start)
        else:  # cancelled, auto_cancelled_late
            type_, body = NotificationType.CHANGE_ALERT, messages.cancelled(patient, doctor, start)
            doctor_body = messages.doctor_cancelled(doctor, patient, start)

        async with self.sessions() as s, s.begin():
            if not await self._first_time(s, env):
                return False
            if kind is not Kind.BOOKED:  # the old reminders no longer apply
                await s.execute(delete(Notification).where(
                    Notification.appointment_id == appointment_id,
                    Notification.type == NotificationType.APPOINTMENT_REMINDER,
                    Notification.status != NotificationStatus.SENT,
                ))
            self._add(s, p.patient_id, patient, appointment_id, type_, body)
            if doctor_body:
                self._add(s, p.doctor_id, doctor, appointment_id, type_, doctor_body)
            if kind in (Kind.BOOKED, Kind.RESCHEDULED):
                for hours in self.settings.reminder_offsets:
                    at = start - timedelta(hours=hours)
                    if at > _now():
                        body = messages.reminder(patient, doctor, start, hours)
                        self.schedule_reminder(s, appointment_id, at, p.patient_id, patient, body)
        return True

    async def on_doctor_absence(self, env: EventEnvelope) -> bool:
        """CD8 onDoctorAbsence(event): confirms the absence to the doctor. The patients get an
        ABSENCE_ALERT from appointment.cancelled_doctor_absent, one per cancelled appointment."""
        p = DoctorAbsencePayload.model_validate(env.payload)
        doctor = await self.contacts.get(p.doctor_id)
        body = messages.absence_alert_doctor(doctor, p.from_date, p.to_date)
        async with self.sessions() as s, s.begin():
            if not await self._first_time(s, env):
                return False
            self._add(s, p.doctor_id, doctor, None, NotificationType.ABSENCE_ALERT, body)
        return True

    def schedule_reminder(self, s: AsyncSession, appointment_id: uuid.UUID, at: datetime,
                          patient_id: uuid.UUID, patient: Contact | None, body: str) -> None:
        """CD8 scheduleReminder(apptId, at): a PENDING reminder the dispatcher sends at `at`."""
        self._add(s, patient_id, patient, appointment_id, NotificationType.APPOINTMENT_REMINDER, body, at)

    # ---------------------------------------------------------------- sending
    async def dispatch_pending(self) -> int:
        """Sends the PENDING notifications whose scheduledAt has passed."""
        return await self._send_due(Notification.status == NotificationStatus.PENDING)

    async def retry_failed(self) -> int:
        """CD8 retryFailed(): sends the FAILED notifications again, up to max_retries times."""
        return await self._send_due(Notification.status == NotificationStatus.FAILED,
                                    Notification.retry_count < self.settings.max_retries)

    async def _send_due(self, *where) -> int:
        async with self.sessions() as s, s.begin():
            rows = (await s.scalars(
                select(Notification)
                .where(*where, Notification.scheduled_at <= _now())
                .order_by(Notification.scheduled_at)
                .limit(50)
                .with_for_update(skip_locked=True)  # two replicas never send the same row
            )).all()
            for n in rows:
                try:
                    await self.senders[n.channel].send(n)
                    n.status = NotificationStatus.SENT
                except Exception as e:
                    n.retry_count += 1
                    n.status = NotificationStatus.FAILED
                    # wait 30 s, 60 s, 120 s... before the next try
                    delay = self.settings.retry_base_delay_seconds * 2 ** (n.retry_count - 1)
                    n.scheduled_at = _now() + timedelta(seconds=delay)
                    log.warning("notification %s failed (try %s): %s", n.id, n.retry_count, e)
        return len(rows)

    # ---------------------------------------------------------------- helpers
    def _local(self, d, t) -> datetime:
        return datetime.combine(d, t, tzinfo=self.settings.clinic_tz)

    async def _first_time(self, s: AsyncSession, env: EventEnvelope) -> bool:
        """Idempotent consumer: False if this event_id was already handled."""
        if await s.get(ProcessedEvent, env.event_id):
            log.info("duplicate event %s ignored", env.event_id)
            return False
        s.add(ProcessedEvent(event_id=env.event_id))
        return True

    def _add(self, s: AsyncSession, recipient_id: uuid.UUID, contact: Contact | None,
             appointment_id: uuid.UUID | None, type_: NotificationType, body: str,
             at: datetime | None = None) -> None:
        """One notification per channel: always IN_APP, plus EMAIL when the person has an address."""
        channels = [Channel.IN_APP] + ([Channel.EMAIL] if contact and contact.email else [])
        for channel in channels:
            s.add(Notification(
                recipient_id=recipient_id, type=type_, channel=channel, content=body,
                scheduled_at=(at or _now()).astimezone(timezone.utc),
                status=NotificationStatus.PENDING, retry_count=0, appointment_id=appointment_id,
            ))
