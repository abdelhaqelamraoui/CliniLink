import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import Principal, current_principal
from app.db import get_session
from app.errors import ProblemError
from app.metrics import CALL_NEXT
from app.models import QueueType
from app.realtime import publish_snapshots
from app.schemas import CallNextResult, MyQueueEntry, ProblemDetails, QueueSnapshot, StatusUpdate
from app.service import QueueKey, build_snapshot, call_next, change_status, get_queue_for_manager, my_entries, today


def _problems(*codes: tuple[int, str]) -> dict:
    # Served as application/problem+json; main._openapi moves the schema to that media type.
    return {status: {"model": ProblemDetails, "description": desc} for status, desc in codes}


AUTH = ((400, "Invalid parameter (VALIDATION_FAILED)"), (401, "Missing or invalid token (UNAUTHORIZED)"),
        (503, "Authentication not configured (AUTH_NOT_CONFIGURED)"))
MANAGE = ((403, "Not this queue's doctor, nor staff (FORBIDDEN)"), (404, "Unknown queue (QUEUE_NOT_FOUND)"))

router = APIRouter(prefix="/api/v1/queues", tags=["queues"], responses=_problems(*AUTH))

DayParam = Query(default=None, alias="date", description="YYYY-MM-DD, defaults to today")


@router.get("/doctors/{doctor_id}", response_model=QueueSnapshot,
            summary="Current queue of a doctor (FR19)")
async def get_doctor_queue(doctor_id: uuid.UUID, day: date | None = DayParam,
                           viewer: Principal = Depends(current_principal),
                           s: AsyncSession = Depends(get_session)):
    return await build_snapshot(s, QueueKey(QueueType.DOCTOR, doctor_id, day or today()), viewer)


@router.get("/resources/{resource_id}", response_model=QueueSnapshot,
            summary="Current queue of a facility resource (FR20)")
async def get_resource_queue(resource_id: uuid.UUID, day: date | None = DayParam,
                             viewer: Principal = Depends(current_principal),
                             s: AsyncSession = Depends(get_session)):
    return await build_snapshot(s, QueueKey(QueueType.RESOURCE, resource_id, day or today()), viewer)


@router.get("/me", response_model=list[MyQueueEntry],
            summary="The caller's own place in today's and upcoming queues")
async def get_my_entries(viewer: Principal = Depends(current_principal), s: AsyncSession = Depends(get_session)):
    return await my_entries(s, viewer)


@router.post("/{queue_id}/call-next", response_model=CallNextResult,
             summary="Call the next waiting patient (queue's doctor or staff)",
             responses=_problems(*MANAGE, (409, "Nobody is waiting (QUEUE_EMPTY)")))
async def post_call_next(queue_id: uuid.UUID, viewer: Principal = Depends(current_principal),
                         s: AsyncSession = Depends(get_session)):
    q = await get_queue_for_manager(s, queue_id, viewer)
    try:
        entry = await call_next(s, q)
    except ProblemError:
        CALL_NEXT.labels("empty").inc()
        raise
    CALL_NEXT.labels("called").inc()
    entry_id, key = entry.id, QueueKey.of(q)
    await s.commit()
    snap = await build_snapshot(s, key, viewer)
    await publish_snapshots([key])
    called = next(v for v in snap.current if v.entry_id == entry_id)
    return CallNextResult(called=called, queue=snap)


@router.patch("/{queue_id}/entries/{entry_id}", response_model=QueueSnapshot,
              summary="Change an entry's status (queue's doctor or staff)",
              responses=_problems(*MANAGE, (404, "Unknown queue (QUEUE_NOT_FOUND) or entry (ENTRY_NOT_FOUND)"),
                                  (409, "Transition not allowed (INVALID_TRANSITION)")))
async def patch_entry(queue_id: uuid.UUID, entry_id: uuid.UUID, body: StatusUpdate,
                      viewer: Principal = Depends(current_principal), s: AsyncSession = Depends(get_session)):
    q = await get_queue_for_manager(s, queue_id, viewer)
    await change_status(s, q, entry_id, body.status)
    key = QueueKey.of(q)
    await s.commit()
    await publish_snapshots([key])
    return await build_snapshot(s, key, viewer)
