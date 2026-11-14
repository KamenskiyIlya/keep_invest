import logging
import os
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from t_tech.invest import Client, InstrumentIdType
from t_tech.invest.exceptions import RequestError
from t_tech.invest.schemas import LastPriceType
from t_tech.invest.utils import money_to_decimal, quotation_to_decimal

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class CurrentPrice:
    instrument_uid: str
    price: Decimal | None
    quoted_at: datetime | None
    nominal: Decimal | None = None
    accrued_interest: Decimal | None = None


def get_last_prices(
    instrument_uids: list[str], bond_uids: list[str] | None = None
) -> dict[str, CurrentPrice]:
    unique_uids = list(set(instrument_uids))
    if not unique_uids:
        return {}

    with Client(os.environ["TINVEST_TOKEN"]) as client:
        response = client.market_data.get_last_prices(
            instrument_id=unique_uids,
            last_price_type=LastPriceType.LAST_PRICE_EXCHANGE,
        )
        prices: dict[str, CurrentPrice] = {}
        for instrument in response.last_prices:
            price = quotation_to_decimal(instrument.price)
            prices[instrument.instrument_uid] = CurrentPrice(
                instrument_uid=instrument.instrument_uid,
                price=price if price > 0 else None,
                quoted_at=instrument.time if price > 0 else None,
            )
        for uid in set(bond_uids or []):
            current_price = prices.get(uid)
            try:
                bond = client.instruments.bond_by(
                    id_type=InstrumentIdType.INSTRUMENT_ID_TYPE_UID, id=uid
                ).instrument
            except RequestError as error:
                logger.warning(
                    'Не удалось получить параметры облигации %s: %s',
                    uid, error.code,
                )
                continue
            if bond.nominal.currency.lower() != 'rub':
                continue
            prices[uid] = CurrentPrice(
                instrument_uid=uid,
                price=current_price.price if current_price else None,
                quoted_at=current_price.quoted_at if current_price else None,
                nominal=money_to_decimal(bond.nominal),
                accrued_interest=money_to_decimal(bond.aci_value),
            )
    return prices
