"""Add received dividend payments.

Revision ID: 72a5c9e4d1f0
Revises: 5a831e7bc04d
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '72a5c9e4d1f0'
down_revision: str | Sequence[str] | None = '5a831e7bc04d'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        'dividend_payments',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column(
            'order_key', sa.BigInteger(),
            server_default=sa.text("nextval('operation_order_seq')"),
            nullable=False,
        ),
        sa.Column('portfolio_id', sa.Integer(), nullable=False),
        sa.Column('asset_id', sa.Integer(), nullable=False),
        sa.Column('amount', sa.Numeric(20, 2), nullable=False),
        sa.Column('occurred_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('comment', sa.Text(), nullable=True),
        sa.CheckConstraint('amount > 0', name='ck_dividend_payments_amount_positive'),
        sa.ForeignKeyConstraint(['portfolio_id'], ['portfolios.id']),
        sa.ForeignKeyConstraint(['asset_id'], ['assets.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('order_key', name='uq_dividend_payments_order_key'),
    )
    op.create_index('ix_dividend_payments_portfolio_id', 'dividend_payments', ['portfolio_id'])
    op.create_index('ix_dividend_payments_asset_id', 'dividend_payments', ['asset_id'])


def downgrade() -> None:
    op.drop_index('ix_dividend_payments_asset_id', table_name='dividend_payments')
    op.drop_index('ix_dividend_payments_portfolio_id', table_name='dividend_payments')
    op.drop_table('dividend_payments')
