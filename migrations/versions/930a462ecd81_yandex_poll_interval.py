"""Интервал опроса для каждого выданного кода."""
import sqlalchemy as sa
from alembic import op

revision = "930a462ecd81"
down_revision = "6093ac7cf0c4"


def upgrade():
    op.add_column("target_links", sa.Column("poll_interval", sa.Integer, nullable=False, server_default="5"))
    op.add_column("target_links", sa.Column("next_poll_at", sa.DateTime(timezone=True)))


def downgrade():
    op.drop_column("target_links", "next_poll_at")
    op.drop_column("target_links", "poll_interval")
