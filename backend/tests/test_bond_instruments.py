from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace
from typing import Self

import pytest
from app.assets import tinvest
from app.prices import tinvest as price_tinvest
from t_tech.invest import InstrumentType
from t_tech.invest.schemas import MoneyValue, Quotation


class FakeInstruments:
    def __init__(self, indexed: bool) -> None:
        self.indexed = indexed

    def get_instrument_by(self, **_kwargs: object) -> SimpleNamespace:
        return SimpleNamespace(
            instrument=SimpleNamespace(
                instrument_kind=InstrumentType.INSTRUMENT_TYPE_BOND,
                uid='test-uid',
                ticker='TEST',
                name='Тестовая облигация',
                isin='RU0000000000',
                class_code='TQOB',
                currency='rub',
                lot=1,
            )
        )

    def bond_by(self, **_kwargs: object) -> SimpleNamespace:
        return SimpleNamespace(
            instrument=SimpleNamespace(
                asset_uid='test-asset-uid',
                nominal=MoneyValue(currency='rub', units=1000, nano=0),
                aci_value=MoneyValue(currency='rub', units=57, nano=230000000),
                maturity_date=datetime(2030, 1, 1, tzinfo=UTC),
                amortization_flag=False,
            )
        )

    def get_asset_by(self, **_kwargs: object) -> SimpleNamespace:
        return SimpleNamespace(
            asset=SimpleNamespace(
                security=SimpleNamespace(
                    bond=SimpleNamespace(
                        amortization_flag=False,
                        indexed_nominal_flag=self.indexed,
                    )
                )
            )
        )


class FakeClient:
    def __init__(self, indexed: bool) -> None:
        self.instruments = FakeInstruments(indexed)
        self.market_data = SimpleNamespace(
            get_last_prices=lambda **_kwargs: SimpleNamespace(last_prices=[])
        )

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_args: object) -> None:
        return None


def test_plain_bond_details_are_loaded(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv('TINVEST_TOKEN', 'test-token')
    monkeypatch.setattr(tinvest, 'Client', lambda _token: FakeClient(False))

    details = tinvest.get_instrument_details('test-uid')

    assert details.kind == 'bond'
    assert details.bond is not None
    assert details.bond.nominal == 1000
    assert details.bond.maturity_date is not None
    assert details.bond.maturity_date.isoformat() == '2030-01-01'


def test_indexed_bond_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv('TINVEST_TOKEN', 'test-token')
    monkeypatch.setattr(tinvest, 'Client', lambda _token: FakeClient(True))

    with pytest.raises(ValueError, match='Индексируемые|индексируемые'):
        tinvest.get_instrument_details('test-uid')


def test_bond_accrued_interest_is_available_without_last_price(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv('TINVEST_TOKEN', 'test-token')
    monkeypatch.setattr(price_tinvest, 'Client', lambda _token: FakeClient(False))

    prices = price_tinvest.get_last_prices(['test-uid'], ['test-uid'])

    assert prices['test-uid'].price is None
    assert prices['test-uid'].accrued_interest == Decimal('57.23')


def test_zero_last_price_is_treated_as_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class ClientWithZeroPrice(FakeClient):
        def __init__(self) -> None:
            super().__init__(False)
            self.market_data = SimpleNamespace(
                get_last_prices=lambda **_kwargs: SimpleNamespace(
                    last_prices=[
                        SimpleNamespace(
                            instrument_uid='test-uid',
                            price=Quotation(units=0, nano=0),
                            time=datetime(1970, 1, 1, tzinfo=UTC),
                        )
                    ]
                )
            )

    monkeypatch.setenv('TINVEST_TOKEN', 'test-token')
    monkeypatch.setattr(price_tinvest, 'Client', lambda _token: ClientWithZeroPrice())

    price = price_tinvest.get_last_prices(['test-uid'], ['test-uid'])['test-uid']

    assert price.price is None
    assert price.quoted_at is None
    assert price.nominal == Decimal(1000)
    assert price.accrued_interest == Decimal('57.23')


def test_search_prefers_traded_bond_board(monkeypatch: pytest.MonkeyPatch) -> None:
    class SearchClient:
        def __init__(self) -> None:
            self.instruments = SimpleNamespace(find_instrument=self.find_instrument)

        def find_instrument(self, **kwargs: object) -> SimpleNamespace:
            if kwargs['instrument_kind'] != InstrumentType.INSTRUMENT_TYPE_BOND:
                return SimpleNamespace(instruments=[])
            return SimpleNamespace(
                instruments=[
                    SimpleNamespace(
                        uid=uid,
                        ticker='RU000A10AV98',
                        name='МТС 001P-28',
                        isin='RU000A10AV98',
                        class_code=class_code,
                        lot=1,
                    )
                    for uid, class_code in (
                        ('a36-uid', 'A36'),
                        ('tqcb-uid', 'TQCB'),
                    )
                ]
            )

        def __enter__(self) -> Self:
            return self

        def __exit__(self, *_args: object) -> None:
            return None

    monkeypatch.setenv('TINVEST_TOKEN', 'test-token')
    monkeypatch.setattr(tinvest, 'Client', lambda _token: SearchClient())

    matches = tinvest.search_instruments('RU000A10AV98')

    assert [item.class_code for item in matches] == ['TQCB', 'A36']
