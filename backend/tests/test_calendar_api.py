from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal

import pytest
from app import models
from app.calendar import api as calendar_api
from app.calendar.tinvest import ScheduledEvent
from app.main import app
from fastapi import HTTPException
from grpc import StatusCode
from sqlalchemy import create_engine, event
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from sqlalchemy.sql.functions import next_value
from t_tech.invest.exceptions import RequestError


@compiles(next_value, 'sqlite')
def compile_test_sequence(*_args: object, **_kwargs: object) -> str:
    return '1'


@pytest.fixture
def session():
    engine = create_engine('sqlite://', poolclass=StaticPool)

    @event.listens_for(engine, 'connect')
    def enable_foreign_keys(connection, _record):
        connection.execute('PRAGMA foreign_keys=ON')

    models.Base.metadata.create_all(engine)
    with Session(engine) as db_session:
        db_session.add_all(
            [
                models.Portfolio(id=1, name='Первый'),
                models.Portfolio(id=2, name='Второй'),
                models.Asset(
                    id=10,
                    ticker='STOCK',
                    name='Акция',
                    kind='stock',
                    instrument_uid='stock-uid',
                    currency='rub',
                    lot=10,
                ),
            ]
        )
        db_session.commit()
        yield db_session
    engine.dispose()


def add_trade(
    session: Session,
    kind: str,
    quantity: int,
    occurred_on: date,
    order_key: int,
):
    session.add(
        models.Trade(
            portfolio_id=1,
            asset_id=10,
            kind=kind,
            lot_quantity=quantity,
            lot_size=10,
            price_per_instrument=Decimal(100),
            commission=Decimal(0),
            occurred_at=datetime.combine(occurred_on, time.min, UTC),
            order_key=order_key,
        )
    )
    session.commit()


def read_calendar(session: Session, today: date, portfolio_id: int = 1):
    return calendar_api.get_portfolio_calendar(
        portfolio_id,
        today,
        today + timedelta(days=10),
        session,
    )


def test_calendar_refresh_payment_and_cache(session: Session, monkeypatch):
    today = datetime.now(UTC).date()
    add_trade(session, 'buy', 2, today - timedelta(days=1), 1)
    scheduled = ScheduledEvent(
        source_key='tinvest:dividend:stock-uid:test',
        instrument_uid='stock-uid',
        kind='dividend',
        payment_date=today + timedelta(days=5),
        record_date=today + timedelta(days=1),
        expected_amount_per_instrument=Decimal('12.34'),
    )
    monkeypatch.setenv('TINVEST_TOKEN', 'test-token')
    monkeypatch.setattr(
        calendar_api, 'load_scheduled_events', lambda *_args: [scheduled]
    )

    first = read_calendar(session, today)
    assert first.schedule_status == 'fresh'
    event_row = first.events[0]
    assert event_row.instrument_quantity == 20
    assert event_row.expected_total_amount == Decimal('246.80')
    assert event_row.status == 'pending'

    session.add(
        models.DividendPayment(
            portfolio_id=1,
            asset_id=10,
            calendar_event_id=event_row.id,
            amount=Decimal('245.00'),
            occurred_at=datetime.combine(
                today + timedelta(days=5), time.min, UTC
            ),
            order_key=2,
        )
    )
    session.commit()

    confirmed = read_calendar(session, today).events[0]
    assert confirmed.id == event_row.id
    assert confirmed.status == 'received'
    assert confirmed.received_amount == Decimal('245.00')
    assert confirmed.payment_id is not None
    assert read_calendar(session, today, portfolio_id=2).events == []

    def unavailable(*_args):
        raise RequestError(
            StatusCode.UNAVAILABLE, 'T-Invest unavailable', None
        )

    monkeypatch.setattr(calendar_api, 'load_scheduled_events', unavailable)
    cached = read_calendar(session, today)
    assert cached.schedule_status == 'cached'
    assert cached.events[0].id == event_row.id

    monkeypatch.setattr(
        calendar_api, 'load_scheduled_events', lambda *_args: []
    )
    assert len(read_calendar(session, today).events) == 1


def test_calendar_filters_dates_and_validates_query(
    session: Session, monkeypatch
):
    today = datetime.now(UTC).date()
    add_trade(session, 'buy', 1, today - timedelta(days=1), 1)
    scheduled = ScheduledEvent(
        source_key='tinvest:dividend:stock-uid:test',
        instrument_uid='stock-uid',
        kind='dividend',
        payment_date=today + timedelta(days=5),
        record_date=today + timedelta(days=1),
        expected_amount_per_instrument=Decimal('10.00'),
    )
    monkeypatch.setenv('TINVEST_TOKEN', 'test-token')
    monkeypatch.setattr(
        calendar_api, 'load_scheduled_events', lambda *_args: [scheduled]
    )
    assert len(read_calendar(session, today).events) == 1

    add_trade(session, 'sell', 1, today, 2)
    assert read_calendar(session, today).events == []

    with pytest.raises(HTTPException) as missing:
        calendar_api.get_portfolio_calendar(
            999, today, today + timedelta(days=1), session
        )
    assert missing.value.status_code == 404
    with pytest.raises(HTTPException) as invalid:
        calendar_api.get_portfolio_calendar(1, today, today, session)
    assert invalid.value.status_code == 422

    route = app.openapi()['paths']['/api/portfolios/{portfolio_id}/calendar'][
        'get'
    ]
    assert {'portfolio_id', 'from', 'to'} <= {
        parameter['name'] for parameter in route['parameters']
    }


def test_dividend_remains_after_sale_following_record_date(
    session: Session,
    monkeypatch,
):
    today = datetime.now(UTC).date()
    record_date = today - timedelta(days=2)
    add_trade(session, 'buy', 1, record_date - timedelta(days=1), 1)
    add_trade(session, 'sell', 1, record_date + timedelta(days=1), 2)
    scheduled = ScheduledEvent(
        source_key='tinvest:dividend:stock-uid:past',
        instrument_uid='stock-uid',
        kind='dividend',
        payment_date=today + timedelta(days=5),
        record_date=record_date,
        expected_amount_per_instrument=Decimal('5.00'),
    )
    monkeypatch.setenv('TINVEST_TOKEN', 'test-token')
    monkeypatch.setattr(
        calendar_api, 'load_scheduled_events', lambda *_args: [scheduled]
    )

    result = read_calendar(session, today)
    assert len(result.events) == 1
    assert result.events[0].instrument_quantity == 10
    assert result.events[0].expected_total_amount == Decimal('50.00')
