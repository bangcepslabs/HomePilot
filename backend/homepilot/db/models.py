from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    TypeDecorator,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utc_now() -> datetime:
    return datetime.now(UTC)


class UTCDateTime(TypeDecorator[datetime]):
    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=UTC)
        return value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)


class Base(DeclarativeBase):
    pass


class Host(Base):
    __tablename__ = "hosts"

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    first_seen_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)
    last_seen_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)
    host_name: Mapped[str | None] = mapped_column(String(255))
    operating_system: Mapped[str | None] = mapped_column(String(255))
    kernel_version: Mapped[str | None] = mapped_column(String(255))
    cpu_model: Mapped[str | None] = mapped_column(String(512))
    logical_cores: Mapped[int | None] = mapped_column(Integer)
    physical_cores: Mapped[int | None] = mapped_column(Integer)
    memory_total_bytes: Mapped[int | None] = mapped_column(Integer)
    boot_time: Mapped[datetime | None] = mapped_column(UTCDateTime())
    collection_mode: Mapped[str | None] = mapped_column(String(24))
    host_scope: Mapped[str | None] = mapped_column(String(64))
    metrics: Mapped[list["HostMetric"]] = relationship(
        back_populates="host", cascade="all, delete-orphan"
    )


class HostMetric(Base):
    __tablename__ = "host_metrics"
    __table_args__ = (
        Index("ix_host_metrics_host_measured", "host_id", "measured_at"),
        Index("ix_host_metrics_measured", "measured_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    host_id: Mapped[str] = mapped_column(ForeignKey("hosts.id", ondelete="CASCADE"), index=True)
    measured_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    collection_mode: Mapped[str] = mapped_column(String(24), nullable=False)
    host_scope: Mapped[str] = mapped_column(String(64), nullable=False)
    collection_status: Mapped[str] = mapped_column(String(24), nullable=False)
    quality: Mapped[str] = mapped_column(String(24), nullable=False)
    quality_reason: Mapped[str | None] = mapped_column(String(1000))
    cpu_percent: Mapped[float | None] = mapped_column(Float)
    cpu_per_core_percent: Mapped[list[float | None]] = mapped_column(JSON, default=list)
    memory_total_bytes: Mapped[int | None] = mapped_column(Integer)
    memory_available_bytes: Mapped[int | None] = mapped_column(Integer)
    memory_used_bytes: Mapped[int | None] = mapped_column(Integer)
    memory_percent: Mapped[float | None] = mapped_column(Float)
    swap_total_bytes: Mapped[int | None] = mapped_column(Integer)
    swap_used_bytes: Mapped[int | None] = mapped_column(Integer)
    swap_percent: Mapped[float | None] = mapped_column(Float)
    disk_total_bytes: Mapped[int | None] = mapped_column(Integer)
    disk_used_bytes: Mapped[int | None] = mapped_column(Integer)
    disk_free_bytes: Mapped[int | None] = mapped_column(Integer)
    disk_percent: Mapped[float | None] = mapped_column(Float)
    network_bytes_sent: Mapped[int | None] = mapped_column(Integer)
    network_bytes_received: Mapped[int | None] = mapped_column(Integer)
    uptime_seconds: Mapped[float | None] = mapped_column(Float)
    temperatures_celsius: Mapped[dict[str, float | None]] = mapped_column(JSON, default=dict)
    unsupported: Mapped[dict[str, str]] = mapped_column(JSON, default=dict)
    host: Mapped[Host] = relationship(back_populates="metrics")


class Admin(Base):
    __tablename__ = "admins"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    username: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(512), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)


class LoginThrottle(Base):
    __tablename__ = "login_throttles"

    username: Mapped[str] = mapped_column(String(128), primary_key=True)
    failed_attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    window_started_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utc_now, nullable=False
    )
    locked_until: Mapped[datetime | None] = mapped_column(UTCDateTime())


class AuthSession(Base):
    __tablename__ = "auth_sessions"
    __table_args__ = (Index("ix_auth_sessions_expires", "expires_at"),)

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    admin_id: Mapped[str] = mapped_column(
        ForeignKey("admins.id", ondelete="CASCADE"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
