from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from app.application.interfaces.unit_of_work import UnitOfWork
from app.infrastructure.persistence.database import get_db
from app.infrastructure.persistence.sqlalchemy_unit_of_work import SqlAlchemyUnitOfWork


def get_unit_of_work(session: Annotated[Session, Depends(get_db)]) -> UnitOfWork:
    """Provide a Unit of Work using the request's database session."""
    return SqlAlchemyUnitOfWork(session)
