"""Publish a test event to RabbitMQ in the contract format (shared/events/event-catalog.md),
as appointment-service, doctor-availability-service or medical-records-service would.

    python scripts/publish_event.py booked
    python scripts/publish_event.py cancelled --appointment <id> --version 2
    python scripts/publish_event.py absence
    python scripts/publish_event.py report

The patient and doctor default to the dev accounts (user-auth-service seed-dev), so
notification-service finds their names and email addresses and the emails reach Mailpit.
"""

import argparse
import asyncio
import json
import uuid
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import aio_pika

PATIENT = "00000000-0000-4000-8000-000000000001"
DOCTOR = "00000000-0000-4000-8000-000000000002"
APPOINTMENT_KINDS = ["booked", "rescheduled", "cancelled", "auto_cancelled_late", "cancelled_doctor_absent",
                     "checked_in", "completed", "no_show", "expired"]


def pascal(dotted: str) -> str:
    return "".join(part.capitalize() for part in dotted.replace(".", "_").split("_"))


async def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("kind", choices=[*APPOINTMENT_KINDS, "absence", "report"])
    p.add_argument("--appointment", default=str(uuid.uuid4()))
    p.add_argument("--version", type=int, default=1, help="aggregate_version (raise it for later events)")
    p.add_argument("--patient", default=PATIENT)
    p.add_argument("--doctor", default=DOCTOR)
    p.add_argument("--hours", type=float, default=26, help="appointment start, hours from now")
    p.add_argument("--url", default="amqp://clinilink:clinilink@localhost:5672/clinilink")
    a = p.parse_args()

    start = (datetime.now(timezone.utc) + timedelta(hours=a.hours)).astimezone(ZoneInfo("Europe/Paris"))
    if a.kind == "absence":
        key, aggregate = "doctor.absence_recorded", str(uuid.uuid4())
        payload = {"absence_id": aggregate, "doctor_id": a.doctor, "from_date": start.date().isoformat(),
                   "to_date": (start.date() + timedelta(days=2)).isoformat(), "reason": "Medical conference"}
    elif a.kind == "report":
        key, aggregate = "report.created", str(uuid.uuid4())
        payload = {"report_id": aggregate, "appointment_id": a.appointment, "patient_id": a.patient,
                   "doctor_id": a.doctor}
    else:
        key, aggregate = f"appointment.{a.kind}", a.appointment
        payload = {"patient_id": a.patient, "doctor_id": a.doctor, "facility_id": str(uuid.uuid4()),
                   "resource_id": None, "appointment_date": start.date().isoformat(),
                   "start_time": start.strftime("%H:%M"), "end_time": (start + timedelta(minutes=30)).strftime("%H:%M")}
        if a.kind == "rescheduled":
            before = start - timedelta(days=1)
            payload |= {"previous_appointment_date": before.date().isoformat(),
                        "previous_start_time": before.strftime("%H:%M"),
                        "previous_end_time": (before + timedelta(minutes=30)).strftime("%H:%M")}
        if a.kind == "cancelled_doctor_absent":
            payload["absence_id"] = str(uuid.uuid4())

    event = {"event_id": str(uuid.uuid4()), "event_type": pascal(key), "event_version": 1,
             "aggregate_id": aggregate, "aggregate_version": a.version,
             "occurred_at": datetime.now(timezone.utc).isoformat(), "correlation_id": str(uuid.uuid4()),
             "producer": "publish_event.py", "payload": payload}

    conn = await aio_pika.connect_robust(a.url)
    async with conn:
        ch = await conn.channel()
        ex = await ch.get_exchange("clinilink.events", ensure=False)
        await ex.publish(aio_pika.Message(json.dumps(event).encode(), content_type="application/json",
                                          message_id=event["event_id"], type=event["event_type"],
                                          correlation_id=event["correlation_id"],
                                          delivery_mode=aio_pika.DeliveryMode.PERSISTENT), routing_key=key)
    print(f"published {key}:\n{json.dumps(event, indent=2)}")


if __name__ == "__main__":
    asyncio.run(main())
