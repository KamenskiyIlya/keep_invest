from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class Portfolio(Base):
    __tablename__ = 'portfolios'
    __table_args__ = (
        CheckConstraint(
            'length(trim(name)) > 0',
            name='ck_portfolios_name_not_blank',
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)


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
    )

    id: Mapped[int] = mapped_column(primary_key=True)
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
