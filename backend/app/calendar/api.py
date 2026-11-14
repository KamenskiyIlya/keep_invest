import os
from datetime import UTC, date, datetime, time
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import TypeAdapter
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from t_tech.invest.exceptions import RequestError

from ..assets.models import Asset
from ..bonds.api import validate_bond_payment
from ..bonds.models import BondPayment
from ..bonds.schemas import BondPaymentCreate, BondPaymentRead
from ..db import begin_write, get_db_session
from ..dividends.api import validate_dividend
from ..dividends.models import DividendPayment
from ..dividends.schemas import DividendPaymentCreate, DividendPaymentRead
from ..operations.ordering import allocate_order_key
from ..operations.service import (
    calculate_portfolio_state,
    load_portfolio_operations,
)
from ..portfolios.models import Portfolio
from ..trades.models import Trade
from .models import CalendarEvent, CorporateAction, EventKind
from .schemas import (
    CalendarConfirmationCreate,
    CalendarEventRead,
    CalendarRead,
    CorporateActionCreate,
    CorporateActionRead,
)
from .service import instrument_quantity_at, save_scheduled_events
from .tinvest import CalendarInstrument, load_scheduled_events

router = APIRouter(prefix='/api', tags=['calendar'])
session_depends = Annotated[Session, Depends(get_db_session)]
event_kind_adapter: TypeAdapter[EventKind] = TypeAdapter(EventKind)


def check_portfolio_history(session: Session, portfolio_id: int) -> None:
    try:
        calculate_portfolio_state(
            load_portfolio_operations(session, portfolio_id)
        )
    except ValueError as error:
        session.rollback()
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.post(
    '/portfolios/{portfolio_id}/corporate-actions',
    response_model=CorporateActionRead,
    status_code=201,
)
def create_corporate_action(
    portfolio_id: int,
    body: CorporateActionCreate,
    session: session_depends,
) -> CorporateAction:
    begin_write(session)
    portfolio = session.get(Portfolio, portfolio_id)
    if portfolio is None:
        raise HTTPException(status_code=404, detail='Портфель не найден')
    asset = session.get(Asset, body.asset_id)
    if asset is None or asset.kind != 'stock':
        raise HTTPException(status_code=422, detail='Акция не найдена')
    if (
        session.scalar(
            select(Trade.id)
            .where(
                Trade.portfolio_id == portfolio_id,
                Trade.asset_id == asset.id,
                Trade.lot_size != asset.lot,
            )
            .limit(1)
        )
        is not None
    ):
        raise HTTPException(
            status_code=422,
            detail='Исторический размер лота отличается от текущего',
        )
    if body.occurred_at > datetime.now(UTC):
        raise HTTPException(
            status_code=422, detail='Дата события ещё не наступила'
        )
    if (
        body.kind == 'split' and body.after_quantity <= body.before_quantity
    ) or (
        body.kind == 'consolidation'
        and body.after_quantity >= body.before_quantity
    ):
        raise HTTPException(
            status_code=422, detail='Коэффициент не соответствует виду события'
        )

    action = CorporateAction(
        order_key=allocate_order_key(session),
        portfolio_id=portfolio_id,
        asset_id=asset.id,
        kind=body.kind,
        before_quantity=body.before_quantity,
        after_quantity=body.after_quantity,
        lot_size=asset.lot,
        occurred_at=body.occurred_at,
        comment=body.comment,
    )
    session.add(action)
    try:
        session.flush()
    except IntegrityError as error:
        session.rollback()
        constraint = getattr(
            getattr(error.orig, 'diag', None), 'constraint_name', None
        )
        sqlite_duplicate = 'UNIQUE constraint failed' in str(
            error.orig
        ) and 'corporate_actions.portfolio_id' in str(error.orig)
        if constraint == 'uq_corporate_actions_event' or sqlite_duplicate:
            raise HTTPException(
                status_code=409, detail='Событие уже добавлено'
            ) from error
        raise
    session.expire(action, ['occurred_at'])
    check_portfolio_history(session, portfolio_id)
    session.commit()
    session.refresh(action)
    return action


