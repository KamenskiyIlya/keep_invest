"""Add bond details, trade terms, and bond payments.

Revision ID: 5a831e7bc04d
Revises: 8b4c01a2d9f0
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '5a831e7bc04d'
down_revision: str | Sequence[str] | None = '8b4c01a2d9f0'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        'bonds',
        sa.Column('asset_id', sa.Integer(), nullable=False),
        sa.Column('nominal', sa.Numeric(20, 2), nullable=False),
        sa.Column('maturity_date', sa.Date(), nullable=True),
        sa.Column('amortization_flag', sa.Boolean(), nullable=False),
        sa.Column('indexed_nominal_flag', sa.Boolean(), nullable=False),
        sa.CheckConstraint('nominal > 0', name='ck_bonds_nominal_positive'),
        sa.ForeignKeyConstraint(['asset_id'], ['assets.id']),
        sa.PrimaryKeyConstraint('asset_id'),
    )
    op.add_column(
        'trades', sa.Column('gross_amount', sa.Numeric(20, 2), nullable=True)
    )
    op.create_check_constraint(
        'ck_trades_gross_amount_positive',
        'trades', 'gross_amount IS NULL OR gross_amount > 0',
    )
    op.create_table(
        'bond_trade_details',
        sa.Column('trade_id', sa.Integer(), nullable=False),
        sa.Column('clean_price_percent', sa.Numeric(14, 6), nullable=False),
        sa.Column('nominal_at_trade', sa.Numeric(20, 2), nullable=False),
        sa.Column('accrued_interest', sa.Numeric(20, 2), nullable=False),
        sa.CheckConstraint(
            'clean_price_percent > 0', name='ck_bond_trades_price_positive'
        ),
        sa.CheckConstraint(
            'nominal_at_trade > 0', name='ck_bond_trades_nominal_positive'
        ),
        sa.CheckConstraint(
            'accrued_interest >= 0', name='ck_bond_trades_aci_nonnegative'
        ),
        sa.ForeignKeyConstraint(
            ['trade_id'], ['trades.id'], ondelete='CASCADE'
        ),
        sa.PrimaryKeyConstraint('trade_id'),
    )
    op.create_table(
        'bond_payments',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column(
            'order_key', sa.BigInteger(),
            server_default=sa.text("nextval('operation_order_seq')"),
            nullable=False,
        ),
        sa.Column('portfolio_id', sa.Integer(), nullable=False),
        sa.Column('asset_id', sa.Integer(), nullable=False),
        sa.Column('kind', sa.String(10), nullable=False),
        sa.Column('amount', sa.Numeric(20, 2), nullable=False),
        sa.Column('quantity', sa.Integer(), nullable=True),
        sa.Column('lot_size', sa.Integer(), nullable=True),
        sa.Column('occurred_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('comment', sa.Text(), nullable=True),
        sa.CheckConstraint(
            "kind IN ('coupon', 'redemption')", name='ck_bond_payments_kind'
        ),
        sa.CheckConstraint('amount > 0', name='ck_bond_payments_amount_positive'),
        sa.CheckConstraint(
            "(kind = 'coupon' AND quantity IS NULL AND lot_size IS NULL) OR "
            "(kind = 'redemption' AND quantity > 0 AND lot_size > 0)",
            name='ck_bond_payments_quantity',
        ),
        sa.ForeignKeyConstraint(['portfolio_id'], ['portfolios.id']),
        sa.ForeignKeyConstraint(['asset_id'], ['assets.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('order_key', name='uq_bond_payments_order_key'),
    )
    op.create_index(
        'ix_bond_payments_portfolio_id', 'bond_payments', ['portfolio_id']
    )
    op.create_index('ix_bond_payments_asset_id', 'bond_payments', ['asset_id'])


def downgrade() -> None:
    op.drop_index('ix_bond_payments_asset_id', table_name='bond_payments')
    op.drop_index('ix_bond_payments_portfolio_id', table_name='bond_payments')
    op.drop_table('bond_payments')
    op.drop_table('bond_trade_details')
    op.drop_constraint(
        'ck_trades_gross_amount_positive', 'trades', type_='check'
    )
    op.drop_column('trades', 'gross_amount')
    op.drop_table('bonds')
