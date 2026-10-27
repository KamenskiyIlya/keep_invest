"""Store the price of one instrument and the lot size for each trade.

Revision ID: 8b4c01a2d9f0
Revises: 7d22ca6a91be
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '8b4c01a2d9f0'
down_revision: str | Sequence[str] | None = '7d22ca6a91be'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('trades', sa.Column('lot_size', sa.Integer(), nullable=True))
    op.add_column(
        'trades',
        sa.Column('price_per_instrument', sa.Numeric(38, 20), nullable=True),
    )

    op.execute(
        """
        UPDATE trades AS trade
        SET lot_size = asset.lot,
            price_per_instrument = trade.price_per_lot / asset.lot
        FROM assets AS asset
        WHERE asset.id = trade.asset_id
        """
    )

    changed_amounts = op.get_bind().scalar(
        sa.text(
            """
            SELECT count(*) FROM trades
            WHERE round(lot_quantity * price_per_lot, 2)
                <> round(
                    lot_quantity * lot_size * price_per_instrument, 2
                )
            """
        )
    )
    if changed_amounts:
        raise RuntimeError('Migration would change the amount of a trade')

    op.alter_column(
        'trades', 'lot_size', existing_type=sa.Integer(), nullable=False
    )
    op.alter_column(
        'trades',
        'price_per_instrument',
        existing_type=sa.Numeric(38, 20),
        nullable=False,
    )
    op.create_check_constraint(
        'ck_trades_lot_size_positive', 'trades', 'lot_size > 0'
    )
    op.create_check_constraint(
        'ck_trades_price_per_instrument_positive',
        'trades',
        'price_per_instrument > 0',
    )
    op.drop_constraint(
        'ck_trades_price_per_lot_positive', 'trades', type_='check'
    )
    op.drop_column('trades', 'price_per_lot')


def downgrade() -> None:
    op.add_column(
        'trades', sa.Column('price_per_lot', sa.Numeric(20, 8), nullable=True)
    )
    op.execute(
        'UPDATE trades SET price_per_lot = price_per_instrument * lot_size'
    )
    op.alter_column(
        'trades',
        'price_per_lot',
        existing_type=sa.Numeric(20, 8),
        nullable=False,
    )
    op.create_check_constraint(
        'ck_trades_price_per_lot_positive', 'trades', 'price_per_lot > 0'
    )
    op.drop_constraint(
        'ck_trades_price_per_instrument_positive', 'trades', type_='check'
    )
    op.drop_constraint('ck_trades_lot_size_positive', 'trades', type_='check')
    op.drop_column('trades', 'price_per_instrument')
    op.drop_column('trades', 'lot_size')
