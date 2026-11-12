from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from sqlalchemy import (
    Date,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base

EventKind = Literal[
    'coupon', 'redemption', 'dividend', 'split', 'consolidation'
]


class CalendarEvent(Base):
    __tablename__ = 'calendar_events'
    __table_args__ = (
        UniqueConstraint('source_key', name='uq_calendar_events_source_key'),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey('assets.id'), index=True)
    source: Mapped[str] = mapped_column(String(20))
    source_key: Mapped[str] = mapped_column(String(256))
    kind: Mapped[EventKind] = mapped_column(String(20))
    payment_date: Mapped[date] = mapped_column(Date)
    record_date: Mapped[date | None] = mapped_column(Date)
    expected_amount_per_instrument: Mapped[Decimal | None] = mapped_column(
        Numeric(20, 2)
    )
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
