from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from app import models
from app.bonds.models import BondPayment
from app.calendar.models import CalendarEvent
from app.calendar.service import save_scheduled_events
from app.calendar.tinvest import ScheduledEvent
from app.dividends.models import DividendPayment
from sqlalchemy import create_engine, event, select
from sqlalchemy.exc import IntegrityError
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

    @event.listens_for(engine, 'connect')
    def enable_foreign_keys(connection, _record):
        connection.execute('PRAGMA foreign_keys=ON')

    models.Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as db_session:
        db_session.add_all(
            [
                models.Portfolio(id=1, name='Первый'),
                models.Portfolio(id=2, name='Второй'),
                models.Asset(
                    id=10,
                    ticker='BOND',
                    name='Облигация',
                    kind='bond',
                    instrument_uid='bond-uid',
                    currency='rub',
                    lot=1,
                ),
                models.Asset(
                    id=11,
                    ticker='STOCK',
                    name='Акция',
                    kind='stock',
                    instrument_uid='stock-uid',
                    currency='rub',
                    lot=1,
                ),
            ]
        )
        db_session.commit()
        yield db_session
    engine.dispose()


def test_schedule_update_keeps_existing_payment(session: Session):
    scheduled = ScheduledEvent(
        source_key='tinvest:bond:bond-uid:1:3',
        instrument_uid='bond-uid',
        kind='coupon',
        payment_date=date(2026, 11, 12),
        record_date=date(2026, 11, 11),
        expected_amount_per_instrument=Decimal('30.50'),
    )
    event_row = save_scheduled_events(session, [scheduled])[0]
    payment = BondPayment(
        portfolio_id=1,
        asset_id=10,
        calendar_event_id=event_row.id,
        kind='coupon',
        amount=Decimal('53.07'),
        quantity=None,
        lot_size=None,
        occurred_at=datetime(2026, 11, 13, tzinfo=UTC),
        order_key=1,
    )
    session.add(payment)
    session.commit()

    revised = ScheduledEvent(
        source_key=scheduled.source_key,
        instrument_uid='bond-uid',
        kind='coupon',
        payment_date=date(2026, 11, 14),
        record_date=date(2026, 11, 11),
        expected_amount_per_instrument=Decimal('31.00'),
    )
    saved = save_scheduled_events(session, [revised])[0]
    session.commit()

    assert saved.id == event_row.id
    stored_event = session.scalar(
        select(CalendarEvent).where(CalendarEvent.id == saved.id)
    )
    assert stored_event is not None
    assert stored_event.payment_date == date(2026, 11, 14)
    assert payment.calendar_event_id == saved.id
    assert payment.amount == Decimal('53.07')


def test_one_event_can_be_confirmed_once_per_portfolio(session: Session):
    event_row = save_scheduled_events(
        session,
        [
            ScheduledEvent(
                source_key='tinvest:dividend:stock-uid:2026-10-25:2026-09-01',
                instrument_uid='stock-uid',
                kind='dividend',
                payment_date=date(2026, 11, 12),
                record_date=date(2026, 10, 25),
                expected_amount_per_instrument=Decimal(12),
            )
        ],
    )[0]
    session.add_all(
        [
            DividendPayment(
                portfolio_id=1,
                asset_id=11,
                calendar_event_id=event_row.id,
                amount=Decimal(12),
                occurred_at=datetime(2026, 11, 12, tzinfo=UTC),
                order_key=1,
            ),
            DividendPayment(
                portfolio_id=2,
                asset_id=11,
                calendar_event_id=event_row.id,
                amount=Decimal(24),
                occurred_at=datetime(2026, 11, 12, tzinfo=UTC),
                order_key=2,
            ),
        ]
    )
    session.commit()

    session.add(
        DividendPayment(
            portfolio_id=1,
            asset_id=11,
            calendar_event_id=event_row.id,
            amount=Decimal(12),
            occurred_at=datetime(2026, 11, 12, tzinfo=UTC),
            order_key=3,
        )
    )
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()


def test_deleting_event_keeps_received_payment(session: Session):
    event_row = save_scheduled_events(
        session,
        [
            ScheduledEvent(
                source_key='tinvest:bond:bond-uid:1:3',
                instrument_uid='bond-uid',
                kind='coupon',
                payment_date=date(2026, 11, 12),
                record_date=None,
                expected_amount_per_instrument=Decimal(30),
            )
        ],
    )[0]
    payment = BondPayment(
        portfolio_id=1,
        asset_id=10,
        calendar_event_id=event_row.id,
        kind='coupon',
        amount=Decimal(30),
        quantity=None,
        lot_size=None,
        occurred_at=datetime(2026, 11, 12, tzinfo=UTC),
        order_key=1,
    )
    session.add(payment)
    session.commit()

    session.delete(event_row)
    session.commit()
    session.refresh(payment)

    assert payment.calendar_event_id is None
    assert payment.amount == Decimal(30)
