from collections.abc import Iterable
from decimal import Decimal

from ..models import CashOperation


def calculate_cash_balance(operations: Iterable[CashOperation]) -> Decimal:
    balance = Decimal(0)

    for operation in operations:
        if operation.kind == 'deposit':
            balance += operation.amount - operation.commission
        else:
            balance -= operation.amount + operation.commission

        if balance < 0:
            raise ValueError(
                'После операции денежный остаток стал отрицательным'
            )

    return balance
