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


class CashOperation(Base):
    __tablename__ = 'cash_operations'
    __table_args__ = (
        CheckConstraint(
            "kind IN ('deposit', 'withdrawal')",
            name='ck_cash_operations_kind',
        ),
        CheckConstraint(
            'amount > 0',
            name='ck_cash_operations_amount_positive',
        ),
        CheckConstraint(
            'commission >= 0',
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
        server_default=operation_order_seq.next_value(),
        nullable=False,
    )
    portfolio_id: Mapped[int] = mapped_column(
        ForeignKey('portfolios.id'), index=True
    )
    kind: Mapped[str] = mapped_column(String(10))
    amount: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    commission: Mapped[Decimal] = mapped_column(
        Numeric(20, 2),
        server_default='0',
    )
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    comment: Mapped[str | None] = mapped_column(Text)
