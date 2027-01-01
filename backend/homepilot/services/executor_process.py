"""Test-only standalone process for the guarded Docker Executor transport.

The HomePilot API never imports this as a runtime service. This entrypoint refuses
to start unless its explicit process mode is TEST, binds only to loopback, and
requires independent request and Docker-target allowlists.
"""

from __future__ import annotations

import os
import signal
import sqlite3
import stat
import sys
import threading

from homepilot.services.docker_executor import DockerTLSExecutor
from homepilot.services.executor_boundary import (
    ExecutorAllowlist,
    ExecutorRequestGuard,
    SignedControllerApprovalVerifier,
    SQLiteReplayStore,
)
from homepilot.services.executor_transport import serve_executor

TEST_MODE = "TEST"
EXIT_CONFIGURATION_ERROR = 78


def _required(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise ValueError("required executor configuration is missing")
    return value


def _listen_port() -> int:
    try:
        port = int(_required("HOMEPILOT_EXECUTOR_LISTEN_PORT"))
    except ValueError as exc:
        raise ValueError("executor listen port is invalid") from exc
    if not 1 <= port <= 65_535:
        raise ValueError("executor listen port is invalid")
    return port


def _load_private_key(path: str) -> bytes:
    try:
        info = os.lstat(path)
        if not stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode):
            raise ValueError
        if os.name != "nt" and info.st_mode & (stat.S_IRWXG | stat.S_IRWXO):
            raise PermissionError
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        descriptor = os.open(path, flags)
        try:
            opened_info = os.fstat(descriptor)
            if not stat.S_ISREG(opened_info.st_mode):
                raise ValueError
            if os.name != "nt" and opened_info.st_mode & (
                stat.S_IRWXG | stat.S_IRWXO
            ):
                raise PermissionError
            key = os.read(descriptor, 4_097)
        finally:
            os.close(descriptor)
    except (OSError, ValueError) as exc:
        raise ValueError("executor key file is unavailable") from exc
    if not 32 <= len(key) <= 4_096:
        raise ValueError("executor key file is invalid")
    return key


def build_server_from_environment():
    if os.environ.get("HOMEPILOT_EXECUTOR_PROCESS_MODE") != TEST_MODE:
        raise ValueError("executor process is test-only")

    key = _load_private_key(_required("HOMEPILOT_EXECUTOR_HMAC_KEY_FILE"))
    allowlist = ExecutorAllowlist.load(
        _required("HOMEPILOT_EXECUTOR_TARGET_ALLOWLIST_FILE")
    )
    replay_store = SQLiteReplayStore(_required("HOMEPILOT_EXECUTOR_REPLAY_DB"))
    guard = ExecutorRequestGuard(
        key=key,
        allowed_targets=allowlist.as_mapping(),
        replay_store=replay_store,
        approval_verifier=SignedControllerApprovalVerifier(),
    )
    docker_executor = DockerTLSExecutor.from_files(
        _required("HOMEPILOT_EXECUTOR_DOCKER_ENDPOINT"),
        ca_file=_required("HOMEPILOT_EXECUTOR_DOCKER_CA_FILE"),
        client_cert_file=_required("HOMEPILOT_EXECUTOR_DOCKER_CERT_FILE"),
        client_key_file=_required("HOMEPILOT_EXECUTOR_DOCKER_KEY_FILE"),
        allowlist_file=_required("HOMEPILOT_EXECUTOR_DOCKER_ALLOWLIST_FILE"),
        timeout_seconds=5,
    )
    return serve_executor(guard, docker_executor.execute, port=_listen_port())


def main() -> int:
    if os.environ.get("HOMEPILOT_EXECUTOR_PROCESS_MODE") != TEST_MODE:
        print("executor_process_test_mode_required", file=sys.stderr)
        return EXIT_CONFIGURATION_ERROR
    try:
        server = build_server_from_environment()
    except (OSError, ValueError, TypeError, sqlite3.Error):
        print("executor_process_configuration_invalid", file=sys.stderr)
        return EXIT_CONFIGURATION_ERROR

    stop_requested = threading.Event()

    def request_stop(_signum, _frame) -> None:
        if not stop_requested.is_set():
            stop_requested.set()
            threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, request_stop)
    if hasattr(signal, "SIGINT"):
        signal.signal(signal.SIGINT, request_stop)
    try:
        server.serve_forever(poll_interval=0.1)
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
