from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.assets.models import Asset
from app.bonds.models import BondPayment
from app.cash_operations.models import CashOperation
from app.operations.service import PortfolioState, calculate_portfolio_state
from app.portfolios.schemas import PortfolioValuationRead
from app.portfolios.service import calculate_portfolio_valuation
from app.prices.tinvest import CurrentPrice
from app.trades.models import Trade


def test_valuation_accounts_for_instruments_in_lot():
    asset = Asset(
        id=7,
        ticker='TEST',
        name='Тестовая бумага',
        kind='stock',
        instrument_uid='test-uid',
        currency='rub',
        lot=10,
    )
    state = PortfolioState(
        cash=Decimal(100),
        positions={7: 2},
        position_costs={7: Decimal(200)},
    )
    price = CurrentPrice(
        instrument_uid='test-uid',
        price=Decimal('12.345'),
        quoted_at=datetime(2026, 1, 1, tzinfo=UTC),
    )

    valuation = calculate_portfolio_valuation(
        state, [asset], {'test-uid': price}, invested_amount=Decimal(300)
    )

    assert valuation.positions[0].market_value == Decimal('246.90')
    assert valuation.positions[0].average_entry_price == Decimal('10.00000000')
    assert valuation.positions[0].unrealized_result == Decimal('46.90')
    assert valuation.positions[0].unrealized_result_percent == Decimal('23.45')
    assert valuation.total_value == Decimal('346.90')
    assert valuation.invested_amount == Decimal(300)


def test_valuation_uses_position_cost_when_price_is_missing():
    asset = Asset(
        id=7,
        ticker='TEST',
        name='Тестовая бумага',
        kind='stock',
        instrument_uid='test-uid',
        currency='rub',
        lot=10,
    )
    state = PortfolioState(
        cash=Decimal(100),
        positions={7: 2},
        position_costs={7: Decimal(200)},
    )

    valuation = calculate_portfolio_valuation(
        state,
        [asset],
        {},
        invested_amount=Decimal(300),
        prices_unavailable=True,
    )

    assert valuation.positions[0].market_value == Decimal(200)
    assert valuation.positions[0].price_missing is True
    assert valuation.positions[0].average_entry_price == Decimal('10.00000000')
    assert valuation.positions[0].unrealized_result is None
    assert valuation.total_value == Decimal(300)
    assert valuation.prices_unavailable is True
    assert valuation.has_missing_prices is True


def test_bond_with_zero_quote_uses_position_cost():
    asset = Asset(
        id=7,
        ticker='BOND',
        name='Облигация',
        kind='bond',
        instrument_uid='bond-uid',
        currency='rub',
        lot=1,
    )
    state = PortfolioState(
        cash=Decimal(100),
        positions={7: 2},
        position_costs={7: Decimal(2000)},
    )
    price = CurrentPrice(
        instrument_uid='bond-uid',
        price=Decimal(0),
        quoted_at=datetime(1970, 1, 1, tzinfo=UTC),
        nominal=Decimal(1000),
        accrued_interest=Decimal('33.59'),
    )

    valuation = calculate_portfolio_valuation(
        state, [asset], {'bond-uid': price}, invested_amount=Decimal(2100)
    )

    assert valuation.positions[0].market_value == Decimal(2000)
    assert valuation.positions[0].price_missing is True
    assert valuation.positions[0].accrued_interest_per_instrument == Decimal('33.59')
    assert valuation.total_value == Decimal(2100)


