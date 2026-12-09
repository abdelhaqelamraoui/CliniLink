from datetime import timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.application.dto.availability_change_request import (
    AvailabilityChangeRequest,
)
from app.application.dto.availability_change_result import (
    AvailabilityChangeResult,
)
from app.application.interfaces.availability_request_repository import (
    AvailabilityRequestRepository,
)
from app.infrastructure.persistence.availability_request_model import (
    AvailabilityRequestModel,
)


def _serialize_periods(
    request: AvailabilityChangeRequest,
) -> list[dict[str, str]]:
    """Serialize periods consistently, normalizing timestamps to UTC."""

    periods = [
        {
            "start_at": period.start_at.astimezone(timezone.utc).isoformat(),
            "end_at": period.end_at.astimezone(timezone.utc).isoformat(),
        }
        for period in request.affected_periods
    ]

    return sorted(
        periods,
        key=lambda period: (period["start_at"], period["end_at"]),
    )


class SqlAlchemyAvailabilityRequestRepository(
    AvailabilityRequestRepository
):
    """SQLAlchemy implementation of affected-period request persistence."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def operation_exists(self, operation_id: UUID) -> bool:
        return (
            self.session.get(
                AvailabilityRequestModel,
                operation_id,
            )
            is not None
        )

    def get_result(
        self,
        operation_id: UUID,
    ) -> AvailabilityChangeResult | None:
        model = self.session.get(
            AvailabilityRequestModel,
            operation_id,
        )

        if model is None or model.result is None:
            return None

        return AvailabilityChangeResult(
            operation_id=model.operation_id,
            success=model.result["success"],
            cancelled_appointment_ids=tuple(
                UUID(value)
                for value in model.result["cancelled_appointment_ids"]
            ),
            failure_reason=model.result["failure_reason"],
        )

    def register(
        self,
        request: AvailabilityChangeRequest,
    ) -> None:
        model = AvailabilityRequestModel(
            operation_id=request.operation_id,
            doctor_id=request.doctor_id,
            affected_periods=_serialize_periods(request),
        )

        self.session.add(model)
        self.session.flush()

    def matches(
        self,
        request: AvailabilityChangeRequest,
    ) -> bool:
        model = self.session.get(
            AvailabilityRequestModel,
            request.operation_id,
        )

        if model is None:
            return False

        return (
            model.doctor_id == request.doctor_id
            and model.affected_periods == _serialize_periods(request)
        )

    def save_result(
        self,
        result: AvailabilityChangeResult,
    ) -> None:
        model = self.session.get(
            AvailabilityRequestModel,
            result.operation_id,
        )

        if model is None:
            raise ValueError(
                "Cannot save a result for an unregistered availability request"
            )

        model.result = {
            "success": result.success,
            "cancelled_appointment_ids": [
                str(appointment_id)
                for appointment_id in result.cancelled_appointment_ids
            ],
            "failure_reason": result.failure_reason,
        }

        self.session.flush()