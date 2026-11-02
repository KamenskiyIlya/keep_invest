from decimal import Decimal
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from ..bonds.schemas import BondTradeDetailsRead


class TradeCreate(BaseModel):
    asset_id: int
    kind: Literal['buy', 'sell']
    instrument_quantity: int = Field(gt=0)
    price_per_instrument: Decimal = Field(
        gt=0, max_digits=38, decimal_places=20
    )
    commission: Decimal = Field(
        default=Decimal(0),
        ge=0,
        max_digits=20,
        decimal_places=2,
    )
    occurred_at: AwareDatetime
    comment: str | None = None


class TradeRead(TradeCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    order_key: int
    portfolio_id: int
    lot_quantity: int
    lot_size: int
    amount_without_commission: Decimal
    bond_details: BondTradeDetailsRead | None = None