def test_only_missing_quote_uses_position_cost():
    assets = [
        Asset(
            id=1, ticker='ONE', name='Первая', kind='stock',
            instrument_uid='one', currency='rub', lot=1,
        ),
        Asset(
            id=2, ticker='TWO', name='Вторая', kind='stock',
            instrument_uid='two', currency='rub', lot=1,
        ),
    ]
    state = PortfolioState(
        cash=Decimal('50'),
        positions={1: 2, 2: 3},
        position_costs={1: Decimal('200'), 2: Decimal('300')},
    )
    prices = {
        'one': CurrentPrice(
            'one', Decimal('120'), datetime(2026, 1, 1, tzinfo=UTC)
        )
    }

    valuation = calculate_portfolio_valuation(
        state, assets, prices, invested_amount=Decimal('550')
    )

    assert valuation.total_value == Decimal('590.00')
    assert valuation.has_missing_prices is True
    assert valuation.positions[0].market_value == Decimal('240.00')
    assert valuation.positions[0].price_missing is False
    assert valuation.positions[1].market_value == Decimal('300')
    assert valuation.positions[1].price_missing is True
    assert valuation.positions[1].price_per_instrument is None
    assert valuation.positions[1].unrealized_result is None


def test_average_entry_price_after_partial_sale_includes_buy_commissions():
    start = datetime(2026, 1, 1, tzinfo=UTC)
    operations = [
        CashOperation(
            kind='deposit',
            amount=Decimal(5000),
            commission=Decimal(0),
            occurred_at=start,
            order_key=1,
        ),
        Trade(
            kind='buy',
            asset_id=7,
            lot_quantity=2,
            lot_size=10,
            price_per_instrument=Decimal(100),
            commission=Decimal(20),
            occurred_at=start + timedelta(days=1),
            order_key=2,
        ),
        Trade(
            kind='buy',
            asset_id=7,
            lot_quantity=1,
            lot_size=10,
            price_per_instrument=Decimal(120),
            commission=Decimal(10),
            occurred_at=start + timedelta(days=2),
            order_key=3,
        ),
        Trade(
            kind='sell',
            asset_id=7,
            lot_quantity=1,
            lot_size=10,
            price_per_instrument=Decimal(130),
            commission=Decimal(7),
            occurred_at=start + timedelta(days=3),
            order_key=4,
        ),
    ]
    asset = Asset(
        id=7,
        ticker='TEST',
        name='Тестовая бумага',
        kind='stock',
        instrument_uid='test-uid',
        currency='rub',
        lot=10,
    )
    price = CurrentPrice('test-uid', Decimal(115), start + timedelta(days=4))

    state = calculate_portfolio_state(reversed(operations))
    valuation = calculate_portfolio_valuation(
        state, [asset], {'test-uid': price}, invested_amount=Decimal(5000)
    )
    position = valuation.positions[0]

    assert position.lot_quantity == 2
    assert position.average_entry_price == Decimal('107.66666667')
    assert position.market_value == Decimal('2300.00')
    assert position.unrealized_result == Decimal('146.67')
    assert position.unrealized_result_percent == Decimal('6.81')


def test_average_entry_price_resets_after_full_sale():
    start = datetime(2026, 1, 1, tzinfo=UTC)
    operations = [
        CashOperation(
            kind='deposit',
            amount=Decimal(5000),
            commission=Decimal(0),
            occurred_at=start,
            order_key=1,
        ),
        Trade(
            kind='buy',
            asset_id=7,
            lot_quantity=2,
            lot_size=10,
            price_per_instrument=Decimal(100),
            commission=Decimal(20),
            occurred_at=start + timedelta(days=1),
            order_key=2,
        ),
        Trade(
            kind='sell',
            asset_id=7,
            lot_quantity=2,
            lot_size=10,
            price_per_instrument=Decimal(110),
            commission=Decimal(5),
            occurred_at=start + timedelta(days=2),
            order_key=3,
        ),
        Trade(
            kind='buy',
            asset_id=7,
            lot_quantity=1,
            lot_size=10,
            price_per_instrument=Decimal(120),
            commission=Decimal(10),
            occurred_at=start + timedelta(days=3),
            order_key=4,
        ),
    ]

    state = calculate_portfolio_state(operations)

    assert state.positions == {7: 1}
    assert state.position_costs == {7: Decimal(1210)}


