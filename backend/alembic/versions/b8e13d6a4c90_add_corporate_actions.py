from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = 'b8e13d6a4c90'
down_revision: str | Sequence[str] | None = 'a4c2f9e17b60'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        'corporate_actions',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column(
            'order_key', sa.BigInteger(),
            server_default=sa.text("nextval('operation_order_seq')"),
            nullable=False,
        ),
        sa.Column('portfolio_id', sa.Integer(), nullable=False),
        sa.Column('asset_id', sa.Integer(), nullable=False),
        sa.Column('kind', sa.String(20), nullable=False),
        sa.Column('before_quantity', sa.Integer(), nullable=False),
        sa.Column('after_quantity', sa.Integer(), nullable=False),
        sa.Column('lot_size', sa.Integer(), nullable=False),
        sa.Column('occurred_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('comment', sa.Text(), nullable=True),
        sa.CheckConstraint(
            "kind IN ('split', 'consolidation')",
            name='ck_corporate_actions_kind',
        ),
        sa.CheckConstraint(
            'before_quantity > 0 AND after_quantity > 0',
            name='ck_corporate_actions_ratio_positive',
        ),
        sa.CheckConstraint(
            'lot_size > 0', name='ck_corporate_actions_lot_size_positive'
        ),
        sa.ForeignKeyConstraint(['asset_id'], ['assets.id']),
        sa.ForeignKeyConstraint(['portfolio_id'], ['portfolios.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('order_key', name='uq_corporate_actions_order_key'),
        sa.UniqueConstraint(
            'portfolio_id', 'asset_id', 'kind', 'occurred_at',
            name='uq_corporate_actions_event',
        ),
    )
    op.create_index(
        'ix_corporate_actions_portfolio_id', 'corporate_actions', ['portfolio_id']
    )
    op.create_index(
        'ix_corporate_actions_asset_id', 'corporate_actions', ['asset_id']
    )


def downgrade() -> None:
    op.drop_index('ix_corporate_actions_asset_id', table_name='corporate_actions')
    op.drop_index('ix_corporate_actions_portfolio_id', table_name='corporate_actions')
    op.drop_table('corporate_actions')
