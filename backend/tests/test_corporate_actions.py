from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Literal

import pytest
from app import models
from app.calendar.api import (
    create_corporate_action,
    delete_corporate_action,
    get_portfolio_calendar,
)
from app.calendar.schemas import CorporateActionCreate
from app.operations.service import (
    calculate_portfolio_state,
    load_portfolio_operations,
)
from app.portfolios.service import calculate_portfolio_valuation
from app.prices.tinvest import CurrentPrice
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from sqlalchemy.sql.functions import next_value


@compiles(next_value, 'sqlite')
def compile_test_sequence(*_args: object, **_kwargs: object) -> str:
    return '1'


@pytest.fixture
def session():
    engine = create_engine('sqlite://', poolclass=StaticPool)
    models.Base.metadata.create_all(engine)
    with Session(engine) as db_session:
        db_session.add_all(
            [
                models.Portfolio(id=1, name='Основной'),
                models.Asset(
                    id=7,
                    ticker='TEST',
                    name='Тестовая акция',
                    kind='stock',
                    instrument_uid='stock-uid',
                    currency='rub',
                    lot=1,
                ),
                models.CashOperation(
                    portfolio_id=1,
                    kind='deposit',
                    amount=Decimal(1000),
                    commission=Decimal(0),
                    occurred_at=datetime(2026, 1, 1, tzinfo=UTC),
                    order_key=1,
                ),
                models.Trade(
                    portfolio_id=1,
                    asset_id=7,
                    kind='buy',
                    lot_quantity=2,
                    lot_size=1,
                    price_per_instrument=Decimal(100),
                    commission=Decimal(0),
                    occurred_at=datetime(2026, 1, 2, tzinfo=UTC),
                    order_key=2,
                ),
            ]
        )
        db_session.commit()
        yield db_session
    engine.dispose()


def action_input(
    kind: Literal['split', 'consolidation'], before: int, after: int
) -> CorporateActionCreate:
    return CorporateActionCreate(
        asset_id=7,
        kind=kind,
        before_quantity=before,
        after_quantity=after,
        occurred_at=datetime(2026, 1, 3, tzinfo=UTC),
    )


def test_split_changes_quantity_and_average_price_without_cash(
    session: Session, monkeypatch
):
    monkeypatch.delenv('TINVEST_TOKEN', raising=False)
    action = create_corporate_action(1, action_input('split', 1, 2), session)
    operations = load_portfolio_operations(session, 1)
    state = calculate_portfolio_state(operations)
    assert state.cash == Decimal(800)
    assert state.positions == {7: 4}
    assert state.position_costs == {7: Decimal(200)}

    asset = session.get(models.Asset, 7)
    assert asset is not None
    valuation = calculate_portfolio_valuation(
        state,
        [asset],
        {'stock-uid': CurrentPrice('stock-uid', Decimal(50), None)},
        invested_amount=Decimal(1000),
        operations=operations,
    )
    assert valuation.positions[0].average_entry_price == Decimal('50.00000000')
    assert valuation.positions[0].unrealized_result == Decimal('0.00')

    calendar = get_portfolio_calendar(
        1, date(2026, 1, 1), date(2026, 2, 1), session
    )
    assert len(calendar.events) == 1
    assert calendar.events[0].kind == 'split'
    assert calendar.events[0].status == 'applied'
    assert calendar.events[0].instrument_quantity == 4
    assert calendar.events[0].before_quantity == 1
    assert calendar.events[0].after_quantity == 2

    delete_corporate_action(1, action.id, session)
    assert calculate_portfolio_state(
        load_portfolio_operations(session, 1)
    ).positions == {7: 2}
    assert (
        get_portfolio_calendar(
            1, date(2026, 1, 1), date(2026, 2, 1), session
        ).events
        == []
    )


def test_consolidation_rejects_fractional_shares(session: Session):
    with pytest.raises(HTTPException) as error:
        create_corporate_action(
            1, action_input('consolidation', 3, 1), session
        )
    assert error.value.status_code == 409
    assert session.query(models.CorporateAction).count() == 0


