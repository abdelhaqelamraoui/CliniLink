from functools import lru_cache
from typing import Annotated

import httpx
from fastapi import Depends

from app.application.interfaces.appointment_service import AppointmentService
from app.application.interfaces.unit_of_work import UnitOfWork
from app.appointments import AppointmentClient, CompletionClient
from app.config import get_settings
from app.presentation.dependencies.unit_of_work import get_unit_of_work


@lru_cache
def _http() -> httpx.Client:
    """One HTTP client for the whole process."""
    return httpx.Client(timeout=get_settings().http_timeout_seconds)


@lru_cache
def _appointment_client() -> AppointmentClient:
    """One cached Keycloak service token for the whole process."""
    return AppointmentClient(get_settings(), _http())


def get_appointment_service(
    uow: Annotated[UnitOfWork, Depends(get_unit_of_work)],
) -> AppointmentService:
    """The client for the appointment-service in use: see ``ms5_internal_token``."""
    settings = get_settings()
    if settings.ms5_internal_token:
        return CompletionClient(settings, uow.completed_visit_repository, _http())
    return _appointment_client()
