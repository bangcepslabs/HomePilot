from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class HealthResponse(BaseModel):
    status: str


class PasswordConfirmRequest(BaseModel):
    password: str


class CollectorState(StrEnum):
    RUNNING = "RUNNING"
    WARMING_UP = "WARMING_UP"
    DEGRADED = "DEGRADED"
    DISABLED = "DISABLED"
    NOT_CONFIGURED = "NOT_CONFIGURED"


class DatabaseCapacityState(StrEnum):
    UNKNOWN = "UNKNOWN"
    OK = "OK"
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"


class SystemStatusResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: str
    environment: str
    started_at_utc: datetime
    started_at_local: datetime
    uptime_seconds: float
    collector_state: CollectorState
    collection_mode: str
    last_success_at_utc: datetime | None
    consecutive_failures: int
    database_size_bytes: int
    database_wal_size_bytes: int
    database_capacity_state: DatabaseCapacityState
    database_capacity_limit_bytes: int
    host_agent_status: str
    docker_collector_status: str
    executor_status: str
    ai_provider_status: str
    external_notifications_status: str
    background_worker_status: dict[str, str]
    background_worker_last_heartbeat_at_utc: dict[str, datetime | None]


class BackupRunSummary(BaseModel):
    status: str
    started_at_utc: datetime | None
    finished_at_utc: datetime | None
    backup_size_bytes: int | None


class BackupAutomationStatusResponse(BaseModel):
    configured: bool
    status: str
    started_at_utc: datetime | None
    finished_at_utc: datetime | None
    backup_size_bytes: int | None
    age_seconds: int | None
    history: list[BackupRunSummary]
    restore_verification: BackupRunSummary | None = None


class OperationsReportRunSummary(BaseModel):
    status: str
    started_at_utc: datetime
    finished_at_utc: datetime
    report_size_bytes: int | None


class OperationsReportStatusResponse(BaseModel):
    configured: bool
    status: str
    started_at_utc: datetime | None
    finished_at_utc: datetime | None
    age_seconds: int | None
    report_size_bytes: int | None
    history: list[OperationsReportRunSummary]


class AutomationQueueStatus(BaseModel):
    queue: str
    pending_count: int
    oldest_pending_age_seconds: int | None


class AutomationQueuesResponse(BaseModel):
    observed_at_utc: datetime
    items: list[AutomationQueueStatus]


class WorkerHealthHistoryEntry(BaseModel):
    worker_name: str
    status: str
    sampled_at_utc: datetime
    heartbeat_at_utc: datetime | None


class WorkerHealthHistoryResponse(BaseModel):
    from_utc: datetime
    to_utc: datetime
    sample_interval_seconds: int
    truncated: bool
    items: list[WorkerHealthHistoryEntry]


class WorkerHealthTrendResponse(BaseModel):
    from_utc: datetime
    to_utc: datetime
    sample_interval_seconds: int
    bucket_interval_seconds: int
    source_sample_count: int
    truncated: bool
    items: list[WorkerHealthHistoryEntry]


class HostInfoResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    host_id: str
    host_name: str | None
    host_name_reason: str | None
    operating_system: str | None
    kernel_version: str | None
    cpu_model: str | None
    logical_cores: int | None
    physical_cores: int | None
    memory_total_bytes: int | None
    boot_time_utc: datetime | None
    collection_mode: str
    observed_scope: str
    quality: str
    unsupported: dict[str, str]


class CurrentMetricsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    host_id: str
    measured_at_utc: datetime | None
    measured_at_local: datetime | None
    freshness: str
    collection_mode: str
    observed_scope: str
    collection_state: CollectorState
    quality: str
    quality_reason: str | None
    cpu_percent: float | None
    cpu_per_core_percent: list[float | None]
    cpu_load_average: list[float | None]
    memory_total_bytes: int | None
    memory_available_bytes: int | None
    memory_used_bytes: int | None
    memory_percent: float | None
    swap_total_bytes: int | None
    swap_used_bytes: int | None
    swap_percent: float | None
    disk_total_bytes: int | None
    disk_used_bytes: int | None
    disk_free_bytes: int | None
    disk_percent: float | None
    disk_read_bytes: int | None
    disk_write_bytes: int | None
    network_bytes_sent: int | None
    network_bytes_received: int | None
    uptime_seconds: float | None
    temperatures_celsius: dict[str, float | None]
    unsupported: dict[str, str]


class HistoryPoint(BaseModel):
    measured_at_utc: datetime
    measured_at_local: datetime
    samples: int
    collection_mode: str
    observed_scope: str
    quality: str
    cpu_percent: float | None
    memory_used_bytes: int | None
    memory_percent: float | None
    swap_used_bytes: int | None
    swap_percent: float | None
    disk_used_bytes: int | None
    disk_percent: float | None
    network_bytes_sent: int | None
    network_bytes_received: int | None
    uptime_seconds: float | None


class HistoryResponse(BaseModel):
    host_id: str
    start_utc: datetime
    end_utc: datetime
    bucket_seconds: int | None
    points: list[HistoryPoint]
    truncated: bool


class AggregateHistoryPoint(BaseModel):
    measured_at_utc: datetime
    measured_at_local: datetime
    resolution: str
    observed_samples: int
    expected_samples: int
    missing_samples: int
    quality: str
    cpu_avg: float | None
    cpu_min: float | None
    cpu_max: float | None
    memory_avg_bytes: float | None
    memory_min_bytes: int | None
    memory_max_bytes: int | None
    swap_avg_bytes: float | None
    swap_min_bytes: int | None
    swap_max_bytes: int | None
    disk_avg_bytes: float | None
    disk_min_bytes: int | None
    disk_max_bytes: int | None
    network_sent_delta_bytes: int | None
    network_received_delta_bytes: int | None
    counter_valid_samples: int
    counter_reset_count: int


class AggregateHistoryResponse(BaseModel):
    host_id: str
    start_utc: datetime
    end_utc: datetime
    resolution: str
    total: int
    items: list[AggregateHistoryPoint]
    truncated: bool


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=1, max_length=1024)


class AdminResponse(BaseModel):
    username: str


class ErrorEnvelope(BaseModel):
    error: dict[str, str]
