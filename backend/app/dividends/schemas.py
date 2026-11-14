from decimal import Decimal
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field


class DividendPaymentCreate(BaseModel):
    asset_id: int
    amount: Decimal = Field(gt=0, max_digits=20, decimal_places=2)
    tax_withheld: Decimal = Field(
        default=Decimal(0), ge=0, max_digits=20, decimal_places=2
    )
    occurred_at: AwareDatetime
    comment: str | None = None


class DividendPaymentRead(DividendPaymentCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    portfolio_id: int
    order_key: int
    calendar_event_id: int | None
    kind: Literal['dividend']
    gross_amount: Decimal
