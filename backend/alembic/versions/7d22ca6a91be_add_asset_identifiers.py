"""Add instrument identifiers for distinguishing search results.

Revision ID: 7d22ca6a91be
Revises: fbd9ce1165df
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '7d22ca6a91be'
down_revision: str | Sequence[str] | None = 'fbd9ce1165df'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('assets', sa.Column('isin', sa.String(12), nullable=True))
    op.add_column(
        'assets', sa.Column('class_code', sa.String(32), nullable=True)
    )


def downgrade() -> None:
    op.drop_column('assets', 'class_code')
    op.drop_column('assets', 'isin')
