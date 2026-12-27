"""Администратор площадки.

Администратор — тот, кто развернул сервис. Системы ролей нет: он один, и им
остаётся при любом числе пользователей. Его учётная запись называется
в настройках развёртывания идентификатором аккаунта источника — его человек
знает про себя заранее, в отличие от внутреннего идентификатора, который
появится только после первого входа.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from spotify_yandex.access import ConnectionState, connection_state
from spotify_yandex.config import Settings
from spotify_yandex.models import Account, Connection, Service

СКОРО = timedelta(days=14)
"""За сколько до конца срока считать доступ истекающим."""


def is_admin(db: Session, account: Account, settings: Settings) -> bool:
    """Тот ли это, кто развернул сервис."""
    if not settings.admin_account_id:
        return False

    источник = db.scalar(
        select(Connection).where(
            Connection.account_id == account.id, Connection.service == Service.SOURCE
        )
    )
    return источник is not None and источник.external_account_id == settings.admin_account_id


@dataclass(frozen=True)
class ServiceRow:
    """Одна сторона одной учётной записи."""

    state: ConnectionState
    granted_at: datetime | None
    expires_at: datetime | None
    last_used_at: datetime | None
    expiring_soon: bool


@dataclass(frozen=True)
class AccountRow:
    """Строка списка: учётная запись и обе её стороны.

    Средств доступа здесь нет и быть не может: то, что нельзя показать
    наружу, нельзя показать и администратору.
    """

    account_id: str
    created_at: datetime
    source: ServiceRow
    target: ServiceRow


def _row(подключение: Connection | None, now: datetime) -> ServiceRow:
    состояние = connection_state(подключение, now)
    истекает_скоро = bool(
        подключение is not None
        and подключение.expires_at is not None
        and now < подключение.expires_at <= now + СКОРО
    )
    return ServiceRow(
        state=состояние,
        granted_at=подключение.granted_at if подключение else None,
        expires_at=подключение.expires_at if подключение else None,
        last_used_at=подключение.last_used_at if подключение else None,
        expiring_soon=истекает_скоро,
    )


def list_accounts(db: Session, now: datetime | None = None) -> list[AccountRow]:
    """Все учётные записи с состоянием доступов и датами."""
    now = now or datetime.now(UTC)
    строки: list[AccountRow] = []

    for запись in db.scalars(select(Account).order_by(Account.created_at)).all():
        по_стороне = {c.service: c for c in запись.connections}
        строки.append(
            AccountRow(
                account_id=str(запись.id),
                created_at=запись.created_at,
                source=_row(по_стороне.get(Service.SOURCE), now),
                target=_row(по_стороне.get(Service.TARGET), now),
            )
        )

    return строки
