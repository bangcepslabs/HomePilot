import ipaddress
import os
import re
import stat
from datetime import datetime
from enum import StrEnum
from functools import lru_cache
from pathlib import Path
from typing import Self
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, SecretStr, ValidationInfo, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class RuntimeEnvironment(StrEnum):
    DEVELOPMENT = "development"
    TEST = "test"
    PRODUCTION = "production"


class CollectionMode(StrEnum):
    MOCK = "MOCK"
    LOCAL_PROCESS = "LOCAL_PROCESS"
    CONTAINER = "CONTAINER"
    HOST_AGENT = "HOST_AGENT"


class RecoveryExecutorMode(StrEnum):
    DISABLED = "DISABLED"
    MOCK = "MOCK"
    LOOPBACK_FIXTURE = "LOOPBACK_FIXTURE"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="HOMEPILOT_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        validate_default=True,
    )

    @property
    def observed_host_id(self) -> str:
        return self.host_agent_host_id if self.host_agent_enabled else self.host_id

    app_name: str = "HomePilot"
    version: str = "0.1.0"
    environment: RuntimeEnvironment = RuntimeEnvironment.DEVELOPMENT
    bind_host: str = "127.0.0.1"
    containerized: bool = False
    port: int = Field(default=8094, ge=1, le=65535)
    database_url: str = "sqlite:////data/homepilot.db"
    database_size_warning_bytes: int = Field(default=1_073_741_824, ge=1_048_576)
    database_size_critical_bytes: int = Field(default=2_147_483_648, ge=1_048_576)
    worker_health_sample_interval_seconds: int = Field(default=300, ge=60, le=3600)
    worker_health_retention_days: int = Field(default=30, ge=1, le=365)
    collection_mode: CollectionMode = CollectionMode.LOCAL_PROCESS
    collection_interval_seconds: float = Field(default=5.0, gt=0, le=3600)
    history_interval_seconds: int = Field(default=60, ge=5, le=86400)
    history_retention_days: int = Field(default=7, ge=1, le=3650)
    history_max_rows: int = Field(default=1000, ge=1, le=10000)
    history_default_hours: int = Field(default=24, ge=1, le=168)
    aggregate_5m_retention_days: int = Field(default=30, ge=1, le=365)
    aggregate_1h_retention_days: int = Field(default=365, ge=1, le=1095)
    aggregate_1d_retention_days: int = Field(default=1095, ge=1, le=3650)
    metrics_enabled: bool = True
    session_ttl_hours: int = Field(default=12, ge=1, le=168)
    login_failure_limit: int = Field(default=5, ge=1, le=20)
    login_lockout_minutes: int = Field(default=15, ge=1, le=1440)
    session_cookie_name: str = "homepilot_session"
    session_cookie_secure: bool = False
    display_timezone: str = "Asia/Seoul"
    host_id: str = "local"
    host_agent_enabled: bool = False
    host_agent_id: str | None = None
    host_agent_host_id: str | None = None
    host_agent_token_file: Path | None = None
    host_agent_token_expires_at: datetime | None = None
    host_agent_max_age_seconds: int = Field(default=30, ge=5, le=300)
    host_agent_future_skew_seconds: int = Field(default=30, ge=0, le=300)
    host_agent_requests_per_minute: int = Field(default=12, ge=1, le=120)
    allowed_hosts: list[str] = Field(default_factory=lambda: ["localhost", "127.0.0.1", "[::1]"])
    trusted_proxy_ips: list[str] = Field(default_factory=list)
    hsts_enabled: bool = False
    data_directory: Path = Path("/data")
    backup_automation_status_file: Path | None = None
    operations_report_status_file: Path | None = None
    development_admin_password: SecretStr | None = None
    health_allowed_targets: list[str] = Field(default_factory=list)
    health_max_concurrency: int = Field(default=10, ge=1, le=50)
    service_max_count: int = Field(default=100, ge=1, le=1000)
    service_history_retention_days: int = Field(default=7, ge=1, le=365)
    event_retention_days: int = Field(default=365, ge=1, le=3650)
    notification_retention_days: int = Field(default=365, ge=1, le=3650)
    resolved_incident_retention_days: int = Field(default=365, ge=1, le=3650)
    delivery_retention_days: int = Field(default=90, ge=1, le=3650)
    notification_global_limit_per_minute: int = Field(default=30, ge=1, le=600)
    notification_channel_limit_per_minute: int = Field(default=10, ge=1, le=300)
    external_notifications_enabled: bool = False
    docker_collector_url: str | None = None
    docker_collector_token: SecretStr | None = None
    telegram_bot_token: SecretStr | None = None
    telegram_chat_id: SecretStr | None = None
    ntfy_token: SecretStr | None = None
    telegram_bot_token_file: Path | None = None
    telegram_chat_id_file: Path | None = None
    ntfy_token_file: Path | None = None
    notification_allowed_hosts: list[str] = Field(default_factory=list)
    notification_allowed_private_hosts: list[str] = Field(default_factory=list)
    recovery_default_mode: str = "DRY_RUN"
    recovery_executor_mode: RecoveryExecutorMode = RecoveryExecutorMode.DISABLED
    recovery_automatic_enabled: bool = False
    recovery_policy_interval_seconds: int = Field(default=10, ge=1, le=300)
    recovery_approval_ttl_minutes: int = Field(default=5, ge=1, le=30)
    recovery_recent_reauth_minutes: int = Field(default=5, ge=1, le=15)
    recovery_fixture_port: int = Field(default=18094, ge=1, le=65535)
    recovery_fixture_compose_project: str = Field(
        default="fixture-lab", pattern=r"^[A-Za-z0-9_.-]{1,63}$"
    )
    recovery_fixture_timeout_seconds: float = Field(default=5.0, gt=0, le=30)
    recovery_worker_lease_seconds: int = Field(default=15, ge=3, le=120)
    recovery_fixture_token: SecretStr | None = None
    analysis_enabled: bool = True
    analysis_interval_seconds: int = Field(default=60, ge=10, le=3600)
    analysis_min_samples: int = Field(default=30, ge=10, le=10000)
    analysis_short_baseline_hours: int = Field(default=1, ge=1, le=24)
    analysis_baseline_hours: int = Field(default=24, ge=1, le=720)
    analysis_retention_days: int = Field(default=365, ge=1, le=3650)
    ai_provider: str = Field(default="RULE", pattern="^(RULE|MOCK|CODEX_CLI)$")
    ai_codex_enabled: bool = False
    ai_codex_executable: str = "codex"
    ai_codex_timeout_seconds: int = Field(default=120, ge=1, le=120)
    ai_daily_call_limit: int = Field(default=3, ge=1, le=100)
    ai_concurrency: int = Field(default=1, ge=1, le=1)
    ai_target_cooldown_minutes: int = Field(default=60, ge=0, le=1440)
    ai_timezone: str = "Asia/Seoul"
    ai_max_input_bytes: int = Field(default=32768, ge=1024, le=131072)
    ai_max_output_bytes: int = Field(default=32768, ge=1024, le=131072)
    ai_mock_mode: str = Field(
        default="NORMAL",
        pattern="^(NORMAL|DELAY|TIMEOUT|INVALID_JSON|MISSING_FIELD|AUTH_REQUIRED|RATE_LIMITED|FAILED|UNSUPPORTED_EVIDENCE|FORBIDDEN_ACTION)$",
    )

    @field_validator("health_allowed_targets", mode="before")
    @classmethod
    def parse_health_targets(cls, value):
        if isinstance(value, str):
            return [entry.strip().casefold() for entry in value.split(",") if entry.strip()]
        return [str(entry).strip().casefold() for entry in value]

    @field_validator(
        "telegram_bot_token_file",
        "telegram_chat_id_file",
        "ntfy_token_file",
        mode="before",
    )
    @classmethod
    def parse_optional_secret_file(cls, value):
        return None if value is None or value == "" else value

    @field_validator("notification_allowed_hosts", mode="before")
    @classmethod
    def parse_notification_hosts(cls, value):
        if isinstance(value, str):
            return [entry.strip().casefold() for entry in value.split(",") if entry.strip()]
        return [str(entry).strip().casefold() for entry in value]

    @field_validator("notification_allowed_private_hosts", mode="before")
    @classmethod
    def parse_private_notification_hosts(cls, value):
        if isinstance(value, str):
            return [entry.strip().casefold() for entry in value.split(",") if entry.strip()]
        return [str(entry).strip().casefold() for entry in value]

    @field_validator("allowed_hosts", mode="before")
    @classmethod
    def parse_allowed_hosts(cls, value):
        if isinstance(value, str):
            return [entry.strip().casefold() for entry in value.split(",") if entry.strip()]
        return [str(entry).strip().casefold() for entry in value]

    @field_validator("trusted_proxy_ips", mode="before")
    @classmethod
    def parse_trusted_proxy_ips(cls, value):
        if isinstance(value, str):
            entries = [entry.strip() for entry in value.split(",") if entry.strip()]
        else:
            entries = [str(entry).strip() for entry in value]
        normalized: list[str] = []
        for entry in entries:
            try:
                normalized.append(str(ipaddress.ip_address(entry)))
            except ValueError as exc:
                raise ValueError("trusted proxy entries must be exact IP addresses") from exc
        return normalized

    @field_validator("allowed_hosts")
    @classmethod
    def validate_allowed_hosts(cls, value: list[str]) -> list[str]:
        if not value or "*" in value:
            raise ValueError("allowed_hosts must contain exact host names; wildcards are forbidden")
        return value

    @field_validator("bind_host")
    @classmethod
    def require_loopback_binding(cls, value: str) -> str:
        if value not in {"127.0.0.1", "localhost", "::1", "0.0.0.0"}:
            raise ValueError("HomePilot must bind to loopback or the isolated Compose interface")
        return value

    @field_validator("host_id")
    @classmethod
    def validate_host_id(cls, value: str) -> str:
        if not value or len(value) > 128 or any(ord(ch) < 33 for ch in value):
            raise ValueError("host_id must be a non-empty printable identifier")
        return value

    @field_validator("ai_timezone")
    @classmethod
    def validate_ai_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("AI timezone must be an installed IANA timezone") from exc
        return value

    @field_validator("host_agent_token_expires_at", mode="before")
    @classmethod
    def validate_agent_expiry(cls, value: datetime | None) -> datetime | None:
        if value == "":
            return None
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError("Host Agent token expiry must include a timezone")
        return value

    @field_validator("docker_collector_url")
    @classmethod
    def validate_docker_collector_url(cls, value: str | None, info: ValidationInfo) -> str | None:
        if value in (None, ""):
            return None
        if value.rstrip("/") != "http://docker-collector:8765":
            normalized = value.rstrip("/")
            loopback = re.fullmatch(r"http://127\.0\.0\.1:([1-9][0-9]{0,4})", normalized)
            if info.data.get("environment") == RuntimeEnvironment.TEST and loopback:
                if int(loopback.group(1)) <= 65535:
                    return normalized
            raise ValueError("Docker collector URL must use the private Compose service name")
        return value.rstrip("/")

    @model_validator(mode="after")
    def require_collector_token_when_enabled(self) -> Self:
        if self.docker_collector_url and (
            self.docker_collector_token is None
            or len(self.docker_collector_token.get_secret_value()) < 32
        ):
            raise ValueError("Docker collector requires a token of at least 32 characters")
        return self

    @model_validator(mode="after")
    def validate_database_size_thresholds(self) -> Self:
        if self.database_size_critical_bytes <= self.database_size_warning_bytes:
            raise ValueError("database critical size threshold must exceed warning threshold")
        return self

    @model_validator(mode="after")
    def load_notification_secret_files(self) -> Self:
        for field_name in (
            "telegram_bot_token",
            "telegram_chat_id",
            "ntfy_token",
        ):
            path = getattr(self, f"{field_name}_file")
            if path is None:
                continue
            if getattr(self, field_name) is not None:
                raise ValueError(f"{field_name} and its file setting cannot both be configured")
            try:
                info = path.lstat()
                if not stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode):
                    raise ValueError("secret file must be a regular file")
                if info.st_size < 1 or info.st_size > 4096:
                    raise ValueError("secret file size is invalid")
                if os.name != "nt" and info.st_mode & (stat.S_IRWXG | stat.S_IRWXO):
                    raise PermissionError("secret file permissions are too broad")
                value = path.read_text(encoding="utf-8").strip()
                if not value or "\x00" in value:
                    raise ValueError("secret file is empty or invalid")
            except (OSError, ValueError) as exc:
                raise ValueError(f"{field_name} secret file is unavailable or unsafe") from exc
            setattr(self, field_name, SecretStr(value))
        return self

    @model_validator(mode="after")
    def validate_security_settings(self) -> Self:
        if self.bind_host == "0.0.0.0" and not self.containerized:
            raise ValueError("wildcard binding is only allowed inside the isolated Compose network")
        if self.containerized and self.collection_mode is not CollectionMode.CONTAINER:
            if self.collection_mode is not CollectionMode.HOST_AGENT or not self.host_agent_enabled:
                raise ValueError(
                    "containerized deployments require CONTAINER or configured HOST_AGENT mode"
                )
        if self.environment is RuntimeEnvironment.PRODUCTION and not self.session_cookie_secure:
            raise ValueError("production requires secure session cookies behind HTTPS")
        if self.hsts_enabled and self.environment is not RuntimeEnvironment.PRODUCTION:
            raise ValueError("HSTS can only be enabled in production")
        if self.host_agent_enabled:
            if (
                not self.host_agent_id
                or not self.host_agent_host_id
                or not self.host_agent_token_file
            ):
                raise ValueError("Host Agent requires an ID, host ID, and token file")
            if self.collection_mode is not CollectionMode.HOST_AGENT:
                raise ValueError("Host Agent requires HOST_AGENT collection mode")
        elif (
            self.collection_mode is CollectionMode.HOST_AGENT
            and self.environment is not RuntimeEnvironment.TEST
        ):
            raise ValueError("HOST_AGENT collection mode requires an enabled Agent")
        if self.recovery_default_mode != "DRY_RUN":
            raise ValueError("recovery default mode must remain DRY_RUN")
        if self.environment is not RuntimeEnvironment.TEST and (
            self.recovery_executor_mode is not RecoveryExecutorMode.DISABLED
            or self.recovery_automatic_enabled
        ):
            raise ValueError("recovery executor and automatic mode are disabled outside tests")
        if self.ai_codex_enabled and self.environment is RuntimeEnvironment.PRODUCTION:
            raise ValueError(
                "Codex CLI provider is disabled in production pending Phase 8 isolation"
            )
        if self.ai_provider == "MOCK" and self.environment is not RuntimeEnvironment.TEST:
            raise ValueError("Mock AI provider is available only in test environments")
        if self.ai_provider == "CODEX_CLI" and not self.ai_codex_enabled:
            raise ValueError("Codex CLI provider must be explicitly enabled")
        if Path(self.ai_codex_executable).name.casefold() not in {"codex", "codex.exe"}:
            raise ValueError("Codex CLI executable must be named codex")
        if self.recovery_executor_mode is RecoveryExecutorMode.LOOPBACK_FIXTURE and (
            self.recovery_fixture_token is None
            or len(self.recovery_fixture_token.get_secret_value()) < 32
        ):
            raise ValueError("loopback fixture needs a test token of at least 32 characters")
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
