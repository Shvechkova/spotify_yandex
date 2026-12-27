"""Подключение приёмника.

Главное обязательство из docs/adr/0002-yandex-music-access.md: человеку
показывается честное предупреждение ДО того, как он попадёт на экран согласия
приёмника. Мы не можем изменить чужой экран — но можем поставить перед ним
свой и сказать правду.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from spotify_yandex.config import Settings
from spotify_yandex.credentials import target_credentials
from spotify_yandex.crypto import SecretBox
from spotify_yandex.models import Account, Connection, LinkStatus, Service, TargetLink
from spotify_yandex.target.port import CodeExpired, ScopeMismatch, Target

ПРЕДУПРЕЖДЕНИЕ: list[tuple[str, str]] = [
    (
        "На экране будет чужое имя",
        "Яндекс покажет «Приложение Яндекс.Музыка», а не название этого сервиса. "
        "Это не подмена и не ошибка: официального способа подключить сторонний "
        "сервис к Яндекс.Музыке не существует, поэтому используется механизм "
        "официального приложения.",
    ),
    (
        "Проверьте три музыкальных разрешения",
        "Нужны каталог Яндекс Музыки, чтение и изменение плейлистов. "
        "Если Яндекс запрашивает платежи, почту, умный дом или любые другие права, "
        "отмените вход. Пульс не сохранит доступ без подтверждения этих трёх прав и только их.",
    ),
    (
        "Что сервис делает на самом деле",
        "Читает вашу библиотеку и ставит лайки после подтверждения плана "
        "или по включённому вами расписанию. Платежи и умный дом не используются никогда.",
    ),
    (
        "Как отозвать доступ",
        "id.yandex.ru → управление аккаунтом → подключённые приложения. "
        "Учтите: там подключение будет значиться под именем официального "
        "приложения, потому что выдано оно ему.",
    ),
]
"""Четыре обязательных пункта. Источник правды и для страницы, и для теста."""

ПИСЬМО_О_ВХОДЕ = (
    "Яндекс может прислать вам письмо о подозрительном входе: запросы идут "
    "с серверов сервиса, а не с вашего устройства. Это ожидаемо."
)


class WarningNotAccepted(Exception):
    """Предупреждение не подтверждено — запрашивать код нельзя."""


class NoActiveLink(Exception):
    """Начатого подключения нет."""


def active_link(db: Session, account: Account) -> TargetLink | None:
    """Незавершённое подключение приёмника, если оно есть."""
    return db.scalar(
        select(TargetLink)
        .where(
            TargetLink.account_id == account.id,
            TargetLink.status.in_([LinkStatus.WARNING_ACCEPTED, LinkStatus.AWAITING]),
        )
        .order_by(TargetLink.warning_accepted_at.desc())
    )


def accept_warning(db: Session, account: Account) -> TargetLink:
    """Человек подтвердил предупреждение. Первый переход состояния."""
    # Прежние незавершённые попытки больше не нужны.
    for прежняя in db.scalars(
        select(TargetLink).where(
            TargetLink.account_id == account.id,
            TargetLink.status.in_([LinkStatus.WARNING_ACCEPTED, LinkStatus.AWAITING]),
        )
    ).all():
        прежняя.status = LinkStatus.EXPIRED

    связь = TargetLink(account_id=account.id, status=LinkStatus.WARNING_ACCEPTED)
    db.add(связь)
    db.flush()
    return связь


def request_code(
    db: Session,
    target: Target,
    settings: Settings,
    secret_box: SecretBox,
    account: Account,
) -> TargetLink:
    """Запросить код устройства.

    Raises:
        WarningNotAccepted: предупреждение не подтверждено.
    """
    связь = active_link(db, account)
    if связь is None:
        raise WarningNotAccepted("предупреждение не подтверждено")
    if связь.status is LinkStatus.AWAITING:
        return связь

    код = target.request_device_code(target_credentials(settings))

    связь.device_code = secret_box.encrypt(код.device_code)
    связь.user_code = код.user_code
    связь.verification_url = код.verification_url
    связь.poll_interval = max(1, код.interval)
    связь.code_expires_at = datetime.now(UTC) + timedelta(seconds=код.expires_in)
    связь.status = LinkStatus.AWAITING
    db.flush()
    return связь


def poll_link(
    db: Session,
    target: Target,
    settings: Settings,
    secret_box: SecretBox,
    account: Account,
) -> LinkStatus:
    """Спросить приёмник, подтвердил ли человек доступ."""
    связь = db.scalar(
        select(TargetLink)
        .where(TargetLink.account_id == account.id)
        .order_by(TargetLink.warning_accepted_at.desc())
        .limit(1)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if связь is None:
        raise NoActiveLink("начатого подключения нет")
    if связь.status is not LinkStatus.AWAITING:
        return связь.status

    if связь.code_expires_at is not None and связь.code_expires_at <= datetime.now(UTC):
        связь.status = LinkStatus.EXPIRED
        db.flush()
        return связь.status

    сейчас = datetime.now(UTC)
    if связь.next_poll_at and сейчас < связь.next_poll_at:
        return связь.status
    связь.next_poll_at = сейчас + timedelta(seconds=связь.poll_interval)
    try:
        выдано = target.poll(
            target_credentials(settings), secret_box.decrypt(связь.device_code or "")
        )
    except ScopeMismatch:
        связь.status = LinkStatus.EXPIRED
        связь.device_code = None
        db.flush()
        raise
    except CodeExpired:
        связь.status = LinkStatus.EXPIRED
        db.flush()
        return связь.status

    if выдано is None:
        return связь.status

    _store_access(db, secret_box, account, выдано)
    связь.status = LinkStatus.CONNECTED
    # Средство опроса больше не нужно — не храним ничего лишнего.
    связь.device_code = None
    db.flush()
    return связь.status


def _store_access(db: Session, secret_box: SecretBox, account: Account, выдано) -> None:
    подключение = db.scalar(
        select(Connection).where(
            Connection.account_id == account.id, Connection.service == Service.TARGET
        )
    )
    if подключение is None:
        подключение = Connection(
            account_id=account.id,
            service=Service.TARGET,
            external_account_id=str(account.id),
        )
        db.add(подключение)

    подключение.access_token = secret_box.encrypt(выдано.access_token)
    подключение.display_name = None
    подключение.refresh_token = (
        secret_box.encrypt(выдано.refresh_token) if выдано.refresh_token else None
    )
    подключение.granted_at = datetime.now(UTC)
    подключение.expires_at = выдано.expires_at
    db.flush()


def forget_expired_links(db: Session) -> int:
    """Убрать незавершённые подключения с истёкшим кодом."""
    сейчас = datetime.now(UTC)
    просроченные = db.scalars(
        select(TargetLink).where(
            TargetLink.status == LinkStatus.AWAITING,
            TargetLink.code_expires_at <= сейчас,
        )
    ).all()
    for связь in просроченные:
        db.delete(связь)
    db.flush()
    return len(просроченные)
