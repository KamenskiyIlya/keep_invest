from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base
from ..db_types import ExactDecimal, UTCDateTime


class CashOperation(Base):
    __tablename__ = 'cash_operations'
    __table_args__ = (
        CheckConstraint(
            "kind IN ('deposit', 'withdrawal')",
            name='ck_cash_operations_kind',
        ),
        CheckConstraint(
            'CAST(amount AS NUMERIC) > 0',
            name='ck_cash_operations_amount_positive',
        ),
        CheckConstraint(
            'CAST(commission AS NUMERIC) >= 0',
            name='ck_cash_operations_commission_positive',
        ),
        UniqueConstraint(
            'order_key',
            name='uq_cash_operations_order_key',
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
    kind: Mapped[str] = mapped_column(String(10))
    amount: Mapped[Decimal] = mapped_column(ExactDecimal())
    commission: Mapped[Decimal] = mapped_column(
        ExactDecimal(),
        server_default='0',
    )
    occurred_at: Mapped[datetime] = mapped_column(UTCDateTime())
    comment: Mapped[str | None] = mapped_column(Text)
