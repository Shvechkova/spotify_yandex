"""Работа с сохранённым доступом: состояние, обновление, отметка об использовании.

Доступ к источнику живёт ограниченный срок и по его истечении перестаёт
действовать. Это **нормальный ход вещей**, а не поломка, и человеку он
объясняется соответственно: спека требует объяснения, а не сообщения об ошибке.
"""

from __future__ import annotations

import enum
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from spotify_yandex.config import Settings
from spotify_yandex.credentials import source_credentials
from spotify_yandex.crypto import Secret, SecretBox
from spotify_yandex.models import Connection
from spotify_yandex.source.port import AccessExpired, Source

ЗАПАС = timedelta(minutes=5)
"""Насколько заранее считать доступ истекающим, чтобы не упасть на границе."""


class ConnectionState(enum.StrEnum):
    """Что показывать человеку про подключение."""

    NOT_CONNECTED = "not_connected"
    CONNECTED = "connected"
    NEEDS_RECONNECT = "needs_reconnect"
    """Доступ больше не действует. Нужно подключиться заново."""


ОБЪЯСНЕНИЯ: dict[ConnectionState, str] = {
    ConnectionState.NOT_CONNECTED: "Не подключено.",
    ConnectionState.CONNECTED: "Подключено.",
    ConnectionState.NEEDS_RECONNECT: (
        "Доступ закончился — так и задумано: Spotify выдаёт его на ограниченный "
        "срок и просит подтверждать заново. Войдите ещё раз, и всё продолжится."
    ),
}
"""Формулировки для человека. Про истёкший доступ говорим как о сроке, а не о поломке."""


class AccessUnusable(Exception):
    """Доступом воспользоваться нельзя: нужно подключаться заново."""


def connection_state(connection: Connection | None, now: datetime | None = None) -> ConnectionState:
    """Состояние подключения на данный момент."""
    if connection is None:
        return ConnectionState.NOT_CONNECTED

    now = now or datetime.now(UTC)
    if connection.expires_at is not None and connection.expires_at <= now:
        return ConnectionState.NEEDS_RECONNECT
    return ConnectionState.CONNECTED


def mark_used(db: Session, connection: Connection) -> None:
    """Отметить успешное обращение.

    Вызывается только после успеха: неуспешное обращение дату не двигает,
    иначе по ней нельзя будет понять, когда доступ работал в последний раз.
    """
    connection.last_used_at = datetime.now(UTC)
    db.flush()


def mark_unusable(db: Session, connection: Connection) -> None:
    """Запомнить, что доступ больше не действует."""
    connection.expires_at = datetime.now(UTC)
    db.flush()


def ensure_source_access(
    db: Session,
    source: Source,
    settings: Settings,
    secret_box: SecretBox,
    connection: Connection,
) -> Secret:
    """Действующий доступ к источнику, при необходимости обновлённый.

    Raises:
        AccessUnusable: обновить не удалось — нужен повторный вход.
    """
    сейчас = datetime.now(UTC)
    ещё_живёт = connection.expires_at is None or connection.expires_at > сейчас + ЗАПАС

    if ещё_живёт:
        доступ = secret_box.decrypt(connection.access_token)
        mark_used(db, connection)
        return доступ

    if not connection.refresh_token:
        mark_unusable(db, connection)
        raise AccessUnusable("доступ истёк, обновить его нечем")

    try:
        выдано = source.refresh(
            source_credentials(connection.app_credential_id, settings),
            secret_box.decrypt(connection.refresh_token),
        )
    except AccessExpired as ошибка:
        mark_unusable(db, connection)
        raise AccessUnusable("источник больше не принимает это средство обновления") from ошибка

    connection.access_token = secret_box.encrypt(выдано.access_token)
    connection.display_name = выдано.display_name or connection.display_name
    if выдано.refresh_token:
        connection.refresh_token = secret_box.encrypt(выдано.refresh_token)
    connection.granted_at = datetime.now(UTC)
    connection.expires_at = выдано.expires_at
    mark_used(db, connection)
    return выдано.access_token
