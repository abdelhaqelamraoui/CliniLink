from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import delete, insert, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.errors import UserNotFoundError, VersionConflictError
from src.domain.staff_assignment import StaffAssignment
from src.domain.value_objects import AssignmentTarget, TargetKind
from src.infrastructure.persistence.models import StaffAssignmentModel, StaffAssignmentSetModel


class SqlAlchemyStaffAssignmentRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, staff_user_id: UUID) -> StaffAssignment:
        version = await self._session.scalar(
            select(StaffAssignmentSetModel.version).where(
                StaffAssignmentSetModel.staff_user_id == staff_user_id
            )
        )
        if version is None:
            return StaffAssignment(staff_user_id=staff_user_id)
        targets = await self._load_targets(staff_user_id)
        return StaffAssignment(staff_user_id=staff_user_id, targets=targets, version=version)

    async def save(self, assignment: StaffAssignment) -> None:
        if assignment.version == assignment.persisted_version:
            return
        now = datetime.now(UTC)
        try:
            if assignment.persisted_version == 0:
                await self._session.execute(
                    insert(StaffAssignmentSetModel).values(
                        staff_user_id=assignment.staff_user_id,
                        version=assignment.version,
                        updated_at=now,
                    )
                )
            else:
                result = await self._session.execute(
                    update(StaffAssignmentSetModel)
                    .where(
                        StaffAssignmentSetModel.staff_user_id == assignment.staff_user_id,
                        StaffAssignmentSetModel.version == assignment.persisted_version,
                    )
                    .values(version=assignment.version, updated_at=now)
                    .execution_options(synchronize_session=False)
                )
                if result.rowcount == 0:
                    raise VersionConflictError("the assignments were modified concurrently; retry")
            await self._sync_targets(assignment, now)
            await self._session.flush()
        except IntegrityError as error:
            message = str(error.orig)
            if "fk_staff_assignment_sets_user_id" in message:
                raise UserNotFoundError("the staff user does not exist") from error
            if "staff_assignment_sets_pkey" in message:
                raise VersionConflictError(
                    "the assignments were created concurrently; retry"
                ) from error
            raise
        assignment.mark_persisted()

    async def list_all(self) -> list[StaffAssignment]:
        result = await self._session.execute(
            select(
                StaffAssignmentSetModel.staff_user_id,
                StaffAssignmentSetModel.version,
                StaffAssignmentModel.target_kind,
                StaffAssignmentModel.target_id,
            )
            .join(
                StaffAssignmentModel,
                StaffAssignmentModel.staff_user_id == StaffAssignmentSetModel.staff_user_id,
            )
            .order_by(
                StaffAssignmentSetModel.staff_user_id,
                StaffAssignmentModel.target_kind,
                StaffAssignmentModel.target_id,
            )
        )
        versions: dict[UUID, int] = {}
        targets: dict[UUID, list[AssignmentTarget]] = {}
        for staff_user_id, version, kind, target_id in result.all():
            versions[staff_user_id] = version
            targets.setdefault(staff_user_id, []).append(
                AssignmentTarget(TargetKind(kind), target_id)
            )
        return [
            StaffAssignment(
                staff_user_id=staff_user_id, targets=found, version=versions[staff_user_id]
            )
            for staff_user_id, found in targets.items()
        ]

    # internals

    async def _load_targets(self, staff_user_id: UUID) -> frozenset[AssignmentTarget]:
        result = await self._session.execute(
            select(StaffAssignmentModel.target_kind, StaffAssignmentModel.target_id).where(
                StaffAssignmentModel.staff_user_id == staff_user_id
            )
        )
        return frozenset(
            AssignmentTarget(TargetKind(kind), target_id) for kind, target_id in result.all()
        )

    async def _sync_targets(self, assignment: StaffAssignment, now: datetime) -> None:
        existing = await self._load_targets(assignment.staff_user_id)
        for target in existing - assignment.targets:
            await self._session.execute(
                delete(StaffAssignmentModel).where(
                    StaffAssignmentModel.staff_user_id == assignment.staff_user_id,
                    StaffAssignmentModel.target_kind == target.kind.value,
                    StaffAssignmentModel.target_id == target.target_id,
                )
            )
        added = assignment.targets - existing
        if added:
            await self._session.execute(
                insert(StaffAssignmentModel),
                [
                    {
                        "staff_user_id": assignment.staff_user_id,
                        "target_kind": target.kind.value,
                        "target_id": target.target_id,
                        "assigned_at": now,
                    }
                    for target in sorted(added)
                ],
            )
