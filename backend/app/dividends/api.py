from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..assets.models import Asset
from ..db import get_db_session
from ..operations.service import (
    calculate_portfolio_state,
    load_portfolio_operations,
)
from ..portfolios.models import Portfolio
from ..trades.models import Trade
from .models import DividendPayment
from .schemas import DividendPaymentCreate, DividendPaymentRead

router = APIRouter(prefix='/api/portfolios/{portfolio_id}', tags=['dividends'])
session_depends = Annotated[Session, Depends(get_db_session)]


def validate_dividend(
    session: Session, portfolio_id: int, body: DividendPaymentCreate
) -> None:
    asset = session.get(Asset, body.asset_id)
    if not asset or asset.kind != 'stock':
        raise HTTPException(status_code=422, detail='Акция не найдена')

    prior_buy = session.scalar(
        select(Trade.id)
        .where(
            Trade.portfolio_id == portfolio_id,
            Trade.asset_id == body.asset_id,
            Trade.kind == 'buy',
            Trade.occurred_at <= body.occurred_at,
        )
        .limit(1)
    )
    if not prior_buy:
        raise HTTPException(
            status_code=422,
            detail='Сначала добавьте покупку этой акции в портфель',
        )


def check_portfolio_history(session: Session, portfolio_id: int) -> None:
    try:
        calculate_portfolio_state(
            load_portfolio_operations(session, portfolio_id)
        )
    except ValueError as error:
        session.rollback()
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.get('/dividends', response_model=list[DividendPaymentRead])
def get_dividends(
    portfolio_id: int, session: session_depends
) -> list[DividendPayment]:
    if not session.get(Portfolio, portfolio_id):
        raise HTTPException(status_code=404, detail='Портфель не найден')
    return list(
        session.scalars(
            select(DividendPayment)
            .where(DividendPayment.portfolio_id == portfolio_id)
            .order_by(DividendPayment.occurred_at, DividendPayment.order_key)
        ).all()
    )


@router.post('/dividends', response_model=DividendPaymentRead, status_code=201)
def create_dividend(
    portfolio_id: int, body: DividendPaymentCreate, session: session_depends
) -> DividendPayment:
    portfolio = session.scalar(
        select(Portfolio).where(Portfolio.id == portfolio_id).with_for_update()
    )
    if not portfolio:
        raise HTTPException(status_code=404, detail='Портфель не найден')
    validate_dividend(session, portfolio_id, body)

    payment = DividendPayment(
        portfolio_id=portfolio_id,
        asset_id=body.asset_id,
        amount=body.amount,
        tax_withheld=body.tax_withheld,
        occurred_at=body.occurred_at,
        comment=body.comment,
    )
    session.add(payment)
    session.flush()
    session.expire(payment, ['occurred_at'])
    check_portfolio_history(session, portfolio_id)
    session.commit()
    session.refresh(payment)
    return payment


@router.put('/dividends/{payment_id}', response_model=DividendPaymentRead)
def update_dividend(
    portfolio_id: int,
    payment_id: int,
    body: DividendPaymentCreate,
    session: session_depends,
) -> DividendPayment:
    portfolio = session.scalar(
        select(Portfolio).where(Portfolio.id == portfolio_id).with_for_update()
    )
    if not portfolio:
        raise HTTPException(status_code=404, detail='Портфель не найден')
    payment = session.scalar(
        select(DividendPayment).where(
            DividendPayment.id == payment_id,
            DividendPayment.portfolio_id == portfolio_id,
        )
    )
    if not payment:
        raise HTTPException(status_code=404, detail='Дивиденд не найден')
    validate_dividend(session, portfolio_id, body)

    if payment.asset_id != body.asset_id:
        payment.calendar_event_id = None
    payment.asset_id = body.asset_id
    payment.amount = body.amount
    payment.tax_withheld = body.tax_withheld
    payment.occurred_at = body.occurred_at
    payment.comment = body.comment
    session.flush()
    session.expire(payment, ['occurred_at'])
    check_portfolio_history(session, portfolio_id)
    session.commit()
    session.refresh(payment)
    return payment


@router.delete('/dividends/{payment_id}', status_code=204)
def delete_dividend(
    portfolio_id: int, payment_id: int, session: session_depends
) -> None:
    portfolio = session.scalar(
        select(Portfolio).where(Portfolio.id == portfolio_id).with_for_update()
    )
    if not portfolio:
        raise HTTPException(status_code=404, detail='Портфель не найден')
    payment = session.scalar(
        select(DividendPayment).where(
            DividendPayment.id == payment_id,
            DividendPayment.portfolio_id == portfolio_id,
        )
    )
    if not payment:
        raise HTTPException(status_code=404, detail='Дивиденд не найден')

    session.delete(payment)
    session.flush()
    check_portfolio_history(session, portfolio_id)
    session.commit()
