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
    UniqueConstraint,
    text,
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


class HostMetricAggregate(Base):
    __tablename__ = "host_metric_aggregates"
    __table_args__ = (
        Index("ix_host_metric_aggregates_query", "host_id", "resolution", "bucket_start"),
    )

    host_id: Mapped[str] = mapped_column(
        ForeignKey("hosts.id", ondelete="CASCADE"), primary_key=True
    )
    resolution: Mapped[str] = mapped_column(String(8), primary_key=True)
    bucket_start: Mapped[datetime] = mapped_column(UTCDateTime(), primary_key=True)
    observed_samples: Mapped[int] = mapped_column(Integer, nullable=False)
    expected_samples: Mapped[int] = mapped_column(Integer, nullable=False)
    missing_samples: Mapped[int] = mapped_column(Integer, nullable=False)
    quality: Mapped[str] = mapped_column(String(24), nullable=False)
    cpu_valid_samples: Mapped[int] = mapped_column(Integer, nullable=False)
    cpu_avg: Mapped[float | None] = mapped_column(Float)
    cpu_min: Mapped[float | None] = mapped_column(Float)
    cpu_max: Mapped[float | None] = mapped_column(Float)
    memory_valid_samples: Mapped[int] = mapped_column(Integer, nullable=False)
    memory_avg_bytes: Mapped[float | None] = mapped_column(Float)
    memory_min_bytes: Mapped[int | None] = mapped_column(Integer)
    memory_max_bytes: Mapped[int | None] = mapped_column(Integer)
    swap_valid_samples: Mapped[int] = mapped_column(Integer, nullable=False)
    swap_avg_bytes: Mapped[float | None] = mapped_column(Float)
    swap_min_bytes: Mapped[int | None] = mapped_column(Integer)
    swap_max_bytes: Mapped[int | None] = mapped_column(Integer)
    disk_valid_samples: Mapped[int] = mapped_column(Integer, nullable=False)
    disk_avg_bytes: Mapped[float | None] = mapped_column(Float)
    disk_min_bytes: Mapped[int | None] = mapped_column(Integer)
    disk_max_bytes: Mapped[int | None] = mapped_column(Integer)
    counter_valid_samples: Mapped[int] = mapped_column(Integer, nullable=False)
    counter_reset_count: Mapped[int] = mapped_column(Integer, nullable=False)
    network_sent_delta_bytes: Mapped[int | None] = mapped_column(Integer)
    network_received_delta_bytes: Mapped[int | None] = mapped_column(Integer)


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


class Service(Base):
    __tablename__ = "services"
    __table_args__ = (Index("ix_services_enabled_type", "enabled", "service_type"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    service_type: Mapped[str] = mapped_column(String(24), nullable=False)
    description: Mapped[str | None] = mapped_column(String(500))
    host_id: Mapped[str] = mapped_column(String(128), nullable=False, default="local")
    adapter_type: Mapped[str] = mapped_column(String(32), nullable=False)
    target_url: Mapped[str | None] = mapped_column(String(2048))
    check_interval_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    timeout_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    failure_threshold: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    recovery_threshold: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    registered_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)
    modified_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)
    last_observed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    observations: Mapped[list["ServiceObservation"]] = relationship(
        back_populates="service", cascade="all, delete-orphan"
    )


