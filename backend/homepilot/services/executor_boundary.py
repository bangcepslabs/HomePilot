"""Pure policy checks for an isolated Executor transport; no service control here."""

import hashlib
import hmac
import json
import threading
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Protocol
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ExecutorAction(StrEnum):
    START = "START"
    STOP = "STOP"
    RESTART = "RESTART"
    HEALTH_CHECK = "HEALTH_CHECK"


class ExecutorEnvelope(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    request_id: UUID
    issued_at: datetime
    expires_at: datetime
    action: ExecutorAction
    execution_mode: str = Field(pattern="^(MANUAL|AUTOMATIC)$")
    compose_project: str = Field(pattern="^[A-Za-z0-9_.-]{1,63}$")
    service_id: str = Field(pattern="^[A-Za-z0-9_.-]{1,128}$")
    target_fingerprint: str = Field(pattern="^[a-f0-9]{64}$")
    approval_id: UUID | None = None


class ReplayStore(Protocol):
    def claim(self, request_id: str, expires_at: datetime) -> bool: ...


class ApprovalVerifier(Protocol):
    def approves(self, envelope: ExecutorEnvelope) -> bool: ...


class MemoryReplayStore:
    """Test-only replay store. A production Executor needs durable atomic storage."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._claimed: dict[str, datetime] = {}

    def claim(self, request_id: str, expires_at: datetime) -> bool:
        now = datetime.now(UTC)
        with self._lock:
            self._claimed = {key: expiry for key, expiry in self._claimed.items() if expiry > now}
            if request_id in self._claimed:
                return False
            self._claimed[request_id] = expires_at
            return True


class ExecutorPolicyError(ValueError):
    pass


def canonical_bytes(envelope: ExecutorEnvelope) -> bytes:
    return json.dumps(
        envelope.model_dump(mode="json"), sort_keys=True, separators=(",", ":")
    ).encode()


def sign(envelope: ExecutorEnvelope, key: bytes) -> str:
    return hmac.new(key, canonical_bytes(envelope), hashlib.sha256).hexdigest()


class ExecutorRequestGuard:
    """Authentication, time, target and replay checks intended for an isolated executor."""

    def __init__(
        self,
        *,
        key: bytes,
        allowed_targets: dict[tuple[str, str], str],
        replay_store: ReplayStore,
        approval_verifier: ApprovalVerifier | None = None,
        max_ttl: timedelta = timedelta(minutes=2),
        max_concurrency: int = 1,
    ) -> None:
        if len(key) < 32:
            raise ValueError("executor key must contain at least 32 bytes")
        self._key = key
        self._allowed_targets = dict(allowed_targets)
        self._replay_store = replay_store
        self._approval_verifier = approval_verifier
        self._max_ttl = max_ttl
        self._semaphore = threading.BoundedSemaphore(max_concurrency)

    def verify(
        self, envelope: ExecutorEnvelope, signature: str, *, now: datetime | None = None
    ) -> None:
        instant = now or datetime.now(UTC)
        if envelope.issued_at.tzinfo is None or envelope.expires_at.tzinfo is None:
            raise ExecutorPolicyError("timestamps must include timezone offsets")
        issued = envelope.issued_at.astimezone(UTC)
        expires = envelope.expires_at.astimezone(UTC)
        if issued > instant + timedelta(seconds=30) or expires <= instant:
            raise ExecutorPolicyError("request is outside its valid time window")
        if expires - issued > self._max_ttl:
            raise ExecutorPolicyError("request lifetime exceeds the executor limit")
        if not hmac.compare_digest(sign(envelope, self._key), signature):
            raise ExecutorPolicyError("request authentication failed")
        if envelope.action is ExecutorAction.STOP and envelope.execution_mode == "AUTOMATIC":
            raise ExecutorPolicyError("automatic STOP is forbidden")
        expected_fingerprint = self._allowed_targets.get(
            (envelope.compose_project, envelope.service_id)
        )
        if expected_fingerprint is None:
            raise ExecutorPolicyError("target is outside the executor allowlist")
        if not hmac.compare_digest(expected_fingerprint, envelope.target_fingerprint):
            raise ExecutorPolicyError("target fingerprint changed")
        if envelope.action is not ExecutorAction.HEALTH_CHECK and envelope.approval_id is None:
            raise ExecutorPolicyError("control request requires an approval reference")
        if envelope.action is not ExecutorAction.HEALTH_CHECK and (
            self._approval_verifier is None or not self._approval_verifier.approves(envelope)
        ):
            raise ExecutorPolicyError("approval does not cover this action and target")
        if not self._replay_store.claim(str(envelope.request_id), expires):
            raise ExecutorPolicyError("request replay was rejected")

    def try_acquire(self) -> bool:
        return self._semaphore.acquire(blocking=False)

    def release(self) -> None:
        self._semaphore.release()
