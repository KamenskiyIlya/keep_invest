from datetime import UTC, datetime
from decimal import Decimal

import pytest
from app.assets.models import Asset
from app.cash_operations.models import CashOperation
from app.db import Base
from app.dividends.models import DividendPayment
from app.portfolios.api import delete_portfolio
from app.portfolios.models import Portfolio
from app.trades.models import Trade
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from sqlalchemy.sql.functions import next_value


@compiles(next_value, 'sqlite')
def compile_test_sequence(*_args: object, **_kwargs: object) -> str:
    return '1'


def test_delete_portfolio_removes_only_its_operations() -> None:
    engine = create_engine(
        'sqlite://',
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        session.add_all(
            [
                Portfolio(id=1, name='Удаляемый'),
                Portfolio(id=2, name='Оставшийся'),
                Asset(
                    id=1,
                    ticker='TEST',
                    name='Тестовая бумага',
                    kind='stock',
                    instrument_uid='test-uid',
                    currency='rub',
                    lot=1,
                ),
            ]
        )
        session.flush()
        occurred_at = datetime(2026, 1, 1, tzinfo=UTC)
        session.add_all(
            [
                CashOperation(
                    portfolio_id=1,
                    order_key=1,
                    kind='deposit',
                    amount=Decimal(100),
                    commission=Decimal(0),
                    occurred_at=occurred_at,
                ),
                CashOperation(
                    portfolio_id=2,
                    order_key=2,
                    kind='deposit',
                    amount=Decimal(200),
                    commission=Decimal(0),
                    occurred_at=occurred_at,
                ),
                Trade(
                    portfolio_id=1,
                    asset_id=1,
                    order_key=3,
                    kind='buy',
                    lot_quantity=1,
                    lot_size=1,
                    price_per_instrument=Decimal(10),
                    commission=Decimal(0),
                    occurred_at=occurred_at,
                ),
                Trade(
                    portfolio_id=2,
                    asset_id=1,
                    order_key=4,
                    kind='buy',
                    lot_quantity=1,
                    lot_size=1,
                    price_per_instrument=Decimal(20),
                    commission=Decimal(0),
                    occurred_at=occurred_at,
                ),
                DividendPayment(
                    portfolio_id=1,
                    asset_id=1,
                    order_key=5,
                    amount=Decimal(10),
                    occurred_at=occurred_at,
                ),
                DividendPayment(
                    portfolio_id=2,
                    asset_id=1,
                    order_key=6,
                    amount=Decimal(20),
                    occurred_at=occurred_at,
                ),
            ]
        )
        session.commit()

    with Session(engine) as session:
        delete_portfolio(1, session)
        with pytest.raises(HTTPException) as error:
            delete_portfolio(1, session)
        assert error.value.status_code == 404
    with Session(engine) as session:
        assert session.scalars(select(Portfolio.id)).all() == [2]
        assert session.scalars(select(CashOperation.portfolio_id)).all() == [2]
        assert session.scalars(select(Trade.portfolio_id)).all() == [2]
        assert session.scalars(select(DividendPayment.portfolio_id)).all() == [2]
        assert session.scalars(select(Asset.id)).all() == [1]

    engine.dispose()
