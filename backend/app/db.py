import os
import sqlite3
from collections.abc import Iterator
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.engine import URL
from sqlalchemy.orm import DeclarativeBase, Session


class Base(DeclarativeBase):
    pass


def get_database_file() -> Path:
    xdg_data_home = os.environ.get('XDG_DATA_HOME')

    if xdg_data_home and Path(xdg_data_home).is_absolute():
        data_dir = Path(xdg_data_home)
    else:
        data_dir = Path.home() / '.local' / 'share'

    app_dir = data_dir / 'keep-invest'
    app_dir.mkdir(parents=True, exist_ok=True, mode=0o700)

    database_file = app_dir / 'keep-invest.sqlite3'
    database_file.touch(exist_ok=True, mode=0o600)
    return database_file


engine = create_engine(
    URL.create('sqlite+pysqlite', database=str(get_database_file())),
    connect_args={
        'autocommit': sqlite3.LEGACY_TRANSACTION_CONTROL,
        'timeout': 5,
    },
)


@event.listens_for(engine, 'connect')
def enable_foreign_keys(connection: sqlite3.Connection, _record: object) -> None:
    connection.execute('PRAGMA foreign_keys=ON')


def begin_write(session: Session) -> None:
    session.connection().exec_driver_sql('BEGIN IMMEDIATE')


def get_db_session() -> Iterator[Session]:
    with Session(engine) as session:
        yield session
