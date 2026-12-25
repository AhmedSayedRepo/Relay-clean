"""Which photos came over the link to Mashaweer's admin: the fees couriers and
shops pay by transfer, matched only to a bank SMS near the time they were sent.

Revision ID: 0041
Revises: 0040
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0041"
down_revision: str | Sequence[str] | None = "0040"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "mashaweer_transfers",
        sa.Column("fee", sa.Boolean(), server_default=sa.false(), nullable=False),
    )


def downgrade() -> None:
    with op.batch_alter_table("mashaweer_transfers") as batch:
        batch.drop_column("fee")
