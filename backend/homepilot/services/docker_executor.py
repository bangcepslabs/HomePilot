"""Fixed-route Docker Engine mTLS transport for an isolated recovery Executor.

This module does not enable an Executor or expose a Docker socket to the API.
Callers must have already completed approval, replay, fingerprint and dependency
checks. The Docker daemon authorization plugin must enforce the same target IDs.
"""

from __future__ import annotations

import hmac
import json
import os
import re
import ssl
import stat
from dataclasses import dataclass
from http.client import HTTPException, HTTPSConnection
from urllib.parse import urlsplit

from homepilot.services.executor_boundary import ExecutorAction, ExecutorEnvelope

DOCKER_API_PREFIX = "/v1.41"
MAX_RESPONSE_BYTES = 8_192
CONTAINER_ID_PATTERN = re.compile(r"[a-f0-9]{12,64}\Z")
FINGERPRINT_PATTERN = re.compile(r"[a-f0-9]{64}\Z")
IDENTIFIER_PATTERN = re.compile(r"[A-Za-z0-9_.-]{1,128}\Z")
PROTECTED_MARKERS = ("homepilot", "host-agent", "collector", "executor", "database", "-db")


@dataclass(frozen=True)
class DockerExecutorTarget:
    container_id: str
    fingerprint: str


