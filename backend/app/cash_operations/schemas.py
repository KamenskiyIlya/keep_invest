from decimal import Decimal
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field


class CashOperationCreate(BaseModel):
    kind: Literal['deposit', 'withdrawal']
    amount: Decimal = Field(gt=0, max_digits=20, decimal_places=2)
    commission: Decimal = Field(
        default=Decimal(0),
        ge=0,
        max_digits=20,
        decimal_places=2,
    )
    occurred_at: AwareDatetime
    comment: str | None = None


class CashOperationRead(CashOperationCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    order_key: int
    portfolio_id: int


class CashBalanceRead(BaseModel):
    balance: Decimal
