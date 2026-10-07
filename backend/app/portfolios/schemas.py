from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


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
