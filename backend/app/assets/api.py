from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from grpc import StatusCode
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from t_tech.invest.exceptions import RequestError

from ..bonds.models import Bond
from ..db import begin_write, get_db_session
from .models import Asset
from .schemas import AssetCreate, AssetRead, InstrumentSearchRead
from .tinvest import (
    InstrumentCandidate,
    get_instrument_details,
    search_instruments,
)

router = APIRouter(
    prefix='/api/assets',
    tags=[
        'assets',
    ],
)

session_depends = Annotated[Session, Depends(get_db_session)]


@router.get('/search', response_model=list[InstrumentSearchRead])
def search_assets(
    q: Annotated[str, Query(min_length=1, max_length=100)],
) -> list[InstrumentCandidate]:
    return search_instruments(q)


@router.get('', response_model=list[AssetRead])
def get_assets(session: session_depends) -> list[Asset]:
    query = select(Asset).order_by(Asset.id)
    return list(session.scalars(query).all())


@router.post('', response_model=AssetRead, status_code=201)
def get_or_create_asset(
    data: AssetCreate,
    response: Response,
    session: session_depends,
) -> Asset:
    uid = str(data.uid)

    existing = session.scalar(select(Asset).where(Asset.instrument_uid == uid))
    if existing:
        response.status_code = 200
        return existing

    try:
        details = get_instrument_details(uid)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except RequestError as error:
        if error.code == StatusCode.NOT_FOUND:
            raise HTTPException(
                status_code=404,
                detail='Инструмент не найден',
            ) from error
        raise HTTPException(
            status_code=502,
            detail='Не удалось получить данные от T-Invest',
        ) from error

    begin_write(session)
    existing = session.scalar(select(Asset).where(Asset.instrument_uid == uid))
    if existing:
        response.status_code = 200
        return existing

    asset = Asset(
        instrument_uid=details.uid,
        ticker=details.ticker,
        name=details.name,
        kind=details.kind,
        isin=details.isin,
        class_code=details.class_code,
        currency=details.currency,
        lot=details.lot,
    )
    if details.bond:
        asset.bond = Bond(
            nominal=details.bond.nominal,
            maturity_date=details.bond.maturity_date,
            amortization_flag=details.bond.amortization_flag,
            indexed_nominal_flag=details.bond.indexed_nominal_flag,
        )
    session.add(asset)

    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        existing = session.scalar(
            select(Asset).where(Asset.instrument_uid == uid)
        )
        if not existing:
            raise
        response.status_code = 200
        return existing

    session.refresh(asset)
    return asset
