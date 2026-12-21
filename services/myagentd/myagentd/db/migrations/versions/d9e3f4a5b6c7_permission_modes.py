"""permission modes and auto review

Revision ID: d9e3f4a5b6c7
Revises: c8d2b3e4f5a6
Create Date: 2026-12-21 18:50:00.000000

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d9e3f4a5b6c7"
down_revision: str | None = "c8d2b3e4f5a6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("runs", schema=None) as batch_op:
        batch_op.add_column(sa.Column("permission_mode", sa.Text(), nullable=True))

    with op.batch_alter_table("approvals", schema=None) as batch_op:
        batch_op.add_column(sa.Column("source", sa.Text(), nullable=False, server_default="policy"))
        batch_op.add_column(sa.Column("review", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("approvals", schema=None) as batch_op:
        batch_op.drop_column("review")
        batch_op.drop_column("source")

    with op.batch_alter_table("runs", schema=None) as batch_op:
        batch_op.drop_column("permission_mode")
