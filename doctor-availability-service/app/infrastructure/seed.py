"""Dev-only demo data (SEED_DEV_DATA=true): the facilities and doctors the frontend
showed as mock data. Idempotent: existing rows are left alone.

The first doctor is the dev account doctor@clinilink.test (same id and name as in
shared/dev/dev-accounts.json), so signing in as that doctor shows this profile.
"""

import logging
import uuid
from datetime import time
from decimal import Decimal

from sqlalchemy.orm import Session, sessionmaker

from app.infrastructure.persistence.models import (
    DoctorModel,
    FacilityModel,
    WorkingDayModel,
)

log = logging.getLogger(__name__)


def _id(n: str) -> uuid.UUID:
    return uuid.UUID(f"00000000-0000-4000-8000-{n}")


PAU, BAYONNE, TARBES, LAB = (_id(f"00400000000{i}") for i in range(1, 5))

FACILITIES = [
    (PAU, "Clinique Pau Centre", "CLINIC", "Pau", "12 rue Serviez, Pau"),
    (
        BAYONNE,
        "Hôpital de Bayonne",
        "HOSPITAL",
        "Bayonne",
        "13 avenue Interne Jacques Loëb, Bayonne",
    ),
    (TARBES, "Centre Médical Tarbes", "CLINIC", "Tarbes", "4 place de Verdun, Tarbes"),
    (LAB, "Laboratoire Pyrénées", "LAB", "Pau", "28 boulevard des Pyrénées, Pau"),
]

# id, first, last, specialty, facility, price, rating, count, languages, bio, active
DOCTORS = [
    (
        _id("000000000002"),
        "Daniel",
        "Lefevre",
        "cardiology",
        PAU,
        "50",
        "4.8",
        126,
        ["fr", "en", "ar"],
        "Cardiologist with 12 years of experience in heart rhythm disorders "
        "and prevention.",
        True,
    ),
    (
        _id("002000000002"),
        "Karim",
        "Benali",
        "general",
        PAU,
        "25",
        "4.6",
        210,
        ["fr", "ar"],
        "General practitioner for adults and families. "
        "Check-ups, vaccinations and chronic care.",
        True,
    ),
    (
        _id("002000000003"),
        "Claire",
        "Martin",
        "dermatology",
        BAYONNE,
        "45",
        "4.7",
        88,
        ["fr", "en"],
        "Dermatologist: skin checks, acne, eczema and mole screening.",
        True,
    ),
    (
        _id("002000000004"),
        "Youssef",
        "El Idrissi",
        "pediatrics",
        PAU,
        "35",
        "4.9",
        154,
        ["fr", "ar", "en"],
        "Pediatrician for newborns to teenagers. Growth follow-up and vaccinations.",
        True,
    ),
    (
        _id("002000000005"),
        "Julien",
        "Moreau",
        "orthopedics",
        BAYONNE,
        "55",
        "4.4",
        61,
        ["fr"],
        "Orthopedic surgeon specialised in knee and shoulder injuries.",
        True,
    ),
    (
        _id("002000000006"),
        "Leila",
        "Mansouri",
        "ophthalmology",
        TARBES,
        "40",
        "4.5",
        73,
        ["fr", "ar"],
        "Ophthalmologist: vision tests, glasses prescriptions and glaucoma follow-up.",
        True,
    ),
    (
        _id("002000000007"),
        "Thomas",
        "Laurent",
        "neurology",
        PAU,
        "60",
        "4.3",
        39,
        ["fr", "en"],
        "Neurologist: headaches, sleep disorders and epilepsy.",
        True,
    ),
    (
        _id("002000000008"),
        "Nadia",
        "Cherkaoui",
        "gynecology",
        BAYONNE,
        "45",
        "4.8",
        97,
        ["fr", "ar", "en"],
        "Gynecologist: pregnancy follow-up and women's health.",
        False,
    ),
]

# weekday, enabled, start, end
WEEK = [
    (1, True, "09:00", "17:00"),
    (2, True, "09:00", "17:00"),
    (3, True, "09:00", "12:00"),
    (4, True, "09:00", "17:00"),
    (5, True, "09:00", "16:00"),
    (6, False, "09:00", "12:00"),
    (7, False, "09:00", "12:00"),
]


def seed_dev_data(session_factory: sessionmaker[Session]) -> None:
    with session_factory() as s:
        created = 0
        for fid, name, type_, city, address in FACILITIES:
            if s.get(FacilityModel, fid) is None:
                s.add(
                    FacilityModel(
                        id=fid, name=name, type=type_, city=city, address=address
                    )
                )
                created += 1
        s.flush()
        for (
            did,
            first,
            last,
            spec,
            fid,
            price,
            rating,
            count,
            langs,
            bio,
            active,
        ) in DOCTORS:
            if s.get(DoctorModel, did) is not None:
                continue
            s.add(
                DoctorModel(
                    id=did,
                    first_name=first,
                    last_name=last,
                    specialty=spec,
                    facility_id=fid,
                    price=Decimal(price),
                    currency="EUR",
                    average_rating=Decimal(rating),
                    rating_count=count,
                    completed_visits=0,
                    languages=langs,
                    bio=bio,
                    slot_minutes=30,
                    active=active,
                    version=1,
                )
            )
            s.flush()
            for weekday, enabled, start, end in WEEK:
                s.add(
                    WorkingDayModel(
                        doctor_id=did,
                        weekday=weekday,
                        enabled=enabled,
                        start_time=time.fromisoformat(start),
                        end_time=time.fromisoformat(end),
                    )
                )
            created += 1
        s.commit()
        log.info("seed-dev: %s rows created", created)
