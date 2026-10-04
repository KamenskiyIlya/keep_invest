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


def calculate_portfolio_state(
    operations: Iterable[CashOperation | Trade],
) -> PortfolioState:
    state = PortfolioState(cash=Decimal(0), positions={})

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
                operation.quantity * operation.price
            ).quantize(ROUND_STEP, rounding=ROUND_HALF_UP)
            current_quantity = state.positions.get(operation.asset_id, 0)

            if operation.kind == 'buy':
                state.cash -= amount_without_commission + operation.commission
                state.positions[operation.asset_id] = (
                    current_quantity + operation.quantity
                )
            elif operation.kind == 'sell':
                if current_quantity < operation.quantity:
                    raise ValueError('Недостаточно бумаг для продажи')

                state.cash += amount_without_commission - operation.commission
                remain_quantity = current_quantity - operation.quantity

                if remain_quantity:
                    state.positions[operation.asset_id] = remain_quantity
                else:
                    del state.positions[operation.asset_id]
            else:
                raise ValueError('Не известный тип сделки')

        else:
            raise TypeError('Не известный тип операции')

        if state.cash < 0:
            raise ValueError(
                'После операции денежный остаток стал отрицательным'
            )

    return state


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
