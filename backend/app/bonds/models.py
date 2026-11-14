from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base
from ..db_types import ExactDecimal, UTCDateTime


class Bond(Base):
    __tablename__ = 'bonds'
    __table_args__ = (
        CheckConstraint(
            'CAST(nominal AS NUMERIC) > 0', name='ck_bonds_nominal_positive'
        ),
    )

    asset_id: Mapped[int] = mapped_column(
        ForeignKey('assets.id'), primary_key=True
    )
    nominal: Mapped[Decimal] = mapped_column(ExactDecimal())
    maturity_date: Mapped[date | None] = mapped_column(Date)
    amortization_flag: Mapped[bool] = mapped_column(default=False)
    indexed_nominal_flag: Mapped[bool] = mapped_column(default=False)


class BondTradeDetails(Base):
    __tablename__ = 'bond_trade_details'
    __table_args__ = (
        CheckConstraint(
            'CAST(clean_price_percent AS NUMERIC) > 0',
            name='ck_bond_trades_price_positive',
        ),
        CheckConstraint(
            'CAST(nominal_at_trade AS NUMERIC) > 0',
            name='ck_bond_trades_nominal_positive',
        ),
        CheckConstraint(
            'CAST(accrued_interest AS NUMERIC) >= 0',
            name='ck_bond_trades_aci_nonnegative',
        ),
    )

    trade_id: Mapped[int] = mapped_column(
        ForeignKey('trades.id', ondelete='CASCADE'), primary_key=True
    )
    clean_price_percent: Mapped[Decimal] = mapped_column(ExactDecimal())
    nominal_at_trade: Mapped[Decimal] = mapped_column(ExactDecimal())
    accrued_interest: Mapped[Decimal] = mapped_column(ExactDecimal())


class BondPayment(Base):
    __tablename__ = 'bond_payments'
    __table_args__ = (
        CheckConstraint(
            "kind IN ('coupon', 'redemption')", name='ck_bond_payments_kind'
        ),
        CheckConstraint(
            'CAST(amount AS NUMERIC) > 0',
            name='ck_bond_payments_amount_positive',
        ),
        CheckConstraint(
            "(kind = 'coupon' AND quantity IS NULL AND lot_size IS NULL) OR "
            "(kind = 'redemption' AND quantity > 0 AND lot_size > 0)",
            name='ck_bond_payments_quantity',
        ),
        UniqueConstraint('order_key', name='uq_bond_payments_order_key'),
        UniqueConstraint(
            'portfolio_id', 'calendar_event_id',
            name='uq_bond_payments_portfolio_calendar_event',
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    order_key: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
    )
    portfolio_id: Mapped[int] = mapped_column(
        ForeignKey('portfolios.id'), index=True
    )
    asset_id: Mapped[int] = mapped_column(ForeignKey('assets.id'), index=True)
    calendar_event_id: Mapped[int | None] = mapped_column(
        ForeignKey('calendar_events.id', ondelete='SET NULL'), index=True
    )
    kind: Mapped[str] = mapped_column(String(10))
    amount: Mapped[Decimal] = mapped_column(ExactDecimal())
    quantity: Mapped[int | None] = mapped_column()
    lot_size: Mapped[int | None] = mapped_column()
    occurred_at: Mapped[datetime] = mapped_column(UTCDateTime())
    comment: Mapped[str | None] = mapped_column(Text)
