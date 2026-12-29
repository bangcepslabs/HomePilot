from datetime import datetime
from enum import StrEnum
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field

from homepilot.core.config import CollectionMode


class CollectionQuality(StrEnum):
    GOOD = "GOOD"
    PARTIAL = "PARTIAL"
    MOCK = "MOCK"
    UNAVAILABLE = "UNAVAILABLE"


class MetricSnapshot(BaseModel):
    model_config = ConfigDict(frozen=True)

    measured_at: datetime
    host_id: str
    collection_mode: CollectionMode
    host_scope: str
    quality: CollectionQuality
    quality_reason: str | None = None
    host_name: str | None = None
    host_name_reason: str | None = None
    os_name: str | None = None
    kernel_version: str | None = None
    cpu_model: str | None = None
    logical_cores: int | None = None
    physical_cores: int | None = None
    memory_total_bytes: int | None = None
    memory_available_bytes: int | None = None
    cpu_percent: float | None = None
    cpu_per_core_percent: list[float | None]
    cpu_load_average: list[float | None] = Field(default_factory=list)
    memory_used_bytes: int | None = None
    memory_percent: float | None = None
    swap_total_bytes: int | None = None
    swap_used_bytes: int | None = None
    swap_percent: float | None = None
    disk_total_bytes: int | None = None
    disk_used_bytes: int | None = None
    disk_free_bytes: int | None = None
    disk_percent: float | None = None
    disk_read_bytes: int | None = None
    disk_write_bytes: int | None = None
    network_bytes_sent: int | None = None
    network_bytes_received: int | None = None
    boot_time: datetime | None = None
    uptime_seconds: float | None = None
    temperatures_celsius: dict[str, float | None]
    unsupported: dict[str, str]
    agent_id: str | None = None
    agent_version: str | None = None
    agent_sequence: int | None = None
    observation_id: str | None = None


class Collector(Protocol):
    def collect_once(self) -> MetricSnapshot: ...
