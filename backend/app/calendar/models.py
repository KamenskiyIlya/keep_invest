from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base
from ..operations.ordering import operation_order_seq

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


class CorporateAction(Base):
    __tablename__ = 'corporate_actions'
    __table_args__ = (
        CheckConstraint(
            "kind IN ('split', 'consolidation')",
            name='ck_corporate_actions_kind',
        ),
        CheckConstraint(
            'before_quantity > 0 AND after_quantity > 0',
            name='ck_corporate_actions_ratio_positive',
        ),
        CheckConstraint('lot_size > 0', name='ck_corporate_actions_lot_size_positive'),
        UniqueConstraint('order_key', name='uq_corporate_actions_order_key'),
        UniqueConstraint(
            'portfolio_id', 'asset_id', 'kind', 'occurred_at',
            name='uq_corporate_actions_event',
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    order_key: Mapped[int] = mapped_column(
        BigInteger, server_default=operation_order_seq.next_value(), nullable=False
    )
    portfolio_id: Mapped[int] = mapped_column(
        ForeignKey('portfolios.id'), index=True
    )
    asset_id: Mapped[int] = mapped_column(ForeignKey('assets.id'), index=True)
    kind: Mapped[Literal['split', 'consolidation']] = mapped_column(String(20))
    before_quantity: Mapped[int] = mapped_column()
    after_quantity: Mapped[int] = mapped_column()
    lot_size: Mapped[int] = mapped_column()
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    comment: Mapped[str | None] = mapped_column(Text)
