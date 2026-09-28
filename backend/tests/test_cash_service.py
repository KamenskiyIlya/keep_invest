from decimal import Decimal

import pytest
from app.cash_operations.models import CashOperation
from app.cash_operations.service import calculate_cash_balance


def make_operation(
    kind: str,
    amount: str,
    commission: str = '0',
) -> CashOperation:
    return CashOperation(
        kind=kind,
        amount=Decimal(amount),
        commission=Decimal(commission),
    )


def test_empty_portfolio_has_zero_balance():
    balance = calculate_cash_balance([])

    assert balance == Decimal(0)


def test_precision_calculations():
    operations = [
        make_operation('deposit', '0.30'),
        make_operation('deposit', '0.30'),
        make_operation('withdrawal', '0.60'),
    ]

    balance = calculate_cash_balance(operations)

    assert balance == Decimal(0)


def test_deposit_commision_reduces_received_amount():
    operations = [
        make_operation('deposit', '10000', '50'),
    ]

    balance = calculate_cash_balance(operations)

    assert balance == Decimal(9950)


def test_deposit_and_withdrawal_with_commisions():
    operations = [
        make_operation('deposit', '10000', '50'),
        make_operation('withdrawal', '1000', '5'),
    ]

    balance = calculate_cash_balance(operations)

    assert balance == Decimal(8945)


def test_withdrawal_cant_exceeding_balance():
    operations = [
        make_operation('deposit', '1000'),
        make_operation('withdrawal', '1001'),
    ]

    with pytest.raises(ValueError):
        calculate_cash_balance(operations)


def test_withdrawal_and_commission_cant_exceeding_balance():
    operations = [
        make_operation('deposit', '1000'),
        make_operation('withdrawal', '1000', '1'),
    ]

    with pytest.raises(ValueError):
        calculate_cash_balance(operations)


def test_later_deposit_not_fix_negative_history():
    operations = [
        make_operation('withdrawal', '100'),
        make_operation('deposit', '1000'),
    ]

    with pytest.raises(ValueError):
        calculate_cash_balance(operations)