@router.delete(
    '/portfolios/{portfolio_id}/corporate-actions/{action_id}', status_code=204
)
def delete_corporate_action(
    portfolio_id: int, action_id: int, session: session_depends
) -> None:
    begin_write(session)
    portfolio = session.get(Portfolio, portfolio_id)
    if portfolio is None:
        raise HTTPException(status_code=404, detail='Портфель не найден')
    action = session.scalar(
        select(CorporateAction).where(
            CorporateAction.id == action_id,
            CorporateAction.portfolio_id == portfolio_id,
        )
    )
    if action is None:
        raise HTTPException(status_code=404, detail='Событие не найдено')
    session.delete(action)
    session.flush()
    check_portfolio_history(session, portfolio_id)
    session.commit()


@router.get('/portfolios/{portfolio_id}/calendar', response_model=CalendarRead)
def get_portfolio_calendar(
    portfolio_id: int,
    from_date: Annotated[date, Query(alias='from')],
    to_date: Annotated[date, Query(alias='to')],
    session: session_depends,
) -> CalendarRead:
    if session.get(Portfolio, portfolio_id) is None:
        raise HTTPException(status_code=404, detail='Портфель не найден')
    if from_date >= to_date or (to_date - from_date).days > 366:
        raise HTTPException(
            status_code=422, detail='Период должен быть от 1 до 366 дней'
        )

    trades = list(
        session.scalars(
            select(Trade).where(Trade.portfolio_id == portfolio_id)
        )
    )
    asset_ids = {trade.asset_id for trade in trades if trade.kind == 'buy'}
    if not asset_ids:
        return CalendarRead(schedule_status='fresh', events=[])

    assets = {
        asset.id: asset
        for asset in session.scalars(
            select(Asset).where(
                Asset.id.in_(asset_ids), Asset.kind.in_(('bond', 'stock'))
            )
        )
    }
    if not assets:
        return CalendarRead(schedule_status='fresh', events=[])

    instruments = [
        CalendarInstrument(
            uid=asset.instrument_uid,
            kind='bond' if asset.kind == 'bond' else 'stock',
        )
        for asset in assets.values()
    ]
    schedule_status = 'fresh'
    current_keys: set[str] = set()
    if not os.environ.get('TINVEST_TOKEN'):
        schedule_status = 'cached'
    else:
        try:
            scheduled = load_scheduled_events(
                instruments,
                datetime.combine(from_date, time.min, UTC),
                datetime.combine(to_date, time.min, UTC),
            )
        except RequestError:
            schedule_status = 'cached'
        else:
            save_scheduled_events(session, scheduled)
            session.commit()
            current_keys = {item.source_key for item in scheduled}

    events = list(
        session.scalars(
            select(CalendarEvent)
            .where(
                CalendarEvent.asset_id.in_(assets),
                CalendarEvent.payment_date >= from_date,
                CalendarEvent.payment_date < to_date,
            )
            .order_by(CalendarEvent.payment_date, CalendarEvent.id)
        )
    )
    actions = list(
        session.scalars(
            select(CorporateAction).where(
                CorporateAction.portfolio_id == portfolio_id,
                CorporateAction.asset_id.in_(assets),
            )
        )
    )

    event_ids = {event.id for event in events}
    bond_payments = {
        payment.calendar_event_id: payment
        for payment in session.scalars(
            select(BondPayment).where(
                BondPayment.portfolio_id == portfolio_id,
                BondPayment.calendar_event_id.in_(event_ids),
            )
        )
    }
    dividend_payments = {
        payment.calendar_event_id: payment
        for payment in session.scalars(
            select(DividendPayment).where(
                DividendPayment.portfolio_id == portfolio_id,
                DividendPayment.calendar_event_id.in_(event_ids),
            )
        )
    }
    redemptions = list(
        session.scalars(
            select(BondPayment).where(
                BondPayment.portfolio_id == portfolio_id,
                BondPayment.kind == 'redemption',
                BondPayment.asset_id.in_(assets),
            )
        )
    )

    today = datetime.now().astimezone().date()
    rows: list[CalendarEventRead] = []
    for event in events:
        payment = (
            dividend_payments.get(event.id)
            if event.kind == 'dividend'
            else bond_payments.get(event.id)
        )
        if (
            schedule_status == 'fresh'
            and event.source_key not in current_keys
            and payment is None
        ):
            continue

        cutoff = min(event.record_date or event.payment_date, today)
        quantity = instrument_quantity_at(
            event.asset_id, cutoff, trades, redemptions, actions
        )
        if quantity <= 0 and payment is None:
            continue

        expected_total = (
            (event.expected_amount_per_instrument * quantity).quantize(
                Decimal('0.01'), rounding=ROUND_HALF_UP
            )
            if event.expected_amount_per_instrument is not None
            else None
        )
        asset = assets[event.asset_id]
        rows.append(
            CalendarEventRead(
                id=event.id,
                asset_id=event.asset_id,
                ticker=asset.ticker,
                name=asset.name,
                kind=event_kind_adapter.validate_python(event.kind),
                payment_date=event.payment_date,
                record_date=event.record_date,
                expected_amount_per_instrument=event.expected_amount_per_instrument,
                instrument_quantity=max(quantity, 0),
                expected_total_amount=expected_total,
                status='received' if payment is not None else 'pending',
                payment_id=payment.id if payment is not None else None,
                received_amount=payment.amount
                if payment is not None
                else None,
                tax_withheld=payment.tax_withheld
                if isinstance(payment, DividendPayment)
                else None,
            )
        )

    for action in actions:
        action_date = action.occurred_at.astimezone().date()
        if not from_date <= action_date < to_date:
            continue
        asset = assets[action.asset_id]
        quantity = instrument_quantity_at(
            action.asset_id,
            action_date,
            trades,
            redemptions,
            actions,
            through=action,
        )
        rows.append(
            CalendarEventRead(
                id=action.id,
                asset_id=action.asset_id,
                ticker=asset.ticker,
                name=asset.name,
                kind=action.kind,
                payment_date=action_date,
                record_date=None,
                expected_amount_per_instrument=None,
                instrument_quantity=quantity,
                expected_total_amount=None,
                status='applied',
                payment_id=None,
                received_amount=None,
                before_quantity=action.before_quantity,
                after_quantity=action.after_quantity,
            )
        )

    rows.sort(key=lambda item: (item.payment_date, item.kind, item.id))

    return CalendarRead(schedule_status=schedule_status, events=rows)


