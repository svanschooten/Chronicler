"""record which transcript lines were cut from a longer segment

Revision ID: b7d4e9a2c615
Revises: e2b9c4f7a610
Create Date: 2027-01-02

Existing rows keep a NULL flag: they are whole segments, or come from an import. See
docs/cleaning.md.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'b7d4e9a2c615'
down_revision: Union[str, Sequence[str], None] = 'e2b9c4f7a610'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('transcript_lines', sa.Column('part_of_segment', sa.Boolean(), nullable=True))


def downgrade() -> None:
    op.drop_column('transcript_lines', 'part_of_segment')
