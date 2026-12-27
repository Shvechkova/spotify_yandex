"""Достать идентификатор аккаунта источника из хранилища.

Нужен мастеру scripts/setup-spotify.sh: администратор площадки задаётся
именно тем значением, по которому идёт сверка, а оно лежит только в базе.
"""

from __future__ import annotations

import os

from sqlalchemy import create_engine, text

engine = create_engine(os.environ["DATABASE_URL"], future=True)
with engine.connect() as connection:
    найдено = connection.execute(
        text(
            "SELECT external_account_id FROM connections "
            "WHERE service = 'SOURCE' ORDER BY granted_at DESC LIMIT 1"
        )
    ).scalar()

print(найдено or "")
