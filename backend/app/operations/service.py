from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..bonds.models import BondPayment
from ..calendar.models import CorporateAction
from ..cash_operations.models import CashOperation
from ..dividends.models import DividendPayment
from ..trades.models import Trade

ROUND_STEP = Decimal('0.01')
PortfolioOperation = CashOperation | Trade | BondPayment | DividendPayment | CorporateAction


@dataclass
class PortfolioState:
    cash: Decimal
    positions: dict[int, int]
    position_costs: dict[int, Decimal]


def calculate_portfolio_state(
    operations: Iterable[PortfolioOperation],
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

        elif isinstance(operation, BondPayment):
            state.cash += operation.amount
            if operation.kind == 'redemption':
                if (
                    not operation.quantity
                    or not operation.lot_size
                    or operation.lot_size <= 0
                    or operation.quantity <= 0
                    or operation.quantity % operation.lot_size != 0
                ):
                    raise ValueError(
                        'Некорректное количество погашенных облигаций'
                    )
                current_lots = state.positions.get(operation.asset_id, 0)
                redeemed_lots = operation.quantity // operation.lot_size
                if current_lots < redeemed_lots:
                    raise ValueError('Недостаточно облигаций для погашения')
                remaining_lots = current_lots - redeemed_lots
                if remaining_lots:
                    state.positions[operation.asset_id] = remaining_lots
                    state.position_costs[operation.asset_id] *= Decimal(
                        remaining_lots
                    ) / Decimal(current_lots)
                else:
                    del state.positions[operation.asset_id]
                    del state.position_costs[operation.asset_id]
            elif operation.kind != 'coupon':
                raise ValueError('Неизвестный вид выплаты')

        elif isinstance(operation, DividendPayment):
            state.cash += operation.amount

        elif isinstance(operation, CorporateAction):
            if (operation.kind == 'split' and operation.after_quantity <= operation.before_quantity) or (
                operation.kind == 'consolidation' and operation.after_quantity >= operation.before_quantity
            ):
                raise ValueError('Коэффициент не соответствует виду корпоративного действия')
            current_lots = state.positions.get(operation.asset_id, 0)
            if current_lots <= 0:
                raise ValueError('Нет бумаг для корпоративного действия')
            new_instruments, remainder = divmod(
                current_lots * operation.lot_size * operation.after_quantity,
                operation.before_quantity,
            )
            if remainder or new_instruments <= 0:
                raise ValueError('После корпоративного действия получилось дробное количество бумаг')
            new_lots, remainder = divmod(new_instruments, operation.lot_size)
            if remainder:
                raise ValueError('Количество бумаг после операции не кратно размеру лота')
            state.positions[operation.asset_id] = new_lots

        elif isinstance(operation, Trade):
            amount_without_commission = operation.amount_without_commission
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
                    raise ValueError('Недостаточно бумаг для продажи')

                state.cash += amount_without_commission - operation.commission
                remaining_lots = current_lot_quantity - operation.lot_quantity

                if remaining_lots:
                    state.positions[operation.asset_id] = remaining_lots
                    state.position_costs[operation.asset_id] *= Decimal(
                        remaining_lots
                    ) / Decimal(current_lot_quantity)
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
    operations: Iterable[PortfolioOperation],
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
) -> list[PortfolioOperation]:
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

    bond_payments = list(
        session.scalars(
            select(BondPayment).where(BondPayment.portfolio_id == portfolio_id)
        )
    )

    dividends = list(
        session.scalars(
            select(DividendPayment).where(
                DividendPayment.portfolio_id == portfolio_id
            )
        )
    )

    corporate_actions = list(
        session.scalars(
            select(CorporateAction).where(
                CorporateAction.portfolio_id == portfolio_id
            )
        )
    )

    return cash_operations + trades + bond_payments + dividends + corporate_actions
