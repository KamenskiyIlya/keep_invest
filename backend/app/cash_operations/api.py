from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db_session
from ..portfolios.models import Portfolio
from .models import CashOperation
from .schemas import CashBalanceRead, CashOperationCreate, CashOperationRead
from .service import calculate_cash_balance

router = APIRouter(
    prefix='/api/portfolios/{portfolio_id}',
    tags=['cash operations'],
)

session_depends = Annotated[Session, Depends(get_db_session)]


@router.get('/cash-operations', response_model=list[CashOperationRead])
def get_cash_operations(
    portfolio_id: int,
    session: session_depends,
) -> list[CashOperation]:
    if not session.get(Portfolio, portfolio_id):
        raise HTTPException(status_code=404, detail='Портфель не найден')

    query = (
        select(CashOperation)
        .where(CashOperation.portfolio_id == portfolio_id)
        .order_by(CashOperation.occurred_at, CashOperation.order_key)
    )
    return list(session.scalars(query).all())


@router.get('/cash-balance', response_model=CashBalanceRead)
def get_cash_balance(
    portfolio_id: int,
    session: session_depends,
) -> CashBalanceRead:
    if not session.get(Portfolio, portfolio_id):
        raise HTTPException(status_code=404, detail='Портфель не найден')

    query = (
        select(CashOperation)
        .where(CashOperation.portfolio_id == portfolio_id)
        .order_by(CashOperation.occurred_at, CashOperation.order_key)
    )

    balance = calculate_cash_balance(session.scalars(query))
    return CashBalanceRead(balance=balance)


@router.post(
    '/cash-operations', response_model=CashOperationRead, status_code=201
)
def create_cash_operation(
    portfolio_id: int, body: CashOperationCreate, session: session_depends
) -> CashOperation:
    portfolio = session.scalar(
        select(Portfolio).where(Portfolio.id == portfolio_id).with_for_update()
    )
    if not portfolio:
        raise HTTPException(status_code=404, detail='Портфель не найден')

    operation = CashOperation(
        portfolio_id=portfolio_id,
        kind=body.kind,
        amount=body.amount,
        commission=body.commission,
        occurred_at=body.occurred_at,
        comment=body.comment,
    )
    session.add(operation)
    session.flush()

    query = (
        select(CashOperation)
        .where(CashOperation.portfolio_id == portfolio_id)
        .order_by(CashOperation.occurred_at, CashOperation.order_key)
    )

    try:
        calculate_cash_balance(session.scalars(query))
    except ValueError as error:
        session.rollback()
        raise HTTPException(status_code=409, detail=str(error)) from error

    session.commit()
    session.refresh(operation)
    return operation
