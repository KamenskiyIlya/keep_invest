import os
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from t_tech.invest import Client
from t_tech.invest.schemas import LastPriceType
from t_tech.invest.utils import quotation_to_decimal


@dataclass(frozen=True)
class CurrentPrice:
    instrument_uid: str
    price: Decimal
    quoted_at: datetime


def get_last_prices(instrument_uids: list[str]) -> dict[str, CurrentPrice]:
    unique_uids = list(set(instrument_uids))
    if not unique_uids:
        return {}

    with Client(os.environ["TINVEST_TOKEN"]) as client:
        response = client.market_data.get_last_prices(
            instrument_id=unique_uids,
            last_price_type=LastPriceType.LAST_PRICE_EXCHANGE,
        )

    return {
        instrument.instrument_uid: CurrentPrice(
            instrument_uid=instrument.instrument_uid,
            price=quotation_to_decimal(instrument.price),
            quoted_at=instrument.time,
        )
        for instrument in response.last_prices
    }
