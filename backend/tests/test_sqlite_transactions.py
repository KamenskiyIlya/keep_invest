import sqlite3
from threading import Event, Thread

from app.db import begin_write, engine
from app.portfolios.models import Portfolio
from sqlalchemy import create_engine
from sqlalchemy.orm import Session


def test_foreign_keys_are_enabled_on_app_connections() -> None:
    with engine.connect() as connection:
        assert connection.exec_driver_sql('PRAGMA foreign_keys').scalar_one() == 1


def test_second_writer_sees_first_writers_committed_change(tmp_path) -> None:
    test_engine = create_engine(
        f'sqlite:///{tmp_path / "transactions.sqlite3"}',
        connect_args={
            'autocommit': sqlite3.LEGACY_TRANSACTION_CONTROL,
            'timeout': 2,
        },
    )
    Portfolio.__table__.create(test_engine)
    with Session(test_engine) as session:
        session.add(Portfolio(id=1, name='Исходное'))
        session.commit()

    started = Event()
    finished = Event()
    observed_names: list[str] = []
    errors: list[Exception] = []

    def second_writer() -> None:
        try:
            with Session(test_engine) as session:
                started.set()
                begin_write(session)
                portfolio = session.get(Portfolio, 1)
                assert portfolio is not None
                observed_names.append(portfolio.name)
                portfolio.name = 'Второй'
                session.commit()
        except Exception as error:
            errors.append(error)
        finally:
            finished.set()

    with Session(test_engine) as session:
        begin_write(session)
        portfolio = session.get(Portfolio, 1)
        assert portfolio is not None
        portfolio.name = 'Первый'

        worker = Thread(target=second_writer)
        worker.start()
        try:
            assert started.wait(1)
            assert not finished.wait(0.1)
        finally:
            session.commit()

    worker.join(timeout=2)
    assert not worker.is_alive()
    assert errors == []
    assert observed_names == ['Первый']

    with Session(test_engine) as session:
        portfolio = session.get(Portfolio, 1)
        assert portfolio is not None
        assert portfolio.name == 'Второй'

    test_engine.dispose()
