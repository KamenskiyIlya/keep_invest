from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace

from app.calendar import tinvest
from t_tech.invest.schemas import EventType, MoneyValue


def test_schedule_normalizes_bond_and_dividend_events(monkeypatch):
    start = datetime(2026, 11, 1, tzinfo=UTC)
    end = datetime(2026, 12, 1, tzinfo=UTC)
    coupon_date = datetime(2026, 11, 12, tzinfo=UTC)
    record_date = datetime(2026, 10, 25, tzinfo=UTC)
    declared_date = datetime(2026, 9, 1, tzinfo=UTC)
    requests = []

    class FakeInstruments:
        def get_bond_events(self, request):
            requests.append(request)
            return SimpleNamespace(
                events=[
                    SimpleNamespace(
                        event_type=EventType.EVENT_TYPE_CPN,
                        event_number=3,
                        pay_date=coupon_date,
                        fix_date=record_date,
                        operation_type='Фиксированный',
                        pay_one_bond=MoneyValue(
                            currency='rub', units=30, nano=500000000
                        ),
                    ),
                    SimpleNamespace(
                        event_type=EventType.EVENT_TYPE_MTY,
                        event_number=1,
                        pay_date=coupon_date,
                        fix_date=record_date,
                        operation_type='OA',
                        pay_one_bond=MoneyValue(
                            currency='rub', units=100, nano=0
                        ),
                    ),
                    SimpleNamespace(
                        event_type=EventType.EVENT_TYPE_MTY,
                        event_number=2,
                        pay_date=coupon_date,
                        fix_date=record_date,
                        operation_type='CM',
                        pay_one_bond=MoneyValue(
                            currency='rub', units=1000, nano=0
                        ),
                    ),
                ]
            )

        def get_dividends(self, *, instrument_id, from_, to):
            assert instrument_id == 'stock-uid'
            assert from_ < record_date < start
            assert to == end
            return SimpleNamespace(
                dividends=[
                    SimpleNamespace(
                        payment_date=coupon_date,
                        record_date=record_date,
                        declared_date=declared_date,
                        dividend_type='',
                        dividend_net=MoneyValue(
                            currency='rub', units=12, nano=0
                        ),
                    ),
                    SimpleNamespace(
                        payment_date=coupon_date,
                        record_date=record_date,
                        declared_date=declared_date,
                        dividend_type='Cancelled',
                        dividend_net=MoneyValue(
                            currency='rub', units=12, nano=0
                        ),
                    ),
                ]
            )

    class FakeClient:
        def __init__(self, token):
            assert token == 'test-token'
            self.instruments = FakeInstruments()

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

    monkeypatch.setenv('TINVEST_TOKEN', 'test-token')
    monkeypatch.setattr(tinvest, 'Client', FakeClient)

    events = tinvest.load_scheduled_events(
        [
            tinvest.CalendarInstrument('bond-uid', 'bond'),
            tinvest.CalendarInstrument('stock-uid', 'stock'),
        ],
        start,
        end,
    )

    assert [event.kind for event in events] == [
        'coupon',
        'redemption',
        'dividend',
    ]
    assert [event.expected_amount_per_instrument for event in events] == [
        Decimal('30.5'),
        Decimal(1000),
        Decimal(12),
    ]
    assert events[0].source_key == 'tinvest:bond:bond-uid:1:3'
    assert events[1].source_key == 'tinvest:bond:bond-uid:3:2'
    assert events[2].source_key == (
        'tinvest:dividend:stock-uid:2026-10-25:2026-09-01'
    )
    assert requests[0].instrument_id == 'bond-uid'
    assert requests[0].from_ < record_date


def test_empty_portfolio_does_not_request_token():
    start = datetime(2026, 11, 1, tzinfo=UTC)
    end = datetime(2026, 12, 1, tzinfo=UTC)
    assert tinvest.load_scheduled_events([], start, end) == []
