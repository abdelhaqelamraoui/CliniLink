
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app.application.interfaces.unit_of_work import UnitOfWork
from app.domain.repositories.appointment_repository import (
    AppointmentRepository,
)
from app.presentation.dependencies.appointment_repository import (
    get_appointment_repository,
)
from app.presentation.dependencies.unit_of_work import get_unit_of_work


def test_database_dependencies_reuse_same_session() -> None:
    app = FastAPI()

    fake_session = object()

    def override_get_db():
        yield fake_session

    app.dependency_overrides[
        __import__(
            "app.infrastructure.persistence.database",
            fromlist=["get_db"],
        ).get_db
    ] = override_get_db

    @app.get("/test-dependencies")
    def test_dependencies(
        unit_of_work: UnitOfWork = Depends(get_unit_of_work),
        repository: AppointmentRepository = Depends(
            get_appointment_repository
        ),
    ):
        return {
            "same_session": (
                unit_of_work.session is repository.session
            )
        }

    with TestClient(app) as client:
        response = client.get("/test-dependencies")

    assert response.status_code == 200
    assert response.json() == {"same_session": True}