@router.post(
    '/portfolios/{portfolio_id}/calendar/{event_id}/confirm',
    response_model=BondPaymentRead | DividendPaymentRead,
    status_code=201,
)
def confirm_calendar_event(
    portfolio_id: int,
    event_id: int,
    body: CalendarConfirmationCreate,
    session: session_depends,
) -> BondPayment | DividendPayment:
    begin_write(session)
    portfolio = session.get(Portfolio, portfolio_id)
    if portfolio is None:
        raise HTTPException(status_code=404, detail='Портфель не найден')

    event = session.get(CalendarEvent, event_id)
    if event is None:
        raise HTTPException(status_code=404, detail='Событие не найдено')
    if event.kind not in ('coupon', 'redemption', 'dividend'):
        raise HTTPException(
            status_code=422,
            detail='Подтверждение этого события не поддерживается',
        )

    existing_bond = session.scalar(
        select(BondPayment.id).where(
            BondPayment.portfolio_id == portfolio_id,
            BondPayment.calendar_event_id == event_id,
        )
    )
    existing_dividend = session.scalar(
        select(DividendPayment.id).where(
            DividendPayment.portfolio_id == portfolio_id,
            DividendPayment.calendar_event_id == event_id,
        )
    )
    if existing_bond is not None or existing_dividend is not None:
        raise HTTPException(status_code=409, detail='Событие уже подтверждено')

    asset = session.get(Asset, event.asset_id)
    if asset is None:
        raise HTTPException(status_code=422, detail='Бумага не найдена')

    trades = list(
        session.scalars(
            select(Trade).where(
                Trade.portfolio_id == portfolio_id,
                Trade.asset_id == event.asset_id,
            )
        )
    )
    redemptions = list(
        session.scalars(
            select(BondPayment).where(
                BondPayment.portfolio_id == portfolio_id,
                BondPayment.asset_id == event.asset_id,
                BondPayment.kind == 'redemption',
            )
        )
    )
    cutoff = min(
        event.record_date or event.payment_date,
        datetime.now(UTC).date(),
    )
    if (
        instrument_quantity_at(event.asset_id, cutoff, trades, redemptions)
        <= 0
    ):
        raise HTTPException(
            status_code=422,
            detail='На дату отсечки этой бумаги не было в портфеле',
        )

    if event.kind == 'dividend':
        if body.quantity is not None:
            raise HTTPException(
                status_code=422,
                detail='Для дивиденда количество не указывается',
            )
        dividend_body = DividendPaymentCreate(
            asset_id=event.asset_id,
            amount=body.amount,
            tax_withheld=body.tax_withheld,
            occurred_at=body.occurred_at,
            comment=body.comment,
        )
        validate_dividend(session, portfolio_id, dividend_body)
        payment: BondPayment | DividendPayment = DividendPayment(
            order_key=allocate_order_key(session),
            portfolio_id=portfolio_id,
            asset_id=event.asset_id,
            calendar_event_id=event.id,
            amount=body.amount,
            tax_withheld=body.tax_withheld,
            occurred_at=body.occurred_at,
            comment=body.comment,
        )
    else:
        if body.tax_withheld:
            raise HTTPException(
                status_code=422,
                detail='Удержанный налог указывается только для дивиденда',
            )
        bond_kind: Literal['coupon', 'redemption'] = (
            'coupon' if event.kind == 'coupon' else 'redemption'
        )
        bond_body = BondPaymentCreate(
            asset_id=event.asset_id,
            kind=bond_kind,
            amount=body.amount,
            quantity=body.quantity,
            occurred_at=body.occurred_at,
            comment=body.comment,
        )
        validate_bond_payment(session, portfolio_id, bond_body)
        payment = BondPayment(
            order_key=allocate_order_key(session),
            portfolio_id=portfolio_id,
            asset_id=event.asset_id,
            calendar_event_id=event.id,
            kind=bond_kind,
            amount=body.amount,
            quantity=body.quantity,
            lot_size=asset.lot if event.kind == 'redemption' else None,
            occurred_at=body.occurred_at,
            comment=body.comment,
        )

    session.add(payment)
    try:
        session.flush()
    except IntegrityError as error:
        session.rollback()
        constraint = getattr(
            getattr(error.orig, 'diag', None), 'constraint_name', None
        )
        sqlite_duplicate = 'UNIQUE constraint failed' in str(
            error.orig
        ) and 'calendar_event_id' in str(error.orig)
        if (
            constraint
            in (
                'uq_bond_payments_portfolio_calendar_event',
                'uq_dividend_payments_portfolio_calendar_event',
            )
            or sqlite_duplicate
        ):
            raise HTTPException(
                status_code=409, detail='Событие уже подтверждено'
            ) from error
        raise
    session.expire(payment, ['occurred_at'])
    check_portfolio_history(session, portfolio_id)

    session.commit()
    session.refresh(payment)
    return payment


