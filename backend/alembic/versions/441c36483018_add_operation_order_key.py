"""add operation order key

Revision ID: 441c36483018
Revises: c31de7791d80
Create Date: 2026-09-29 20:22:10.129362

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = '441c36483018'
down_revision: str | Sequence[str] | None = 'c31de7791d80'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    sa.Sequence('operation_order_seq').create(op.get_bind())

    op.add_column(
        'cash_operations',
        sa.Column('order_key', sa.BigInteger(), nullable=True),
    )

    op.execute('UPDATE cash_operations SET order_key = id')

    op.execute(
        """
        SELECT setval(
            'operation_order_seq',
            COALESCE(
                (SELECT MAX(order_key) FROM cash_operations),
                0
            ) + 1,
            false
        )
        """
    )

    op.alter_column(
        'cash_operations',
        'order_key',
        existing_type=sa.BigInteger(),
        nullable=False,
        server_default=sa.text("nextval('operation_order_seq')"),
    )

    op.create_unique_constraint(
        'uq_cash_operations_order_key',
        'cash_operations',
        ['order_key'],
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(
        'uq_cash_operations_order_key',
        'cash_operations',
        type_='unique',
    )
    op.drop_column('cash_operations', 'order_key')
    sa.Sequence('operation_order_seq').drop(op.get_bind())
