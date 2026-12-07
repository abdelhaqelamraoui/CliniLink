# Shared

Code and contracts shared between services. Keep it small: contracts and common documentation, not a shared domain-model library.

- Event contracts: AppointmentEvent, DoctorAbsenceRecorded, DoctorRated

## Broker conventions

- Topic exchange `clinilink.events` (durable); dead-letter exchange `clinilink.dlx`
- Messages are JSON, camelCase fields, persistent, and always carry a unique `eventId` (consumers are idempotent)
- Each consumer owns one durable queue named after the service, with a `<queue>.dlq` dead-letter queue

## AppointmentEvent (routing key `appointment.event`, published by the Appointment Service)

```json
{
  "eventId": "uuid",
  "eventType": "BOOKED | RESCHEDULED | CANCELLED | AUTO_CANCELLED_LATE | CANCELLED_DOCTOR_ABSENT | CHECKED_IN | COMPLETED",
  "occurredAt": "2026-12-07T10:00:00Z",
  "appointmentId": "uuid",
  "patientId": "uuid",
  "patientEmail": "optional, needed for email notifications",
  "patientName": "optional",
  "doctorId": "uuid",
  "doctorName": "optional",
  "startTime": "2026-12-09T09:30:00Z",
  "previousStartTime": "only for RESCHEDULED",
  "location": "optional"
}
```

When a doctor records an absence, the Appointment Service publishes one `CANCELLED_DOCTOR_ABSENT` event per affected appointment.

## DoctorAbsenceRecorded (routing key `doctor.absence.recorded`, published by the Doctor & Availability Service)

```json
{
  "eventId": "uuid",
  "occurredAt": "2026-12-07T10:00:00Z",
  "doctorId": "uuid",
  "doctorEmail": "optional",
  "doctorName": "optional",
  "start": "2026-12-08T00:00:00Z",
  "end": "2026-12-10T00:00:00Z",
  "reason": "optional"
}
```

## DoctorRated (routing key `doctor.rated`, published by the Feedback Service)

To be defined.
