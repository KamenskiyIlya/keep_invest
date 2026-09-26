from fastapi import FastAPI
from sqlalchemy import text

from app.db import engine

from .portfolio_api import router as portfolio_router

app = FastAPI(title='Keep Invest')

app.include_router(portfolio_router)


@app.get('/api/health')
def health() -> dict[str, str]:
    return {'status': 'ok'}


@app.get('/api/health/db')
def database_health() -> dict[str, str]:
    with engine.connect() as connection:
        connection.execute(text('SELECT 1')).scalar_one()
    return {'database': 'ok'}
