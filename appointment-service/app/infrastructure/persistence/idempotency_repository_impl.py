from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.application.interfaces.idempotency_repository import (
    IdempotencyRepository,
)
from app.infrastructure.persistence.idempotency_record_model import (
    IdempotencyRecordModel,
)


class SqlAlchemyIdempotencyRepository(IdempotencyRepository):
    """SQLAlchemy implementation of idempotency persistence."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def get(
        self,
        operation: str,
        idempotency_key: UUID,
    ) -> dict[str, Any] | None:
        statement = select(IdempotencyRecordModel).where(
            IdempotencyRecordModel.operation == operation,
            IdempotencyRecordModel.idempotency_key == str(idempotency_key),
        )
        model = self.session.scalar(statement)

        if model is None:
            return None

        return {
            "request_hash": model.request_hash,
            "response_body": model.response_body,
            "response_status": model.response_status,
        }

    def register(
        self,
        operation: str,
        idempotency_key: UUID,
        request_hash: str,
    ) -> None:
        model = IdempotencyRecordModel(
            operation=operation,
            idempotency_key=str(idempotency_key),
            request_hash=request_hash,
        )
        self.session.add(model)
        self.session.flush()

    def save_response(
        self,
        operation: str,
        idempotency_key: UUID,
        response_body: dict[str, Any],
        response_status: int,
    ) -> None:
        statement = select(IdempotencyRecordModel).where(
            IdempotencyRecordModel.operation == operation,
            IdempotencyRecordModel.idempotency_key == str(idempotency_key),
        )
        model = self.session.scalar(statement)

        if model is None:
            raise ValueError("Idempotency record was not registered")

        model.response_body = response_body
        model.response_status = response_status
        self.session.flush()
