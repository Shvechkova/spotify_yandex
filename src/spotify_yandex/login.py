"""Вход через аккаунт источника.

Учётная запись находится по устойчивому идентификатору аккаунта, а не по
почте: почта и имя меняются, и человек не должен из-за этого получить вторую
учётную запись.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from spotify_yandex.config import Settings
from spotify_yandex.credentials import source_credentials
from spotify_yandex.crypto import SecretBox
from spotify_yandex.models import Account, Connection, PendingLogin, Service
from spotify_yandex.source.port import AccessDenied, Source

PENDING_TTL = timedelta(minutes=15)
"""Сколько живёт начатый вход. Человек либо вернулся, либо начинает заново."""


class UnknownState(Exception):
    """Возврат не сопоставлен ни с одним начатым входом, или он просрочен."""


def start_login(
    db: Session,
    source: Source,
    settings: Settings,
    secret_box: SecretBox,
    app_credential_id: str | None = None,
    library_owner: UUID | None = None,
) -> str:
    """Начать вход. Возвращает адрес экрана согласия источника."""
    credentials = source_credentials(app_credential_id, settings)
    запрос = source.build_authorization(
        credentials, settings.spotify_redirect_uri, **({"library": True} if library_owner else {})
    )

    db.add(
        PendingLogin(
            library_owner=library_owner,
            state=запрос.state,
            code_verifier=secret_box.encrypt(запрос.code_verifier),
            app_credential_id=app_credential_id,
            expires_at=datetime.now(UTC) + PENDING_TTL,
        )
    )
    db.flush()
    return запрос.url


def complete_login(
    db: Session,
    source: Source,
    settings: Settings,
    secret_box: SecretBox,
    state: str,
    code: str,
) -> Account:
    """Завершить вход: обменять код на доступ, открыть или создать запись."""
    начатый = db.scalar(select(PendingLogin).where(PendingLogin.state == state))
    if начатый is None or начатый.expires_at <= datetime.now(UTC):
        raise UnknownState("начатый вход не найден или просрочен")

    app_credential_id = начатый.app_credential_id
    проверочный = secret_box.decrypt(начатый.code_verifier)
    # Начатый вход одноразовый: повторно тем же state воспользоваться нельзя.
    db.delete(начатый)
    db.flush()

    выдано = source.exchange(
        source_credentials(app_credential_id, settings),
        settings.spotify_redirect_uri,
        code,
        проверочный,
    )

    подключение = db.scalar(
        select(Connection).where(
            Connection.service == Service.SOURCE,
            Connection.external_account_id == выдано.external_account_id,
        )
    )

    if начатый.library_owner and (
        not подключение
        or подключение.account_id != начатый.library_owner
        or not выдано.library_read
    ):
        raise AccessDenied("Не подтверждено чтение библиотеки текущего аккаунта")
    if подключение and выдано.display_name:
        подключение.display_name = выдано.display_name
    # Обычный вход не должен заменить действующий доступ к библиотеке токеном без прав.
    if подключение and подключение.library_read and not выдано.library_read:
        return подключение.account
    if подключение is None:
        запись = Account()
        db.add(запись)
        db.flush()
        подключение = Connection(
            account_id=запись.id,
            service=Service.SOURCE,
            external_account_id=выдано.external_account_id,
        )
        db.add(подключение)

    подключение.app_credential_id = app_credential_id
    подключение.display_name = выдано.display_name or подключение.display_name
    подключение.library_read = выдано.library_read
    подключение.access_token = secret_box.encrypt(выдано.access_token)
    подключение.refresh_token = (
        secret_box.encrypt(выдано.refresh_token) if выдано.refresh_token else None
    )
    подключение.granted_at = datetime.now(UTC)
    подключение.expires_at = выдано.expires_at
    db.flush()

    return подключение.account


def forget_expired_logins(db: Session) -> int:
    """Убрать просроченные начатые входы. Ничего вечного не храним."""
    просроченные = db.scalars(
        select(PendingLogin).where(PendingLogin.expires_at <= datetime.now(UTC))
    ).all()
    for запись in просроченные:
        db.delete(запись)
    db.flush()
    return len(просроченные)
