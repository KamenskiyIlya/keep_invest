from decimal import ROUND_HALF_UP, Decimal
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
from ..trades.schemas import TradeRead
from .models import BondPayment, BondTradeDetails
from .schemas import BondPaymentCreate, BondPaymentRead, BondTradeCreate

router = APIRouter(prefix='/api/portfolios/{portfolio_id}', tags=['bonds'])
session_depends = Annotated[Session, Depends(get_db_session)]
KOPECK = Decimal('0.01')


def check_portfolio_history(session: Session, portfolio_id: int) -> None:
    try:
        calculate_portfolio_state(
            load_portfolio_operations(session, portfolio_id)
        )
    except ValueError as error:
        session.rollback()
        raise HTTPException(status_code=409, detail=str(error)) from error


def validate_bond_payment(
    session: Session,
    portfolio_id: int,
    body: BondPaymentCreate,
) -> Asset:
    asset = session.get(Asset, body.asset_id)
    if not asset or asset.kind != 'bond' or not asset.bond:
        raise HTTPException(status_code=422, detail='Облигация не найдена')

    prior_trade = session.scalar(
        select(Trade.id)
        .where(
            Trade.portfolio_id == portfolio_id,
            Trade.asset_id == body.asset_id,
            Trade.kind == 'buy',
            Trade.occurred_at <= body.occurred_at,
        )
        .limit(1)
    )
    if not prior_trade:
        raise HTTPException(
            status_code=422,
            detail='Сначала добавьте сделку с этой облигацией в портфель',
        )

    if (body.kind == 'coupon' and body.quantity) or (
        body.kind == 'redemption' and not body.quantity
    ):
        raise HTTPException(
            status_code=422,
            detail='Укажите количество только для погашения',
        )

    if body.quantity and body.quantity % asset.lot != 0:
        raise HTTPException(
            status_code=422,
            detail=f'Количество должно быть кратно размеру лота ({asset.lot} шт.)',
        )

    return asset


def bond_trade_values(
    session: Session, body: BondTradeCreate
) -> tuple[Asset, Decimal, Decimal, Decimal]:
    asset = session.get(Asset, body.asset_id)
    if not asset or asset.kind != 'bond' or not asset.bond:
        raise HTTPException(status_code=422, detail='Облигация не найдена')
    if asset.bond.amortization_flag or asset.bond.indexed_nominal_flag:
        raise HTTPException(
            status_code=422, detail='Этот выпуск пока не поддерживается'
        )
    if body.instrument_quantity % asset.lot != 0:
        raise HTTPException(
            status_code=422,
            detail=f'Количество должно быть кратно размеру лота ({asset.lot} шт.)',
        )

    clean_amount = (
        body.instrument_quantity
        * asset.bond.nominal
        * body.clean_price_percent
        / 100
    ).quantize(KOPECK, rounding=ROUND_HALF_UP)
    gross_amount = (
        body.total_amount - body.commission
        if body.kind == 'buy'
        else body.total_amount + body.commission
    )
    accrued_interest = gross_amount - clean_amount
    if gross_amount <= 0 or accrued_interest < 0:
        raise HTTPException(
            status_code=422,
            detail='Итог сделки меньше чистой цены облигаций с учётом комиссии',
        )
    return asset, gross_amount, accrued_interest, asset.bond.nominal


@router.post('/bond-trades', response_model=TradeRead, status_code=201)
def create_bond_trade(
    portfolio_id: int, body: BondTradeCreate, session: session_depends
) -> Trade:
    portfolio = session.scalar(
        select(Portfolio).where(Portfolio.id == portfolio_id).with_for_update()
    )
    if not portfolio:
        raise HTTPException(status_code=404, detail='Портфель не найден')

    asset, gross_amount, accrued_interest, nominal = bond_trade_values(session, body)

    trade = Trade(
        portfolio_id=portfolio_id,
        asset_id=asset.id,
        kind=body.kind,
        lot_quantity=body.instrument_quantity // asset.lot,
        lot_size=asset.lot,
        price_per_instrument=nominal * body.clean_price_percent / 100,
        gross_amount=gross_amount,
        commission=body.commission,
        occurred_at=body.occurred_at,
        comment=body.comment,
        bond_details=BondTradeDetails(
            clean_price_percent=body.clean_price_percent,
            nominal_at_trade=nominal,
            accrued_interest=accrued_interest,
        ),
    )
    session.add(trade)
    session.flush()
    check_portfolio_history(session, portfolio_id)
    session.commit()
    session.refresh(trade)
    return trade


