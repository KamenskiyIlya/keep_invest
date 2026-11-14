from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from app.assets.models import Asset
from app.cash_operations.models import CashOperation
from app.db import Base
from app.dividends.api import (
    create_dividend,
    delete_dividend,
    get_dividends,
    update_dividend,
)
from app.dividends.models import DividendPayment
from app.dividends.schemas import DividendPaymentCreate, DividendPaymentRead
from app.operations.service import (
    calculate_invested_amount,
    calculate_portfolio_state,
    load_portfolio_operations,
)
from app.portfolios.models import Portfolio
from app.portfolios.service import calculate_portfolio_valuation
from app.trades.models import Trade
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from sqlalchemy.sql.functions import next_value

START = datetime(2026, 11, 1, tzinfo=UTC)


@compiles(next_value, 'sqlite')
def compile_test_sequence(*_args: object, **_kwargs: object) -> str:
    return '4'


def make_dividend(amount: str, occurred_at: datetime = START + timedelta(days=3), tax: str = '0') -> DividendPaymentCreate:
    return DividendPaymentCreate(
        asset_id=7,
        amount=Decimal(amount),
        tax_withheld=Decimal(tax),
        occurred_at=occurred_at,
    )


def test_dividend_after_sale_changes_cash_and_closed_result() -> None:
    engine = create_engine('sqlite://', poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as session:
        session.add_all([
            Portfolio(id=1, name='Тест'),
            Asset(id=7, ticker='TEST', name='Акция', kind='stock',
                  instrument_uid='stock-uid', currency='rub', lot=1),
            CashOperation(portfolio_id=1, kind='deposit', amount=Decimal(1000),
                          commission=Decimal(0), occurred_at=START, order_key=1),
            Trade(portfolio_id=1, asset_id=7, kind='buy', lot_quantity=1,
                  lot_size=1, price_per_instrument=Decimal(100),
                  commission=Decimal(1), occurred_at=START + timedelta(days=1),
                  order_key=2),
            Trade(portfolio_id=1, asset_id=7, kind='sell', lot_quantity=1,
                  lot_size=1, price_per_instrument=Decimal(120),
                  commission=Decimal(2), occurred_at=START + timedelta(days=2),
                  order_key=3),
        ])
        session.commit()
        session.expire_all()

        dividend = create_dividend(1, make_dividend('10.00', tax='2.00'), session)
        dividend.occurred_at = START + timedelta(days=3)
        dividend_read = DividendPaymentRead.model_validate(dividend)
        assert dividend_read.kind == 'dividend'
        assert dividend_read.amount == Decimal('10.00')
        assert dividend_read.tax_withheld == Decimal('2.00')
        assert dividend_read.gross_amount == Decimal('12.00')
        session.expire(dividend, ['occurred_at'])
        assert [payment.id for payment in get_dividends(1, session)] == [dividend.id]
        operations = load_portfolio_operations(session, 1)
        state = calculate_portfolio_state(operations)
        valuation = calculate_portfolio_valuation(
            state, [], {}, invested_amount=calculate_invested_amount(operations),
            operations=operations,
        )
        assert state.positions == {}
        assert state.cash == Decimal('1027.00')
        assert valuation.invested_amount == Decimal('1000.00')
        assert valuation.closed_positions[0].total_result == Decimal('27.00')
        assert valuation.closed_positions[0].paid_dividends == Decimal('10.00')

        corrected = update_dividend(1, dividend.id, make_dividend('15.00', tax='3.00'), session)
        assert corrected.order_key == dividend.order_key
        assert corrected.tax_withheld == Decimal('3.00')
        assert corrected.gross_amount == Decimal('18.00')
        assert calculate_portfolio_state(load_portfolio_operations(session, 1)).cash == Decimal('1032.00')

        delete_dividend(1, dividend.id, session)
        assert session.get(DividendPayment, dividend.id) is None
        operations = load_portfolio_operations(session, 1)
        valuation = calculate_portfolio_valuation(
            calculate_portfolio_state(operations), [], {},
            invested_amount=calculate_invested_amount(operations),
            operations=operations,
        )
        assert valuation.closed_positions[0].total_result == Decimal('17.00')
    engine.dispose()


def test_dividend_requires_stock_bought_in_same_portfolio_before_payment() -> None:
    engine = create_engine('sqlite://', poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add_all([
            Portfolio(id=1, name='Первый'),
            Portfolio(id=2, name='Второй'),
            Asset(id=7, ticker='TEST', name='Акция', kind='stock',
                  instrument_uid='stock-uid', currency='rub', lot=1),
            Asset(id=8, ticker='BOND', name='Облигация', kind='bond',
                  instrument_uid='bond-uid', currency='rub', lot=1),
            Trade(portfolio_id=1, asset_id=7, kind='buy', lot_quantity=1,
                  lot_size=1, price_per_instrument=Decimal(100),
                  commission=Decimal(0), occurred_at=START + timedelta(days=1),
                  order_key=2),
        ])
        session.commit()

        with pytest.raises(HTTPException) as other_portfolio:
            create_dividend(2, make_dividend('10.00'), session)
        assert other_portfolio.value.status_code == 422

        with pytest.raises(HTTPException) as before_buy:
            create_dividend(1, make_dividend('10.00', START), session)
        assert before_buy.value.status_code == 422

        with pytest.raises(HTTPException) as bond:
            create_dividend(1, DividendPaymentCreate(
                asset_id=8, amount=Decimal(10), occurred_at=START + timedelta(days=3),
            ), session)
        assert bond.value.status_code == 422
    engine.dispose()


def test_dividend_cannot_be_removed_when_later_purchase_needs_the_cash() -> None:
    engine = create_engine('sqlite://', poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as session:
        session.add_all([
            Portfolio(id=1, name='Тест'),
            Asset(id=7, ticker='TEST', name='Акция', kind='stock',
                  instrument_uid='stock-uid', currency='rub', lot=1),
            CashOperation(portfolio_id=1, kind='deposit', amount=Decimal(100),
                          commission=Decimal(0), occurred_at=START, order_key=1),
            Trade(portfolio_id=1, asset_id=7, kind='buy', lot_quantity=1,
                  lot_size=1, price_per_instrument=Decimal(100),
                  commission=Decimal(0), occurred_at=START + timedelta(days=1),
                  order_key=2),
        ])
        session.commit()
        session.expire_all()
        dividend = create_dividend(1, make_dividend('20.00'), session)
        session.add(Trade(
            portfolio_id=1, asset_id=7, kind='buy', lot_quantity=1,
            lot_size=1, price_per_instrument=Decimal(20), commission=Decimal(0),
            occurred_at=START + timedelta(days=4), order_key=5,
        ))
        session.commit()
        session.expire_all()

        with pytest.raises(HTTPException) as error:
            delete_dividend(1, dividend.id, session)
        assert error.value.status_code == 409
        assert session.get(DividendPayment, dividend.id) is not None
        assert calculate_portfolio_state(load_portfolio_operations(session, 1)).cash == Decimal(0)
    engine.dispose()
