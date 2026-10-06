import os
from dataclasses import dataclass

from t_tech.invest import Client, InstrumentType


@dataclass(frozen=True)
class InstrumentCandidate:
    uid: str
    ticker: str
    name: str
    kind: str
    class_code: str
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
