"""Pure policy checks for an isolated Executor transport; no service control here."""

import ctypes
import errno
import hashlib
import hmac
import json
import os
import re
import sqlite3
import stat
import threading
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Protocol
from uuid import UUID, uuid4

if os.name == "nt":
    from ctypes import wintypes
else:
    import fcntl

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


class SQLiteReplayStore:
    """Durable atomic replay claims for a separately mounted Executor database."""

    _process_locks_guard = threading.Lock()
    _process_locks: set[str] = set()

    def __init__(self, path: str, *, busy_timeout_ms: int = 2_000) -> None:
        if busy_timeout_ms < 1 or busy_timeout_ms > 10_000:
            raise ValueError("invalid replay store timeout")
        self._path = path
        self._busy_timeout_ms = busy_timeout_ms
        self._owner_id = str(uuid4())
        self._lock_path = f"{path}.execution.lock"
        self._lock_fd: int | None = None
        self._lock_owner_thread: threading.Thread | None = None
        self._lock_release_event: threading.Event | None = None
        self._lock_result: dict[str, object] | None = None
        self._lock_key: str | None = None
        self._lock_guard = threading.Lock()
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            self._path, timeout=self._busy_timeout_ms / 1000, isolation_level=None
        )
        connection.execute(f"PRAGMA busy_timeout={self._busy_timeout_ms}")
        connection.execute("PRAGMA synchronous=FULL")
        return connection

    def _initialize(self) -> None:
        parent = os.path.dirname(os.path.abspath(self._path))
        parent_info = os.stat(parent, follow_symlinks=False)
        if not stat.S_ISDIR(parent_info.st_mode):
            raise OSError("replay store directory is unavailable")
        if os.name != "nt" and parent_info.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
            raise PermissionError("replay store directory permissions are too broad")
        self._ensure_private_database_file(self._path, "replay store")
        self._ensure_private_database_file(self._lock_path, "executor lock")
        with closing(self._connect()) as connection:
            existing_tables = {
                row[0]
                for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
            }
            if existing_tables - {"replay_claims", "executor_lock"}:
                raise ValueError("replay store must not share the HomePilot database")
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute(
                "CREATE TABLE IF NOT EXISTS replay_claims ("
                "request_id TEXT PRIMARY KEY, expires_at TEXT NOT NULL, state TEXT NOT NULL, "
                "created_at TEXT NOT NULL)"
            )
    @staticmethod
    def _ensure_private_database_file(path: str, label: str) -> None:
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
        except FileExistsError:
            try:
                db_info = os.lstat(path)
            except OSError as exc:
                raise ValueError(f"{label} file is unavailable") from exc
            if not stat.S_ISREG(db_info.st_mode) or stat.S_ISLNK(db_info.st_mode):
                raise ValueError(f"{label} must be a regular file") from None
            if os.name != "nt" and db_info.st_mode & (stat.S_IRWXG | stat.S_IRWXO):
                raise PermissionError(f"{label} permissions are too broad") from None
        else:
            if label == "executor lock":
                os.write(fd, b"\0")
            os.close(fd)
            return
        if label == "executor lock" and os.path.getsize(path) == 0:
            fd = os.open(path, os.O_RDWR)
            try:
                os.write(fd, b"\0")
            finally:
                os.close(fd)

    def claim(self, request_id: str, expires_at: datetime) -> bool:
        now = datetime.now(UTC)
        try:
            with closing(self._connect()) as connection:
                connection.execute("BEGIN IMMEDIATE")
                connection.execute(
                    "DELETE FROM replay_claims WHERE expires_at <= ? AND state != 'RUNNING'",
                    (now.isoformat(),),
                )
                connection.execute(
                    "INSERT INTO replay_claims(request_id, expires_at, state, created_at) "
                    "VALUES (?, ?, 'CLAIMED', ?)",
                    (request_id, expires_at.astimezone(UTC).isoformat(), now.isoformat()),
                )
                connection.commit()
                return True
        except sqlite3.IntegrityError:
            return False

    def mark_running(self, request_id: str) -> bool:
        return self._set_state(request_id, "CLAIMED", "RUNNING")

    def mark_outcome(self, request_id: str, outcome: str) -> bool:
        if outcome not in {"SUCCEEDED", "FAILED", "UNKNOWN_OUTCOME"}:
            raise ValueError("invalid executor outcome")
        return self._set_state(request_id, "RUNNING", outcome)

    def try_acquire(self) -> bool:
        with self._lock_guard:
            key = os.path.normcase(os.path.realpath(self._lock_path))
            with self._process_locks_guard:
                if key in self._process_locks:
                    return False
                if os.name == "nt":
                    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
                    kernel32.CreateMutexW.argtypes = [
                        wintypes.LPVOID,
                        wintypes.BOOL,
                        wintypes.LPCWSTR,
                    ]
                    kernel32.CreateMutexW.restype = wintypes.HANDLE
                    kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
                    kernel32.WaitForSingleObject.restype = wintypes.DWORD
                    kernel32.ReleaseMutex.argtypes = [wintypes.HANDLE]
                    kernel32.ReleaseMutex.restype = wintypes.BOOL
                    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
                    name = "Local\\HomePilotExecutor-" + hashlib.sha256(key.encode()).hexdigest()
                    acquired = threading.Event()
                    release_requested = threading.Event()
                    lock_result = {"acquired": False, "error": None}

                    def own_mutex() -> None:
                        handle = kernel32.CreateMutexW(None, False, name)
                        if not handle:
                            lock_result["error"] = ctypes.WinError(ctypes.get_last_error())
                            acquired.set()
                            return
                        try:
                            result = kernel32.WaitForSingleObject(handle, 0)
                            if result in {0, 0x80}:
                                lock_result["acquired"] = True
                                acquired.set()
                                release_requested.wait()
                                if not kernel32.ReleaseMutex(handle):
                                    lock_result["error"] = ctypes.WinError(ctypes.get_last_error())
                            elif result == 0x102:
                                acquired.set()
                            else:
                                lock_result["error"] = ctypes.WinError(ctypes.get_last_error())
                                acquired.set()
                        finally:
                            kernel32.CloseHandle(handle)

                    owner = threading.Thread(
                        target=own_mutex,
                        name="homepilot-executor-lock-owner",
                        daemon=True,
                    )
                    owner.start()
                    acquired.wait()
                    if lock_result["error"]:
                        owner.join()
                        raise lock_result["error"]
                    if not lock_result["acquired"]:
                        owner.join()
                        return False
                    self._lock_owner_thread = owner
                    self._lock_release_event = release_requested
                    self._lock_result = lock_result
                    self._lock_key = key
                    self._process_locks.add(key)
                    return True
                fd = os.open(self._lock_path, os.O_RDWR)
            try:
                os.lseek(fd, 0, os.SEEK_SET)
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as exc:
                os.close(fd)
                if exc.errno in {errno.EACCES, errno.EAGAIN, errno.EDEADLK}:
                    return False
                raise
            with self._process_locks_guard:
                self._process_locks.add(key)
            self._lock_key = key
            self._lock_fd = fd
            return True

    def release(self) -> None:
        with self._lock_guard:
            fd, self._lock_fd = self._lock_fd, None
            if fd is not None:
                try:
                    fcntl.flock(fd, fcntl.LOCK_UN)
                finally:
                    os.close(fd)
                    if self._lock_key is not None:
                        with self._process_locks_guard:
                            self._process_locks.discard(self._lock_key)
                        self._lock_key = None
            owner, self._lock_owner_thread = self._lock_owner_thread, None
            release_event, self._lock_release_event = self._lock_release_event, None
            lock_result, self._lock_result = self._lock_result, None
            if owner is not None and release_event is not None:
                release_event.set()
                owner.join(timeout=5)
                if owner.is_alive():
                    raise RuntimeError("Executor lock owner did not release its mutex")
                if self._lock_key is not None:
                    with self._process_locks_guard:
                        self._process_locks.discard(self._lock_key)
                    self._lock_key = None
                if lock_result:
                    error = lock_result["error"]
                    if isinstance(error, BaseException):
                        raise error

    def _set_state(self, request_id: str, expected: str, state: str) -> bool:
        with closing(self._connect()) as connection:
            connection.execute("BEGIN IMMEDIATE")
            cursor = connection.execute(
                "UPDATE replay_claims SET state=? WHERE request_id=? AND state=?",
                (state, request_id, expected),
            )
            connection.commit()
            return cursor.rowcount == 1


