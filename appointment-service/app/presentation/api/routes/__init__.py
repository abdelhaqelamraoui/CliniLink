from fastapi import APIRouter

from app.presentation.api.routes.appointments import (
    router as appointments_router,
)
from app.presentation.api.routes.patients import (
    router as patients_router,
)


router = APIRouter()

router.include_router(appointments_router)
router.include_router(patients_router)


__all__ = ["router"]