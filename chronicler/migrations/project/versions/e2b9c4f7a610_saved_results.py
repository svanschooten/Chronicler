"""remember which task runs already saved their result

Revision ID: e2b9c4f7a610
Revises: 74deed8515be
Create Date: 2026-12-21

A new table only: nothing an older version wrote is changed. See docs/tasks.md.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'e2b9c4f7a610'
down_revision: Union[str, Sequence[str], None] = '74deed8515be'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'saved_results',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )


def downgrade() -> None:
    op.drop_table('saved_results')
