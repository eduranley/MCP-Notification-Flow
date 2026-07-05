"""add scheduled_at to notifications

Revision ID: f0a5b3c4d6e7
Revises: e9f4b2c3d5a6
Create Date: 2026-07-05 00:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f0a5b3c4d6e7"
down_revision: Union[str, Sequence[str], None] = "e9f4b2c3d5a6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "notifications",
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        op.f("ix_notifications_scheduled_at"),
        "notifications",
        ["scheduled_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_notifications_scheduled_at"), table_name="notifications")
    op.drop_column("notifications", "scheduled_at")
