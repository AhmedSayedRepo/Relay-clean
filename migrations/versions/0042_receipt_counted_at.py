"""An old receipt confirmed by its own day's bank SMS counts in the shift of
that SMS: the moment it counts from, when it is not when the photo arrived.

Revision ID: 0042
Revises: 0041
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0042"
down_revision: str | Sequence[str] | None = "0041"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "receipt_candidates",
        sa.Column("counted_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    with op.batch_alter_table("receipt_candidates") as batch:
        batch.drop_column("counted_at")
