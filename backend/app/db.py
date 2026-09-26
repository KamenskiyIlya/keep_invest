import os
from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session


class Base(DeclarativeBase):
    pass


engine = create_engine(
    os.environ['DATABASE_URL'], pool_pre_ping=True, echo=True
)


def get_db_session() -> Iterator[Session]:
    with Session(engine) as session:
        yield session
