from collections.abc import Iterable
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..cash_operations.models import CashOperation
from ..trades.models import Trade

ROUND_STEP = Decimal('0.01')


@dataclass
class PortfolioState:
    cash: Decimal
    positions: dict[int, int]
    position_costs: dict[int, Decimal]


def calculate_portfolio_state(
    operations: Iterable[CashOperation | Trade],
) -> PortfolioState:
    state = PortfolioState(cash=Decimal(0), positions={}, position_costs={})

    ordered_operations = sorted(
        operations,
        key=lambda operation: (operation.occurred_at, operation.order_key),
    )

    for operation in ordered_operations:
        if isinstance(operation, CashOperation):
            if operation.kind == 'deposit':
                state.cash += operation.amount - operation.commission
            elif operation.kind == 'withdrawal':
                state.cash -= operation.amount + operation.commission
            else:
                raise ValueError('Не известный вид денежной операции')

        elif isinstance(operation, Trade):
            amount_without_commission = (
                operation.lot_quantity * operation.price_per_lot
            ).quantize(ROUND_STEP, rounding=ROUND_HALF_UP)
            current_lot_quantity = state.positions.get(operation.asset_id, 0)

            if operation.kind == 'buy':
                state.cash -= amount_without_commission + operation.commission
                state.positions[operation.asset_id] = (
                    current_lot_quantity + operation.lot_quantity
                )
                state.position_costs[operation.asset_id] = (
                    state.position_costs.get(operation.asset_id, Decimal(0))
                    + amount_without_commission
                    + operation.commission
                )
            elif operation.kind == 'sell':
                if current_lot_quantity < operation.lot_quantity:
                    raise ValueError('Недостаточно лотов для продажи')

                state.cash += amount_without_commission - operation.commission
                remaining_lots = current_lot_quantity - operation.lot_quantity

                if remaining_lots:
                    state.positions[operation.asset_id] = remaining_lots
                    state.position_costs[operation.asset_id] *= (
                        Decimal(remaining_lots) / Decimal(current_lot_quantity)
                    )
                else:
                    del state.positions[operation.asset_id]
                    del state.position_costs[operation.asset_id]
            else:
                raise ValueError('Не известный тип сделки')

        else:
            raise TypeError('Не известный тип операции')

        if state.cash < 0:
            raise ValueError(
                'После операции денежный остаток стал отрицательным'
            )

    return state


def calculate_invested_amount(
    operations: Iterable[CashOperation | Trade],
) -> Decimal:
    """Пополнения минус выводы; комиссии учитываются в результате портфеля."""
    total = Decimal(0)

    for operation in operations:
        if isinstance(operation, CashOperation):
            if operation.kind == 'deposit':
                total += operation.amount
            elif operation.kind == 'withdrawal':
                total -= operation.amount

    return total


def load_portfolio_operations(
    session: Session,
    portfolio_id: int,
) -> list[CashOperation | Trade]:
    cash_operations = list(
        session.scalars(
            select(CashOperation).where(
                CashOperation.portfolio_id == portfolio_id
            )
        )
    )
    trades = list(
        session.scalars(
            select(Trade).where(Trade.portfolio_id == portfolio_id)
        )
    )

    return cash_operations + trades
