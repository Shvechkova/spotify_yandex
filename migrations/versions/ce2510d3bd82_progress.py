"""Подписи подключений и прогресс обработки."""
from alembic import op
import sqlalchemy as sa

revision = "ce2510d3bd82"
down_revision = "930a462ecd81"


def upgrade():
    op.add_column("connections", sa.Column("display_name", sa.String()))
    op.add_column("sync_runs", sa.Column("stage", sa.String()))
    op.add_column("sync_runs", sa.Column("total", sa.Integer()))
    op.add_column("sync_runs", sa.Column("checked", sa.Integer()))


def downgrade():
    op.drop_column("sync_runs", "checked")
    op.drop_column("sync_runs", "total")
    op.drop_column("sync_runs", "stage")
    op.drop_column("connections", "display_name")
