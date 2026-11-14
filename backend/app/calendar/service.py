from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..assets.models import Asset
from ..bonds.models import BondPayment
from ..db import begin_write
from ..trades.models import Trade
from .models import CalendarEvent, CorporateAction
from .tinvest import ScheduledEvent


def instrument_quantity_at(
    asset_id: int,
    cutoff: date,
    trades: list[Trade],
    redemptions: list[BondPayment],
    actions: list[CorporateAction] | None = None,
    through: CorporateAction | None = None,
) -> int:
    relevant = [
        operation
        for operation in [*trades, *redemptions, *(actions or [])]
        if operation.asset_id == asset_id
        and operation.occurred_at.astimezone().date() <= cutoff
        and (
            through is None
            or (operation.occurred_at, operation.order_key)
            <= (through.occurred_at, through.order_key)
        )
    ]
    quantity = 0
    for operation in sorted(
        relevant, key=lambda item: (item.occurred_at, item.order_key)
    ):
        if isinstance(operation, Trade):
            quantity += (
                1 if operation.kind == 'buy' else -1
            ) * operation.instrument_quantity
        elif isinstance(operation, BondPayment):
            quantity -= operation.quantity or 0
        else:
            quantity = (
                quantity * operation.after_quantity // operation.before_quantity
            )
    return quantity


def save_scheduled_events(
    session: Session,
    scheduled_events: list[ScheduledEvent],
) -> list[CalendarEvent]:
    if not scheduled_events:
        return []

    begin_write(session)
    source_keys = {item.source_key for item in scheduled_events}
    instrument_uids = {item.instrument_uid for item in scheduled_events}
    assets = {
        asset.instrument_uid: asset
        for asset in session.scalars(
            select(Asset).where(Asset.instrument_uid.in_(instrument_uids))
        )
    }
    existing = {
        event.source_key: event
        for event in session.scalars(
            select(CalendarEvent).where(
                CalendarEvent.source_key.in_(source_keys)
            )
        )
    }

    saved: list[CalendarEvent] = []
    seen_at = datetime.now(UTC)
    for scheduled in scheduled_events:
        asset = assets.get(scheduled.instrument_uid)
        if asset is None:
            raise ValueError('Бумага для события не найдена')
        if scheduled.kind in ('coupon', 'redemption') and asset.kind != 'bond':
            raise ValueError('Выплата по облигации привязана к другой бумаге')
        if scheduled.kind == 'dividend' and asset.kind != 'stock':
            raise ValueError('Дивиденд привязан к другой бумаге')

        event = existing.get(scheduled.source_key)
        if event is None:
            event = CalendarEvent(
                source='tinvest',
                source_key=scheduled.source_key,
                asset_id=asset.id,
                kind=scheduled.kind,
                payment_date=scheduled.payment_date,
                record_date=scheduled.record_date,
                expected_amount_per_instrument=(
                    scheduled.expected_amount_per_instrument
                ),
                last_seen_at=seen_at,
            )
            session.add(event)
            existing[scheduled.source_key] = event
        else:
            if event.asset_id != asset.id or event.kind != scheduled.kind:
                raise ValueError('Источник изменил бумагу или вид события')
            event.payment_date = scheduled.payment_date
            event.record_date = scheduled.record_date
            event.expected_amount_per_instrument = (
                scheduled.expected_amount_per_instrument
            )
            event.last_seen_at = seen_at
        saved.append(event)

    session.flush()
    return saved
