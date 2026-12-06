from decimal import Decimal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field


class PortfolioCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=100)


class PortfolioRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class PositionRead(BaseModel):
    asset_id: int
    lot_quantity: int


class PortfolioStateRead(BaseModel):
    cash: Decimal
    positions: list[PositionRead]


class PositionValuationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    asset_id: int
    lot_quantity: int
    price_per_instrument: Decimal | None
    quoted_at: AwareDatetime | None
    market_value: Decimal | None
    average_entry_price: Decimal
    unrealized_result: Decimal | None
    unrealized_result_percent: Decimal | None
    total_result: Decimal | None
    total_result_percent: Decimal | None
    paid_coupons: Decimal
    paid_redemptions: Decimal
    paid_dividends: Decimal
    quote_percent: Decimal | None = None
    accrued_interest_per_instrument: Decimal | None = None
    price_missing: bool


class ClosedPositionValuationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    asset_id: int
    total_result: Decimal
    total_result_percent: Decimal | None
    paid_coupons: Decimal
    paid_redemptions: Decimal
    paid_dividends: Decimal


class PortfolioValuationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    cash: Decimal
    positions: list[PositionValuationRead]
    closed_positions: list[ClosedPositionValuationRead]
    total_value: Decimal | None
    invested_amount: Decimal
    prices_unavailable: bool
    has_missing_prices: bool
