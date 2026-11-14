"""Record tax withheld from dividend payments.

Revision ID: d4f81a0b725c
Revises: b8e13d6a4c90
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = 'd4f81a0b725c'
down_revision: str | None = 'b8e13d6a4c90'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        'dividend_payments',
        sa.Column('tax_withheld', sa.Numeric(20, 2), server_default='0', nullable=False),
    )
    op.create_check_constraint(
        'ck_dividend_payments_tax_withheld_nonnegative',
        'dividend_payments',
        'tax_withheld >= 0',
    )


def downgrade() -> None:
    op.drop_constraint(
        'ck_dividend_payments_tax_withheld_nonnegative',
        'dividend_payments',
        type_='check',
    )
    op.drop_column('dividend_payments', 'tax_withheld')
