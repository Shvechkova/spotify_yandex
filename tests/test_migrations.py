"""Задача 1.6: миграции применяются на пустой базе, повторный запуск ничего не ломает."""

from __future__ import annotations

from alembic import command
from alembic.script import ScriptDirectory

from helpers import alembic_config, current_revision, recreate_database

SCRATCH_DATABASE = "sy_migration_check"
SCRATCH_URL = f"postgresql+psycopg://sy:sy@localhost:55432/{SCRATCH_DATABASE}"


def test_миграции_применяются_на_пустой_базе_и_повторный_запуск_ничего_не_ломает():
    recreate_database(SCRATCH_DATABASE)
    assert current_revision(SCRATCH_URL) is None

    config = alembic_config(SCRATCH_URL)
    command.upgrade(config, "head")

    голова = ScriptDirectory.from_config(config).get_current_head()
    assert current_revision(SCRATCH_URL) == голова

    # Повторный прогон: ошибки быть не должно, ревизия не меняется.
    command.upgrade(alembic_config(SCRATCH_URL), "head")
    assert current_revision(SCRATCH_URL) == голова
