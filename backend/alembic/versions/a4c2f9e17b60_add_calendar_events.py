from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = 'a4c2f9e17b60'
down_revision: str | Sequence[str] | None = '72a5c9e4d1f0'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        'calendar_events',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('asset_id', sa.Integer(), nullable=False),
        sa.Column('source', sa.String(20), nullable=False),
        sa.Column('source_key', sa.String(256), nullable=False),
        sa.Column('kind', sa.String(20), nullable=False),
        sa.Column('payment_date', sa.Date(), nullable=False),
        sa.Column('record_date', sa.Date(), nullable=True),
        sa.Column(
            'expected_amount_per_instrument', sa.Numeric(20, 2), nullable=True
        ),
        sa.Column('last_seen_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['asset_id'], ['assets.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('source_key', name='uq_calendar_events_source_key'),
    )
    op.create_index('ix_calendar_events_asset_id', 'calendar_events', ['asset_id'])

    for table, constraint in (
        ('bond_payments', 'uq_bond_payments_portfolio_calendar_event'),
        ('dividend_payments', 'uq_dividend_payments_portfolio_calendar_event'),
    ):
        op.add_column(
            table, sa.Column('calendar_event_id', sa.Integer(), nullable=True)
        )
        op.create_foreign_key(
            f'fk_{table}_calendar_event_id',
            table,
            'calendar_events',
            ['calendar_event_id'],
            ['id'],
            ondelete='SET NULL',
        )
        op.create_index(
            f'ix_{table}_calendar_event_id', table, ['calendar_event_id']
        )
        op.create_unique_constraint(
            constraint, table, ['portfolio_id', 'calendar_event_id']
        )


def downgrade() -> None:
    for table, constraint in (
        ('dividend_payments', 'uq_dividend_payments_portfolio_calendar_event'),
        ('bond_payments', 'uq_bond_payments_portfolio_calendar_event'),
    ):
        op.drop_constraint(constraint, table, type_='unique')
        op.drop_index(f'ix_{table}_calendar_event_id', table_name=table)
        op.drop_constraint(f'fk_{table}_calendar_event_id', table, type_='foreignkey')
        op.drop_column(table, 'calendar_event_id')

    op.drop_index('ix_calendar_events_asset_id', table_name='calendar_events')
    op.drop_table('calendar_events')
