"""rename trade fields to lots

Revision ID: fbd9ce1165df
Revises: c9e8a96a58bf
Create Date: 2026-10-07 21:09:05.124093

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'fbd9ce1165df'
down_revision: str | Sequence[str] | None = 'c9e8a96a58bf'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.drop_constraint('ck_trades_quantity_positive', 'trades', type_='check')
    op.drop_constraint('ck_trades_price_positive', 'trades', type_='check')

    op.alter_column('trades', 'quantity', new_column_name='lot_quantity')
    op.alter_column('trades', 'price', new_column_name='price_per_lot')

    op.create_check_constraint(
        'ck_trades_lot_quantity_positive',
        'trades',
        'lot_quantity > 0',
    )
    op.create_check_constraint(
        'ck_trades_price_per_lot_positive',
        'trades',
        'price_per_lot > 0',
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(
        'ck_trades_lot_quantity_positive', 'trades', type_='check'
    )
    op.drop_constraint(
        'ck_trades_price_per_lot_positive', 'trades', type_='check'
    )

    op.alter_column('trades', 'lot_quantity', new_column_name='quantity')
    op.alter_column('trades', 'price_per_lot', new_column_name='price')

    op.create_check_constraint(
        'ck_trades_quantity_positive',
        'trades',
        'quantity > 0',
    )
    op.create_check_constraint(
        'ck_trades_price_positive',
        'trades',
        'price > 0',
    )
