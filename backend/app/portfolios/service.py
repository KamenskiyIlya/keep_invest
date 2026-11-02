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
    average_entry_price: Decimal
    unrealized_result: Decimal | None
    unrealized_result_percent: Decimal | None
    quote_percent: Decimal | None = None
    accrued_interest_per_instrument: Decimal | None = None


@dataclass(frozen=True)
class PortfolioValuation:
    cash: Decimal
    positions: list[PositionValuation]
    total_value: Decimal | None
    invested_amount: Decimal
    prices_unavailable: bool


def calculate_portfolio_valuation(
    state: PortfolioState,
    assets: list[Asset],
    prices: Mapping[str, CurrentPrice],
    invested_amount: Decimal,
    prices_unavailable: bool = False,
) -> PortfolioValuation:
    assets_by_id = {asset.id: asset for asset in assets}
    positions: list[PositionValuation] = []
    total_value = state.cash
    has_missing_price = False

    for asset_id, lot_quantity in sorted(state.positions.items()):
        asset = assets_by_id[asset_id]
        position_cost = state.position_costs[asset_id]
        average_entry_price = (
            position_cost / Decimal(lot_quantity * asset.lot)
        ).quantize(Decimal('0.00000001'), rounding=ROUND_HALF_UP)
        current_price = prices.get(asset.instrument_uid)

        if current_price is None or current_price.price is None or (
            asset.kind == 'bond'
            and (
                current_price.nominal is None
                or current_price.accrued_interest is None
            )
        ):
            has_missing_price = True
            positions.append(
                PositionValuation(
                    asset_id=asset_id,
                    lot_quantity=lot_quantity,
                    price_per_instrument=None,
                    quoted_at=None,
                    market_value=None,
                    average_entry_price=average_entry_price,
                    unrealized_result=None,
                    unrealized_result_percent=None,
                    accrued_interest_per_instrument=(
                        current_price.accrued_interest
                        if asset.kind == 'bond' and current_price is not None
                        else None
                    ),
                )
            )
            continue

        if asset.kind == 'bond':
            nominal = current_price.nominal
            accrued_interest = current_price.accrued_interest
            assert nominal is not None and accrued_interest is not None
            clean_price = current_price.price * nominal / 100
            price_per_instrument = clean_price.quantize(
                ROUND_STEP, rounding=ROUND_HALF_UP
            )
            market_value = (
                Decimal(lot_quantity)
                * asset.lot
                * (clean_price + accrued_interest)
            ).quantize(ROUND_STEP, rounding=ROUND_HALF_UP)
        else:
            price_per_instrument = current_price.price
            market_value = (
                Decimal(lot_quantity) * asset.lot * current_price.price
            ).quantize(ROUND_STEP, rounding=ROUND_HALF_UP)
        unrealized_result = (market_value - position_cost).quantize(
            ROUND_STEP, rounding=ROUND_HALF_UP
        )
        unrealized_result_percent = (
            ((market_value - position_cost) * 100 / position_cost).quantize(
                ROUND_STEP, rounding=ROUND_HALF_UP
            )
            if position_cost > 0
            else None
        )

        total_value += market_value
        positions.append(
            PositionValuation(
                asset_id=asset_id,
                lot_quantity=lot_quantity,
                price_per_instrument=price_per_instrument,
                quoted_at=current_price.quoted_at,
                market_value=market_value,
                average_entry_price=average_entry_price,
                unrealized_result=unrealized_result,
                unrealized_result_percent=unrealized_result_percent,
                quote_percent=current_price.price
                if asset.kind == 'bond'
                else None,
                accrued_interest_per_instrument=(
                    current_price.accrued_interest
                    if asset.kind == 'bond'
                    else None
                ),
            )
        )

    return PortfolioValuation(
        cash=state.cash,
        positions=positions,
        total_value=None if has_missing_price else total_value,
        invested_amount=invested_amount,
        prices_unavailable=prices_unavailable,
    )
