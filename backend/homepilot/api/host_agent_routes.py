"""Authenticated ingestion boundary for the optional Ubuntu Host Agent."""

import hmac
import threading
import time
from collections import defaultdict, deque
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from homepilot.api.routes import persist_snapshot
from homepilot.collectors.base import CollectionQuality, MetricSnapshot
from homepilot.core.config import CollectionMode
from homepilot.db.models import HostMetric, utc_now

router = APIRouter()
_rate_lock = threading.Lock()
_rate_events: dict[str, deque[float]] = defaultdict(deque)


class HostAgentObservation(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    observation_id: UUID
    agent_id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9._-]+$")
    host_id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9._-]+$")
    source: Literal["HOST_AGENT"]
    measured_at: datetime
    agent_version: str = Field(min_length=1, max_length=64)
    sequence: int = Field(ge=1, le=2**63 - 1)
    quality: Literal["GOOD", "PARTIAL"]
    unsupported: dict[str, str] = Field(default_factory=dict, max_length=64)
    host_name: str = Field(min_length=1, max_length=255)
    os_name: str = Field(min_length=1, max_length=255)
    kernel_version: str = Field(min_length=1, max_length=255)
    cpu_model: str | None = Field(default=None, max_length=512)
    logical_cores: int = Field(ge=1, le=4096)
    physical_cores: int | None = Field(default=None, ge=1, le=4096)
    memory_total_bytes: int = Field(ge=1, le=2**63 - 1)
    memory_available_bytes: int = Field(ge=0, le=2**63 - 1)
    cpu_percent: float | None = Field(default=None, ge=0, le=100)
    cpu_per_core_percent: list[float | None] = Field(default_factory=list, max_length=4096)
    cpu_load_average: list[float | None] = Field(default_factory=list, min_length=3, max_length=3)
    memory_used_bytes: int = Field(ge=0, le=2**63 - 1)
    memory_percent: float = Field(ge=0, le=100)
    swap_total_bytes: int | None = Field(default=None, ge=0, le=2**63 - 1)
    swap_used_bytes: int | None = Field(default=None, ge=0, le=2**63 - 1)
    swap_percent: float | None = Field(default=None, ge=0, le=100)
    disk_total_bytes: int | None = Field(default=None, ge=1, le=2**63 - 1)
    disk_used_bytes: int | None = Field(default=None, ge=0, le=2**63 - 1)
    disk_free_bytes: int | None = Field(default=None, ge=0, le=2**63 - 1)
    disk_percent: float | None = Field(default=None, ge=0, le=100)
    disk_read_bytes: int | None = Field(default=None, ge=0, le=2**63 - 1)
    disk_write_bytes: int | None = Field(default=None, ge=0, le=2**63 - 1)
    network_bytes_sent: int | None = Field(default=None, ge=0, le=2**63 - 1)
    network_bytes_received: int | None = Field(default=None, ge=0, le=2**63 - 1)
    boot_time: datetime | None = None
    uptime_seconds: float | None = Field(default=None, ge=0, le=2**31)
    temperatures_celsius: dict[str, float | None] = Field(default_factory=dict, max_length=32)

    @field_validator("measured_at", "boot_time")
    @classmethod
    def require_utc_offset(cls, value: datetime | None) -> datetime | None:
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError("timestamps must include a timezone")
        return value.astimezone(UTC) if value is not None else None

    @field_validator("cpu_per_core_percent")
    @classmethod
    def validate_core_values(cls, values: list[float | None]) -> list[float | None]:
        if any(value is not None and not 0 <= value <= 100 for value in values):
            raise ValueError("per-core CPU values must be between 0 and 100")
        return values

    @field_validator("cpu_load_average")
    @classmethod
    def validate_load_average(cls, values: list[float | None]) -> list[float | None]:
        if any(value is not None and value < 0 for value in values):
            raise ValueError("CPU load values cannot be negative")
        return values

    @model_validator(mode="after")
    def validate_consistent_capacities(self) -> "HostAgentObservation":
        if self.memory_available_bytes > self.memory_total_bytes:
            raise ValueError("available memory exceeds total memory")
        if self.memory_used_bytes > self.memory_total_bytes:
            raise ValueError("used memory exceeds total memory")
        if self.disk_total_bytes is not None and self.disk_used_bytes is not None:
            if self.disk_used_bytes > self.disk_total_bytes:
                raise ValueError("used disk exceeds total disk")
        return self


def _secret(request: Request) -> bytes:
    configured = request.app.state.settings.host_agent_token_file
    if configured is None:
        raise HTTPException(status_code=503, detail="Host Agent is not configured")
    try:
        value = Path(configured).read_bytes().strip()
    except OSError as exc:
        raise HTTPException(status_code=503, detail="Host Agent is not configured") from exc
    if len(value) < 32:
        raise HTTPException(status_code=503, detail="Host Agent is not configured")
    return value


