"""the request shape a model connection accepts (v7 Y14)

Revision ID: 0021
Revises: 0020
Create Date: 2026-12-06 10:00:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0021'
down_revision: str | None = '0020'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('model_endpoint', sa.Column('options', sa.JSON(), nullable=False, server_default='{}'))


def downgrade() -> None:
    op.drop_column('model_endpoint', 'options')
