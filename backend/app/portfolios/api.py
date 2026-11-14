from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session
from t_tech.invest.exceptions import RequestError

from ..assets.models import Asset
from ..bonds.models import BondPayment
from ..calendar.models import CorporateAction
from ..cash_operations.models import CashOperation
from ..db import begin_write, get_db_session
from ..dividends.models import DividendPayment
from ..operations.service import (
    calculate_invested_amount,
    calculate_portfolio_state,
    load_portfolio_operations,
)
from ..prices.tinvest import get_last_prices
from ..trades.models import Trade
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
    begin_write(session)
    portfolio = Portfolio(name=data.name)
    session.add(portfolio)
    session.commit()
    session.refresh(portfolio)
    return portfolio


@router.patch('/portfolios/{portfolio_id}', response_model=PortfolioRead)
def rename_portfolio(
    portfolio_id: int, data: PortfolioCreate, session: session_depends
) -> Portfolio:
    begin_write(session)
    portfolio = session.get(Portfolio, portfolio_id)
    if portfolio is None:
        raise HTTPException(status_code=404, detail='Портфель не найден')

    portfolio.name = data.name
    session.commit()
    session.refresh(portfolio)
    return portfolio


@router.delete('/portfolios/{portfolio_id}', status_code=204)
def delete_portfolio(portfolio_id: int, session: session_depends) -> None:
    begin_write(session)
    portfolio = session.get(Portfolio, portfolio_id)
    if portfolio is None:
        raise HTTPException(status_code=404, detail='Портфель не найден')

    session.execute(delete(Trade).where(Trade.portfolio_id == portfolio_id))
    session.execute(
        delete(CorporateAction).where(
            CorporateAction.portfolio_id == portfolio_id
        )
    )
    session.execute(
        delete(BondPayment).where(BondPayment.portfolio_id == portfolio_id)
    )
    session.execute(
        delete(DividendPayment).where(
            DividendPayment.portfolio_id == portfolio_id
        )
    )
    session.execute(
        delete(CashOperation).where(CashOperation.portfolio_id == portfolio_id)
    )
    session.delete(portfolio)
    session.commit()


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
        prices = get_last_prices(
            [asset.instrument_uid for asset in assets],
            [asset.instrument_uid for asset in assets if asset.kind == 'bond'],
        )
        prices_unavailable = False
    except RequestError:
        prices = {}
        prices_unavailable = True

    return calculate_portfolio_valuation(
        state,
        assets,
        prices,
        invested_amount=calculate_invested_amount(operations),
        prices_unavailable=prices_unavailable,
        operations=operations,
    )
