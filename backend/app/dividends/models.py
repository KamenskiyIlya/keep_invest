from datetime import datetime
from decimal import Decimal
from typing import Literal

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Numeric,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base
from ..operations.ordering import operation_order_seq


class DividendPayment(Base):
    __tablename__ = 'dividend_payments'
    __table_args__ = (
        CheckConstraint(
            'amount > 0', name='ck_dividend_payments_amount_positive'
        ),
        CheckConstraint(
            'tax_withheld >= 0', name='ck_dividend_payments_tax_withheld_nonnegative'
        ),
        UniqueConstraint('order_key', name='uq_dividend_payments_order_key'),
        UniqueConstraint(
            'portfolio_id',
            'calendar_event_id',
            name='uq_dividend_payments_portfolio_calendar_event',
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    order_key: Mapped[int] = mapped_column(
        BigInteger,
        server_default=operation_order_seq.next_value(),
        nullable=False,
    )
    portfolio_id: Mapped[int] = mapped_column(
        ForeignKey('portfolios.id'), index=True
    )
    asset_id: Mapped[int] = mapped_column(ForeignKey('assets.id'), index=True)
    calendar_event_id: Mapped[int | None] = mapped_column(
        ForeignKey('calendar_events.id', ondelete='SET NULL'), index=True
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    tax_withheld: Mapped[Decimal] = mapped_column(
        Numeric(20, 2), server_default='0'
    )
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    comment: Mapped[str | None] = mapped_column(Text)

    @property
    def kind(self) -> Literal['dividend']:
        return 'dividend'

    @property
    def gross_amount(self) -> Decimal:
        return self.amount + self.tax_withheld
