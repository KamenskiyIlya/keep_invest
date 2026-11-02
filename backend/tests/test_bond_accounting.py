from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from app.assets.models import Asset
from app.bonds.api import create_bond_payment, create_bond_trade
from app.bonds.models import Bond, BondTradeDetails
from app.bonds.schemas import BondPaymentCreate, BondTradeCreate
from app.cash_operations.models import CashOperation
from app.db import Base
from app.operations.service import (
    calculate_invested_amount,
    calculate_portfolio_state,
    load_portfolio_operations,
)
from app.portfolios.models import Portfolio
from app.portfolios.service import calculate_portfolio_valuation
from app.prices.tinvest import CurrentPrice
from app.trades.api import delete_trade
from app.trades.models import Trade
from app.trades.schemas import TradeRead
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from sqlalchemy.sql.functions import next_value

START = datetime(2026, 10, 24, tzinfo=UTC)


@compiles(next_value, 'sqlite')
def compile_test_sequence(*_args: object, **_kwargs: object) -> str:
    return '2'


def make_bond() -> Asset:
    return Asset(
        id=7,
        ticker='TEST-BOND',
        name='Тестовая облигация',
        kind='bond',
        instrument_uid='bond-uid',
        currency='rub',
        lot=1,
        bond=Bond(
            nominal=Decimal('1000.00'),
            amortization_flag=False,
            indexed_nominal_flag=False,
        ),
    )


