"""Средства доступа: хранение в зашифрованном виде и защита от утечки в вывод.

Два обязательства из docs/adr/0002-yandex-music-access.md:
доступ шифруется ключом, лежащим вне базы, и никогда не попадает в журналы,
сообщения об ошибках и отдаваемые наружу данные.

`Secret` закрывает второе обязательство механически, а не дисциплиной: значение
невозможно случайно напечатать, потому что все способы превратить объект
в строку отдают маску. Чтобы добраться до значения, нужно явно позвать
``reveal()`` — и это видно в коде при чтении.
"""

from __future__ import annotations

from typing import Any

from cryptography.fernet import Fernet, InvalidToken

MASK = "***"


class BadEncryptionKey(Exception):
    """Ключ шифрования задан, но не годится."""


class CannotDecrypt(Exception):
    """Зашифрованное значение не читается этим ключом."""


class Secret:
    """Значение, которое нельзя случайно напечатать."""

    __slots__ = ("_value",)

    def __init__(self, value: str) -> None:
        self._value = value

    def reveal(self) -> str:
        """Явно достать значение. Единственный способ."""
        return self._value

    def __repr__(self) -> str:
        return f"Secret({MASK})"

    def __str__(self) -> str:
        return MASK

    def __format__(self, format_spec: str) -> str:
        return MASK

    def __eq__(self, other: Any) -> bool:
        return isinstance(other, Secret) and other._value == self._value

    def __hash__(self) -> int:
        return hash(("Secret", self._value))

    def __bool__(self) -> bool:
        return bool(self._value)


class SecretBox:
    """Шифрование и расшифровка средств доступа."""

    def __init__(self, key: str) -> None:
        try:
            self._fernet = Fernet(key.encode("utf-8"))
        except (ValueError, TypeError) as ошибка:
            raise BadEncryptionKey(
                "ENCRYPTION_KEY должен быть ключом Fernet: 32 байта в urlsafe base64"
            ) from ошибка

    def encrypt(self, secret: Secret) -> str:
        """Зашифровать значение для хранения."""
        return self._fernet.encrypt(secret.reveal().encode("utf-8")).decode("ascii")

    def decrypt(self, stored: str) -> Secret:
        """Прочитать сохранённое значение.

        Raises:
            CannotDecrypt: значение испорчено или зашифровано другим ключом.
        """
        try:
            raw = self._fernet.decrypt(stored.encode("ascii"))
        except (InvalidToken, ValueError) as ошибка:
            raise CannotDecrypt("значение не читается этим ключом") from ошибка
        return Secret(raw.decode("utf-8"))


def generate_key() -> str:
    """Сгенерировать пригодный ключ шифрования. Для развёртывания, не для кода."""
    return Fernet.generate_key().decode("ascii")