def _check_rate(request: Request, agent_id: str) -> None:
    now = time.monotonic()
    peer = request.client.host if request.client else "unknown"
    key = f"{peer}:{agent_id}"
    with _rate_lock:
        events = _rate_events[key]
        while events and now - events[0] >= 60:
            events.popleft()
        if len(events) >= request.app.state.settings.host_agent_requests_per_minute:
            raise HTTPException(status_code=429, detail="Agent request limit exceeded")
        events.append(now)
        if len(_rate_events) > 1024:
            for stale_key in [name for name, values in _rate_events.items() if not values]:
                _rate_events.pop(stale_key, None)


@router.post("/internal/v1/host-agent/observations")
def ingest_observation(
    payload: HostAgentObservation,
    request: Request,
    authorization: str | None = Header(default=None),
) -> dict[str, str | bool]:
    settings = request.app.state.settings
    if not settings.host_agent_enabled or settings.collection_mode is not CollectionMode.HOST_AGENT:
        raise HTTPException(status_code=404, detail="Not found")
    expires_at = settings.host_agent_token_expires_at
    if expires_at is not None and utc_now() >= expires_at.astimezone(UTC):
        raise HTTPException(status_code=401, detail="Agent authentication required")
    expected = _secret(request)
    supplied = authorization.removeprefix("Bearer ").encode() if authorization else b""
    if (
        not authorization
        or not authorization.startswith("Bearer ")
        or not hmac.compare_digest(supplied, expected)
    ):
        raise HTTPException(status_code=401, detail="Agent authentication required")
    _check_rate(request, payload.agent_id)
    if payload.agent_id != settings.host_agent_id or payload.host_id != settings.host_agent_host_id:
        raise HTTPException(status_code=403, detail="Agent identity is not allowed")
    now = utc_now()
    age = (now - payload.measured_at).total_seconds()
    if age < -settings.host_agent_future_skew_seconds or age > settings.host_agent_max_age_seconds:
        raise HTTPException(
            status_code=422, detail="Observation timestamp is outside the allowed window"
        )

    with request.app.state.session_factory() as session:
        duplicate = session.scalar(
            select(HostMetric.id).where(
                HostMetric.agent_id == payload.agent_id,
                HostMetric.agent_sequence == payload.sequence,
            )
        )
        if duplicate:
            return {"accepted": True, "duplicate": True}
        last_sequence = session.scalar(
            select(HostMetric.agent_sequence)
            .where(HostMetric.agent_id == payload.agent_id)
            .order_by(HostMetric.agent_sequence.desc())
            .limit(1)
        )
        if last_sequence is not None and payload.sequence < last_sequence:
            raise HTTPException(
                status_code=409, detail="Observation sequence is older than stored data"
            )

    snapshot = MetricSnapshot(
        measured_at=payload.measured_at,
        host_id=payload.host_id,
        collection_mode=CollectionMode.HOST_AGENT,
        host_scope="linux-host-agent",
        quality=CollectionQuality(payload.quality),
        quality_reason="; ".join(payload.unsupported.values()) or None,
        host_name=payload.host_name,
        os_name=payload.os_name,
        kernel_version=payload.kernel_version,
        cpu_model=payload.cpu_model,
        logical_cores=payload.logical_cores,
        physical_cores=payload.physical_cores,
        memory_total_bytes=payload.memory_total_bytes,
        memory_available_bytes=payload.memory_available_bytes,
        cpu_percent=payload.cpu_percent,
        cpu_per_core_percent=payload.cpu_per_core_percent,
        cpu_load_average=payload.cpu_load_average,
        memory_used_bytes=payload.memory_used_bytes,
        memory_percent=payload.memory_percent,
        swap_total_bytes=payload.swap_total_bytes,
        swap_used_bytes=payload.swap_used_bytes,
        swap_percent=payload.swap_percent,
        disk_total_bytes=payload.disk_total_bytes,
        disk_used_bytes=payload.disk_used_bytes,
        disk_free_bytes=payload.disk_free_bytes,
        disk_percent=payload.disk_percent,
        disk_read_bytes=payload.disk_read_bytes,
        disk_write_bytes=payload.disk_write_bytes,
        network_bytes_sent=payload.network_bytes_sent,
        network_bytes_received=payload.network_bytes_received,
        boot_time=payload.boot_time,
        uptime_seconds=payload.uptime_seconds,
        temperatures_celsius=payload.temperatures_celsius,
        unsupported=payload.unsupported,
        agent_id=payload.agent_id,
        agent_version=payload.agent_version,
        agent_sequence=payload.sequence,
        observation_id=str(payload.observation_id),
    )
    try:
        persist_snapshot(request.app.state.session_factory, snapshot)
    except IntegrityError:
        return {"accepted": True, "duplicate": True}
    request.app.state.latest_snapshot = snapshot
    request.app.state.last_success_at = payload.measured_at
    request.app.state.consecutive_failures = 0
    request.app.state.host_agent_state = "CONNECTED"
    return {"accepted": True, "duplicate": False}
