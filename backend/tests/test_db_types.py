from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal

from app.db_types import ExactDecimal, UTCDateTime
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column


class StorageBase(DeclarativeBase):
    pass


class StoredValue(StorageBase):
    __tablename__ = 'stored_values'

    id: Mapped[int] = mapped_column(primary_key=True)
    amount: Mapped[Decimal] = mapped_column(ExactDecimal())
    occurred_at: Mapped[datetime] = mapped_column(UTCDateTime())


def test_decimal_and_time_survive_sqlite_round_trip() -> None:
    engine = create_engine('sqlite:///:memory:')
    StorageBase.metadata.create_all(engine)

    amount = Decimal('168.49000000000000000001')
    local_time = datetime(
        2026,
        11,
        14,
        17,
        30,
        tzinfo=timezone(timedelta(hours=3)),
    )

    with Session(engine) as session:
        session.add(StoredValue(id=1, amount=amount, occurred_at=local_time))
        session.commit()
        session.expunge_all()

        saved = session.get(StoredValue, 1)

        assert saved is not None
        assert saved.amount == amount
        assert saved.occurred_at == datetime(2026, 11, 14, 14, 30, tzinfo=UTC)

    engine.dispose()
