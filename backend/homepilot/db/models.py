from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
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
        Index("uq_host_metrics_agent_sequence", "agent_id", "agent_sequence", unique=True),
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
    cpu_load_average: Mapped[list[float | None]] = mapped_column(JSON, default=list)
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
    disk_read_bytes: Mapped[int | None] = mapped_column(Integer)
    disk_write_bytes: Mapped[int | None] = mapped_column(Integer)
    network_bytes_sent: Mapped[int | None] = mapped_column(Integer)
    network_bytes_received: Mapped[int | None] = mapped_column(Integer)
    uptime_seconds: Mapped[float | None] = mapped_column(Float)
    temperatures_celsius: Mapped[dict[str, float | None]] = mapped_column(JSON, default=dict)
    unsupported: Mapped[dict[str, str]] = mapped_column(JSON, default=dict)
    agent_id: Mapped[str | None] = mapped_column(String(128))
    agent_version: Mapped[str | None] = mapped_column(String(64))
    agent_sequence: Mapped[int | None] = mapped_column(Integer)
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


class WorkerHealthSample(Base):
    __tablename__ = "worker_health_samples"
    __table_args__ = (
        Index("ix_worker_health_samples_sampled_at", "sampled_at"),
        Index("ix_worker_health_samples_worker_sampled", "worker_name", "sampled_at"),
    )

    worker_name: Mapped[str] = mapped_column(String(64), primary_key=True)
    sampled_at: Mapped[datetime] = mapped_column(UTCDateTime(), primary_key=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    heartbeat_at: Mapped[datetime | None] = mapped_column(UTCDateTime())


class AnalysisRun(Base):
    __tablename__ = "analysis_runs"
    __table_args__ = (Index("ix_analysis_runs_started", "started_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    started_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now)
    completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="RUNNING")
    algorithm_version: Mapped[str] = mapped_column(String(32), nullable=False)
    baseline_hours: Mapped[int] = mapped_column(Integer, nullable=False, default=24)
    sample_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    anomaly_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_code: Mapped[str | None] = mapped_column(String(64))


class AnomalyEvent(Base):
    __tablename__ = "anomaly_events"
    __table_args__ = (
        UniqueConstraint("dedupe_key", name="uq_anomaly_events_dedupe"),
        Index("ix_anomaly_events_state_time", "state", "last_seen_at"),
        Index("ix_anomaly_events_target_metric", "target_type", "target_id", "metric"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    dedupe_key: Mapped[str] = mapped_column(String(256), nullable=False)
    target_type: Mapped[str] = mapped_column(String(24), nullable=False)
    target_id: Mapped[str] = mapped_column(String(128), nullable=False)
    target_name: Mapped[str] = mapped_column(String(120), nullable=False)
    metric: Mapped[str] = mapped_column(String(48), nullable=False)
    source: Mapped[str] = mapped_column(String(32), nullable=False)
    scope: Mapped[str] = mapped_column(String(64), nullable=False, default="default")
    state: Mapped[str] = mapped_column(String(16), nullable=False, default="OPEN")
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    algorithm: Mapped[str] = mapped_column(String(32), nullable=False)
    algorithm_version: Mapped[str] = mapped_column(String(32), nullable=False)
    baseline_hours: Mapped[int] = mapped_column(Integer, nullable=False, default=24)
    first_seen_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    value: Mapped[float] = mapped_column(Float, nullable=False)
    baseline: Mapped[float] = mapped_column(Float, nullable=False)
    scale: Mapped[float | None] = mapped_column(Float)
    deviation_score: Mapped[float | None] = mapped_column(Float)
    sample_count: Mapped[int] = mapped_column(Integer, nullable=False)
    window_start: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    window_end: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    quality: Mapped[str] = mapped_column(String(24), nullable=False)
    related_observation_id: Mapped[str | None] = mapped_column(String(36))
    incident_id: Mapped[str | None] = mapped_column(String(36))


class TrendEstimate(Base):
    __tablename__ = "trend_estimates"
    __table_args__ = (
        UniqueConstraint(
            "target_type",
            "target_id",
            "metric",
            "source",
            "scope",
            name="uq_trend_estimate_target_metric_source_scope",
        ),
        Index(
            "ix_trend_estimates_target_metric_time",
            "target_type",
            "target_id",
            "metric",
            "computed_at",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    target_type: Mapped[str] = mapped_column(String(24), nullable=False)
    target_id: Mapped[str] = mapped_column(String(128), nullable=False)
    target_name: Mapped[str] = mapped_column(String(120), nullable=False)
    metric: Mapped[str] = mapped_column(String(48), nullable=False)
    source: Mapped[str] = mapped_column(String(32), nullable=False)
    scope: Mapped[str] = mapped_column(String(64), nullable=False, default="default")
    algorithm_version: Mapped[str] = mapped_column(String(32), nullable=False)
    computed_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now)
    window_start: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    window_end: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    sample_count: Mapped[int] = mapped_column(Integer, nullable=False)
    current_value: Mapped[float | None] = mapped_column(Float)
    slope_per_hour: Mapped[float | None] = mapped_column(Float)
    threshold_value: Mapped[float | None] = mapped_column(Float)
    hours_to_threshold: Mapped[float | None] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    quality: Mapped[str] = mapped_column(String(24), nullable=False)


class AIAnalysisJob(Base):
    __tablename__ = "ai_analysis_jobs"
    __table_args__ = (
        UniqueConstraint("request_fingerprint", name="uq_ai_analysis_job_fingerprint"),
        Index("ix_ai_analysis_jobs_status_created", "status", "created_at"),
        Index(
            "ix_ai_analysis_jobs_target_type_period",
            "target_key",
            "analysis_type",
            "period_start",
            "period_end",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    analysis_type: Mapped[str] = mapped_column(String(32), nullable=False)
    target_key: Mapped[str] = mapped_column(String(128), nullable=False, default="system")
    provider: Mapped[str] = mapped_column(String(24), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="PENDING")
    request_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    period_start: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    period_end: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    input_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    result_json: Mapped[dict | None] = mapped_column(JSON)
    error_code: Mapped[str | None] = mapped_column(String(48))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now)
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())


class AIReport(Base):
    __tablename__ = "ai_analysis_reports"
    __table_args__ = (
        UniqueConstraint("analysis_type", "period_start", "period_end", name="uq_ai_report_period"),
        Index("ix_ai_reports_generated", "generated_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    job_id: Mapped[str] = mapped_column(
        ForeignKey("ai_analysis_jobs.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    analysis_type: Mapped[str] = mapped_column(String(32), nullable=False)
    provider: Mapped[str] = mapped_column(String(24), nullable=False)
    period_start: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    period_end: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    content_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    generated_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now)


class AIProviderSettings(Base):
    __tablename__ = "ai_provider_settings"

    id: Mapped[str] = mapped_column(String(24), primary_key=True, default="default")
    provider: Mapped[str] = mapped_column(String(24), nullable=False, default="RULE")
    automatic_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    daily_reports_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    daily_report_time: Mapped[str] = mapped_column(String(5), nullable=False, default="08:00")
    weekly_reports_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    weekly_report_weekday: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    weekly_report_time: Mapped[str] = mapped_column(String(5), nullable=False, default="08:00")
    report_retention_days: Mapped[int] = mapped_column(Integer, nullable=False, default=365)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now)


class AIWorkerLease(Base):
    """Database-backed singleton lease shared by all application processes."""

    __tablename__ = "ai_worker_leases"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    owner_token: Mapped[str | None] = mapped_column(String(36), nullable=True)
    lease_expires_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now)


class AIUsageRecord(Base):
    __tablename__ = "ai_usage_records"
    __table_args__ = (Index("ix_ai_usage_created_provider", "created_at", "provider"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    job_id: Mapped[str] = mapped_column(
        ForeignKey("ai_analysis_jobs.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    provider: Mapped[str] = mapped_column(String(24), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now)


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
    last_reauthenticated_at: Mapped[datetime | None] = mapped_column(UTCDateTime())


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
    collection_started_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    target_snapshot: Mapped[str | None] = mapped_column(String(64))
    adapter_version: Mapped[str | None] = mapped_column(String(32))
    connection_state: Mapped[str] = mapped_column(String(24), nullable=False, default="UNKNOWN")
    execution_state: Mapped[str] = mapped_column(String(24), nullable=False, default="UNKNOWN")
    health_state: Mapped[str] = mapped_column(String(24), nullable=False, default="UNKNOWN")
    database_state: Mapped[str] = mapped_column(String(24), nullable=False, default="UNKNOWN")
    service_version: Mapped[str | None] = mapped_column(String(128))
    uptime_seconds: Mapped[float | None] = mapped_column(Float)
    capabilities: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    unresolved_event_count: Mapped[int | None] = mapped_column(Integer)
    last_job_success_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    last_job_failure_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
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


class ServiceDependency(Base):
    """Directed dependency edge: service_id requires dependency_id."""

    __tablename__ = "service_dependencies"
    __table_args__ = (
        Index("ix_service_dependencies_dependency", "dependency_id"),
        CheckConstraint("service_id <> dependency_id", name="ck_service_dependency_not_self"),
    )

    service_id: Mapped[str] = mapped_column(
        ForeignKey("services.id", ondelete="CASCADE"), primary_key=True
    )
    dependency_id: Mapped[str] = mapped_column(
        ForeignKey("services.id", ondelete="CASCADE"), primary_key=True
    )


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
    notification_type: Mapped[str] = mapped_column(String(48), nullable=False)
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


class RecoveryPolicy(Base):
    __tablename__ = "recovery_policies"
    __table_args__ = (
        UniqueConstraint("service_id", name="uq_recovery_policy_service"),
        Index("ix_recovery_policies_enabled", "enabled"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    service_id: Mapped[str] = mapped_column(
        ForeignKey("services.id", ondelete="CASCADE"), nullable=False
    )
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    allowed_actions: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    allowed_incident_types: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    minimum_consecutive_failures: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    minimum_incident_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=60)
    maximum_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    cooldown_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=900)
    execution_timeout_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=60)
    verification_timeout_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=120)
    hourly_limit: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    daily_limit: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    approval_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    automatic_dependencies_verified: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    circuit_open: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    circuit_opened_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    circuit_open_reason: Mapped[str | None] = mapped_column(String(64))
    circuit_incident_id: Mapped[str | None] = mapped_column(String(36))
    circuit_action_id: Mapped[str | None] = mapped_column(String(36))
    circuit_failure_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    circuit_last_result: Mapped[str | None] = mapped_column(String(32))
    circuit_last_reset_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    circuit_last_reset_admin_id: Mapped[str | None] = mapped_column(
        ForeignKey("admins.id", ondelete="SET NULL")
    )
    circuit_reset_reason: Mapped[str | None] = mapped_column(String(500))
    last_attempt_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now)


class RecoveryPolicyEvaluation(Base):
    __tablename__ = "recovery_policy_evaluations"
    __table_args__ = (
        UniqueConstraint("policy_id", name="uq_recovery_policy_evaluation_policy"),
        Index("ix_recovery_policy_evaluations_result_time", "last_result", "last_evaluated_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    policy_id: Mapped[str] = mapped_column(
        ForeignKey("recovery_policies.id", ondelete="CASCADE"), nullable=False
    )
    service_id: Mapped[str] = mapped_column(
        ForeignKey("services.id", ondelete="CASCADE"), nullable=False
    )
    policy_version: Mapped[int] = mapped_column(Integer, nullable=False)
    target_snapshot: Mapped[str] = mapped_column(String(64), nullable=False)
    incident_id: Mapped[str | None] = mapped_column(String(36))
    last_observation_id: Mapped[str | None] = mapped_column(String(36))
    last_collection_started_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    last_observed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    consecutive_failures: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    first_failure_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    last_evaluated_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    last_result: Mapped[str] = mapped_column(String(24), nullable=False)
    last_reason: Mapped[str] = mapped_column(String(64), nullable=False)
    incident_attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    hourly_attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    daily_attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_action_id: Mapped[str | None] = mapped_column(String(36))
    cooldown_until: Mapped[datetime | None] = mapped_column(UTCDateTime())


class ActionRequest(Base):
    __tablename__ = "action_requests"
    __table_args__ = (
        Index("ix_action_requests_service_created", "service_id", "requested_at"),
        Index("ix_action_requests_status_created", "status", "requested_at"),
        Index(
            "uq_action_requests_active_service",
            "service_id",
            unique=True,
            sqlite_where=text(
                "status IN ('AWAITING_APPROVAL','APPROVED','QUEUED','RUNNING',"
                "'VERIFYING','UNKNOWN_OUTCOME')"
            ),
        ),
        UniqueConstraint("idempotency_key", name="uq_action_request_idempotency"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    service_id: Mapped[str] = mapped_column(
        ForeignKey("services.id", ondelete="RESTRICT"), nullable=False
    )
    target_snapshot: Mapped[str] = mapped_column(String(64), nullable=False)
    dependency_fingerprint: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default="4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945",
    )
    action_type: Mapped[str] = mapped_column(String(24), nullable=False)
    execution_mode: Mapped[str] = mapped_column(String(24), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="REQUESTED")
    policy_id: Mapped[str | None] = mapped_column(
        ForeignKey("recovery_policies.id", ondelete="SET NULL")
    )
    policy_version: Mapped[int | None] = mapped_column(Integer)
    incident_id: Mapped[str | None] = mapped_column(ForeignKey("incidents.id", ondelete="SET NULL"))
    request_admin_id: Mapped[str | None] = mapped_column(
        ForeignKey("admins.id", ondelete="RESTRICT")
    )
    request_source: Mapped[str] = mapped_column(String(24), nullable=False, default="MANUAL")
    evaluation_observation_id: Mapped[str | None] = mapped_column(String(36))
    approver_admin_id: Mapped[str | None] = mapped_column(
        ForeignKey("admins.id", ondelete="RESTRICT")
    )
    requested_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now)
    approval_expires_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    approved_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    lease_expires_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    worker_id: Mapped[str | None] = mapped_column(String(64))
    execution_result: Mapped[str | None] = mapped_column(String(24))
    result_code: Mapped[str | None] = mapped_column(String(64))
    result_summary: Mapped[str | None] = mapped_column(String(500))
    verification_state: Mapped[str | None] = mapped_column(String(24))
    verification_started_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    verification_deadline_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    verification_completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    verification_last_observation_id: Mapped[str | None] = mapped_column(String(36))
    verification_last_observed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    verification_consecutive_successes: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    verification_reason: Mapped[str | None] = mapped_column(String(64))
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)


class ActionApproval(Base):
    __tablename__ = "action_approvals"
    __table_args__ = (UniqueConstraint("action_request_id", name="uq_action_approval_request"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    action_request_id: Mapped[str] = mapped_column(
        ForeignKey("action_requests.id", ondelete="CASCADE"), nullable=False
    )
    admin_id: Mapped[str] = mapped_column(
        ForeignKey("admins.id", ondelete="RESTRICT"), nullable=False
    )
    approved_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    action_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)


class ActionAttempt(Base):
    __tablename__ = "action_attempts"
    __table_args__ = (
        UniqueConstraint("action_request_id", "attempt_number", name="uq_action_attempt_number"),
        Index("ix_action_attempts_service_started", "service_id", "started_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    action_request_id: Mapped[str] = mapped_column(
        ForeignKey("action_requests.id", ondelete="CASCADE"), nullable=False
    )
    service_id: Mapped[str] = mapped_column(
        ForeignKey("services.id", ondelete="RESTRICT"), nullable=False
    )
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    started_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    result_code: Mapped[str | None] = mapped_column(String(64))
    verification_state: Mapped[str | None] = mapped_column(String(24))


class MaintenanceWindow(Base):
    __tablename__ = "maintenance_windows"
    __table_args__ = (
        Index("ix_maintenance_windows_service_time", "service_id", "starts_at", "ends_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    service_id: Mapped[str] = mapped_column(
        ForeignKey("services.id", ondelete="CASCADE"), nullable=False
    )
    starts_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    ends_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    created_by_admin_id: Mapped[str] = mapped_column(
        ForeignKey("admins.id", ondelete="RESTRICT"), nullable=False
    )
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    suppress_alerts: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_logs_occurred", "occurred_at"),
        Index("ix_audit_logs_target_time", "service_id", "occurred_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    actor_admin_id: Mapped[str | None] = mapped_column(ForeignKey("admins.id", ondelete="SET NULL"))
    action_request_id: Mapped[str | None] = mapped_column(
        ForeignKey("action_requests.id", ondelete="SET NULL")
    )
    service_id: Mapped[str | None] = mapped_column(String(64))
    target_snapshot: Mapped[str | None] = mapped_column(String(64))
    action_type: Mapped[str] = mapped_column(String(48), nullable=False)
    policy_version: Mapped[int | None] = mapped_column(Integer)
    incident_id: Mapped[str | None] = mapped_column(String(36))
    execution_mode: Mapped[str | None] = mapped_column(String(24))
    outcome: Mapped[str] = mapped_column(String(32), nullable=False)
    reason_code: Mapped[str | None] = mapped_column(String(64))
    occurred_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now)
