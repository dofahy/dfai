"""add user session version for password-change invalidation"""

import sqlalchemy as sa
from alembic import op

revision = "d14f7a9c2b61"
down_revision = "8d4a0e9c2f71"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                "session_version",
                sa.Integer(),
                server_default=sa.text("0"),
                nullable=False,
            )
        )


def downgrade():
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.drop_column("session_version")
