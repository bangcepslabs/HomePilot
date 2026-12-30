"""Loopback HTTP transport for an independently guarded recovery Executor.

This module provides transport and request enforcement only. Callers must supply a
concrete operation callback; the HomePilot TEST fixture is the only current caller.
Production does not mount or start this endpoint.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from homepilot.services.executor_boundary import (
    ExecutorEnvelope,
    ExecutorPolicyError,
    ExecutorRequestGuard,
)

EXECUTOR_ACTION_PATH = "/v1/actions"
MAX_REQUEST_BYTES = 4_096
MAX_ACTIVE_CONNECTIONS = 8
REQUEST_TIMEOUT_SECONDS = 5
OPERATION_TIMEOUT_SECONDS = 30


class GuardedExecutorHTTPHandler(BaseHTTPRequestHandler):
    server_version = "HomePilotExecutor/1"

    def do_POST(self) -> None:
        guard: ExecutorRequestGuard | None = getattr(self.server, "executor_guard", None)
        if self.client_address[0] != "127.0.0.1" or self.path != EXECUTOR_ACTION_PATH:
            self._respond(404, {"result": "denied", "reason": "request_not_allowed"})
            return
        if guard is None:
            self._respond(503, {"result": "unavailable"})
            return
        if self.headers.get("Transfer-Encoding") is not None:
            self._respond(413, {"result": "denied", "reason": "request_size_invalid"})
            return
        try:
            length = int(self.headers.get("Content-Length", "-1"))
        except ValueError:
            length = -1
        if length < 1 or length > MAX_REQUEST_BYTES:
            self._respond(413, {"result": "denied", "reason": "request_size_invalid"})
            return
        try:
            payload = json.loads(self.rfile.read(length))
            if not isinstance(payload, dict) or set(payload) != {"envelope", "signature"}:
                raise ValueError
            envelope = ExecutorEnvelope.model_validate(payload["envelope"])
            signature = payload["signature"]
            if not isinstance(signature, str) or len(signature) != 64:
                raise ValueError
        except (ValueError, TypeError, json.JSONDecodeError):
            self._respond(400, {"result": "denied", "reason": "request_invalid"})
            return
        try:
            guard.verify(envelope, signature)
        except ExecutorPolicyError:
            self._respond(403, {"result": "denied", "reason": "policy_rejected"})
            return
        if not guard.try_acquire():
            self._respond(409, {"result": "denied", "reason": "executor_busy"})
            return
        operation_started = False
        try:
            if not guard.mark_running(envelope.request_id):
                self._respond(409, {"result": "denied", "reason": "replay_state_invalid"})
                return
            operation: Callable[[ExecutorEnvelope], str] | None = getattr(
                self.server, "executor_operation", None
            )
            if operation is None:
                operation = self.execute_envelope
            if operation is None:
                guard.mark_outcome(envelope.request_id, "FAILED")
                self._respond(503, {"result": "unavailable"})
                return
            outcome = {"result": "unknown"}
            completed = threading.Event()
            outcome_lock = threading.Lock()
            timed_out = False

            def run_operation() -> None:
                nonlocal timed_out
                try:
                    try:
                        result = operation(envelope)
                    except Exception:
                        result = "unknown"
                    state = {
                        "executed": "SUCCEEDED",
                        "failed": "FAILED",
                        "denied": "FAILED",
                    }.get(result, "UNKNOWN_OUTCOME")
                    with outcome_lock:
                        if not timed_out:
                            outcome["result"] = (
                                result
                                if result in {"executed", "failed", "denied"}
                                else "unknown"
                            )
                            guard.mark_outcome(envelope.request_id, state)
                        completed.set()
                finally:
                    guard.release()

            operation_thread = threading.Thread(
                target=run_operation,
                name="homepilot-test-executor-operation",
                daemon=True,
            )
            try:
                operation_thread.start()
            except RuntimeError:
                guard.mark_outcome(envelope.request_id, "FAILED")
                self._respond(503, {"result": "unavailable"})
                return
            operation_started = True

            timeout = getattr(
                self.server, "executor_operation_timeout_seconds", OPERATION_TIMEOUT_SECONDS
            )
            if completed.wait(timeout):
                self._respond(200, outcome)
                return
            with outcome_lock:
                if completed.is_set():
                    self._respond(200, outcome)
                    return
                timed_out = True
                guard.mark_outcome(envelope.request_id, "UNKNOWN_OUTCOME")
            self._respond(200, {"result": "unknown"})
        finally:
            if not operation_started:
                guard.release()

    def do_GET(self) -> None:
        if self.path == "/health" and self.client_address[0] == "127.0.0.1":
            self._respond(200, {"status": "ok"})
            return
        self._respond(404, {"result": "denied"})

    def execute_envelope(self, envelope: ExecutorEnvelope) -> str:
        return "unknown"

    def do_PUT(self) -> None:
        self._respond(405, {"result": "denied"})

    def do_PATCH(self) -> None:
        self._respond(405, {"result": "denied"})

    def do_DELETE(self) -> None:
        self._respond(405, {"result": "denied"})

    def do_OPTIONS(self) -> None:
        self._respond(405, {"result": "denied"})

    def _respond(self, status: int, value: dict) -> None:
        body = json.dumps(value, separators=(",", ":")).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, _format: str, *_args: object) -> None:
        # Request bodies and authentication headers are never logged.
        return


class BoundedExecutorServer(ThreadingHTTPServer):
    request_queue_size = MAX_ACTIVE_CONNECTIONS
    daemon_threads = True

    def __init__(self, address, handler):
        self._connection_slots = threading.BoundedSemaphore(MAX_ACTIVE_CONNECTIONS)
        super().__init__(address, handler)

    def process_request(self, request, client_address) -> None:
        if not self._connection_slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self._connection_slots.release()
            raise

    def process_request_thread(self, request, client_address) -> None:
        try:
            request.settimeout(REQUEST_TIMEOUT_SECONDS)
            super().process_request_thread(request, client_address)
        finally:
            self._connection_slots.release()


def serve_executor(
    guard: ExecutorRequestGuard,
    operation: Callable[[ExecutorEnvelope], str],
    *,
    host: str = "127.0.0.1",
    port: int = 0,
    operation_timeout_seconds: float = OPERATION_TIMEOUT_SECONDS,
) -> BoundedExecutorServer:
    if host != "127.0.0.1":
        raise ValueError("Executor listener must bind to loopback")
    if not 0 < operation_timeout_seconds <= 120:
        raise ValueError("Executor operation timeout is out of range")
    server = BoundedExecutorServer((host, port), GuardedExecutorHTTPHandler)
    server.executor_guard = guard
    server.executor_operation = operation
    server.executor_operation_timeout_seconds = operation_timeout_seconds
    return server
