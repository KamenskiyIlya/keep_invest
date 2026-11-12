from fastapi import FastAPI
from sqlalchemy import text

from app.db import engine

from .assets.api import router as assets_router
from .bonds.api import router as bonds_router
from .calendar.api import router as calendar_router
from .cash_operations.api import router as cash_router
from .dividends.api import router as dividends_router
from .portfolios.api import router as portfolio_router
from .trades.api import router as trades_router

app = FastAPI(title='Keep Invest')

app.include_router(portfolio_router)
app.include_router(cash_router)
app.include_router(assets_router)
app.include_router(trades_router)
app.include_router(bonds_router)
app.include_router(dividends_router)
app.include_router(calendar_router)


@app.get('/api/health')
def health() -> dict[str, str]:
    return {'status': 'ok'}


@app.get('/api/health/db')
def database_health() -> dict[str, str]:
    with engine.connect() as connection:
        connection.execute(text('SELECT 1')).scalar_one()
    return {'database': 'ok'}
