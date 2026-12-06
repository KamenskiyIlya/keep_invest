from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

from ..assets.models import Asset
from ..bonds.models import BondPayment
from ..dividends.models import DividendPayment
from ..operations.service import ROUND_STEP, PortfolioOperation, PortfolioState
from ..prices.tinvest import CurrentPrice
from ..trades.models import Trade


@dataclass
class AssetCashFlow:
    purchases: Decimal = Decimal(0)
    sales: Decimal = Decimal(0)
    coupons: Decimal = Decimal(0)
    redemptions: Decimal = Decimal(0)
    dividends: Decimal = Decimal(0)

    @property
    def net_cash_flow(self) -> Decimal:
        return self.sales + self.coupons + self.redemptions + self.dividends - self.purchases


def calculate_asset_cash_flows(
    operations: Iterable[PortfolioOperation],
) -> dict[int, AssetCashFlow]:
    flows: dict[int, AssetCashFlow] = {}
    for operation in operations:
        if isinstance(operation, Trade):
            flow = flows.setdefault(operation.asset_id, AssetCashFlow())
            if operation.kind == 'buy':
                flow.purchases += (
                    operation.amount_without_commission + operation.commission
                )
            elif operation.kind == 'sell':
                flow.sales += (
                    operation.amount_without_commission - operation.commission
                )
        elif isinstance(operation, BondPayment):
            flow = flows.setdefault(operation.asset_id, AssetCashFlow())
            if operation.kind == 'coupon':
                flow.coupons += operation.amount
            elif operation.kind == 'redemption':
                flow.redemptions += operation.amount
        elif isinstance(operation, DividendPayment):
            flow = flows.setdefault(operation.asset_id, AssetCashFlow())
            flow.dividends += operation.amount
    return flows


def result_percent(result: Decimal, purchases: Decimal) -> Decimal | None:
    if purchases <= 0:
        return None
    return (result * 100 / purchases).quantize(
        ROUND_STEP, rounding=ROUND_HALF_UP
    )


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
    total_result: Decimal | None = None
    total_result_percent: Decimal | None = None
    paid_coupons: Decimal = Decimal(0)
    paid_redemptions: Decimal = Decimal(0)
    paid_dividends: Decimal = Decimal(0)
    quote_percent: Decimal | None = None
    accrued_interest_per_instrument: Decimal | None = None
    price_missing: bool = False


@dataclass(frozen=True)
class ClosedPositionValuation:
    asset_id: int
    total_result: Decimal
    total_result_percent: Decimal | None
    paid_coupons: Decimal
    paid_redemptions: Decimal
    paid_dividends: Decimal


@dataclass(frozen=True)
class PortfolioValuation:
    cash: Decimal
    positions: list[PositionValuation]
    total_value: Decimal | None
    invested_amount: Decimal
    prices_unavailable: bool
    has_missing_prices: bool = False
    closed_positions: list[ClosedPositionValuation] = field(
        default_factory=list
    )


def calculate_portfolio_valuation(
    state: PortfolioState,
    assets: list[Asset],
    prices: Mapping[str, CurrentPrice],
    invested_amount: Decimal,
    prices_unavailable: bool = False,
    operations: Iterable[PortfolioOperation] = (),
) -> PortfolioValuation:
    assets_by_id = {asset.id: asset for asset in assets}
    cash_flows = calculate_asset_cash_flows(operations)
    positions: list[PositionValuation] = []
    total_value = state.cash
    has_missing_price = False

    for asset_id, lot_quantity in sorted(state.positions.items()):
        asset = assets_by_id[asset_id]
        position_cost = state.position_costs[asset_id]
        flow = cash_flows.get(asset_id)
        purchases = flow.purchases if flow is not None else position_cost
        net_cash_flow = (
            flow.net_cash_flow if flow is not None else -position_cost
        )
        average_entry_price = (
            position_cost / Decimal(lot_quantity * asset.lot)
        ).quantize(Decimal('0.00000001'), rounding=ROUND_HALF_UP)
        current_price = prices.get(asset.instrument_uid)

        if (
            current_price is None
            or current_price.price is None
            or current_price.price <= 0
            or (
                asset.kind == 'bond'
                and (
                    current_price.nominal is None
                    or current_price.accrued_interest is None
                )
            )
        ):
            has_missing_price = True
            total_value += position_cost
            positions.append(
                PositionValuation(
                    asset_id=asset_id,
                    lot_quantity=lot_quantity,
                    price_per_instrument=None,
                    quoted_at=None,
                    market_value=position_cost,
                    average_entry_price=average_entry_price,
                    unrealized_result=None,
                    unrealized_result_percent=None,
                    paid_coupons=flow.coupons
                    if flow is not None
                    else Decimal(0),
                    paid_redemptions=flow.redemptions
                    if flow is not None
                    else Decimal(0),
                    paid_dividends=flow.dividends
                    if flow is not None
                    else Decimal(0),
                    accrued_interest_per_instrument=(
                        current_price.accrued_interest
                        if asset.kind == 'bond' and current_price is not None
                        else None
                    ),
                    price_missing=True,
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
        total_result = (market_value + net_cash_flow).quantize(
            ROUND_STEP, rounding=ROUND_HALF_UP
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
                total_result=total_result,
                total_result_percent=result_percent(total_result, purchases),
                paid_coupons=flow.coupons if flow is not None else Decimal(0),
                paid_redemptions=flow.redemptions
                if flow is not None
                else Decimal(0),
                paid_dividends=flow.dividends
                if flow is not None
                else Decimal(0),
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
        total_value=total_value,
        invested_amount=invested_amount,
        prices_unavailable=prices_unavailable,
        has_missing_prices=has_missing_price,
        closed_positions=[
            ClosedPositionValuation(
                asset_id=asset_id,
                total_result=flow.net_cash_flow.quantize(
                    ROUND_STEP, rounding=ROUND_HALF_UP
                ),
                total_result_percent=result_percent(
                    flow.net_cash_flow, flow.purchases
                ),
                paid_coupons=flow.coupons,
                paid_redemptions=flow.redemptions,
                paid_dividends=flow.dividends,
            )
            for asset_id, flow in sorted(cash_flows.items())
            if asset_id not in state.positions and flow.purchases > 0
        ],
    )
