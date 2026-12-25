"""Transfers' photos taken from Mashaweer, and what it was told about them, and
the bank SMS phone that takes them for a shop with one phone. The table is a
company table, so it gets the same Row Level Security as the others (0026).

Revision ID: 0040
Revises: 0039
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0040"
down_revision: str | Sequence[str] | None = "0039"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = ("mashaweer_transfers",)
POLICY = "relay_tenant"
CONDITION = (
    "coalesce(current_setting('relay.tenant_id', true), '') = '' "
    "OR tenant_id = nullif(current_setting('relay.tenant_id', true), '')::uuid"
)


def upgrade() -> None:
    op.add_column(
        "devices",
        sa.Column("own_sms", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.create_table(
        "mashaweer_transfers",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("sent_at", sa.String(length=40), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("state", sa.String(length=16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_mashaweer_transfers_tenant_id_tenants",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "order_id", name="pk_mashaweer_transfers"),
    )
    op.create_index(
        "ix_mashaweer_transfers_tenant_id", "mashaweer_transfers", ["tenant_id"]
    )
    if op.get_bind().dialect.name == "postgresql":
        for table in TABLES:
            op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
            op.execute(
                f"CREATE POLICY {POLICY} ON {table} "
                f"USING ({CONDITION}) WITH CHECK ({CONDITION})"
            )


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        for table in TABLES:
            op.execute(f"DROP POLICY IF EXISTS {POLICY} ON {table}")
    op.drop_table("mashaweer_transfers")
    with op.batch_alter_table("devices") as batch:
        batch.drop_column("own_sms")