def test_bond_purchase_infers_accrued_interest_and_uses_actual_payment() -> (
    None
):
    engine = create_engine('sqlite://', poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as session:
        deposit = CashOperation(
            portfolio_id=1,
            kind='deposit',
            amount=Decimal('1000.00'),
            commission=Decimal(0),
            occurred_at=START,
            order_key=1,
        )
        session.add_all(
            [
                Portfolio(id=1, name='Тест'),
                make_bond(),
                deposit,
            ]
        )
        session.commit()

        trade = create_bond_trade(
            1,
            BondTradeCreate(
                asset_id=7,
                kind='buy',
                instrument_quantity=1,
                clean_price_percent=Decimal('92.55'),
                total_amount=Decimal('983.38'),
                commission=Decimal('0.65'),
                occurred_at=START + timedelta(minutes=1),
            ),
            session,
        )
        # SQLite drops timezone information when refresh() reloads the row.
        trade.occurred_at = START + timedelta(minutes=1)
        response = TradeRead.model_validate(trade)
        state = calculate_portfolio_state([trade, deposit])

        assert response.bond_details is not None
        assert response.bond_details.accrued_interest == Decimal('57.23')
        assert response.bond_details.clean_price_percent == Decimal('92.55')
        assert response.amount_without_commission == Decimal('982.73')
        assert state.cash == Decimal('16.62')
        assert state.positions == {7: 1}

        asset = session.get(Asset, 7)
        assert asset is not None
        price = CurrentPrice(
            'bond-uid',
            Decimal('93.00'),
            START,
            nominal=Decimal('1000.00'),
            accrued_interest=Decimal('80.00'),
        )
        valuation = calculate_portfolio_valuation(
            state, [asset], {'bond-uid': price}, invested_amount=Decimal(1000)
        )
        assert valuation.positions[0].market_value == Decimal('1010.00')
        assert valuation.positions[0].unrealized_result == Decimal('26.62')
        assert valuation.positions[0].unrealized_result_percent == Decimal(
            '2.71'
        )
        assert valuation.total_value == Decimal('1026.62')

        missing_quote = calculate_portfolio_valuation(
            state,
            [asset],
            {
                'bond-uid': CurrentPrice(
                    'bond-uid',
                    None,
                    None,
                    nominal=Decimal('1000.00'),
                    accrued_interest=Decimal('80.00'),
                )
            },
            invested_amount=Decimal(1000),
        )
        assert missing_quote.total_value is None
        assert missing_quote.positions[
            0
        ].accrued_interest_per_instrument == Decimal('80.00')

        coupon = create_bond_payment(
            1,
            BondPaymentCreate(
                asset_id=7,
                kind='coupon',
                amount=Decimal('80.00'),
                occurred_at=START + timedelta(days=1),
            ),
            session,
        )
        coupon.occurred_at = START + timedelta(days=1)
        after_coupon = calculate_portfolio_state([trade, deposit, coupon])
        assert after_coupon.cash == Decimal('96.62')
        assert calculate_invested_amount([trade, coupon, deposit]) == Decimal(
            1000
        )

        after_price = CurrentPrice(
            'bond-uid',
            Decimal('93.00'),
            START + timedelta(days=1),
            nominal=Decimal('1000.00'),
            accrued_interest=Decimal('0.00'),
        )
        after_valuation = calculate_portfolio_valuation(
            after_coupon,
            [asset],
            {'bond-uid': after_price},
            invested_amount=Decimal(1000),
        )
        assert after_valuation.total_value == valuation.total_value
        assert after_valuation.positions[0].unrealized_result == Decimal(
            '-53.38'
        )
    engine.dispose()


def test_redemption_removes_bonds_without_counting_as_deposit() -> None:
    engine = create_engine('sqlite://', poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as session:
        deposit = CashOperation(
            portfolio_id=1,
            kind='deposit',
            amount=Decimal('1200.00'),
            commission=Decimal(0),
            occurred_at=START,
            order_key=1,
        )
        session.add_all(
            [
                Portfolio(id=1, name='Тест'),
                make_bond(),
                deposit,
            ]
        )
        session.commit()
        trade = create_bond_trade(
            1,
            BondTradeCreate(
                asset_id=7,
                kind='buy',
                instrument_quantity=1,
                clean_price_percent=Decimal('92.55'),
                total_amount=Decimal('983.38'),
                commission=Decimal('0.65'),
                occurred_at=START + timedelta(minutes=1),
            ),
            session,
        )
        trade.occurred_at = START + timedelta(minutes=1)
        payment = create_bond_payment(
            1,
            BondPaymentCreate(
                asset_id=7,
                kind='redemption',
                amount=Decimal('1000.00'),
                quantity=1,
                occurred_at=START + timedelta(days=30),
            ),
            session,
        )
        payment.occurred_at = START + timedelta(days=30)
        state = calculate_portfolio_state(
            load_portfolio_operations(session, 1)
        )
        assert payment.quantity == 1
        assert state.positions == {}
        assert state.cash == Decimal('1216.62')
    engine.dispose()


def test_bond_trade_rejects_total_below_clean_price() -> None:
    engine = create_engine('sqlite://', poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add_all([Portfolio(id=1, name='Тест'), make_bond()])
        session.commit()
        with pytest.raises(HTTPException) as error:
            create_bond_trade(
                1,
                BondTradeCreate(
                    asset_id=7,
                    kind='buy',
                    instrument_quantity=1,
                    clean_price_percent=Decimal('92.55'),
                    total_amount=Decimal('925.00'),
                    commission=Decimal('0.65'),
                    occurred_at=START,
                ),
                session,
            )
        assert error.value.status_code == 422
    engine.dispose()


def test_bond_sale_uses_actual_credit_and_deletes_details() -> None:
    engine = create_engine('sqlite://', poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as session:
        deposit = CashOperation(
            portfolio_id=1,
            kind='deposit',
            amount=Decimal('1200.00'),
            commission=Decimal(0),
            occurred_at=START,
            order_key=1,
        )
        buy = Trade(
            portfolio_id=1,
            asset_id=7,
            kind='buy',
            lot_quantity=1,
            lot_size=1,
            price_per_instrument=Decimal('925.50'),
            gross_amount=Decimal('982.73'),
            commission=Decimal('0.65'),
            occurred_at=START + timedelta(minutes=1),
            order_key=3,
            bond_details=BondTradeDetails(
                clean_price_percent=Decimal('92.55'),
                nominal_at_trade=Decimal('1000.00'),
                accrued_interest=Decimal('57.23'),
            ),
        )
        session.add_all(
            [
                Portfolio(id=1, name='Тест'),
                make_bond(),
                deposit,
                buy,
            ]
        )
        session.commit()

        sell = create_bond_trade(
            1,
            BondTradeCreate(
                asset_id=7,
                kind='sell',
                instrument_quantity=1,
                clean_price_percent=Decimal('95.00'),
                total_amount=Decimal('999.35'),
                commission=Decimal('0.65'),
                occurred_at=START + timedelta(minutes=2),
            ),
            session,
        )
        sell.occurred_at = START + timedelta(minutes=2)
        assert sell.bond_details.accrued_interest == Decimal('50.00')
        assert sell.amount_without_commission == Decimal('1000.00')
        assert calculate_portfolio_state(
            load_portfolio_operations(session, 1)
        ).cash == Decimal('1215.97')

        delete_trade(1, sell.id, session)
        assert session.get(BondTradeDetails, sell.id) is None
        assert calculate_portfolio_state(
            load_portfolio_operations(session, 1)
        ).cash == Decimal('216.62')
    engine.dispose()