@router.delete(
    '/portfolios/{portfolio_id}/calendar/{event_id}/confirmation',
    status_code=204,
)
def delete_calendar_confirmation(
    portfolio_id: int,
    event_id: int,
    session: session_depends,
) -> None:
    begin_write(session)
    portfolio = session.get(Portfolio, portfolio_id)
    if portfolio is None:
        raise HTTPException(status_code=404, detail='Портфель не найден')
    if session.get(CalendarEvent, event_id) is None:
        raise HTTPException(status_code=404, detail='Событие не найдено')

    bond_payment = session.scalar(
        select(BondPayment).where(
            BondPayment.portfolio_id == portfolio_id,
            BondPayment.calendar_event_id == event_id,
        )
    )
    dividend_payment = session.scalar(
        select(DividendPayment).where(
            DividendPayment.portfolio_id == portfolio_id,
            DividendPayment.calendar_event_id == event_id,
        )
    )
    if bond_payment is not None and dividend_payment is not None:
        raise HTTPException(
            status_code=409, detail='Событие связано с несколькими выплатами'
        )
    payment = bond_payment or dividend_payment
    if payment is None:
        raise HTTPException(status_code=404, detail='Подтверждение не найдено')

    session.delete(payment)
    session.flush()
    check_portfolio_history(session, portfolio_id)
    session.commit()
