from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from ..bonds.schemas import BondRead


class AssetRead(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
    )

    id: int
    ticker: str
    name: str
    kind: Literal['stock', 'fund', 'bond']
    instrument_uid: str
    isin: str | None
    class_code: str | None
    currency: str
    lot: int
    bond: BondRead | None = None


class InstrumentSearchRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    uid: str
    ticker: str
    name: str
    kind: Literal['stock', 'fund', 'bond']
    isin: str | None
    class_code: str
    lot: int


class AssetCreate(BaseModel):
    uid: UUID