def test_result_percent_is_unknown_when_rounded_purchase_cost_is_zero():
    start = datetime(2026, 1, 1, tzinfo=UTC)
    asset = Asset(
        id=7,
        ticker='TEST',
        name='Тестовая бумага',
        kind='stock',
        instrument_uid='test-uid',
        currency='rub',
        lot=1,
    )
    state = calculate_portfolio_state(
        [
            CashOperation(
                kind='deposit',
                amount=Decimal('0.01'),
                commission=Decimal(0),
                occurred_at=start,
                order_key=1,
            ),
            Trade(
                kind='buy',
                asset_id=7,
                lot_quantity=1,
                lot_size=1,
                price_per_instrument=Decimal('0.001'),
                commission=Decimal(0),
                occurred_at=start + timedelta(days=1),
                order_key=2,
            ),
        ]
    )

    valuation = calculate_portfolio_valuation(
        state,
        [asset],
        {'test-uid': CurrentPrice('test-uid', Decimal(1), start)},
        invested_amount=Decimal('0.01'),
    )

    assert valuation.positions[0].unrealized_result == Decimal('1.00')
    assert valuation.positions[0].unrealized_result_percent is None


def test_open_bond_result_includes_coupon_and_partial_redemption():
    start = datetime(2026, 1, 1, tzinfo=UTC)
    asset = Asset(
        id=7,
        ticker='BOND',
        name='Облигация',
        kind='bond',
        instrument_uid='bond-uid',
        currency='rub',
        lot=1,
    )
    operations = [
        CashOperation(
            kind='deposit',
            amount=Decimal(2000),
            commission=Decimal(0),
            occurred_at=start,
            order_key=1,
        ),
        Trade(
            kind='buy',
            asset_id=7,
            lot_quantity=2,
            lot_size=1,
            price_per_instrument=Decimal(900),
            gross_amount=Decimal(1800),
            commission=Decimal(2),
            occurred_at=start + timedelta(days=1),
            order_key=2,
        ),
        BondPayment(
            kind='coupon',
            asset_id=7,
            amount=Decimal(80),
            occurred_at=start + timedelta(days=2),
            order_key=3,
        ),
        BondPayment(
            kind='redemption',
            asset_id=7,
            amount=Decimal(1000),
            quantity=1,
            lot_size=1,
            occurred_at=start + timedelta(days=3),
            order_key=4,
        ),
    ]
    state = calculate_portfolio_state(operations)
    price = CurrentPrice(
        'bond-uid',
        Decimal(95),
        start + timedelta(days=4),
        nominal=Decimal(1000),
        accrued_interest=Decimal(10),
    )

    valuation = calculate_portfolio_valuation(
        state,
        [asset],
        {'bond-uid': price},
        invested_amount=Decimal(2000),
        operations=operations,
    )

    assert valuation.positions[0].market_value == Decimal('960.00')
    assert valuation.positions[0].unrealized_result == Decimal('59.00')
    assert valuation.positions[0].total_result == Decimal('238.00')
    assert valuation.positions[0].total_result_percent == Decimal('13.21')
    assert valuation.positions[0].paid_coupons == Decimal(80)
    assert valuation.positions[0].paid_redemptions == Decimal(1000)
    assert valuation.total_value is not None
    assert valuation.total_value - valuation.invested_amount == Decimal(
        '238.00'
    )


