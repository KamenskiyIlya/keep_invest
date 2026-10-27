from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from app.cash_operations.models import CashOperation
from app.operations.service import (
    calculate_invested_amount,
    calculate_portfolio_state,
)
from app.trades.models import Trade
from app.trades.schemas import TradeRead

START = datetime(2026, 1, 1, tzinfo=UTC)


def make_cash_operation(
    kind: str,
    amount: str,
    *,
    day: int,
    order_key: int,
    commission: str = '0',
) -> CashOperation:
    return CashOperation(
        kind=kind,
        amount=Decimal(amount),
        commission=Decimal(commission),
        occurred_at=START + timedelta(days=day),
        order_key=order_key,
    )


def make_trade(
    kind: str,
    lot_quantity: int,
    price_per_instrument: str,
    *,
    day: int,
    order_key: int,
    asset_id: int = 1,
    commission: str = '0',
    lot_size: int = 1,
) -> Trade:
    return Trade(
        kind=kind,
        asset_id=asset_id,
        lot_quantity=lot_quantity,
        lot_size=lot_size,
        price_per_instrument=Decimal(price_per_instrument),
        commission=Decimal(commission),
        occurred_at=START + timedelta(days=day),
        order_key=order_key,
    )


def test_empty_portfolio():
    state = calculate_portfolio_state([])

    assert state.cash == Decimal(0)
    assert state.positions == {}


def test_portfolio_base_scenario():

    deposit = make_cash_operation('deposit', '10000', day=0, order_key=1)
    buy = make_trade(
        'buy', 2, '1000', day=1, order_key=2, asset_id=7, commission='10'
    )
    sell = make_trade(
        'sell', 1, '1200', day=2, order_key=3, asset_id=7, commission='5'
    )
    withdrawal = make_cash_operation('withdrawal', '1000', day=3, order_key=4)

    state = calculate_portfolio_state([withdrawal, sell, deposit, buy])

    assert state.cash == Decimal(8185)
    assert state.positions == {7: 1}


def test_cash_operation_commissions():
    state = calculate_portfolio_state(
        [
            make_cash_operation(
                'deposit',
                '100',
                day=0,
                order_key=1,
                commission='2',
            ),
            make_cash_operation(
                'withdrawal',
                '50',
                day=1,
                order_key=2,
                commission='3',
            ),
        ]
    )

    assert state.cash == Decimal(45)
    assert state.positions == {}


def test_invested_amount_subtracts_withdrawals_but_not_fees_or_trades():
    operations = [
        make_cash_operation(
            'deposit', '20000', day=0, order_key=1, commission='10'
        ),
        make_trade('buy', 1, '1000', day=1, order_key=2, commission='5'),
        make_cash_operation(
            'withdrawal', '1000', day=2, order_key=3, commission='3'
        ),
    ]

    assert calculate_invested_amount(operations) == Decimal(19000)


def test_not_buy_without_enough_cash():
    operations = [
        make_cash_operation('deposit', '100', day=0, order_key=1),
        make_trade(
            'buy',
            1,
            '100',
            day=1,
            order_key=2,
            commission='1',
        ),
    ]

    with pytest.raises(ValueError):
        calculate_portfolio_state(operations)


def test_not_sell_more_than_owned():
    operations = [
        make_cash_operation('deposit', '100', day=0, order_key=1),
        make_trade('buy', 1, '50', day=1, order_key=2),
        make_trade('sell', 2, '60', day=2, order_key=3),
    ]

    with pytest.raises(ValueError):
        calculate_portfolio_state(operations)


def test_deposit_not_fix_negative_balance():
    operations = [
        make_cash_operation('deposit', '100', day=1, order_key=1),
        make_trade('buy', 1, '100', day=0, order_key=2),
    ]

    with pytest.raises(ValueError):
        calculate_portfolio_state(operations)


def test_hystory_not_brake_when_time_operation_equal():
    deposit = make_cash_operation('deposit', '100', day=0, order_key=1)
    buy = make_trade('buy', 1, '100', day=0, order_key=2)

    state = calculate_portfolio_state([buy, deposit])

    assert state.cash == Decimal(0)
    assert state.positions == {1: 1}


def test_same_time_operations_with_buy_before_deposit():
    buy = make_trade('buy', 1, '100', day=0, order_key=1)
    deposit = make_cash_operation('deposit', '100', day=0, order_key=2)

    with pytest.raises(ValueError):
        calculate_portfolio_state([buy, deposit])


def test_full_sale_asset_will_remove_position():
    operations = [
        make_cash_operation('deposit', '200', day=0, order_key=1),
        make_trade(
            'buy',
            2,
            '50',
            day=1,
            order_key=2,
            asset_id=1,
        ),
        make_trade(
            'buy',
            1,
            '30',
            day=2,
            order_key=3,
            asset_id=2,
        ),
        make_trade(
            'sell',
            2,
            '60',
            day=3,
            order_key=4,
            asset_id=1,
            commission='5',
        ),
    ]

    state = calculate_portfolio_state(operations)

    assert state.cash == Decimal(185)
    assert state.positions == {2: 1}


def test_trade_amount_is_rounded_to_kopecks():
    operations = [
        make_cash_operation('deposit', '0.01', day=0, order_key=1),
        make_trade('buy', 1, '0.005', day=1, order_key=2),
    ]

    state = calculate_portfolio_state(operations)

    assert state.cash == Decimal('0.00')
    assert state.positions == {1: 1}


def test_trade_price_is_per_instrument_even_when_lot_has_multiple_instruments():
    operations = [
        make_cash_operation('deposit', '1000', day=0, order_key=1),
        make_trade(
            'buy', 2, '12.50', day=1, order_key=2,
            lot_size=10, commission='5',
        ),
        make_trade(
            'sell', 1, '15', day=2, order_key=3,
            lot_size=10, commission='2',
        ),
    ]

    state = calculate_portfolio_state(operations)

    assert state.cash == Decimal('893.00')
    assert state.positions == {1: 1}
    assert state.position_costs == {1: Decimal('127.50')}


def test_trade_amount_excludes_commission_in_api_response():
    trade = make_trade(
        'buy', 2, '168.49', day=1, order_key=2,
        lot_size=10, commission='2.36',
    )
    trade.id = 1
    trade.portfolio_id = 1
    deposit = make_cash_operation('deposit', '4000', day=0, order_key=1)

    state = calculate_portfolio_state([deposit, trade])
    response = TradeRead.model_validate(trade)

    assert response.amount_without_commission == Decimal('3369.80')
    assert response.instrument_quantity == 20
    assert response.lot_quantity == 2
    assert response.commission == Decimal('2.36')
    assert state.cash == Decimal('627.84')
