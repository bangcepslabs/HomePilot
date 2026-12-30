from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ServiceType(StrEnum):
    DOCKER = "DOCKER"
    HTTP = "HTTP"
    APPLICATION = "APPLICATION"
    CUSTOM = "CUSTOM"


class ExecutionState(StrEnum):
    UNKNOWN = "UNKNOWN"
    RUNNING = "RUNNING"
    STOPPED = "STOPPED"
    RESTARTING = "RESTARTING"
    PAUSED = "PAUSED"


class HealthState(StrEnum):
    UNKNOWN = "UNKNOWN"
    HEALTHY = "HEALTHY"
    DEGRADED = "DEGRADED"
    UNHEALTHY = "UNHEALTHY"
    OFFLINE = "OFFLINE"
    STALE = "STALE"


class TaskState(StrEnum):
    UNKNOWN = "UNKNOWN"
    IDLE = "IDLE"
    RUNNING = "RUNNING"
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"


class ServiceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}$")
    name: str = Field(min_length=1, max_length=120)
    service_type: ServiceType
    description: str | None = Field(default=None, max_length=500)
    host_id: str = Field(default="local", min_length=1, max_length=128)
    adapter_type: str = Field(
        default="MOCK", pattern=r"^(HTTP|DOCKER|BLOGPILOT|PUBLICHUB|IMMICH|MOCK)$"
    )
    target_url: str | None = Field(default=None, max_length=2048)
    check_interval_seconds: int = Field(default=30, ge=5, le=3600)
    timeout_seconds: int = Field(default=3, ge=1, le=10)
    failure_threshold: int = Field(default=3, ge=1, le=20)
    recovery_threshold: int = Field(default=2, ge=1, le=20)
    enabled: bool = True


class ServicePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    target_url: str | None = Field(default=None, max_length=2048)
    check_interval_seconds: int | None = Field(default=None, ge=5, le=3600)
    timeout_seconds: int | None = Field(default=None, ge=1, le=10)
    failure_threshold: int | None = Field(default=None, ge=1, le=20)
    recovery_threshold: int | None = Field(default=None, ge=1, le=20)
    enabled: bool | None = None


class ServiceDependencyInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    requires: list[str] = Field(default_factory=list, max_length=50)


class DependencyServiceItem(BaseModel):
    id: str
    name: str
    enabled: bool
    health_state: HealthState
    quality: str


class ServiceDependencyResponse(BaseModel):
    service_id: str
    requires: list[DependencyServiceItem]
    required_by: list[dict[str, str]]
    dependencies_ready: bool
    blockers: list[dict[str, str]]


class ServiceDependencyNode(BaseModel):
    id: str
    name: str
    enabled: bool
    health_state: HealthState
    quality: str
    layer: int
    dependencies_ready: bool
    blocker_count: int


class ServiceDependencyEdge(BaseModel):
    prerequisite_id: str
    dependent_id: str


class ServiceDependencyGraphResponse(BaseModel):
    nodes: list[ServiceDependencyNode]
    edges: list[ServiceDependencyEdge]
    total: int
    truncated: bool
    cycle_detected: bool


class ServiceResponse(BaseModel):
    id: str
    name: str
    service_type: ServiceType
    description: str | None
    host_id: str
    adapter_type: str
    target_url: str | None
    check_interval_seconds: int
    timeout_seconds: int
    failure_threshold: int
    recovery_threshold: int
    enabled: bool
    registered_at: datetime
    modified_at: datetime
    last_observed_at: datetime | None
    adapter_version: str | None = None
    connection_state: str = "UNKNOWN"
    database_state: str = "UNKNOWN"
    service_version: str | None = None
    uptime_seconds: float | None = None
    capabilities: list[str] = Field(default_factory=list)
    unresolved_event_count: int | None = None
    last_job_success_at: datetime | None = None
    last_job_failure_at: datetime | None = None
    execution_state: ExecutionState = ExecutionState.UNKNOWN
    health_state: HealthState = HealthState.UNKNOWN
    task_state: TaskState = TaskState.UNKNOWN
    task_name: str | None = None
    task_started_at: datetime | None = None
    task_completed_at: datetime | None = None
    error_type: str | None = None
    source: str = "NONE"
    quality: str = "UNOBSERVED"
    http_status: int | None = None
    response_ms: float | None = None
    consecutive_successes: int = 0
    consecutive_failures: int = 0
    last_success_at: datetime | None = None
    last_failure_at: datetime | None = None


class ServiceList(BaseModel):
    items: list[ServiceResponse]
    total: int
    limit: int
    offset: int


class HealthHistoryItem(BaseModel):
    checked_at: datetime
    result: HealthState
    http_status: int | None
    response_ms: float | None
    error_type: str | None
    consecutive_successes: int
    consecutive_failures: int


class EventResponse(BaseModel):
    id: str
    service_id: str | None
    event_type: str
    previous_state: str | None
    new_state: str | None
    occurred_at: datetime
    source: str
    error_type: str | None


class CharacterState(BaseModel):
    service_id: str
    state: Literal["UNKNOWN", "IDLE", "WORKING", "SUCCESS", "WARNING", "ERROR", "OFFLINE"]
    reason: str
    observed_at: datetime | None
    task_completed_at: datetime | None
    recovery_action: str | None = None
    recovery_status: str | None = None
    recovery_reason: str | None = None
    recovery_cooldown_until: datetime | None = None
    recovery_consecutive_failures: int = 0
    recovery_incident_attempts: int = 0
    recovery_hourly_attempts: int = 0
    recovery_daily_attempts: int = 0
    recovery_admin_required: bool = False
