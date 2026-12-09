from abc import ABC, abstractmethod

from app.application.interfaces.availability_change_operation_repository import (
    AvailabilityChangeOperationRepository,
)
from app.application.interfaces.availability_request_repository import (
    AvailabilityRequestRepository,
)
from app.application.interfaces.idempotency_repository import (
    IdempotencyRepository,
)
from app.application.interfaces.outbox_repository import OutboxRepository
from app.domain.repositories.appointment_repository import (
    AppointmentRepository,
)


class UnitOfWork(ABC):
    appointment_repository: AppointmentRepository
    availability_change_operation_repository: (
        AvailabilityChangeOperationRepository
    )
    availability_request_repository: AvailabilityRequestRepository
    idempotency_repository: IdempotencyRepository
    outbox_repository: OutboxRepository

    @abstractmethod
    def commit(self) -> None:
        raise NotImplementedError

    @abstractmethod
    def rollback(self) -> None:
        raise NotImplementedError