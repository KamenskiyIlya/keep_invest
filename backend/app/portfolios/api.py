from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from t_tech.invest.exceptions import RequestError

from ..assets.models import Asset
from ..db import get_db_session
from ..operations.service import (
    calculate_invested_amount,
    calculate_portfolio_state,
    load_portfolio_operations,
)
from ..prices.tinvest import get_last_prices
from .models import Portfolio
from .schemas import (
    PortfolioCreate,
    PortfolioRead,
    PortfolioStateRead,
    PortfolioValuationRead,
    PositionRead,
)
from .service import PortfolioValuation, calculate_portfolio_valuation

router = APIRouter(
    prefix='/api',
    tags=[
        'portfolios',
    ],
)
session_depends = Annotated[Session, Depends(get_db_session)]


@router.get('/portfolios', response_model=list[PortfolioRead])
def get_portfolios(session: session_depends) -> list[Portfolio]:
    query = select(Portfolio).order_by(Portfolio.id)
    return list(session.scalars(query).all())


@router.post('/portfolios', response_model=PortfolioRead, status_code=201)
def create_portfolio(
    data: PortfolioCreate, session: session_depends
) -> Portfolio:
    portfolio = Portfolio(name=data.name)
    session.add(portfolio)
    session.commit()
    session.refresh(portfolio)
    return portfolio


@router.get(
    '/portfolios/{portfolio_id}/state',
    response_model=PortfolioStateRead,
)
def get_portfolio_state(
    portfolio_id: int,
    session: session_depends,
) -> PortfolioStateRead:
    if not session.get(Portfolio, portfolio_id):
        raise HTTPException(status_code=404, detail='Портфель не найден')

    operations = load_portfolio_operations(session, portfolio_id)
    state = calculate_portfolio_state(operations)

    positions = [
        PositionRead(asset_id=asset_id, lot_quantity=lot_quantity)
        for asset_id, lot_quantity in sorted(state.positions.items())
    ]

    return PortfolioStateRead(cash=state.cash, positions=positions)


@router.get(
    '/portfolios/{portfolio_id}/valuation',
    response_model=PortfolioValuationRead,
)
def get_portfolio_valuation(
    portfolio_id: int,
    session: session_depends,
) -> PortfolioValuation:
    if not session.get(Portfolio, portfolio_id):
        raise HTTPException(status_code=404, detail='Портфель не найден')

    operations = load_portfolio_operations(session, portfolio_id)
    state = calculate_portfolio_state(operations)

    asset_ids = list(state.positions)
    assets = list(
        session.scalars(select(Asset).where(Asset.id.in_(asset_ids))).all()
    )

    try:
        prices = get_last_prices([asset.instrument_uid for asset in assets])
    except RequestError as error:
        raise HTTPException(
            status_code=502,
            detail='Не удалось получить котировки от T-Invest',
        ) from error

    return calculate_portfolio_valuation(
        state,
        assets,
        prices,
        invested_amount=calculate_invested_amount(operations),
    )
