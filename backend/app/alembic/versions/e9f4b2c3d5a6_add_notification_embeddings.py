"""add notification_embeddings table

Revision ID: e9f4b2c3d5a6
Revises: d8f3a1b2c4e5
Create Date: 2026-07-04 23:55:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e9f4b2c3d5a6"
down_revision: Union[str, Sequence[str], None] = "d8f3a1b2c4e5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"

    if is_postgres:
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    embedding_type = sa.JSON()
    if is_postgres:
        from pgvector.sqlalchemy import Vector

        embedding_type = Vector(1536)

    op.create_table(
        "notification_embeddings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("notification_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("channel", sa.String(length=20), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("embedding", embedding_type, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["notification_id"], ["notifications.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("notification_id"),
    )
    op.create_index(
        op.f("ix_notification_embeddings_notification_id"),
        "notification_embeddings",
        ["notification_id"],
        unique=True,
    )
    op.create_index(
        op.f("ix_notification_embeddings_user_id"),
        "notification_embeddings",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_notification_embeddings_channel"),
        "notification_embeddings",
        ["channel"],
        unique=False,
    )

    if is_postgres:
        op.execute(
            """
            CREATE INDEX ix_notification_embeddings_embedding_hnsw
            ON notification_embeddings
            USING hnsw (embedding vector_cosine_ops)
            """
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP INDEX IF EXISTS ix_notification_embeddings_embedding_hnsw")

    op.drop_index(
        op.f("ix_notification_embeddings_channel"), table_name="notification_embeddings"
    )
    op.drop_index(
        op.f("ix_notification_embeddings_user_id"), table_name="notification_embeddings"
    )
    op.drop_index(
        op.f("ix_notification_embeddings_notification_id"),
        table_name="notification_embeddings",
    )
    op.drop_table("notification_embeddings")
