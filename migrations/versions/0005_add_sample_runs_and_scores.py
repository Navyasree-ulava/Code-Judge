"""add sample runs and scores

Revision ID: 0005
Revises: 0004
"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "submissions",
        sa.Column("samples_only", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column("submissions", sa.Column("sample_results", sa.JSON(), nullable=True))
    # These stay empty for submissions judged before we kept a score.
    op.add_column("submissions", sa.Column("passed_tests", sa.Integer(), nullable=True))
    op.add_column("submissions", sa.Column("total_tests", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.execute("DELETE FROM submissions WHERE samples_only")  # else they would count as real
    for column in ("total_tests", "passed_tests", "sample_results", "samples_only"):
        op.drop_column("submissions", column)
