"""add forced password change flag

Revision ID: 8d4a0e9c2f71
Revises: c070a8a225a7
Create Date: 2026-12-02

"""

import sqlalchemy as sa
from alembic import op

revision = "8d4a0e9c2f71"
down_revision = "c070a8a225a7"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                "must_change_password",
                sa.Boolean(),
                server_default=sa.false(),
                nullable=False,
            )
        )


def downgrade():
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.drop_column("must_change_password")
