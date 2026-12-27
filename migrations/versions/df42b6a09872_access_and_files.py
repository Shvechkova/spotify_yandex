"""Заявки, посещения и временные библиотеки."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "df42b6a09872"
down_revision = "ce2510d3bd82"


def upgrade():
    op.create_table("access_requests",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("contact", sa.String, nullable=False),
        sa.Column("subscription", sa.String),
        sa.Column("created", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("approved", sa.DateTime(timezone=True)),
        sa.Column("delivery", sa.String, nullable=False))
    op.create_table("daily_visits",
        sa.Column("day", sa.Date, primary_key=True),
        sa.Column("visitor", sa.String, primary_key=True),
        sa.Column("event", sa.String, primary_key=True))
    op.create_table("file_libraries",
        sa.Column("owner", sa.Uuid, sa.ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("tracks", JSONB, nullable=False),
        sa.Column("expires", sa.DateTime(timezone=True), nullable=False))


def downgrade():
    op.drop_table("file_libraries")
    op.drop_table("daily_visits")
    op.drop_table("access_requests")
