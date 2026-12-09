import uuid
from datetime import date, datetime
from functools import lru_cache
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, status
from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel
from sqlalchemy.orm import Session

from app import ratings
from app.appointments import AppointmentClient
from app.auth import CurrentViewer
from app.config import get_settings
from app.db import get_db
from app.models import RatingModel

router = APIRouter(prefix="/api/v1")
Db = Annotated[Session, Depends(get_db)]


@lru_cache
def appointment_client() -> AppointmentClient:
    return AppointmentClient(get_settings())


Appointments = Annotated[AppointmentClient, Depends(appointment_client)]


class CamelModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class RatingIn(CamelModel):
    appointment_id: uuid.UUID
    stars: int = Field(ge=1, le=5)
    comment: str | None = Field(default=None, max_length=1000)


class RatingOut(CamelModel):
    id: uuid.UUID
    appointment_id: uuid.UUID
    doctor_id: uuid.UUID
    stars: int
    comment: str | None
    visit_date: date
    created_at: datetime

    @classmethod
    def of(cls, r: RatingModel) -> RatingOut:
        return cls(
            id=r.id,
            appointment_id=r.appointment_id,
            doctor_id=r.doctor_id,
            stars=r.score,
            comment=r.comment,
            visit_date=r.visit_date,
            created_at=r.created_at,
        )


class PublicRating(CamelModel):
    """What anyone may see: no patient identity."""

    stars: int
    comment: str | None
    visit_date: date


class DoctorRatings(CamelModel):
    doctor_id: uuid.UUID
    average: float | None
    count: int
    items: list[PublicRating]


@router.post(
    "/ratings",
    status_code=status.HTTP_201_CREATED,
    response_model=RatingOut,
    response_model_by_alias=True,
    tags=["Ratings"],
    summary="Rate a completed visit (its patient, once)",
)
def rate(
    body: RatingIn,
    viewer: CurrentViewer,
    db: Db,
    appointments: Appointments,
    correlation_id: Annotated[str | None, Header(alias="X-Correlation-ID")] = None,
) -> RatingOut:
    r = ratings.rate(
        db, appointments, viewer, body.appointment_id, body.stars, body.comment, correlation_id
    )
    return RatingOut.of(r)


@router.get(
    "/ratings/me",
    response_model=list[RatingOut],
    response_model_by_alias=True,
    tags=["Ratings"],
    summary="The signed-in patient's ratings",
)
def my_ratings(viewer: CurrentViewer, db: Db) -> list[RatingOut]:
    return [RatingOut.of(r) for r in ratings.my_ratings(db, viewer)]


@router.get(
    "/doctors/{doctor_id}/ratings",
    response_model=DoctorRatings,
    response_model_by_alias=True,
    tags=["Ratings"],
    summary="A doctor's ratings (public, anonymous)",
)
def doctor_ratings(
    doctor_id: uuid.UUID,
    db: Db,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> DoctorRatings:
    rows, count, avg = ratings.doctor_ratings(db, doctor_id, limit, offset)
    return DoctorRatings(
        doctor_id=doctor_id,
        average=avg,
        count=count,
        items=[
            PublicRating(stars=r.score, comment=r.comment, visit_date=r.visit_date) for r in rows
        ],
    )
