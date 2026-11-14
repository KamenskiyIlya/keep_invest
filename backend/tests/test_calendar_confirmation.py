from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from app import models
from app.calendar.api import (
    confirm_calendar_event,
    delete_calendar_confirmation,
    get_portfolio_calendar,
)
from app.calendar.models import EventKind
from app.calendar.schemas import CalendarConfirmationCreate
from app.calendar.service import save_scheduled_events
from app.calendar.tinvest import ScheduledEvent
from app.operations.service import (
    calculate_portfolio_state,
    load_portfolio_operations,
)
from fastapi import HTTPException
from sqlalchemy import create_engine, event
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from sqlalchemy.sql.functions import next_value

START = datetime(2026, 11, 1, tzinfo=UTC)


@compiles(next_value, 'sqlite')
def compile_test_sequence(*_args: object, **_kwargs: object) -> str:
    return '100'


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
                    lot=1,
                ),
                models.Asset(
                    id=11,
                    ticker='BOND',
                    name='Облигация',
                    kind='bond',
                    instrument_uid='bond-uid',
                    currency='rub',
                    lot=1,
                    bond=models.Bond(nominal=Decimal('1000.00')),
                ),
            ]
        )
        db_session.flush()
        db_session.add_all(
            [
                models.CashOperation(
                    portfolio_id=1,
                    kind='deposit',
                    amount=Decimal('10000.00'),
                    commission=Decimal(0),
                    occurred_at=START,
                    order_key=1,
                ),
                models.Trade(
                    portfolio_id=1,
                    asset_id=10,
                    kind='buy',
                    lot_quantity=2,
                    lot_size=1,
                    price_per_instrument=Decimal(100),
                    commission=Decimal(0),
                    occurred_at=START + timedelta(hours=1),
                    order_key=2,
                ),
                models.Trade(
                    portfolio_id=1,
                    asset_id=11,
                    kind='buy',
                    lot_quantity=1,
                    lot_size=1,
                    price_per_instrument=Decimal(1000),
                    commission=Decimal(0),
                    occurred_at=START + timedelta(hours=2),
                    order_key=3,
                ),
            ]
        )
        db_session.commit()
        yield db_session
    engine.dispose()


def create_event(
    session: Session, kind: EventKind, asset_uid: str
) -> models.CalendarEvent:
    scheduled = ScheduledEvent(
        source_key=f'tinvest:{kind}:{asset_uid}:test',
        instrument_uid=asset_uid,
        kind=kind,
        payment_date=date(2026, 11, 5),
        record_date=date(2026, 11, 2),
        expected_amount_per_instrument=Decimal('50.00'),
    )
    saved = save_scheduled_events(session, [scheduled])[0]
    session.commit()
    return saved


def confirmation(amount: str, quantity: int | None = None, tax: str = '0'):
    return CalendarConfirmationCreate(
        amount=Decimal(amount),
        tax_withheld=Decimal(tax),
        occurred_at=START + timedelta(days=5),
        quantity=quantity,
    )


def test_confirm_dividend_uses_actual_amount_and_rejects_duplicate(
    session: Session, monkeypatch,
):
    event_row = create_event(session, 'dividend', 'stock-uid')
    payment = confirm_calendar_event(
        1, event_row.id, confirmation('87.50', tax='12.50'), session
    )

    assert isinstance(payment, models.DividendPayment)
    assert payment.calendar_event_id == event_row.id
    assert payment.amount == Decimal('87.50')
    assert payment.tax_withheld == Decimal('12.50')
    assert payment.gross_amount == Decimal('100.00')
    assert calculate_portfolio_state(
        load_portfolio_operations(session, 1)
    ).cash == Decimal('8887.50')
    monkeypatch.delenv('TINVEST_TOKEN', raising=False)
    calendar = get_portfolio_calendar(
        1, date(2026, 11, 1), date(2026, 12, 1), session
    )
    assert calendar.events[0].status == 'received'
    assert calendar.events[0].received_amount == Decimal('87.50')
    assert calendar.events[0].tax_withheld == Decimal('12.50')

    with pytest.raises(HTTPException) as duplicate:
        confirm_calendar_event(1, event_row.id, confirmation('87.50'), session)
    assert duplicate.value.status_code == 409
    assert len(session.query(models.DividendPayment).all()) == 1


