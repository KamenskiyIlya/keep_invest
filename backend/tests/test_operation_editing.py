from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from app.assets.models import Asset
from app.bonds.api import update_bond_trade
from app.bonds.models import Bond, BondTradeDetails
from app.bonds.schemas import BondTradeCreate
from app.cash_operations.api import update_cash_operation
from app.cash_operations.models import CashOperation
from app.cash_operations.schemas import CashOperationCreate
from app.db import Base
from app.operations.service import calculate_portfolio_state, load_portfolio_operations
from app.portfolios.models import Portfolio
from app.trades.api import update_trade
from app.trades.models import Trade
from app.trades.schemas import TradeCreate
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from sqlalchemy.sql.functions import next_value


@compiles(next_value, 'sqlite')
def compile_test_sequence(*_args: object, **_kwargs: object) -> str:
    return '2'


START = datetime(2026, 11, 1, tzinfo=UTC)


def test_edit_trade_and_cash_operation_rechecks_history() -> None:
    engine = create_engine('sqlite://', poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as session:
        deposit = CashOperation(
            portfolio_id=1,
            kind='deposit',
            amount=Decimal('1000.00'),
            commission=Decimal('0.00'),
            occurred_at=START,
            order_key=1,
        )
        trade = Trade(
            portfolio_id=1,
            asset_id=7,
            kind='buy',
            lot_quantity=2,
            lot_size=1,
            price_per_instrument=Decimal('100.00'),
            commission=Decimal('0.00'),
            occurred_at=START + timedelta(minutes=1),
            order_key=2,
        )
        session.add_all([
            Portfolio(id=1, name='Тест'),
            Asset(
                id=7, ticker='TEST', name='Тест', kind='stock',
                instrument_uid='stock-uid', currency='rub', lot=1,
            ),
            deposit,
            trade,
        ])
        session.commit()
        session.expire_all()

        changed_trade = update_trade(
            1, trade.id,
            TradeCreate(
                asset_id=7, kind='buy', instrument_quantity=3,
                price_per_instrument=Decimal('100.00'), commission=Decimal('1.00'),
                occurred_at=START + timedelta(minutes=1),
            ),
            session,
        )
        assert changed_trade.id == trade.id
        assert changed_trade.order_key == 2
        assert changed_trade.instrument_quantity == 3
        assert calculate_portfolio_state(load_portfolio_operations(session, 1)).cash == Decimal('699.00')

        with pytest.raises(HTTPException) as error:
            update_cash_operation(
                1, deposit.id,
                CashOperationCreate(
                    kind='deposit', amount=Decimal('200.00'),
                    occurred_at=START,
                ),
                session,
            )
        assert error.value.status_code == 409
        assert session.get(CashOperation, deposit.id).amount == Decimal('1000.00')

        changed_deposit = update_cash_operation(
            1, deposit.id,
            CashOperationCreate(
                kind='deposit', amount=Decimal('1200.00'),
                commission=Decimal('2.00'), occurred_at=START,
            ),
            session,
        )
        assert changed_deposit.order_key == 1
        assert calculate_portfolio_state(load_portfolio_operations(session, 1)).cash == Decimal('897.00')
    engine.dispose()


def test_edit_bond_trade_recalculates_accrued_interest() -> None:
    engine = create_engine('sqlite://', poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as session:
        trade = Trade(
            portfolio_id=1,
            asset_id=7,
            kind='buy',
            lot_quantity=1,
            lot_size=1,
            price_per_instrument=Decimal('925.50'),
            gross_amount=Decimal('982.73'),
            commission=Decimal('0.65'),
            occurred_at=START + timedelta(minutes=1),
            order_key=2,
            bond_details=BondTradeDetails(
                clean_price_percent=Decimal('92.55'),
                nominal_at_trade=Decimal('1000.00'),
                accrued_interest=Decimal('57.23'),
            ),
        )
        session.add_all([
            Portfolio(id=1, name='Тест'),
            Asset(
                id=7, ticker='BOND', name='Облигация', kind='bond',
                instrument_uid='bond-uid', currency='rub', lot=1,
                bond=Bond(nominal=Decimal('1000.00'), amortization_flag=False,
                          indexed_nominal_flag=False),
            ),
            CashOperation(
                portfolio_id=1, kind='deposit', amount=Decimal('1200.00'),
                commission=Decimal('0.00'), occurred_at=START, order_key=1,
            ),
            trade,
        ])
        session.commit()

        changed = update_bond_trade(
            1, trade.id,
            BondTradeCreate(
                asset_id=7, kind='buy', instrument_quantity=1,
                clean_price_percent=Decimal('92.55'),
                total_amount=Decimal('990.00'),
                commission=Decimal('0.65'),
                occurred_at=START + timedelta(minutes=1),
            ),
            session,
        )
        assert changed.order_key == 2
        assert changed.bond_details.accrued_interest == Decimal('63.85')
        assert calculate_portfolio_state(load_portfolio_operations(session, 1)).cash == Decimal('210.00')

        with pytest.raises(HTTPException) as error:
            update_bond_trade(
                1, trade.id,
                BondTradeCreate(
                    asset_id=7, kind='buy', instrument_quantity=1,
                    clean_price_percent=Decimal('92.55'),
                    total_amount=Decimal('900.00'),
                    commission=Decimal('0.65'),
                    occurred_at=START + timedelta(minutes=1),
                ),
                session,
            )
        assert error.value.status_code == 422
        assert session.get(Trade, trade.id).gross_amount == Decimal('989.35')
    engine.dispose()


def test_edit_sale_and_withdrawal_keeps_original_rows() -> None:
    engine = create_engine('sqlite://', poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as session:
        sale = Trade(
            portfolio_id=1, asset_id=7, kind='sell', lot_quantity=1, lot_size=1,
            price_per_instrument=Decimal('120.00'), commission=Decimal('0.00'),
            occurred_at=START + timedelta(minutes=2), order_key=3,
        )
        withdrawal = CashOperation(
            portfolio_id=1, kind='withdrawal', amount=Decimal('100.00'),
            commission=Decimal('0.00'), occurred_at=START + timedelta(minutes=3),
            order_key=4,
        )
        session.add_all([
            Portfolio(id=1, name='Тест'),
            Asset(
                id=7, ticker='TEST', name='Тест', kind='stock',
                instrument_uid='stock-uid', currency='rub', lot=1,
            ),
            CashOperation(
                portfolio_id=1, kind='deposit', amount=Decimal('1000.00'),
                commission=Decimal('0.00'), occurred_at=START, order_key=1,
            ),
            Trade(
                portfolio_id=1, asset_id=7, kind='buy', lot_quantity=2,
                lot_size=1, price_per_instrument=Decimal('100.00'),
                commission=Decimal('0.00'),
                occurred_at=START + timedelta(minutes=1), order_key=2,
            ),
            sale,
            withdrawal,
        ])
        session.commit()
        session.expire_all()

        changed_sale = update_trade(
            1, sale.id,
            TradeCreate(
                asset_id=7, kind='sell', instrument_quantity=1,
                price_per_instrument=Decimal('130.00'),
                commission=Decimal('1.00'),
                occurred_at=START + timedelta(minutes=2),
            ),
            session,
        )
        changed_withdrawal = update_cash_operation(
            1, withdrawal.id,
            CashOperationCreate(
                kind='withdrawal', amount=Decimal('200.00'),
                commission=Decimal('2.00'),
                occurred_at=START + timedelta(minutes=3),
            ),
            session,
        )
        assert changed_sale.order_key == 3
        assert changed_withdrawal.order_key == 4
        state = calculate_portfolio_state(load_portfolio_operations(session, 1))
        assert state.positions == {7: 1}
        assert state.cash == Decimal('727.00')
    engine.dispose()
