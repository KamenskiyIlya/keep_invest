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
from .models import Trade
from .schemas import TradeCreate, TradeRead

router = APIRouter(
    prefix='/api/portfolios/{portfolio_id}',
    tags=['trades'],
)

session_depends = Annotated[Session, Depends(get_db_session)]


@router.get('/trades', response_model=list[TradeRead])
def get_trades(
    portfolio_id: int,
    session: session_depends,
) -> list[Trade]:
    if not session.get(Portfolio, portfolio_id):
        raise HTTPException(status_code=404, detail='Портфель не найден')

    query = (
        select(Trade)
        .where(Trade.portfolio_id == portfolio_id)
        .order_by(Trade.occurred_at, Trade.order_key)
    )

    return list(session.scalars(query).all())


@router.post('/trades', response_model=TradeRead, status_code=201)
def create_trade(
    portfolio_id: int,
    body: TradeCreate,
    session: session_depends,
) -> Trade:
    portfolio = session.scalar(
        select(Portfolio).where(Portfolio.id == portfolio_id).with_for_update()
    )
    if not portfolio:
        raise HTTPException(status_code=404, detail='Портфель не найден')

    asset = session.get(Asset, body.asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail='Актив не найден')

    # Для облигаций нужны процентная котировка и фактическая сумма сделки.
    if asset.kind not in ('stock', 'fund'):
        raise HTTPException(
            status_code=422,
            detail='Сделки с этим видом актива пока не поддерживаются',
        )

    if body.instrument_quantity % asset.lot != 0:
        raise HTTPException(
            status_code=422,
            detail=(
                f'Количество бумаг должно быть кратно размеру лота '
                f'({asset.lot} шт.)'
            ),
        )

    trade = Trade(
        portfolio_id=portfolio_id,
        asset_id=body.asset_id,
        kind=body.kind,
        lot_quantity=body.instrument_quantity // asset.lot,
        lot_size=asset.lot,
        price_per_instrument=body.price_per_instrument,
        commission=body.commission,
        occurred_at=body.occurred_at,
        comment=body.comment,
    )
    session.add(trade)
    session.flush()

    try:
        operations = load_portfolio_operations(session, portfolio_id)
        calculate_portfolio_state(operations)
    except ValueError as error:
        session.rollback()
        raise HTTPException(status_code=409, detail=str(error)) from error

    session.commit()
    session.refresh(trade)

    return trade


@router.delete('/trades/{trade_id}', status_code=204)
def delete_trade(
    portfolio_id: int,
    trade_id: int,
    session: session_depends,
) -> None:
    portfolio = session.scalar(
        select(Portfolio).where(Portfolio.id == portfolio_id).with_for_update()
    )
    if not portfolio:
        raise HTTPException(status_code=404, detail='Портфель не найден')

    trade = session.scalar(
        select(Trade).where(
            Trade.id == trade_id,
            Trade.portfolio_id == portfolio_id,
        )
    )
    if not trade:
        raise HTTPException(status_code=404, detail='Сделка не найдена')

    session.delete(trade)
    session.flush()

    try:
        operations = load_portfolio_operations(session, portfolio_id)
        calculate_portfolio_state(operations)
    except ValueError as error:
        session.rollback()
        raise HTTPException(status_code=409, detail=str(error)) from error

    session.commit()


@router.put('/trades/{trade_id}', response_model=TradeRead)
def update_trade(
    portfolio_id: int,
    trade_id: int,
    body: TradeCreate,
    session: session_depends,
) -> Trade:
    portfolio = session.scalar(
        select(Portfolio).where(Portfolio.id == portfolio_id).with_for_update()
    )
    if not portfolio:
        raise HTTPException(status_code=404, detail='Портфель не найден')

    trade = session.scalar(
        select(Trade).where(
            Trade.id == trade_id,
            Trade.portfolio_id == portfolio_id,
        )
    )
    if not trade:
        raise HTTPException(status_code=404, detail='Сделка не найдена')
    if trade.bond_details is not None:
        raise HTTPException(status_code=422, detail='Для облигации используйте редактирование сделки с облигацией')

    asset = session.get(Asset, body.asset_id)
    if not asset or asset.kind not in ('stock', 'fund'):
        raise HTTPException(status_code=422, detail='Акция или фонд не найдены')
    if body.instrument_quantity % asset.lot != 0:
        raise HTTPException(
            status_code=422,
            detail=f'Количество бумаг должно быть кратно размеру лота ({asset.lot} шт.)',
        )

    trade.asset_id = asset.id
    trade.kind = body.kind
    trade.lot_quantity = body.instrument_quantity // asset.lot
    trade.lot_size = asset.lot
    trade.price_per_instrument = body.price_per_instrument
    trade.gross_amount = None
    trade.commission = body.commission
    trade.occurred_at = body.occurred_at
    trade.comment = body.comment
    session.flush()
    session.expire(trade, ['occurred_at'])

    try:
        calculate_portfolio_state(load_portfolio_operations(session, portfolio_id))
    except ValueError as error:
        session.rollback()
        raise HTTPException(status_code=409, detail=str(error)) from error

    session.commit()
    session.refresh(trade)
    return trade