class ServiceObservation(Base):
    __tablename__ = "service_observations"
    __table_args__ = (Index("ix_service_observations_service_time", "service_id", "observed_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    service_id: Mapped[str] = mapped_column(
        ForeignKey("services.id", ondelete="CASCADE"), nullable=False
    )
    observed_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    execution_state: Mapped[str] = mapped_column(String(24), nullable=False, default="UNKNOWN")
    health_state: Mapped[str] = mapped_column(String(24), nullable=False, default="UNKNOWN")
    task_state: Mapped[str] = mapped_column(String(24), nullable=False, default="UNKNOWN")
    task_name: Mapped[str | None] = mapped_column(String(120))
    task_started_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    task_completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    error_type: Mapped[str | None] = mapped_column(String(64))
    source: Mapped[str] = mapped_column(String(32), nullable=False)
    quality: Mapped[str] = mapped_column(String(24), nullable=False, default="OBSERVED")
    http_status: Mapped[int | None] = mapped_column(Integer)
    response_ms: Mapped[float | None] = mapped_column(Float)
    consecutive_successes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    consecutive_failures: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_success_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    last_failure_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    service: Mapped[Service] = relationship(back_populates="observations")


class HealthCheckHistory(Base):
    __tablename__ = "health_check_history"
    __table_args__ = (Index("ix_health_history_service_time", "service_id", "checked_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    service_id: Mapped[str] = mapped_column(
        ForeignKey("services.id", ondelete="CASCADE"), nullable=False
    )
    checked_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    result: Mapped[str] = mapped_column(String(24), nullable=False)
    http_status: Mapped[int | None] = mapped_column(Integer)
    response_ms: Mapped[float | None] = mapped_column(Float)
    error_type: Mapped[str | None] = mapped_column(String(64))
    consecutive_successes: Mapped[int] = mapped_column(Integer, nullable=False)
    consecutive_failures: Mapped[int] = mapped_column(Integer, nullable=False)


class ServiceEvent(Base):
    __tablename__ = "service_events"
    __table_args__ = (
        Index("ix_service_events_time", "occurred_at"),
        Index("ix_service_events_service_time", "service_id", "occurred_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    service_id: Mapped[str | None] = mapped_column(ForeignKey("services.id", ondelete="CASCADE"))
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    previous_state: Mapped[str | None] = mapped_column(String(24))
    new_state: Mapped[str | None] = mapped_column(String(24))
    occurred_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    source: Mapped[str] = mapped_column(String(32), nullable=False)
    error_type: Mapped[str | None] = mapped_column(String(64))


class ContainerMetric(Base):
    __tablename__ = "container_metrics"
    __table_args__ = (Index("ix_container_metrics_container_time", "container_id", "measured_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    container_id: Mapped[str] = mapped_column(String(128), nullable=False)
    container_name: Mapped[str] = mapped_column(String(255), nullable=False)
    measured_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    cpu_percent: Mapped[float | None] = mapped_column(Float)
    memory_usage_bytes: Mapped[int | None] = mapped_column(Integer)
    memory_limit_bytes: Mapped[int | None] = mapped_column(Integer)
    network_rx_bytes: Mapped[int | None] = mapped_column(Integer)
    network_tx_bytes: Mapped[int | None] = mapped_column(Integer)
    block_read_bytes: Mapped[int | None] = mapped_column(Integer)
    block_write_bytes: Mapped[int | None] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(String(32), nullable=False)
    quality: Mapped[str] = mapped_column(String(24), nullable=False)


class AlertRule(Base):
    __tablename__ = "alert_rules"
    __table_args__ = (Index("ix_alert_rules_enabled_type", "enabled", "rule_type"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    rule_type: Mapped[str] = mapped_column(String(32), nullable=False)
    target_type: Mapped[str] = mapped_column(String(16), nullable=False, default="HOST")
    target_id: Mapped[str | None] = mapped_column(String(128))
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    warning_threshold: Mapped[float | None] = mapped_column(Float)
    critical_threshold: Mapped[float | None] = mapped_column(Float)
    duration_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    critical_duration_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    consecutive_failures: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    recovery_successes: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    cooldown_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=300)
    channel_ids: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now, nullable=False)


class AlertRuleState(Base):
    __tablename__ = "alert_rule_states"
    __table_args__ = (
        UniqueConstraint("rule_id", "target_key", name="uq_alert_rule_state_target"),
        Index("ix_alert_rule_states_evaluated", "last_evaluated_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    rule_id: Mapped[str] = mapped_column(
        ForeignKey("alert_rules.id", ondelete="CASCADE"), nullable=False
    )
    target_key: Mapped[str] = mapped_column(String(128), nullable=False)
    condition_level: Mapped[str] = mapped_column(String(16), nullable=False, default="OK")
    breach_started_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    consecutive_breaches: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    consecutive_recoveries: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_evaluated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=utc_now
    )
    last_data_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    last_notification_at: Mapped[datetime | None] = mapped_column(UTCDateTime())


class Incident(Base):
    __tablename__ = "incidents"
    __table_args__ = (
        Index("ix_incidents_status_created", "status", "first_seen_at"),
        Index("ix_incidents_target_status", "target_id", "status"),
        Index(
            "uq_incidents_active_rule_target",
            "rule_id",
            "target_key",
            unique=True,
            sqlite_where=text("status != 'RESOLVED'"),
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    rule_id: Mapped[str | None] = mapped_column(ForeignKey("alert_rules.id", ondelete="SET NULL"))
    rule_name: Mapped[str] = mapped_column(String(120), nullable=False)
    target_type: Mapped[str] = mapped_column(String(16), nullable=False)
    target_id: Mapped[str | None] = mapped_column(String(128))
    target_key: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="OPEN")
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    first_seen_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    last_observed_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    observed_value: Mapped[float | None] = mapped_column(Float)
    cause: Mapped[str] = mapped_column(String(500), nullable=False)
    acknowledgement_note: Mapped[str | None] = mapped_column(String(500))
    closure_reason: Mapped[str | None] = mapped_column(String(32))


class NotificationChannel(Base):
    __tablename__ = "notification_channels"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    channel_type: Mapped[str] = mapped_column(String(16), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    config: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now, nullable=False)


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_created", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    incident_id: Mapped[str | None] = mapped_column(ForeignKey("incidents.id", ondelete="SET NULL"))
    notification_type: Mapped[str] = mapped_column(String(24), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    message: Mapped[str] = mapped_column(String(1000), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now, nullable=False)
    read_at: Mapped[datetime | None] = mapped_column(UTCDateTime())


class NotificationDelivery(Base):
    __tablename__ = "notification_deliveries"
    __table_args__ = (
        UniqueConstraint("notification_id", "channel_id", name="uq_delivery_notification_channel"),
        Index("ix_notification_deliveries_status_due", "status", "next_attempt_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    notification_id: Mapped[str] = mapped_column(
        ForeignKey("notifications.id", ondelete="CASCADE"), nullable=False
    )
    channel_id: Mapped[str] = mapped_column(
        ForeignKey("notification_channels.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="PENDING")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    next_attempt_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=utc_now
    )
    last_attempt_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    last_error: Mapped[str | None] = mapped_column(String(128))
    sent_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now, nullable=False)