def test_confirm_coupon(session: Session):
    coupon = create_event(session, 'coupon', 'bond-uid')
    coupon_payment = confirm_calendar_event(
        1, coupon.id, confirmation('40.25'), session
    )
    assert isinstance(coupon_payment, models.BondPayment)
    assert coupon_payment.kind == 'coupon'
    assert coupon_payment.quantity is None
    assert coupon_payment.calendar_event_id == coupon.id


def test_confirmation_requires_quantity_only_for_redemption(session: Session):
    coupon = create_event(session, 'coupon', 'bond-uid')
    with pytest.raises(HTTPException) as coupon_quantity:
        confirm_calendar_event(
            1, coupon.id, confirmation('40.25', quantity=1), session
        )
    assert coupon_quantity.value.status_code == 422

    redemption = create_event(session, 'redemption', 'bond-uid')
    with pytest.raises(HTTPException) as missing_quantity:
        confirm_calendar_event(1, redemption.id, confirmation('1000.00'), session)
    assert missing_quantity.value.status_code == 422


def test_redemption_removes_position_and_rejects_excess_quantity(
    session: Session,
):
    event_row = create_event(session, 'redemption', 'bond-uid')
    with pytest.raises(HTTPException) as excessive:
        confirm_calendar_event(
            1, event_row.id, confirmation('2000.00', quantity=2), session
        )
    assert excessive.value.status_code == 409
    assert session.query(models.BondPayment).count() == 0

    payment = confirm_calendar_event(
        1, event_row.id, confirmation('1000.00', quantity=1), session
    )
    assert isinstance(payment, models.BondPayment)
    assert payment.kind == 'redemption'
    assert payment.quantity == 1
    assert payment.calendar_event_id == event_row.id
    assert (
        11
        not in calculate_portfolio_state(
            load_portfolio_operations(session, 1)
        ).positions
    )


def test_confirmation_requires_eligible_asset_and_supported_kind(
    session: Session,
):
    event_row = create_event(session, 'dividend', 'stock-uid')
    with pytest.raises(HTTPException) as other_portfolio:
        confirm_calendar_event(2, event_row.id, confirmation('50.00'), session)
    assert other_portfolio.value.status_code == 422

    with pytest.raises(HTTPException) as missing_event:
        confirm_calendar_event(1, 999, confirmation('50.00'), session)
    assert missing_event.value.status_code == 404

    event_row.kind = 'split'
    session.commit()
    with pytest.raises(HTTPException) as unsupported:
        confirm_calendar_event(1, event_row.id, confirmation('50.00'), session)
    assert unsupported.value.status_code == 422


def test_cancel_confirmation_deletes_edited_payment(session: Session):
    event_row = create_event(session, 'dividend', 'stock-uid')
    payment = confirm_calendar_event(
        1, event_row.id, confirmation('50.00'), session
    )
    payment.amount = Decimal('55.00')
    session.commit()

    delete_calendar_confirmation(1, event_row.id, session)
    assert session.get(models.DividendPayment, payment.id) is None
    assert session.get(models.CalendarEvent, event_row.id) is not None
    with pytest.raises(HTTPException) as missing:
        delete_calendar_confirmation(1, event_row.id, session)
    assert missing.value.status_code == 404


def test_cancel_confirmation_keeps_payment_needed_by_later_trade(
    session: Session,
):
    event_row = create_event(session, 'dividend', 'stock-uid')
    payment = confirm_calendar_event(
        1, event_row.id, confirmation('100.00'), session
    )
    session.add(
        models.Trade(
            portfolio_id=1,
            asset_id=10,
            kind='buy',
            lot_quantity=89,
            lot_size=1,
            price_per_instrument=Decimal('100.00'),
            commission=Decimal(0),
            occurred_at=START + timedelta(days=7),
            order_key=4,
        )
    )
    session.commit()

    with pytest.raises(HTTPException) as conflict:
        delete_calendar_confirmation(1, event_row.id, session)
    assert conflict.value.status_code == 409
    assert session.get(models.DividendPayment, payment.id) is not None
