from datetime import datetime, timezone
from decimal import Decimal

from app.assets.models import Asset
from app.operations.service import PortfolioState
from app.portfolios.service import calculate_portfolio_valuation
from app.prices.tinvest import CurrentPrice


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
    state = PortfolioState(cash=Decimal(100), positions={7: 2})
    price = CurrentPrice(
        instrument_uid='test-uid',
        price=Decimal('12.345'),
        quoted_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )

    valuation = calculate_portfolio_valuation(
        state, [asset], {'test-uid': price}
    )

    assert valuation.positions[0].market_value == Decimal('246.90')
    assert valuation.total_value == Decimal('346.90')


def test_valuation_is_unknown_when_price_is_missing():
    asset = Asset(
        id=7,
        ticker='TEST',
        name='Тестовая бумага',
        kind='stock',
        instrument_uid='test-uid',
        currency='rub',
        lot=10,
    )
    state = PortfolioState(cash=Decimal(100), positions={7: 2})

    valuation = calculate_portfolio_valuation(state, [asset], {})

    assert valuation.positions[0].market_value is None
    assert valuation.total_value is None
