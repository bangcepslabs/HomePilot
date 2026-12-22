from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class AlertRuleInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    rule_type: Literal[
        "CPU",
        "MEMORY",
        "DISK",
        "SERVICE_HEALTH",
        "SERVICE_EXECUTION",
        "RESPONSE_TIME",
        "TASK_FAILURE",
        "COLLECTOR",
        "DATA_FRESHNESS",
    ]
    target_type: Literal["HOST", "SERVICE"] = "HOST"
    target_id: str | None = Field(default=None, max_length=128)
    enabled: bool = True
    warning_threshold: float | None = Field(default=None, ge=0)
    critical_threshold: float | None = Field(default=None, ge=0)
    duration_seconds: int = Field(default=0, ge=0, le=86400)
    critical_duration_seconds: int = Field(default=0, ge=0, le=86400)
    consecutive_failures: int = Field(default=1, ge=1, le=100)
    recovery_successes: int = Field(default=2, ge=1, le=100)
    cooldown_seconds: int = Field(default=300, ge=0, le=86400)
    channel_ids: list[str] = Field(default_factory=list, max_length=8)

    @model_validator(mode="after")
    def validate_rule(self):
        if self.target_type == "SERVICE" and not self.target_id:
            raise ValueError("service rules require target_id")
        if self.target_type == "HOST" and self.rule_type in {
            "SERVICE_HEALTH",
            "SERVICE_EXECUTION",
            "RESPONSE_TIME",
            "TASK_FAILURE",
        }:
            raise ValueError("service rule type requires SERVICE target")
        if self.target_type == "SERVICE" and self.rule_type in {
            "CPU",
            "MEMORY",
            "DISK",
            "COLLECTOR",
        }:
            raise ValueError("host rule type requires HOST target")
        if self.rule_type in {"CPU", "MEMORY", "DISK", "RESPONSE_TIME"}:
            if self.warning_threshold is None and self.critical_threshold is None:
                raise ValueError("metric rules require at least one threshold")
            if (
                self.warning_threshold is not None
                and self.critical_threshold is not None
                and self.warning_threshold > self.critical_threshold
            ):
                raise ValueError("warning threshold cannot exceed critical threshold")
        return self


class AlertRuleResponse(AlertRuleInput):
    id: str
    created_at: datetime
    updated_at: datetime


class IncidentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    rule_id: str | None
    rule_name: str
    target_type: str
    target_id: str | None
    status: str
    severity: str
    first_seen_at: datetime
    last_observed_at: datetime
    resolved_at: datetime | None
    observed_value: float | None
    cause: str
    acknowledgement_note: str | None
    closure_reason: str | None


class IncidentAcknowledge(BaseModel):
    model_config = ConfigDict(extra="forbid")
    note: str | None = Field(default=None, max_length=500)


class NotificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    incident_id: str | None
    notification_type: str
    severity: str
    title: str
    message: str
    created_at: datetime
    read_at: datetime | None


class IncidentListResponse(BaseModel):
    items: list[IncidentResponse]
    total: int
    limit: int
    offset: int


class NotificationListResponse(BaseModel):
    items: list[NotificationResponse]
    total: int
    unread_count: int
    limit: int
    offset: int


class ChannelInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=120)
    channel_type: Literal["IN_APP", "TELEGRAM", "NTFY"]
    enabled: bool = False
    server_url: str | None = Field(default=None, max_length=512)
    topic: str | None = Field(default=None, max_length=128)

    @model_validator(mode="after")
    def validate_fields(self):
        if self.channel_type == "NTFY" and not self.server_url:
            raise ValueError("ntfy channel requires server_url")
        if self.channel_type != "NTFY" and (self.server_url or self.topic):
            raise ValueError("server_url and topic are only valid for ntfy")
        return self


class ChannelResponse(BaseModel):
    id: str
    name: str
    channel_type: str
    enabled: bool
    config: dict
    created_at: datetime
    updated_at: datetime


class DeliveryResponse(BaseModel):
    id: str
    notification_id: str
    channel_id: str
    status: str
    attempts: int
    next_attempt_at: datetime
    last_error: str | None
    sent_at: datetime | None
    created_at: datetime