class DockerTLSExecutor:
    """Send only fixed container lifecycle requests over verified mutual TLS."""

    def __init__(
        self,
        endpoint: str,
        *,
        ssl_context: ssl.SSLContext,
        targets: dict[tuple[str, str], DockerExecutorTarget],
        timeout_seconds: float = 5,
        connection_factory=HTTPSConnection,
    ) -> None:
        try:
            parsed = urlsplit(endpoint)
            port = parsed.port or 443
        except ValueError as exc:
            raise ValueError("Docker Executor endpoint is invalid") from exc
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("Docker Executor endpoint must be an HTTPS origin")
        if not isinstance(ssl_context, ssl.SSLContext) or not ssl_context.check_hostname:
            raise ValueError("Docker Executor requires hostname-verified TLS")
        if not 1 <= port <= 65535 or not 0.1 <= timeout_seconds <= 30:
            raise ValueError("Docker Executor timeout or port is invalid")
        if not targets or len(targets) > 100:
            raise ValueError("Docker Executor target allowlist is invalid")
        for (project, service), target in targets.items():
            if not IDENTIFIER_PATTERN.fullmatch(project) or not IDENTIFIER_PATTERN.fullmatch(
                service
            ):
                raise ValueError("Docker Executor target identifier is invalid")
            if any(
                marker in value.casefold()
                for marker in PROTECTED_MARKERS
                for value in (project, service)
            ):
                raise ValueError("Docker Executor protected target is forbidden")
            if not CONTAINER_ID_PATTERN.fullmatch(
                target.container_id
            ) or not FINGERPRINT_PATTERN.fullmatch(target.fingerprint):
                raise ValueError("Docker Executor target is invalid")
        if len({target.container_id for target in targets.values()}) != len(targets):
            raise ValueError("Docker Executor container target is duplicated")
        self._host = parsed.hostname
        self._port = port
        self._context = ssl_context
        self._targets = dict(targets)
        self._timeout = timeout_seconds
        self._connection_factory = connection_factory

    @classmethod
    def from_files(
        cls,
        endpoint: str,
        *,
        ca_file: str,
        client_cert_file: str,
        client_key_file: str,
        allowlist_file: str,
        timeout_seconds: float = 5,
        connection_factory=HTTPSConnection,
    ) -> DockerTLSExecutor:
        opened: dict[str, int] = {}
        try:
            for label, value, private in (
                ("ca", ca_file, False),
                ("certificate", client_cert_file, False),
                ("private_key", client_key_file, True),
                ("allowlist", allowlist_file, False),
            ):
                opened[label] = cls._open_verified_file(value, private=private)
            with os.fdopen(opened.pop("allowlist"), "r", encoding="utf-8") as stream:
                payload = json.load(stream)
            if not isinstance(payload, list) or not 1 <= len(payload) <= 100:
                raise ValueError
            targets: dict[tuple[str, str], DockerExecutorTarget] = {}
            for item in payload:
                if not isinstance(item, dict) or set(item) != {
                    "compose_project",
                    "service_id",
                    "container_id",
                    "target_fingerprint",
                }:
                    raise ValueError
                key = (item["compose_project"], item["service_id"])
                if key in targets:
                    raise ValueError
                targets[key] = DockerExecutorTarget(
                    container_id=item["container_id"],
                    fingerprint=item["target_fingerprint"],
                )
            # On POSIX, pass stable references to the already verified open files.
            # Reopening the original names after lstat would reintroduce a path swap.
            if os.name != "nt":
                if not os.path.isdir("/proc/self/fd"):
                    raise ValueError("stable TLS file descriptors are unavailable")
                ca_source = f"/proc/self/fd/{opened['ca']}"
                cert_source = f"/proc/self/fd/{opened['certificate']}"
                key_source = f"/proc/self/fd/{opened['private_key']}"
            else:
                # Windows is the development path; deployment uses Linux and the
                # stable descriptor references above.
                ca_source, cert_source, key_source = ca_file, client_cert_file, client_key_file
            context = ssl.create_default_context(ssl.Purpose.SERVER_AUTH, cafile=ca_source)
            context.load_cert_chain(certfile=cert_source, keyfile=key_source)
            return cls(
                endpoint,
                ssl_context=context,
                targets=targets,
                timeout_seconds=timeout_seconds,
                connection_factory=connection_factory,
            )
        except (
            OSError,
            TypeError,
            KeyError,
            json.JSONDecodeError,
            ssl.SSLError,
            ValueError,
        ) as exc:
            raise ValueError("Docker Executor security configuration is unavailable") from exc
        finally:
            for descriptor in opened.values():
                os.close(descriptor)

    @staticmethod
    def _open_verified_file(value: str, *, private: bool) -> int:
        descriptor: int | None = None
        try:
            before = os.lstat(value)
            flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
            descriptor = os.open(value, flags)
            after = os.fstat(descriptor)
        except OSError as exc:
            if descriptor is not None:
                os.close(descriptor)
            raise ValueError("Docker Executor security file is unavailable") from exc
        if (
            not stat.S_ISREG(before.st_mode)
            or not stat.S_ISREG(after.st_mode)
            or (before.st_dev, before.st_ino) != (after.st_dev, after.st_ino)
            or after.st_size > 1_048_576
        ):
            os.close(descriptor)
            raise ValueError("Docker Executor security file must be regular")
        if os.name != "nt" and after.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
            os.close(descriptor)
            raise ValueError("Docker Executor security file is writable by other users")
        if private and os.name != "nt" and after.st_mode & (stat.S_IRWXG | stat.S_IRWXO):
            os.close(descriptor)
            raise ValueError("Docker Executor private key permissions are too broad")
        assert descriptor is not None
        return descriptor

    def execute(self, envelope: ExecutorEnvelope) -> str:
        target = self._targets.get((envelope.compose_project, envelope.service_id))
        if (
            target is None
            or not hmac.compare_digest(target.fingerprint, envelope.target_fingerprint)
            or (envelope.execution_mode == "AUTOMATIC" and envelope.action is ExecutorAction.STOP)
        ):
            return "denied"
        container_id = target.container_id
        if envelope.action is ExecutorAction.HEALTH_CHECK:
            method = "GET"
            path = f"{DOCKER_API_PREFIX}/containers/{container_id}/json"
        elif envelope.action is ExecutorAction.START:
            method = "POST"
            path = f"{DOCKER_API_PREFIX}/containers/{container_id}/start"
        elif envelope.action is ExecutorAction.STOP:
            method = "POST"
            path = f"{DOCKER_API_PREFIX}/containers/{container_id}/stop?t=10"
        elif envelope.action is ExecutorAction.RESTART:
            method = "POST"
            path = f"{DOCKER_API_PREFIX}/containers/{container_id}/restart?t=10"
        else:
            return "denied"

        connection = None
        try:
            connection = self._connection_factory(
                self._host, self._port, context=self._context, timeout=self._timeout
            )
            connection.request(method, path, headers={"Accept": "application/json"})
            response = connection.getresponse()
            body = response.read(MAX_RESPONSE_BYTES + 1)
            if len(body) > MAX_RESPONSE_BYTES:
                return "unknown"
            if envelope.action is ExecutorAction.HEALTH_CHECK:
                if response.status != 200:
                    return "failed"
                value = json.loads(body)
                if isinstance(value, dict) and isinstance(value.get("State"), dict):
                    return "executed"
                return "unknown"
            if response.status == 204:
                return "executed"
            if response.status in {401, 403}:
                return "denied"
            if response.status >= 500:
                return "unknown"
            return "failed"
        except (
            OSError,
            TimeoutError,
            HTTPException,
            ssl.SSLError,
            ValueError,
            json.JSONDecodeError,
        ):
            return "unknown"
        finally:
            if connection is not None:
                connection.close()

    def __call__(self, envelope: ExecutorEnvelope) -> str:
        """Allow direct injection as the guarded Executor transport operation."""
        return self.execute(envelope)