def test_closed_bond_keeps_result_without_quote_or_double_counting():
    start = datetime(2026, 1, 1, tzinfo=UTC)
    operations = [
        CashOperation(
            kind='deposit',
            amount=Decimal(1000),
            commission=Decimal(0),
            occurred_at=start,
            order_key=1,
        ),
        Trade(
            kind='buy',
            asset_id=7,
            lot_quantity=1,
            lot_size=1,
            price_per_instrument=Decimal(980),
            gross_amount=Decimal(980),
            commission=Decimal(0),
            occurred_at=start + timedelta(days=1),
            order_key=2,
        ),
        BondPayment(
            kind='coupon',
            asset_id=7,
            amount=Decimal(40),
            occurred_at=start + timedelta(days=2),
            order_key=3,
        ),
        BondPayment(
            kind='redemption',
            asset_id=7,
            amount=Decimal(1000),
            quantity=1,
            lot_size=1,
            occurred_at=start + timedelta(days=3),
            order_key=4,
        ),
    ]
    state = calculate_portfolio_state(operations)
    valuation = calculate_portfolio_valuation(
        state,
        [],
        {},
        invested_amount=Decimal(1000),
        operations=operations,
    )

    assert valuation.positions == []
    assert valuation.closed_positions[0].asset_id == 7
    assert valuation.closed_positions[0].total_result == Decimal('60.00')
    assert valuation.closed_positions[0].total_result_percent == Decimal(
        '6.12'
    )
    assert valuation.total_value == Decimal('1060.00')
    response = PortfolioValuationRead.model_validate(valuation)
    assert response.closed_positions[0].total_result == Decimal('60.00')

    coupon = operations[2]
    assert isinstance(coupon, BondPayment)
    coupon.amount = Decimal(35)
    corrected = calculate_portfolio_valuation(
        calculate_portfolio_state(operations),
        [],
        {},
        invested_amount=Decimal(1000),
        operations=operations,
    )
    assert corrected.closed_positions[0].total_result == Decimal('55.00')
    assert corrected.total_value == Decimal('1055.00')


def test_sold_stock_stays_in_closed_positions_and_reopens_with_history():
    start = datetime(2026, 1, 1, tzinfo=UTC)
    asset = Asset(
        id=7,
        ticker='STOCK',
        name='Акция',
        kind='stock',
        instrument_uid='stock-uid',
        currency='rub',
        lot=1,
    )
    deposit = CashOperation(
        kind='deposit',
        amount=Decimal(1000),
        commission=Decimal(0),
        occurred_at=start,
        order_key=1,
    )
    buy = Trade(
        kind='buy',
        asset_id=7,
        lot_quantity=1,
        lot_size=1,
        price_per_instrument=Decimal(100),
        commission=Decimal(1),
        occurred_at=start + timedelta(days=1),
        order_key=2,
    )
    sell = Trade(
        kind='sell',
        asset_id=7,
        lot_quantity=1,
        lot_size=1,
        price_per_instrument=Decimal(120),
        commission=Decimal(2),
        occurred_at=start + timedelta(days=2),
        order_key=3,
    )
    closed_operations = [deposit, buy, sell]
    closed = calculate_portfolio_valuation(
        calculate_portfolio_state(closed_operations),
        [],
        {},
        invested_amount=Decimal(1000),
        operations=closed_operations,
    )
    assert closed.closed_positions[0].total_result == Decimal('17.00')
    assert closed.total_value == Decimal('1017.00')

    rebuy = Trade(
        kind='buy',
        asset_id=7,
        lot_quantity=1,
        lot_size=1,
        price_per_instrument=Decimal(110),
        commission=Decimal(0),
        occurred_at=start + timedelta(days=3),
        order_key=4,
    )
    reopened_operations = [*closed_operations, rebuy]
    reopened = calculate_portfolio_valuation(
        calculate_portfolio_state(reopened_operations),
        [asset],
        {'stock-uid': CurrentPrice('stock-uid', Decimal(115), start)},
        invested_amount=Decimal(1000),
        operations=reopened_operations,
    )
    assert reopened.closed_positions == []
    assert reopened.positions[0].unrealized_result == Decimal('5.00')
    assert reopened.positions[0].total_result == Decimal('22.00')
    assert reopened.total_value is not None
    assert reopened.total_value - reopened.invested_amount == Decimal('22.00')
