from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field

from .models import EventKind


class CalendarEventRead(BaseModel):
    id: int
    asset_id: int
    ticker: str
    name: str
    kind: EventKind
    payment_date: date
    record_date: date | None
    expected_amount_per_instrument: Decimal | None
    instrument_quantity: int
    expected_total_amount: Decimal | None
    status: Literal['pending', 'received', 'applied']
    payment_id: int | None
    received_amount: Decimal | None
    tax_withheld: Decimal | None = None
    before_quantity: int | None = None
    after_quantity: int | None = None


class CalendarRead(BaseModel):
    schedule_status: Literal['fresh', 'cached']
    events: list[CalendarEventRead]


class CalendarConfirmationCreate(BaseModel):
    amount: Decimal = Field(gt=0, max_digits=20, decimal_places=2)
    tax_withheld: Decimal = Field(
        default=Decimal(0), ge=0, max_digits=20, decimal_places=2
    )
    occurred_at: AwareDatetime
    quantity: int | None = Field(default=None, gt=0)
    comment: str | None = None


class CorporateActionCreate(BaseModel):
    asset_id: int
    kind: Literal['split', 'consolidation']
    before_quantity: int = Field(gt=0)
    after_quantity: int = Field(gt=0)
    occurred_at: AwareDatetime
    comment: str | None = None


class CorporateActionRead(CorporateActionCreate):
    id: int
    portfolio_id: int

    model_config = {'from_attributes': True}
