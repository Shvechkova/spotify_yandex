"""Таблицы хранилища.

Учётная запись отделена от подключения намеренно: личность человека
в системе не тождественна его аккаунту у стороннего сервиса. Иначе смена
источника стоила бы всех учётных записей разом — см. design изменения
add-account-connection и docs/adr/0004-library-source-as-seam.md.
"""

from __future__ import annotations

import enum
import uuid
from datetime import date, datetime

from sqlalchemy import (
    DateTime,
    Enum,
    ForeignKey,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from spotify_yandex.db import Base


class Service(enum.StrEnum):
    """Стороны переноса."""

    SOURCE = "source"
    """Откуда читаем библиотеку. Сейчас Spotify."""

    TARGET = "target"
    """Куда пишем. Яндекс.Музыка."""


class PendingLogin(Base):
    """Начатый вход: человек ушёл на экран согласия и ещё не вернулся.

    Живёт ограниченное время. Хранит то, что нужно сверить при возврате,
    и то, чем завершается обмен.

    Сюда же ляжет начатая регистрация из изменения add-own-spotify-app:
    человек указывает своё приложение ДО того, как у него появляется
    учётная запись, и это значение должно где-то пережить переход.
    """

    __tablename__ = "pending_logins"
    library_owner: Mapped[uuid.UUID | None]

    id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    state: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    """Сверяется при возврате: чужой переход на наш адрес не пройдёт."""

    code_verifier: Mapped[str] = mapped_column(String, nullable=False)
    """Зашифрованный проверочный код. Наружу не уходит никогда."""

    app_credential_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    """Приложение, выбранное до входа. Пусто — общее приложение сервиса."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class LinkStatus(enum.StrEnum):
    """Стадии подключения приёмника."""

    WARNING_ACCEPTED = "warning_accepted"
    """Человек подтвердил предупреждение. Кода ещё нет."""

    AWAITING = "awaiting"
    """Код выдан, ждём подтверждения на стороне приёмника."""

    CONNECTED = "connected"
    """Подтверждение получено, доступ сохранён."""

    EXPIRED = "expired"
    """Срок действия кода истёк, подтверждения не дождались."""


class TargetLink(Base):
    """Подключение приёмника — сущность с состоянием, а не одно действие.

    Поток с кодом устройства растянут во времени: код выдан, человек ушёл на
    чужую страницу, мы ждём. Он может не вернуться, закрыть вкладку, просрочить
    код. Держать это в памяти процесса нельзя — перезапуск потерял бы всё.

    Подтверждение предупреждения — ПЕРВЫЙ переход этого состояния. Поэтому
    запросить код, не подтвердив предупреждение, невозможно по построению,
    а не по проверке в обработчике.
    """

    __tablename__ = "target_links"

    id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[LinkStatus] = mapped_column(
        Enum(LinkStatus, name="link_status", native_enum=True), nullable=False
    )

    device_code: Mapped[str | None] = mapped_column(String, nullable=True)
    """Зашифрованное средство опроса. Человеку не показывается."""

    user_code: Mapped[str | None] = mapped_column(String(50), nullable=True)
    """Короткий код, который человек вводит у приёмника. Не секрет."""

    verification_url: Mapped[str | None] = mapped_column(String(500), nullable=True)

    warning_accepted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    code_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    poll_interval: Mapped[int] = mapped_column(server_default="5")
    next_poll_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Account(Base):
    """Учётная запись человека в нашем сервисе.

    Существует сама по себе: без единого подключения она валидна.
    """

    __tablename__ = "accounts"

    id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    connections: Mapped[list[Connection]] = relationship(
        back_populates="account", cascade="all, delete-orphan", lazy="selectin"
    )


class Connection(Base):
    """Подключение учётной записи к одной из сторон переноса."""

    __tablename__ = "connections"
    library_read: Mapped[bool] = mapped_column(default=False, server_default="false")
    display_name: Mapped[str | None]
    __table_args__ = (
        # Одна учётная запись — одно подключение к каждой стороне.
        UniqueConstraint("account_id", "service", name="uq_connection_account_service"),
        # По устойчивому идентификатору аккаунта находим учётную запись при входе.
        UniqueConstraint("service", "external_account_id", name="uq_connection_service_external"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False
    )
    service: Mapped[Service] = mapped_column(
        Enum(Service, name="service", native_enum=True), nullable=False
    )

    external_account_id: Mapped[str] = mapped_column(String(200), nullable=False)
    """Устойчивый идентификатор аккаунта у стороны. Не почта: она меняется."""

    app_credential_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    """Удостоверение приложения, через которое идёт подключение.

    Пусто — общее приложение сервиса из настроек развёртывания. Непустое
    значение появится, когда человек принесёт своё (изменение
    add-own-spotify-app). Читать настройки в месте вызова нельзя: тогда
    второй путь входа потребует переписывания, а не заполнения поля.
    """

    access_token: Mapped[str] = mapped_column(String, nullable=False)
    """Зашифрованный доступ. В открытом виде не хранится нигде."""

    refresh_token: Mapped[str | None] = mapped_column(String, nullable=True)
    """Зашифрованное средство обновления доступа, если сторона его выдала."""

    granted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    """Когда доступ перестанет действовать, если срок известен."""

    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    """Последнее УСПЕШНОЕ обращение. Неуспешное дату не двигает."""

    account: Mapped[Account] = relationship(back_populates="connections")


class AccessRequest(Base):
    __tablename__ = "access_requests"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    contact: Mapped[str]
    subscription: Mapped[str | None]
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    approved: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    delivery: Mapped[str] = mapped_column(default="site")


class Visit(Base):
    __tablename__ = "daily_visits"
    day: Mapped[date] = mapped_column(primary_key=True)
    visitor: Mapped[str] = mapped_column(primary_key=True)
    event: Mapped[str] = mapped_column(primary_key=True)


class FileLibrary(Base):
    __tablename__ = "file_libraries"
    owner: Mapped[uuid.UUID] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True)
    tracks: Mapped[list] = mapped_column(JSONB, deferred=True)
    expires: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    @property
    def id(self):
        return f"file:{self.owner}"

    @property
    def external_account_id(self):
        return self.id

    library_read = True


class SyncSettings(Base):
    __tablename__ = "sync_settings"
    owner: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True
    )
    generation: Mapped[str]
    pair: Mapped[str | None]
    imported: Mapped[bool] = mapped_column(default=False)
    minutes: Mapped[int] = mapped_column(default=0)
    due: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SyncRun(Base):
    __tablename__ = "sync_runs"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    owner: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sync_settings.owner", ondelete="CASCADE"), index=True
    )
    generation: Mapped[str]
    pair: Mapped[str | None]
    phase: Mapped[str]
    stage: Mapped[str | None]
    total: Mapped[int | None]
    checked: Mapped[int | None]
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    lease: Mapped[uuid.UUID | None]
    until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    message: Mapped[str] = mapped_column(default="")


class SyncItem(Base):
    __tablename__ = "sync_items"
    run: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sync_runs.id", ondelete="CASCADE"), primary_key=True
    )
    source: Mapped[str] = mapped_column(primary_key=True)
    track: Mapped[dict] = mapped_column(JSONB)
    candidates: Mapped[list] = mapped_column(JSONB, default=list)
    target: Mapped[str | None]
    status: Mapped[str]


class SyncRecord(Base):
    """История для пары внешних аккаунтов, включая личные решения."""

    __tablename__ = "sync_records"
    owner: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True
    )
    pair: Mapped[str] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(primary_key=True)
    target: Mapped[str | None]
    status: Mapped[str]
    retry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MatchCache(Base):
    __tablename__ = "match_cache"
    source: Mapped[str] = mapped_column(primary_key=True)
    target: Mapped[str]
