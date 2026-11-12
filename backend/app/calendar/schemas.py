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
    status: Literal['pending', 'received']
    payment_id: int | None
    received_amount: Decimal | None


class CalendarRead(BaseModel):
    schedule_status: Literal['fresh', 'cached']
    events: list[CalendarEventRead]


class CalendarConfirmationCreate(BaseModel):
    amount: Decimal = Field(gt=0, max_digits=20, decimal_places=2)
    occurred_at: AwareDatetime
    quantity: int | None = Field(default=None, gt=0)
    comment: str | None = None