@router.put('/bond-trades/{trade_id}', response_model=TradeRead)
def update_bond_trade(
    portfolio_id: int,
    trade_id: int,
    body: BondTradeCreate,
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
    if trade.bond_details is None:
        raise HTTPException(status_code=422, detail='Это не сделка с облигацией')

    asset, gross_amount, accrued_interest, nominal = bond_trade_values(session, body)
    trade.asset_id = asset.id
    trade.kind = body.kind
    trade.lot_quantity = body.instrument_quantity // asset.lot
    trade.lot_size = asset.lot
    trade.price_per_instrument = nominal * body.clean_price_percent / 100
    trade.gross_amount = gross_amount
    trade.commission = body.commission
    trade.occurred_at = body.occurred_at
    trade.comment = body.comment
    trade.bond_details.clean_price_percent = body.clean_price_percent
    trade.bond_details.nominal_at_trade = nominal
    trade.bond_details.accrued_interest = accrued_interest

    session.flush()
    session.expire(trade, ['occurred_at'])
    check_portfolio_history(session, portfolio_id)
    session.commit()
    session.refresh(trade)
    return trade


@router.get('/bond-payments', response_model=list[BondPaymentRead])
def get_bond_payments(
    portfolio_id: int, session: session_depends
) -> list[BondPayment]:
    if not session.get(Portfolio, portfolio_id):
        raise HTTPException(status_code=404, detail='Портфель не найден')
    return list(
        session.scalars(
            select(BondPayment)
            .where(BondPayment.portfolio_id == portfolio_id)
            .order_by(BondPayment.occurred_at, BondPayment.order_key)
        ).all()
    )


@router.post('/bond-payments', response_model=BondPaymentRead, status_code=201)
def create_bond_payment(
    portfolio_id: int, body: BondPaymentCreate, session: session_depends
) -> BondPayment:
    portfolio = session.scalar(
        select(Portfolio).where(Portfolio.id == portfolio_id).with_for_update()
    )
    if not portfolio:
        raise HTTPException(status_code=404, detail='Портфель не найден')

    asset = validate_bond_payment(session, portfolio_id, body)

    payment = BondPayment(
        portfolio_id=portfolio_id,
        asset_id=asset.id,
        kind=body.kind,
        amount=body.amount,
        quantity=body.quantity,
        lot_size=asset.lot if body.kind == 'redemption' else None,
        occurred_at=body.occurred_at,
        comment=body.comment,
    )
    session.add(payment)
    session.flush()
    check_portfolio_history(session, portfolio_id)
    session.commit()
    session.refresh(payment)
    return payment


@router.put('/bond-payments/{payment_id}', response_model=BondPaymentRead)
def update_bond_payment(
    portfolio_id: int,
    payment_id: int,
    body: BondPaymentCreate,
    session: session_depends,
) -> BondPayment:
    portfolio = session.scalar(
        select(Portfolio).where(Portfolio.id == portfolio_id).with_for_update()
    )
    if not portfolio:
        raise HTTPException(status_code=404, detail='Портфель не найден')

    payment = session.scalar(
        select(BondPayment).where(
            BondPayment.id == payment_id,
            BondPayment.portfolio_id == portfolio_id,
        )
    )
    if not payment:
        raise HTTPException(status_code=404, detail='Выплата не найдена')

    asset = validate_bond_payment(session, portfolio_id, body)

    if payment.asset_id != asset.id or payment.kind != body.kind:
        payment.calendar_event_id = None
    payment.asset_id = asset.id
    payment.kind = body.kind
    payment.amount = body.amount
    payment.quantity = body.quantity
    payment.lot_size = asset.lot if body.kind == 'redemption' else None
    payment.occurred_at = body.occurred_at
    payment.comment = body.comment

    session.flush()
    check_portfolio_history(session, portfolio_id)
    session.commit()
    session.refresh(payment)
    return payment


@router.delete('/bond-payments/{payment_id}', status_code=204)
def delete_bond_payment(
    portfolio_id: int, payment_id: int, session: session_depends
) -> None:
    portfolio = session.scalar(
        select(Portfolio).where(Portfolio.id == portfolio_id).with_for_update()
    )
    if portfolio is None:
        raise HTTPException(status_code=404, detail='Портфель не найден')
    payment = session.scalar(
        select(BondPayment).where(
            BondPayment.id == payment_id,
            BondPayment.portfolio_id == portfolio_id,
        )
    )
    if payment is None:
        raise HTTPException(status_code=404, detail='Выплата не найдена')
    session.delete(payment)
    session.flush()
    check_portfolio_history(session, portfolio_id)
    session.commit()
