"""wiki_pages (auto-generated codebase wiki)

Revision ID: 0004_wiki_pages
Revises: 0003_code_edges
Create Date: 2026-05-31
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0004_wiki_pages"
down_revision: Union[str, None] = "0003_code_edges"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "wiki_pages",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("codebase_id", sa.Integer(), sa.ForeignKey("codebases.id"), nullable=False),
        sa.Column("slug", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("content", sa.Text(), nullable=False, server_default=""),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_wiki_pages_codebase_id", "wiki_pages", ["codebase_id"])


def downgrade() -> None:
    op.drop_table("wiki_pages")
