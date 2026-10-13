import os
from dataclasses import dataclass

from t_tech.invest import Client, InstrumentIdType, InstrumentType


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


def search_instruments(query: str) -> list[InstrumentCandidate]:
    query = query.strip()
    if len(query) < 2:
        return []

    found: list[InstrumentCandidate] = []

    with Client(os.environ["TINVEST_TOKEN"]) as client:
        for api_kind, our_kind in (
            (InstrumentType.INSTRUMENT_TYPE_SHARE, "stock"),
            (InstrumentType.INSTRUMENT_TYPE_ETF, "fund"),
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
            item.class_code not in ("TQBR", "TQTF"),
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

    if instrument.instrument_kind == InstrumentType.INSTRUMENT_TYPE_SHARE:
        kind = "stock"
    elif instrument.instrument_kind == InstrumentType.INSTRUMENT_TYPE_ETF:
        kind = "fund"
    else:
        raise ValueError("Данный вид бумаги не поддерживается")

    currency = instrument.currency.lower()
    if currency != "rub":
        raise ValueError("Пока поддерживаются только бумаги с ценой в рублях")
    if instrument.lot <= 0:
        raise ValueError("У бумаги некорректная лотность")

    return InstrumentDetails(
        uid=instrument.uid,
        ticker=instrument.ticker,
        name=instrument.name,
        kind=kind,
        isin=instrument.isin or None,
        class_code=instrument.class_code,
        currency=currency,
        lot=instrument.lot,
    )
