from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator


class RecoveryAction(StrEnum):
    START = "START"
    STOP = "STOP"
    RESTART = "RESTART"
    HEALTH_CHECK = "HEALTH_CHECK"


class ExecutionMode(StrEnum):
    DRY_RUN = "DRY_RUN"
    MANUAL_APPROVAL = "MANUAL_APPROVAL"
    AUTOMATIC = "AUTOMATIC"


class ActionStatus(StrEnum):
    REQUESTED = "REQUESTED"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    APPROVED = "APPROVED"
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    VERIFYING = "VERIFYING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"
    EXPIRED = "EXPIRED"
    BLOCKED = "BLOCKED"
    UNKNOWN_OUTCOME = "UNKNOWN_OUTCOME"
    SIMULATED = "SIMULATED"


class RecoveryPolicyInput(BaseModel):
    enabled: bool = False
    allowed_actions: list[RecoveryAction] = Field(default_factory=list, max_length=4)
    allowed_incident_types: list[str] = Field(
        default_factory=lambda: ["SERVICE_HEALTH"], max_length=12
    )
    minimum_consecutive_failures: int = Field(default=3, ge=1, le=100)
    minimum_incident_seconds: int = Field(default=60, ge=0, le=86400)
    maximum_attempts: int = Field(default=2, ge=1, le=10)
    cooldown_seconds: int = Field(default=900, ge=60, le=86400)
    execution_timeout_seconds: int = Field(default=60, ge=1, le=600)
    verification_timeout_seconds: int = Field(default=120, ge=1, le=1800)
    hourly_limit: int = Field(default=2, ge=1, le=24)
    daily_limit: int = Field(default=3, ge=1, le=100)
    approval_required: bool = True
    automatic_dependencies_verified: bool = False
    automatic_dependencies_verified: bool = False

    @model_validator(mode="after")
    def require_enum_actions(self):
        if len(set(self.allowed_actions)) != len(self.allowed_actions):
            raise ValueError("allowed_actions must not contain duplicates")
        return self


class ActionRequestInput(BaseModel):
    service_id: str = Field(min_length=1, max_length=64)
    action: RecoveryAction
    mode: ExecutionMode = ExecutionMode.DRY_RUN
    incident_id: str | None = Field(default=None, max_length=36)


class CircuitBreakerResetInput(BaseModel):
    reason: str = Field(min_length=8, max_length=500)

    @model_validator(mode="after")
    def validate_reason(self):
        self.reason = self.reason.strip()
        if len(self.reason) < 8:
            raise ValueError("circuit breaker reset reason must contain at least 8 characters")
        return self


class RecoveryDecisionResponse(BaseModel):
    service_id: str
    action: RecoveryAction
    mode: ExecutionMode
    allowed: bool
    requires_approval: bool
    execution_available: bool
    service_health: str
    target_snapshot: str
    policy_version: int | None
    reasons: list[str]
    expected_impact: str


class ActionRequestResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    service_id: str
    target_snapshot: str
    action_type: str
    execution_mode: str
    status: str
    policy_id: str | None
    policy_version: int | None
    incident_id: str | None
    request_admin_id: str | None
    request_source: str
    evaluation_observation_id: str | None
    approver_admin_id: str | None
    requested_at: datetime
    approval_expires_at: datetime | None
    approved_at: datetime | None
    started_at: datetime | None
    completed_at: datetime | None
    execution_result: str | None
    result_code: str | None
    result_summary: str | None
    verification_state: str | None
    verification_started_at: datetime | None
    verification_deadline_at: datetime | None
    verification_completed_at: datetime | None
    verification_last_observation_id: str | None
    verification_last_observed_at: datetime | None
    verification_consecutive_successes: int
    verification_reason: str | None


class MaintenanceInput(BaseModel):
    starts_at: datetime
    ends_at: datetime
    reason: str = Field(min_length=1, max_length=500)
    suppress_alerts: bool = False

    @model_validator(mode="after")
    def validate_window(self):
        if self.starts_at.tzinfo is None or self.ends_at.tzinfo is None:
            raise ValueError("maintenance times must include a timezone")
        if self.ends_at <= self.starts_at:
            raise ValueError("maintenance end must be after start")
        if (self.ends_at - self.starts_at).total_seconds() > 7 * 86400:
            raise ValueError("maintenance window cannot exceed 7 days")
        return self


class MaintenanceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    service_id: str
    starts_at: datetime
    ends_at: datetime
    reason: str
    created_by_admin_id: str
    enabled: bool
    suppress_alerts: bool
    created_at: datetime
    active_now: bool = False


class AuditLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    actor_admin_id: str | None
    action_request_id: str | None
    service_id: str | None
    target_snapshot: str | None
    action_type: str
    policy_version: int | None
    incident_id: str | None
    execution_mode: str | None
    outcome: str
    reason_code: str | None
    occurred_at: datetime
