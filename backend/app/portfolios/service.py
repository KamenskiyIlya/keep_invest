from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

from ..assets.models import Asset
from ..operations.service import ROUND_STEP, PortfolioState
from ..prices.tinvest import CurrentPrice


@dataclass(frozen=True)
class PositionValuation:
    asset_id: int
    lot_quantity: int
    price_per_instrument: Decimal | None
    quoted_at: datetime | None
    market_value: Decimal | None


@dataclass(frozen=True)
class PortfolioValuation:
    cash: Decimal
    positions: list[PositionValuation]
    total_value: Decimal | None
    invested_amount: Decimal


def calculate_portfolio_valuation(
    state: PortfolioState,
    assets: list[Asset],
    prices: Mapping[str, CurrentPrice],
    invested_amount: Decimal,
) -> PortfolioValuation:
    assets_by_id = {asset.id: asset for asset in assets}
    positions: list[PositionValuation] = []
    total_value = state.cash
    has_missing_price = False

    for asset_id, lot_quantity in sorted(state.positions.items()):
        asset = assets_by_id[asset_id]
        current_price = prices.get(asset.instrument_uid)

        if not current_price:
            has_missing_price = True
            positions.append(
                PositionValuation(
                    asset_id=asset_id,
                    lot_quantity=lot_quantity,
                    price_per_instrument=None,
                    quoted_at=None,
                    market_value=None,
                )
            )
            continue

        market_value = (
            Decimal(lot_quantity) * asset.lot * current_price.price
        ).quantize(ROUND_STEP, rounding=ROUND_HALF_UP)

        total_value += market_value
        positions.append(
            PositionValuation(
                asset_id=asset_id,
                lot_quantity=lot_quantity,
                price_per_instrument=current_price.price,
                quoted_at=current_price.quoted_at,
                market_value=market_value,
            )
        )

    return PortfolioValuation(
        cash=state.cash,
        positions=positions,
        total_value=None if has_missing_price else total_value,
        invested_amount=invested_amount,
    )
