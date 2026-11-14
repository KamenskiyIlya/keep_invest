from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..db import Base
from ..db_types import ExactDecimal, UTCDateTime


class Trade(Base):
    __tablename__ = 'trades'
    __table_args__ = (
        CheckConstraint("kind IN ('buy', 'sell')", name='ck_trades_kind'),
        CheckConstraint(
            'CAST(price_per_instrument AS NUMERIC) > 0',
            name='ck_trades_price_per_instrument_positive',
        ),
        CheckConstraint(
            'gross_amount IS NULL OR CAST(gross_amount AS NUMERIC) > 0',
            name='ck_trades_gross_amount_positive',
        ),
        CheckConstraint('lot_size > 0', name='ck_trades_lot_size_positive'),
        CheckConstraint(
            'CAST(commission AS NUMERIC) >= 0',
            name='ck_trades_commission_positive',
        ),
        CheckConstraint(
            'lot_quantity > 0',
            name='ck_trades_lot_quantity_positive',
        ),
        UniqueConstraint(
            'order_key',
            name='uq_trades_order_key',
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    order_key: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
    )
    portfolio_id: Mapped[int] = mapped_column(
        ForeignKey('portfolios.id'),
        index=True,
    )
    asset_id: Mapped[int] = mapped_column(
        ForeignKey('assets.id'),
        index=True,
    )
    kind: Mapped[str] = mapped_column(String(4))
    lot_quantity: Mapped[int] = mapped_column()
    lot_size: Mapped[int] = mapped_column()
    price_per_instrument: Mapped[Decimal] = mapped_column(ExactDecimal())
    gross_amount: Mapped[Decimal | None] = mapped_column(ExactDecimal())
    commission: Mapped[Decimal] = mapped_column(
        ExactDecimal(),
        server_default='0',
    )
    occurred_at: Mapped[datetime] = mapped_column(UTCDateTime())
    comment: Mapped[str | None] = mapped_column(Text)
    bond_details = relationship(
        'BondTradeDetails',
        uselist=False,
        lazy='selectin',
        cascade='all, delete-orphan',
    )

    @property
    def instrument_quantity(self) -> int:
        return self.lot_quantity * self.lot_size

    @property
    def amount_without_commission(self) -> Decimal:
        if self.gross_amount:
            return self.gross_amount
        return (self.instrument_quantity * self.price_per_instrument).quantize(
            Decimal('0.01'), rounding=ROUND_HALF_UP
        )
