from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db_session
from ..models import Portfolio
from ..schemas import PortfolioCreate, PortfolioRead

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
