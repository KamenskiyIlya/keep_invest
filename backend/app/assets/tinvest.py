import os
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from t_tech.invest import Client, InstrumentIdType, InstrumentType
from t_tech.invest.utils import money_to_decimal


@dataclass(frozen=True)
class InstrumentCandidate:
    uid: str
    ticker: str
    name: str
    kind: str
    isin: str | None
    class_code: str
    lot: int


@dataclass(frozen=True)
class InstrumentDetails:
    uid: str
    ticker: str
    name: str
    kind: str
    isin: str | None
    class_code: str
    currency: str
    lot: int
    bond: 'BondDetails | None' = None


@dataclass(frozen=True)
class BondDetails:
    nominal: Decimal
    maturity_date: date | None
    amortization_flag: bool
    indexed_nominal_flag: bool


def search_instruments(query: str) -> list[InstrumentCandidate]:
    query = query.strip()
    if len(query) < 2:
        return []

    found: list[InstrumentCandidate] = []

    with Client(os.environ["TINVEST_TOKEN"]) as client:
        for api_kind, our_kind in (
            (InstrumentType.INSTRUMENT_TYPE_SHARE, "stock"),
            (InstrumentType.INSTRUMENT_TYPE_ETF, "fund"),
            (InstrumentType.INSTRUMENT_TYPE_BOND, 'bond'),
        ):
            response = client.instruments.find_instrument(
                query=query,
                instrument_kind=api_kind,
            )
            for item in response.instruments:
                found.append(
                    InstrumentCandidate(
                        uid=item.uid,
                        ticker=item.ticker,
                        name=item.name,
                        kind=our_kind,
                        isin=item.isin or None,
                        class_code=item.class_code,
                        lot=item.lot,
                    )
                )

    return sorted(
        found,
        key=lambda item: (
            item.ticker.casefold() != query.casefold(),
            item.class_code not in ('TQBR', 'TQTF', 'TQOB', 'TQCB'),
            item.ticker.casefold(),
            item.uid,
        ),
    )[:20]


def get_instrument_details(uid: str) -> InstrumentDetails:
    with Client(os.environ["TINVEST_TOKEN"]) as client:
        response = client.instruments.get_instrument_by(
            id_type=InstrumentIdType.INSTRUMENT_ID_TYPE_UID,
            id=uid,
        )
        instrument = response.instrument
        bond_response = (
            client.instruments.bond_by(
                id_type=InstrumentIdType.INSTRUMENT_ID_TYPE_UID, id=uid
            )
            if instrument.instrument_kind
            == InstrumentType.INSTRUMENT_TYPE_BOND
            else None
        )
        asset_bond = (
            client.instruments.get_asset_by(
                id=bond_response.instrument.asset_uid
            ).asset.security.bond
            if bond_response and bond_response.instrument.asset_uid
            else None
        )

    if instrument.instrument_kind == InstrumentType.INSTRUMENT_TYPE_SHARE:
        kind = "stock"
    elif instrument.instrument_kind == InstrumentType.INSTRUMENT_TYPE_ETF:
        kind = "fund"
    elif instrument.instrument_kind == InstrumentType.INSTRUMENT_TYPE_BOND:
        kind = 'bond'
    else:
        raise ValueError("Данный вид бумаги не поддерживается")

    currency = instrument.currency.lower()
    if currency != "rub":
        raise ValueError("Пока поддерживаются только бумаги с ценой в рублях")
    if instrument.lot <= 0:
        raise ValueError("У бумаги некорректная лотность")

    bond_details = None
    if bond_response:
        bond = bond_response.instrument
        nominal = money_to_decimal(bond.nominal)
        if bond.nominal.currency.lower() != 'rub' or nominal <= 0:
            raise ValueError(
                'Пока поддерживаются облигации с номиналом в рублях'
            )
        if not asset_bond:
            raise ValueError('Не удалось проверить условия выпуска облигации')
        if (
            bond.amortization_flag
            or asset_bond.amortization_flag
            or asset_bond.indexed_nominal_flag
        ):
            raise ValueError(
                'Амортизируемые и индексируемые облигации пока не поддерживаются'
            )
        bond_details = BondDetails(
            nominal=nominal,
            maturity_date=bond.maturity_date.date()
            if bond.maturity_date
            else None,
            amortization_flag=bond.amortization_flag,
            indexed_nominal_flag=asset_bond.indexed_nominal_flag,
        )

    return InstrumentDetails(
        uid=instrument.uid,
        ticker=instrument.ticker,
        name=instrument.name,
        kind=kind,
        isin=instrument.isin or None,
        class_code=instrument.class_code,
        currency=currency,
        lot=instrument.lot,
        bond=bond_details,
    )
