from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..assets.models import Asset
from ..bonds.models import BondPayment
from ..trades.models import Trade
from .models import CalendarEvent
from .tinvest import ScheduledEvent


def instrument_quantity_at(
    asset_id: int,
    cutoff: date,
    trades: list[Trade],
    redemptions: list[BondPayment],
) -> int:
    bought_and_sold = sum(
        (1 if trade.kind == 'buy' else -1) * trade.instrument_quantity
        for trade in trades
        if trade.asset_id == asset_id and trade.occurred_at.date() <= cutoff
    )
    redeemed = sum(
        payment.quantity or 0
        for payment in redemptions
        if payment.asset_id == asset_id
        and payment.occurred_at.date() <= cutoff
    )
    return bought_and_sold - redeemed


def save_scheduled_events(
    session: Session,
    scheduled_events: list[ScheduledEvent],
) -> list[CalendarEvent]:
    if not scheduled_events:
        return []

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
