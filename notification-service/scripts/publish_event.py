"""Publish a test event to RabbitMQ, as the Appointment / Doctor services would.

    python scripts/publish_event.py booked --email patient@example.com
    python scripts/publish_event.py cancelled --appointment <id>
    python scripts/publish_event.py absence
"""

import argparse
import asyncio
import json
import uuid
from datetime import datetime, timedelta, timezone

import aio_pika

TYPES = {
    "booked": "BOOKED", "rescheduled": "RESCHEDULED", "cancelled": "CANCELLED",
    "late": "AUTO_CANCELLED_LATE", "doctor-absent": "CANCELLED_DOCTOR_ABSENT",
}


async def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("kind", choices=[*TYPES, "absence"])
    p.add_argument("--email", default="patient@example.com")
    p.add_argument("--appointment", default=str(uuid.uuid4()))
    p.add_argument("--patient", default=str(uuid.uuid4()))
    p.add_argument("--hours", type=float, default=26, help="appointment start, hours from now")
    p.add_argument("--url", default="amqp://clinilink:clinilink@localhost:5672/clinilink")
    a = p.parse_args()

    now = datetime.now(timezone.utc)
    if a.kind == "absence":
        key = "doctor.absence.recorded"
        body = {"eventId": str(uuid.uuid4()), "occurredAt": now.isoformat(), "doctorId": str(uuid.uuid4()),
                "doctorEmail": "doctor@example.com", "doctorName": "Benali",
                "start": now.isoformat(), "end": (now + timedelta(days=2)).isoformat(), "reason": "sick leave"}
    else:
        key = "appointment.event"
        start = now + timedelta(hours=a.hours)
        body = {"eventId": str(uuid.uuid4()), "eventType": TYPES[a.kind], "occurredAt": now.isoformat(),
                "appointmentId": a.appointment, "patientId": a.patient, "patientEmail": a.email,
                "patientName": "Sara", "doctorId": str(uuid.uuid4()), "doctorName": "Benali",
                "startTime": start.isoformat(), "location": "CliniLink Center, room 3"}
        if a.kind == "rescheduled":
            body["previousStartTime"] = (start - timedelta(days=1)).isoformat()

    conn = await aio_pika.connect_robust(a.url)
    async with conn:
        ch = await conn.channel()
        ex = await ch.declare_exchange("clinilink.events", aio_pika.ExchangeType.TOPIC, durable=True)
        await ex.publish(aio_pika.Message(json.dumps(body).encode(), content_type="application/json",
                                          delivery_mode=aio_pika.DeliveryMode.PERSISTENT), routing_key=key)
    print(f"published {key}:\n{json.dumps(body, indent=2)}")


if __name__ == "__main__":
    asyncio.run(main())