def test_consolidation_preserves_cost_and_cash(session: Session):
    create_corporate_action(1, action_input('consolidation', 2, 1), session)
    operations = load_portfolio_operations(session, 1)
    state = calculate_portfolio_state(operations)
    assert state.positions == {7: 1}
    assert state.position_costs == {7: Decimal(200)}
    assert state.cash == Decimal(800)

    asset = session.get(models.Asset, 7)
    assert asset is not None
    valuation = calculate_portfolio_valuation(
        state,
        [asset],
        {'stock-uid': CurrentPrice('stock-uid', Decimal(200), None)},
        invested_amount=Decimal(1000),
        operations=operations,
    )
    assert valuation.positions[0].average_entry_price == Decimal('200.00000000')
    assert valuation.positions[0].unrealized_result == Decimal('0.00')


def test_same_action_cannot_be_added_twice(session: Session):
    create_corporate_action(1, action_input('split', 1, 2), session)
    with pytest.raises(HTTPException) as error:
        create_corporate_action(1, action_input('split', 1, 2), session)
    assert error.value.status_code == 409
    assert session.query(models.CorporateAction).count() == 1


def test_backdated_action_cannot_break_later_sale(session: Session):
    session.add(
        models.Trade(
            portfolio_id=1,
            asset_id=7,
            kind='sell',
            lot_quantity=2,
            lot_size=1,
            price_per_instrument=Decimal(120),
            commission=Decimal(0),
            occurred_at=datetime(2026, 1, 4, tzinfo=UTC),
            order_key=3,
        )
    )
    session.commit()
    with pytest.raises(HTTPException) as error:
        create_corporate_action(
            1, action_input('consolidation', 2, 1), session
        )
    assert error.value.status_code == 409
    assert session.query(models.CorporateAction).count() == 0


def test_split_changes_dividend_quantity_on_later_record_date(
    session: Session, monkeypatch
):
    from app.calendar import api as calendar_api
    from app.calendar.tinvest import ScheduledEvent

    create_corporate_action(1, action_input('split', 1, 2), session)
    scheduled = ScheduledEvent(
        source_key='tinvest:dividend:stock-uid:record',
        instrument_uid='stock-uid',
        kind='dividend',
        payment_date=date(2026, 1, 10),
        record_date=date(2026, 1, 5),
        expected_amount_per_instrument=Decimal(10),
    )
    monkeypatch.setenv('TINVEST_TOKEN', 'test-token')
    monkeypatch.setattr(
        calendar_api, 'load_scheduled_events', lambda *_args: [scheduled]
    )
    calendar = get_portfolio_calendar(
        1, date(2026, 1, 1), date(2026, 2, 1), session
    )
    dividend = next(
        event for event in calendar.events if event.kind == 'dividend'
    )
    assert dividend.instrument_quantity == 4
    assert dividend.expected_total_amount == Decimal('40.00')


def test_lot_size_is_respected_for_corporate_actions():
    deposit = models.CashOperation(
        kind='deposit',
        amount=Decimal(10000),
        commission=Decimal(0),
        occurred_at=datetime(2026, 1, 1, tzinfo=UTC),
        order_key=1,
    )
    buy = models.Trade(
        asset_id=7,
        kind='buy',
        lot_quantity=1,
        lot_size=10,
        price_per_instrument=Decimal(100),
        commission=Decimal(0),
        occurred_at=datetime(2026, 1, 2, tzinfo=UTC),
        order_key=2,
    )
    split = models.CorporateAction(
        asset_id=7,
        kind='split',
        before_quantity=1,
        after_quantity=2,
        lot_size=10,
        occurred_at=datetime(2026, 1, 3, tzinfo=UTC),
        order_key=3,
    )
    state = calculate_portfolio_state([split, buy, deposit])
    assert state.positions == {7: 2}
    assert state.position_costs == {7: Decimal(1000)}

    consolidation = models.CorporateAction(
        asset_id=7,
        kind='consolidation',
        before_quantity=2,
        after_quantity=1,
        lot_size=10,
        occurred_at=datetime(2026, 1, 3, tzinfo=UTC),
        order_key=3,
    )
    with pytest.raises(ValueError, match='не кратно размеру лота'):
        calculate_portfolio_state([deposit, buy, consolidation])
