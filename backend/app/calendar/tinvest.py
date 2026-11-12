import os
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Literal

from t_tech.invest import Client
from t_tech.invest.schemas import EventType, GetBondEventsRequest
from t_tech.invest.utils import money_to_decimal

from .models import EventKind


@dataclass(frozen=True)
class CalendarInstrument:
    uid: str
    kind: Literal['bond', 'stock']


@dataclass(frozen=True)
class ScheduledEvent:
    source_key: str
    instrument_uid: str
    kind: EventKind
    payment_date: date
    record_date: date | None
    expected_amount_per_instrument: Decimal | None


def load_scheduled_events(
    instruments: list[CalendarInstrument],
    from_: datetime,
    to: datetime,
) -> list[ScheduledEvent]:
    if from_.tzinfo is None or to.tzinfo is None or from_ >= to:
        raise ValueError('Нужен непустой период с часовым поясом')
    if not instruments:
        return []

    events: dict[str, ScheduledEvent] = {}
    lookup_from = from_ - timedelta(days=366)

    with Client(os.environ['TINVEST_TOKEN']) as client:
        for instrument in instruments:
            if instrument.kind == 'bond':
                response = client.instruments.get_bond_events(
                    GetBondEventsRequest(
                        instrument_id=instrument.uid,
                        from_=lookup_from,
                        to=to,
                    )
                )
                for event in response.events:
                    if event.event_type == EventType.EVENT_TYPE_CPN:
                        kind: EventKind = 'coupon'
                    elif event.event_type == EventType.EVENT_TYPE_MTY:
                        if event.operation_type not in ('CM', 'OM'):
                            continue
                        kind = 'redemption'
                    else:
                        continue
                    if not event.pay_date or not from_ <= event.pay_date < to:
                        continue
                    if event.event_number <= 0:
                        continue
                    if (
                        event.pay_one_bond
                        and event.pay_one_bond.currency.lower() != 'rub'
                    ):
                        continue
                    source_key = (
                        f'tinvest:bond:{instrument.uid}:'
                        f'{int(event.event_type)}:{event.event_number}'
                    )
                    events[source_key] = ScheduledEvent(
                        source_key=source_key,
                        instrument_uid=instrument.uid,
                        kind=kind,
                        payment_date=event.pay_date.date(),
                        record_date=event.fix_date.date()
                        if event.fix_date
                        else None,
                        expected_amount_per_instrument=(
                            money_to_decimal(event.pay_one_bond)
                            if event.pay_one_bond
                            else None
                        ),
                    )
            else:
                response = client.instruments.get_dividends(
                    instrument_id=instrument.uid,
                    from_=lookup_from,
                    to=to,
                )
                for dividend in response.dividends:
                    if (
                        not dividend.payment_date
                        or not from_ <= dividend.payment_date < to
                        or not dividend.record_date
                        or dividend.dividend_type == 'Cancelled'
                    ):
                        continue
                    if (
                        dividend.dividend_net
                        and dividend.dividend_net.currency.lower() != 'rub'
                    ):
                        continue
                    declared = (
                        dividend.declared_date.date().isoformat()
                        if dividend.declared_date
                        else 'unknown'
                    )
                    source_key = (
                        f'tinvest:dividend:{instrument.uid}:'
                        f'{dividend.record_date.date().isoformat()}:{declared}'
                    )
                    events[source_key] = ScheduledEvent(
                        source_key=source_key,
                        instrument_uid=instrument.uid,
                        kind='dividend',
                        payment_date=dividend.payment_date.date(),
                        record_date=dividend.record_date.date(),
                        expected_amount_per_instrument=(
                            money_to_decimal(dividend.dividend_net)
                            if dividend.dividend_net
                            else None
                        ),
                    )

    return sorted(
        events.values(),
        key=lambda event: (event.payment_date, event.source_key),
    )
