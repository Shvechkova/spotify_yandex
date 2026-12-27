"""Проверить, что в хранилище нет незашифрованных средств доступа.

Задача 7.4 сквозной проверки. Спека требует смотреть именно в хранилище
напрямую: содержимое базы здесь и есть специфицированное поведение.

Печатает число подозрительных значений. 0 — всё зашифровано.
"""

from __future__ import annotations

import os

from sqlalchemy import create_engine, text

# Fernet всегда начинается с этой последовательности. Значение, которое
# так не начинается, зашифрованным не является.
ПРИЗНАК_ШИФРА = "gAAAAA"

engine = create_engine(os.environ["DATABASE_URL"], future=True)
with engine.connect() as connection:
    строки = connection.execute(
        text("SELECT access_token, refresh_token FROM connections")
    ).all()
    коды = connection.execute(
        text("SELECT device_code FROM target_links WHERE device_code IS NOT NULL")
    ).all()
    проверочные = connection.execute(
        text("SELECT code_verifier FROM pending_logins")
    ).all()

подозрительные = [
    значение
    for строка in [*строки, *коды, *проверочные]
    for значение in строка
    if значение and not значение.startswith(ПРИЗНАК_ШИФРА)
]

print(len(подозрительные))
