from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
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


class Trade(Base):
    __tablename__ = 'trades'
    __table_args__ = (
        CheckConstraint("kind IN ('buy', 'sell')", name='ck_trades_kind'),
        CheckConstraint(
            'price_per_lot > 0',
            name='ck_trades_price_per_lot_positive',
        ),
        CheckConstraint(
            'commission >= 0',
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
        server_default=operation_order_seq.next_value(),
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
    price_per_lot: Mapped[Decimal] = mapped_column(Numeric(20, 8))
    commission: Mapped[Decimal] = mapped_column(
        Numeric(20, 2),
        server_default='0',
    )
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    comment: Mapped[str | None] = mapped_column(Text)
