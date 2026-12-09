import pytest

from app.domain.repositories.appointment_repository import (
    AppointmentRepository,
)


def test_repository_cannot_be_instantiated_directly():
    with pytest.raises(TypeError):
        AppointmentRepository()