@dataclass(frozen=True)
class ExecutorTarget:
    compose_project: str
    service_id: str
    fingerprint: str


@dataclass(frozen=True)
class ExecutorAllowlist:
    targets: tuple[ExecutorTarget, ...]

    @classmethod
    def load(cls, path: str) -> "ExecutorAllowlist":
        try:
            path_info = os.lstat(path)
            if not stat.S_ISREG(path_info.st_mode) or stat.S_ISLNK(path_info.st_mode):
                raise ValueError("allowlist must be a regular file")
            flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
            descriptor = os.open(path, flags)
            try:
                opened_info = os.fstat(descriptor)
                if (
                    not stat.S_ISREG(opened_info.st_mode)
                    or opened_info.st_dev != path_info.st_dev
                    or opened_info.st_ino != path_info.st_ino
                ):
                    raise ValueError("allowlist changed while opening")
                if os.name != "nt" and opened_info.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
                    raise PermissionError("allowlist must not be group/world writable")
                with os.fdopen(descriptor, encoding="utf-8") as stream:
                    descriptor = -1
                    value = json.load(stream)
            finally:
                if descriptor >= 0:
                    os.close(descriptor)
        except PermissionError:
            raise
        except OSError as exc:
            raise ValueError("allowlist is unavailable") from exc
        if not isinstance(value, list) or len(value) > 100:
            raise ValueError("invalid executor allowlist")
        targets: list[ExecutorTarget] = []
        protected = (
            "homepilot",
            "host-agent",
            "collector",
            "executor",
            "reverse-proxy",
            "database",
            "-db",
        )
        seen: set[tuple[str, str]] = set()
        for item in value:
            if not isinstance(item, dict) or set(item) != {
                "compose_project",
                "service_id",
                "fingerprint",
            }:
                raise ValueError("invalid executor allowlist entry")
            target = ExecutorTarget(**item)
            key = (target.compose_project, target.service_id)
            if any(
                protected_name in value.casefold()
                for protected_name in protected
                for value in (target.compose_project, target.service_id)
            ):
                raise ValueError("protected executor target is forbidden")
            if key in seen or not re.fullmatch(r"[a-f0-9]{64}", target.fingerprint):
                raise ValueError("invalid or duplicate executor target")
            seen.add(key)
            targets.append(target)
        return cls(tuple(targets))

    def as_mapping(self) -> dict[tuple[str, str], str]:
        return {
            (target.compose_project, target.service_id): target.fingerprint
            for target in self.targets
        }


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
        if max_concurrency < 1 or max_concurrency > 8:
            raise ValueError("executor concurrency must be between 1 and 8")
        if max_ttl <= timedelta(0) or max_ttl > timedelta(minutes=5):
            raise ValueError("executor request lifetime must be at most five minutes")
        protected = (
            "homepilot",
            "host-agent",
            "collector",
            "executor",
            "reverse-proxy",
            "database",
            "-db",
        )
        for (project, service), fingerprint in allowed_targets.items():
            if not re.fullmatch(r"[A-Za-z0-9_.-]{1,63}", project) or not re.fullmatch(
                r"[A-Za-z0-9_.-]{1,128}", service
            ):
                raise ValueError("executor allowlist target is invalid")
            if any(
                marker in value.casefold()
                for marker in protected
                for value in (project, service)
            ):
                raise ValueError("protected executor target is forbidden")
            if not re.fullmatch(r"[a-f0-9]{64}", fingerprint):
                raise ValueError("executor allowlist fingerprint is invalid")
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
        if not isinstance(signature, str) or not re.fullmatch(r"[a-f0-9]{64}", signature):
            raise ExecutorPolicyError("request authentication failed")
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
        if (
            envelope.execution_mode == "MANUAL"
            and envelope.action is not ExecutorAction.HEALTH_CHECK
        ):
            if envelope.approval_id is None:
                raise ExecutorPolicyError("control request requires an approval reference")
        if envelope.action is not ExecutorAction.HEALTH_CHECK and (
            self._approval_verifier is None or not self._approval_verifier.approves(envelope)
        ):
            raise ExecutorPolicyError("approval does not cover this action and target")
        if not self._replay_store.claim(str(envelope.request_id), expires):
            raise ExecutorPolicyError("request replay was rejected")

    def try_acquire(self) -> bool:
        durable_acquire = getattr(self._replay_store, "try_acquire", None)
        if durable_acquire is not None:
            return durable_acquire()
        return self._semaphore.acquire(blocking=False)

    def release(self) -> None:
        durable_release = getattr(self._replay_store, "release", None)
        if durable_release is not None:
            durable_release()
            return
        self._semaphore.release()

    def mark_running(self, request_id: UUID) -> bool:
        marker = getattr(self._replay_store, "mark_running", None)
        return bool(marker and marker(str(request_id)))

    def mark_outcome(self, request_id: UUID, outcome: str) -> bool:
        marker = getattr(self._replay_store, "mark_outcome", None)
        return bool(marker and marker(str(request_id), outcome))


class SignedControllerApprovalVerifier:
    """The HMAC-authenticated controller is the approval authority for this transport."""

    def approves(self, envelope: ExecutorEnvelope) -> bool:
        if envelope.execution_mode == "MANUAL":
            return envelope.approval_id is not None
        return envelope.action is ExecutorAction.RESTART
