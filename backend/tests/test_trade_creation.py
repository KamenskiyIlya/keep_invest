from datetime import UTC, datetime
from decimal import Decimal

import pytest
from app.assets.models import Asset
from app.db import Base
from app.portfolios.models import Portfolio
from app.trades.api import create_trade
from app.trades.models import Trade
from app.trades.schemas import TradeCreate
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from sqlalchemy.sql.functions import next_value


@compiles(next_value, 'sqlite')
def compile_test_sequence(*_args: object, **_kwargs: object) -> str:
    return '2'


def test_create_trade_accepts_shares_and_checks_lot_size(monkeypatch) -> None:
    engine = create_engine('sqlite://', poolclass=StaticPool)
    Base.metadata.create_all(engine)
    start = datetime(2026, 1, 1, tzinfo=UTC)
    monkeypatch.setattr('app.trades.api.calculate_portfolio_state', lambda _: None)

    with Session(engine) as session:
        session.add_all([
            Portfolio(id=1, name='Тест'),
            Asset(
                id=7, ticker='TEST', name='Тестовая бумага', kind='stock',
                instrument_uid='test-uid', currency='rub', lot=10,
            ),
        ])
        session.commit()

        data = {
            'asset_id': 7,
            'kind': 'buy',
            'price_per_instrument': Decimal('168.49'),
            'commission': Decimal('2.36'),
            'occurred_at': start,
        }
        with pytest.raises(HTTPException) as error:
            create_trade(1, TradeCreate(**data, instrument_quantity=15), session)
        assert error.value.status_code == 422
        assert session.scalars(select(Trade)).all() == []

        trade = create_trade(1, TradeCreate(**data, instrument_quantity=20), session)

        assert trade.instrument_quantity == 20
        assert trade.lot_quantity == 2
        assert trade.amount_without_commission == Decimal('3369.80')
        assert session.scalars(select(Trade)).all() == [trade]

    engine.dispose()
