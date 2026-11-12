from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field


class BondRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    nominal: Decimal
    maturity_date: date | None
    amortization_flag: bool
    indexed_nominal_flag: bool


class BondTradeDetailsRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    clean_price_percent: Decimal
    nominal_at_trade: Decimal
    accrued_interest: Decimal


class BondTradeCreate(BaseModel):
    asset_id: int
    kind: Literal['buy', 'sell']
    instrument_quantity: int = Field(gt=0)
    clean_price_percent: Decimal = Field(
        gt=0, max_digits=14, decimal_places=6
    )
    total_amount: Decimal = Field(gt=0, max_digits=20, decimal_places=2)
    commission: Decimal = Field(
        default=Decimal(0), ge=0, max_digits=20, decimal_places=2
    )
    occurred_at: AwareDatetime
    comment: str | None = None


class BondPaymentCreate(BaseModel):
    asset_id: int
    kind: Literal['coupon', 'redemption']
    amount: Decimal = Field(gt=0, max_digits=20, decimal_places=2)
    quantity: int | None = Field(default=None, gt=0)
    occurred_at: AwareDatetime
    comment: str | None = None


class BondPaymentRead(BondPaymentCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    portfolio_id: int
    order_key: int
    calendar_event_id: int | None
