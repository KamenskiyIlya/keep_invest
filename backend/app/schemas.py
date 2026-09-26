from decimal import Decimal
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field


class PortfolioCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=100)


class PortfolioRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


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
    portfolio_id: int


class CashBalanceRead(BaseModel):
    balance: Decimal
