
import pytest

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.infrastructure.persistence.base import Base
from app.infrastructure.persistence.sqlalchemy_unit_of_work import (
    SqlAlchemyUnitOfWork,
)


@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:")

    Base.metadata.create_all(bind=engine)

    testing_session = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
    )

    session = testing_session()

    yield session

    session.close()
    engine.dispose()


def test_unit_of_work_uses_the_provided_session(db_session):
    unit_of_work = SqlAlchemyUnitOfWork(db_session)

    assert unit_of_work.session is db_session
    assert unit_of_work.appointment_repository.session is db_session


def test_commit_persists_transaction(db_session):
    unit_of_work = SqlAlchemyUnitOfWork(db_session)

    db_session.execute(
        text("CREATE TABLE transaction_test (id INTEGER PRIMARY KEY)")
    )
    db_session.execute(
        text("INSERT INTO transaction_test (id) VALUES (1)")
    )

    unit_of_work.commit()

    result = db_session.execute(
        text("SELECT id FROM transaction_test")
    ).scalar_one()

    assert result == 1


def test_rollback_discards_transaction(db_session):
    unit_of_work = SqlAlchemyUnitOfWork(db_session)

    db_session.execute(
        text("CREATE TABLE transaction_test (id INTEGER PRIMARY KEY)")
    )
    unit_of_work.commit()

    db_session.execute(
        text("INSERT INTO transaction_test (id) VALUES (1)")
    )

    unit_of_work.rollback()

    result = db_session.execute(
        text("SELECT COUNT(*) FROM transaction_test")
    ).scalar_one()

    assert result == 0
