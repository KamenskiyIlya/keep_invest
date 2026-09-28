from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db_session
from .models import Asset
from .schemas import AssetCreate, AssetRead

router = APIRouter(
    prefix='/api/assets',
    tags=[
        'assets',
    ],
)

session_depends = Annotated[Session, Depends(get_db_session)]


@router.get('', response_model=list[AssetRead])
def get_assets(session: session_depends) -> list[Asset]:
    query = select(Asset).order_by(Asset.id)
    return list(session.scalars(query).all())


@router.post('', response_model=AssetRead, status_code=201)
def create_asset(body: AssetCreate, session: session_depends) -> Asset:
    asset = Asset(
        ticker=body.ticker,
        name=body.name,
        kind=body.kind,
    )

    session.add(asset)
    session.commit()
    session.refresh(asset)
    return asset
