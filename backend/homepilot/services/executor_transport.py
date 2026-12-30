"""Loopback HTTP transport for an independently guarded recovery Executor.

This module provides transport and request enforcement only. Callers must supply a
concrete operation callback; the HomePilot TEST fixture is the only current caller.
Production does not mount or start this endpoint.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from homepilot.services.executor_boundary import (
    ExecutorEnvelope,
    ExecutorPolicyError,
    ExecutorRequestGuard,
)

EXECUTOR_ACTION_PATH = "/v1/actions"
MAX_REQUEST_BYTES = 4_096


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
            try:
                result = operation(envelope)
            except Exception:
                result = "unknown"
            state = {
                "executed": "SUCCEEDED",
                "failed": "FAILED",
                "denied": "FAILED",
            }.get(result, "UNKNOWN_OUTCOME")
            guard.mark_outcome(envelope.request_id, state)
            self._respond(
                200, {"result": result if result in {"executed", "failed", "denied"} else "unknown"}
            )
        finally:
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


def serve_executor(
    guard: ExecutorRequestGuard,
    operation: Callable[[ExecutorEnvelope], str],
    *,
    host: str = "127.0.0.1",
    port: int = 0,
) -> ThreadingHTTPServer:
    if host != "127.0.0.1":
        raise ValueError("Executor listener must bind to loopback")
    server = ThreadingHTTPServer((host, port), GuardedExecutorHTTPHandler)
    server.executor_guard = guard
    server.executor_operation = operation
    return server
