from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.application.ports.doctor_repository import DoctorRepository
from app.domain.entities.doctor import Doctor
from app.domain.value_objects.doctor_search_criteria import DoctorSearchCriteria
from app.domain.value_objects.money import Money
from app.infrastructure.persistence.models import DoctorModel


class SqlAlchemyDoctorRepository(DoctorRepository):
    """SQLAlchemy implementation of the doctor repository."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def get_by_id(self, doctor_id: UUID) -> Doctor | None:
        model = self.session.get(DoctorModel, doctor_id)
        return self._to_entity(model) if model is not None else None

    def get_by_user_id(self, user_id: UUID) -> Doctor | None:
        statement = select(DoctorModel).where(DoctorModel.user_id == user_id)
        model = self.session.scalar(statement)
        return self._to_entity(model) if model is not None else None

    def search(self, criteria: DoctorSearchCriteria) -> list[Doctor]:
        statement = self._build_search_statement(criteria)
        models = self.session.scalars(statement).all()
        return [self._to_entity(model) for model in models]

    def search_paginated(
        self,
        criteria: DoctorSearchCriteria,
        page: int,
        limit: int,
    ) -> tuple[list[Doctor], int]:
        if page < 1:
            raise ValueError("page must be at least 1")

        if limit < 1:
            raise ValueError("limit must be at least 1")

        statement = self._build_search_statement(criteria)

        count_statement = select(func.count()).select_from(
            statement.order_by(None).subquery()
        )
        total_records = self.session.scalar(count_statement) or 0

        paginated_statement = statement.offset((page - 1) * limit).limit(limit)
        models = self.session.scalars(paginated_statement).all()

        return [self._to_entity(model) for model in models], total_records

    @staticmethod
    def _build_search_statement(criteria: DoctorSearchCriteria):
        if criteria.location is not None and criteria.location.strip():
            raise NotImplementedError(
                "Location-based search requires facility location data."
            )

        statement = select(DoctorModel)

        if criteria.min_price is not None:
            statement = statement.where(
                DoctorModel.consultation_price >= criteria.min_price.amount,
                DoctorModel.currency == criteria.min_price.currency,
            )

        if criteria.max_price is not None:
            statement = statement.where(
                DoctorModel.consultation_price <= criteria.max_price.amount
            )

        if criteria.min_rating is not None:
            statement = statement.where(
                DoctorModel.average_rating >= criteria.min_rating
            )

        if criteria.name.strip():
            statement = statement.where(
                DoctorModel.name.ilike(f"%{criteria.name.strip()}%")
            )

        if criteria.specialty.strip():
            statement = statement.where(
                DoctorModel.specialty.ilike(f"%{criteria.specialty.strip()}%")
            )

        return statement.order_by(
            DoctorModel.average_rating.desc(),
            DoctorModel.name,
            DoctorModel.id,
        )

    def save(self, doctor: Doctor) -> None:
        model = DoctorModel(
            id=doctor.id,
            user_id=doctor.user_id,
            facility_id=doctor.facility_id,
            name=doctor.name,
            specialty=doctor.specialty,
            consultation_price=doctor.consultation_price.amount,
            currency=doctor.consultation_price.currency,
            average_rating=doctor.average_rating,
            rating_count=doctor.rating_count,
        )

        try:
            self.session.merge(model)
            self.session.commit()
        except Exception:
            self.session.rollback()
            raise

    @staticmethod
    def _to_entity(model: DoctorModel) -> Doctor:
        return Doctor(
            id=model.id,
            user_id=model.user_id,
            facility_id=model.facility_id,
            name=model.name,
            specialty=model.specialty,
            consultation_price=Money(
                amount=model.consultation_price,
                currency=model.currency,
            ),
            average_rating=model.average_rating,
            rating_count=model.rating_count,
        )
