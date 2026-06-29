"""code_edges (codebase knowledge graph)

Revision ID: 0003_code_edges
Revises: 0002_codebases
Create Date: 2026-05-31
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003_code_edges"
down_revision: Union[str, None] = "0002_codebases"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "code_edges",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("codebase_id", sa.Integer(), sa.ForeignKey("codebases.id"), nullable=False),
        sa.Column("src", sa.String(length=1024), nullable=False),
        sa.Column("dst", sa.String(length=1024), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False, server_default="import"),
    )
    op.create_index("ix_code_edges_codebase_id", "code_edges", ["codebase_id"])


def downgrade() -> None:
    op.drop_table("code_edges")
