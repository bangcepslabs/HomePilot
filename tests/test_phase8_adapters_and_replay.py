import asyncio
import http.client
import json
import os
import socket
import subprocess
import sys
import threading
import time
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from uuid import uuid4

import pytest
from homepilot.core.config import Settings
from homepilot.services import executor_transport, integrations
from homepilot.services.executor_boundary import (
    ExecutorAction,
    ExecutorAllowlist,
    ExecutorEnvelope,
    ExecutorRequestGuard,
    SignedControllerApprovalVerifier,
    SQLiteReplayStore,
    sign,
)
from homepilot.services.executor_transport import (
    EXECUTOR_ACTION_PATH,
    MAX_ACTIVE_CONNECTIONS,
    serve_executor,
)
from homepilot.services.healthcheck import SafeJSONRequestError, SafeJSONResponse, get_json


def service(adapter_type: str = "BLOGPILOT"):
    return SimpleNamespace(
        adapter_type=adapter_type,
        target_url="http://fixture.local",
        timeout_seconds=2,
    )


def run_http_fixture(status: int, body: bytes, *, delay: float = 0.0):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if delay:
                time.sleep(delay)
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_args):
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    port = server.server_address[1]
    return server, thread, f"http://127.0.0.1:{port}/status", [f"127.0.0.1:{port}"]


def stop_http_fixture(server, thread):
    server.shutdown()
    server.server_close()
    thread.join(timeout=1)


def test_blogpilot_adapter_projects_only_confirmed_safe_summary(monkeypatch):
    async def fixture_get(_url, **_kwargs):
        return SafeJSONResponse(
            200,
            {
                "service": "ok",
                "database": "ok",
                "version": "fixture-1.2",
                "uptime_seconds": 90,
                "operations": {"worker_status": "RUNNING"},
                "events": [{"message": "private event detail"}],
            },
            1.0,
        )

    monkeypatch.setattr(integrations, "get_json", fixture_get)
    observed = asyncio.run(
        integrations.BlogPilotAdapter(
            integrations.AdapterContext(["fixture.local:80"])
        ).observe(service())
    )
    assert observed.health_state == "HEALTHY"
    assert observed.database_state == "HEALTHY"
    assert observed.task_state == "UNKNOWN"
    assert observed.unresolved_event_count == 1
    assert "private event detail" not in repr(observed)


def test_publichub_adapter_does_not_invent_job_state(monkeypatch):
    async def fixture_get(_url, **_kwargs):
        return SafeJSONResponse(200, {"status": "UP"}, 0.5)

    monkeypatch.setattr(integrations, "get_json", fixture_get)
    observed = asyncio.run(
        integrations.PublicHubAdapter(
            integrations.AdapterContext(["fixture.local:80"])
        ).observe(service("PUBLICHUB"))
    )
    assert observed.health_state == "HEALTHY"
    assert observed.task_state == "UNKNOWN"
    assert observed.capabilities == ("service_health", "database_health")


def test_immich_adapter_uses_public_ping_and_version_only(monkeypatch):
    requested = []

    async def fixture_get(url, **_kwargs):
        requested.append(url)
        if url.endswith("/api/server/ping"):
            return SafeJSONResponse(200, {"res": "pong"}, 0.2)
        return SafeJSONResponse(
            200, {"major": 2, "minor": 1, "patch": 0, "prerelease": "stable"}, 0.2
        )

    monkeypatch.setattr(integrations, "get_json", fixture_get)
    observed = asyncio.run(
        integrations.ImmichAdapter(
            integrations.AdapterContext(["fixture.local:80"])
        ).observe(service("IMMICH"))
    )
    assert observed.health_state == "HEALTHY"
    assert observed.service_version == "2.1.0-stable"
    assert observed.task_state == "UNKNOWN"
    assert requested == [
        "http://fixture.local/api/server/ping",
        "http://fixture.local/api/server/version",
    ]


def test_adapter_auth_failure_is_normalized(monkeypatch):
    async def fixture_get(_url, **_kwargs):
        raise SafeJSONRequestError("authentication_required", status=401)

    monkeypatch.setattr(integrations, "get_json", fixture_get)
    observed = asyncio.run(
        integrations.BlogPilotAdapter(
            integrations.AdapterContext(["fixture.local:80"])
        ).observe(service())
    )
    assert observed.connection_state == "AUTH_REQUIRED"
    assert observed.error_type == "authentication_required"


def test_bounded_json_request_rejects_auth_redirect_invalid_and_oversize():
    cases = [
        (401, b'{"error":"auth"}', 1024, "authentication_required"),
        (302, b"{}", 1024, "redirect_disabled"),
        (200, b"not-json", 1024, "invalid_json"),
        (200, b'{"too":"large"}', 4, "response_too_large"),
    ]
    for status, body, max_bytes, expected in cases:
        server, thread, url, allowed = run_http_fixture(status, body)
        try:
            with pytest.raises(SafeJSONRequestError, match=expected):
                asyncio.run(
                    get_json(url, allowed_targets=allowed, timeout=1, max_bytes=max_bytes)
                )
        finally:
            stop_http_fixture(server, thread)


def test_bounded_json_request_timeout_is_bounded():
    server, thread, url, allowed = run_http_fixture(200, b"{}", delay=0.4)
    started = time.monotonic()
    try:
        with pytest.raises(SafeJSONRequestError, match="timeout"):
            asyncio.run(get_json(url, allowed_targets=allowed, timeout=0.1))
        assert time.monotonic() - started < 0.35
    finally:
        stop_http_fixture(server, thread)


def test_sqlite_replay_store_survives_process_object_restart_and_marks_unknown(tmp_path):
    path = tmp_path / "executor-replay.sqlite3"
    request_id = str(uuid4())
    expiry = datetime.now(UTC) + timedelta(minutes=1)
    first = SQLiteReplayStore(str(path))
    assert first.claim(request_id, expiry)
    assert first.mark_running(request_id)
    assert first.mark_outcome(request_id, "UNKNOWN_OUTCOME")
    restarted = SQLiteReplayStore(str(path))
    assert not restarted.claim(request_id, expiry)


def test_sqlite_replay_store_serializes_independent_executor_instances(tmp_path):
    path = str(tmp_path / "executor-replay.sqlite3")
    first = SQLiteReplayStore(path)
    second = SQLiteReplayStore(path)
    assert first.try_acquire()
    assert not second.try_acquire()
    first.release()
    assert second.try_acquire()
    second.release()


def test_sqlite_executor_lock_ignores_legacy_persistent_lock_row(tmp_path):
    import sqlite3

    path = tmp_path / "executor-replay.sqlite3"
    with sqlite3.connect(path) as connection:
        connection.execute(
            "CREATE TABLE executor_lock (lock_id INTEGER PRIMARY KEY, owner_id TEXT NOT NULL)"
        )
        connection.execute(
            "INSERT INTO executor_lock(lock_id, owner_id) VALUES (1, 'old-process')"
        )
    path.chmod(0o600)
    store = SQLiteReplayStore(str(path))
    assert store.try_acquire()
    store.release()


def test_sqlite_executor_lock_is_released_by_process_exit(tmp_path):
    path = str(tmp_path / "executor-replay.sqlite3")
    marker = tmp_path / "executor-lock-acquired"
    script = (
        "import pathlib, sys, time; "
        "from homepilot.services.executor_boundary import SQLiteReplayStore; "
        "store = SQLiteReplayStore(sys.argv[1]); "
        "assert store.try_acquire(); pathlib.Path(sys.argv[2]).touch(); time.sleep(30)"
    )
    python_path = os.pathsep.join(
        filter(None, ["backend", os.environ.get("PYTHONPATH")])
    )
    environment = {**os.environ, "PYTHONPATH": python_path}
    process = subprocess.Popen(
        [sys.executable, "-c", script, path, str(marker)],
        cwd=os.getcwd(),
        env=environment,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    try:
        deadline = time.monotonic() + 5
        while (
            not marker.exists()
            and process.poll() is None
            and time.monotonic() < deadline
        ):
            time.sleep(0.01)
        if process.poll() is not None:
            error = process.stderr.read().decode(errors="replace")
        else:
            error = "child did not acquire lock"
        assert marker.exists(), error
        assert not SQLiteReplayStore(path).try_acquire()
        process.terminate()
        process.wait(timeout=5)
        restarted = SQLiteReplayStore(path)
        assert restarted.try_acquire()
        restarted.release()
    finally:
        if process.poll() is None:
            process.terminate()
            process.wait(timeout=5)
        if process.stderr:
            process.stderr.close()


def test_sqlite_replay_store_rejects_existing_application_database_before_mutating_it(
    tmp_path,
):
    import sqlite3

    path = tmp_path / "protected.sqlite3"
    with sqlite3.connect(path) as connection:
        connection.execute("CREATE TABLE services (id TEXT PRIMARY KEY)")
        connection.commit()
    path.chmod(0o600)
    with pytest.raises(ValueError, match="must not share"):
        SQLiteReplayStore(str(path))
    with sqlite3.connect(path) as connection:
        tables = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
    assert tables == {"services"}


def test_executor_allowlist_rejects_protected_targets_and_accepts_exact_target(tmp_path):
    path = tmp_path / "allowlist.json"
    path.write_text(
        '[{"compose_project":"blog-test","service_id":"web",'
        f'"fingerprint":"{"a" * 64}"}}]',
        encoding="utf-8",
    )
    allowlist = ExecutorAllowlist.load(str(path))
    assert allowlist.as_mapping() == {("blog-test", "web"): "a" * 64}
    path.write_text(
        '[{"compose_project":"homepilot","service_id":"web",'
        f'"fingerprint":"{"a" * 64}"}}]',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="protected"):
        ExecutorAllowlist.load(str(path))


def test_executor_allowlist_rejects_file_replaced_between_check_and_open(tmp_path, monkeypatch):
    import homepilot.services.executor_boundary as boundary

    path = tmp_path / "allowlist.json"
    replacement = tmp_path / "replacement.json"
    path.write_text("[]", encoding="utf-8")
    replacement.write_text(
        '[{"compose_project":"fixture-lab","service_id":"web",'
        f'"fingerprint":"{"a" * 64}"}}]',
        encoding="utf-8",
    )
    original_open = boundary.os.open

    def replace_then_open(candidate, flags, *args, **kwargs):
        if os.fspath(candidate) == os.fspath(path):
            os.replace(replacement, path)
        return original_open(candidate, flags, *args, **kwargs)

    monkeypatch.setattr(boundary.os, "open", replace_then_open)
    with pytest.raises(ValueError, match="changed while opening"):
        ExecutorAllowlist.load(str(path))


def test_guarded_executor_transport_enforces_route_method_allowlist_and_replay(tmp_path):
    key = b"isolated-test-key-material-long-enough"
    fingerprint = "a" * 64
    guard = ExecutorRequestGuard(
        key=key,
        allowed_targets={("fixture-lab", "web"): fingerprint},
        replay_store=SQLiteReplayStore(str(tmp_path / "executor-replay.sqlite3")),
        approval_verifier=SignedControllerApprovalVerifier(),
    )
    calls = []
    server = serve_executor(guard, lambda _envelope: calls.append("called") or "executed")
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    envelope = ExecutorEnvelope(
        request_id=uuid4(),
        issued_at=datetime.now(UTC),
        expires_at=datetime.now(UTC) + timedelta(seconds=30),
        action=ExecutorAction.RESTART,
        execution_mode="AUTOMATIC",
        compose_project="fixture-lab",
        service_id="web",
        target_fingerprint=fingerprint,
    )
    body = json.dumps(
        {"envelope": envelope.model_dump(mode="json"), "signature": sign(envelope, key)}
    )
    connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=2)
    try:
        connection.request("POST", EXECUTOR_ACTION_PATH, body=body)
        first = connection.getresponse()
        assert first.status == 200
        assert json.loads(first.read()) == {"result": "executed"}
        connection.close()

        connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=2)
        connection.request("POST", EXECUTOR_ACTION_PATH, body=body)
        repeated = connection.getresponse()
        assert repeated.status == 403
        assert json.loads(repeated.read()) == {
            "result": "denied",
            "reason": "policy_rejected",
        }
        connection.close()

        connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=2)
        malformed_signature = json.dumps(
            {"envelope": envelope.model_dump(mode="json"), "signature": "é" * 64}
        )
        connection.request("POST", EXECUTOR_ACTION_PATH, body=malformed_signature)
        rejected_signature = connection.getresponse()
        assert rejected_signature.status == 403
        assert json.loads(rejected_signature.read()) == {
            "result": "denied",
            "reason": "policy_rejected",
        }
        connection.close()

        connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=2)
        connection.request("PUT", EXECUTOR_ACTION_PATH)
        assert connection.getresponse().status == 405
        connection.close()

        connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=2)
        connection.request("POST", "/v1/containers/web/restart", body=body)
        assert connection.getresponse().status == 404
        assert calls == ["called"]
    finally:
        connection.close()
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_executor_callback_timeout_returns_unknown_without_releasing_execution_lock(tmp_path):
    key = b"isolated-test-key-material-long-enough"
    fingerprint = "b" * 64
    guard = ExecutorRequestGuard(
        key=key,
        allowed_targets={("fixture-lab", "web"): fingerprint},
        replay_store=SQLiteReplayStore(str(tmp_path / "executor-replay.sqlite3")),
        approval_verifier=SignedControllerApprovalVerifier(),
    )
    calls = []
    callback_started = threading.Event()
    allow_callback_to_finish = threading.Event()
    callback_finished = threading.Event()

    def slow_operation(_envelope):
        calls.append("started")
        callback_started.set()
        allow_callback_to_finish.wait(2)
        callback_finished.set()
        return "executed"

    server = serve_executor(guard, slow_operation, operation_timeout_seconds=0.05)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    envelope = ExecutorEnvelope(
        request_id=uuid4(),
        issued_at=datetime.now(UTC),
        expires_at=datetime.now(UTC) + timedelta(seconds=30),
        action=ExecutorAction.RESTART,
        execution_mode="AUTOMATIC",
        compose_project="fixture-lab",
        service_id="web",
        target_fingerprint=fingerprint,
    )
    body = json.dumps(
        {"envelope": envelope.model_dump(mode="json"), "signature": sign(envelope, key)}
    )
    connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=2)
    try:
        connection.request("POST", EXECUTOR_ACTION_PATH, body=body)
        response = connection.getresponse()
        assert response.status == 200
        assert json.loads(response.read()) == {"result": "unknown"}
        assert callback_started.is_set()
        assert calls == ["started"]
        assert not callback_finished.is_set()
        assert not guard.try_acquire()
        allow_callback_to_finish.set()
        assert callback_finished.wait(1)

        deadline = time.monotonic() + 1
        acquired = False
        while not acquired and time.monotonic() < deadline:
            acquired = guard.try_acquire()
            if not acquired:
                time.sleep(0.01)
        assert acquired
        guard.release()
        connection.close()

        connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=2)
        connection.request("POST", EXECUTOR_ACTION_PATH, body=body)
        repeated = connection.getresponse()
        assert repeated.status == 403
        assert calls == ["started"]
    finally:
        connection.close()
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_guarded_executor_transport_bounds_unfinished_connections(tmp_path):
    guard = ExecutorRequestGuard(
        key=b"isolated-test-key-material-long-enough",
        allowed_targets={},
        replay_store=SQLiteReplayStore(str(tmp_path / "executor-replay.sqlite3")),
    )
    server = serve_executor(guard, lambda _envelope: "executed")
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    clients: list[socket.socket] = []
    try:
        for _ in range(MAX_ACTIVE_CONNECTIONS):
            client = socket.create_connection(("127.0.0.1", server.server_port), timeout=1)
            client.sendall(b"POST /v1/actions HTTP/1.1\r\nHost: localhost\r\n")
            clients.append(client)

        deadline = time.monotonic() + 1
        while server._connection_slots._value and time.monotonic() < deadline:
            time.sleep(0.01)
        assert server._connection_slots._value == 0

        overflow = socket.create_connection(("127.0.0.1", server.server_port), timeout=1)
        overflow.settimeout(1)
        try:
            overflow.sendall(b"GET /health HTTP/1.1\r\nHost: localhost\r\n\r\n")
            assert overflow.recv(1) == b""
        finally:
            overflow.close()
    finally:
        for client in clients:
            client.close()
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_guarded_executor_transport_times_out_partial_headers(tmp_path, monkeypatch):
    monkeypatch.setattr(executor_transport, "REQUEST_TIMEOUT_SECONDS", 0.05)
    guard = ExecutorRequestGuard(
        key=b"isolated-test-key-material-long-enough",
        allowed_targets={},
        replay_store=SQLiteReplayStore(str(tmp_path / "executor-replay.sqlite3")),
    )
    server = serve_executor(guard, lambda _envelope: "executed")
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    client = socket.create_connection(("127.0.0.1", server.server_port), timeout=1)
    client.settimeout(1)
    try:
        client.sendall(b"POST /v1/actions HTTP/1.1\r\nHost: localhost\r\n")
        assert client.recv(1) == b""
    finally:
        client.close()
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_executor_guard_cannot_be_configured_with_protected_target_even_directly(tmp_path):
    with pytest.raises(ValueError, match="protected"):
        ExecutorRequestGuard(
            key=b"isolated-test-key-material-long-enough",
            allowed_targets={("fixture-lab", "homepilot-api"): "a" * 64},
            replay_store=SQLiteReplayStore(str(tmp_path / "replay.sqlite3")),
        )


def test_notification_secret_file_is_read_without_exposing_value(tmp_path):
    path = tmp_path / "ntfy-token"
    path.write_text("fixture-secret\n", encoding="utf-8")
    path.chmod(0o600)
    settings = Settings(_env_file=None, ntfy_token_file=path)
    assert settings.ntfy_token is not None
    assert settings.ntfy_token.get_secret_value() == "fixture-secret"
    assert "fixture-secret" not in repr(settings)


def test_production_template_empty_secret_paths_are_unconfigured():
    settings = Settings(
        _env_file=None,
        telegram_bot_token_file="",
        telegram_chat_id_file="",
        ntfy_token_file="",
    )
    assert settings.telegram_bot_token_file is None
    assert settings.telegram_chat_id_file is None
    assert settings.ntfy_token_file is None


def test_notification_secret_file_rejects_symlink_and_missing_files(tmp_path):
    target = tmp_path / "target"
    target.write_text("fixture-secret", encoding="utf-8")
    link = tmp_path / "link"
    try:
        link.symlink_to(target)
    except OSError:
        pytest.skip("this Windows account cannot create a symlink")
    with pytest.raises(ValueError, match="secret file"):
        Settings(_env_file=None, ntfy_token_file=link)
    with pytest.raises(ValueError, match="secret file"):
        Settings(_env_file=None, ntfy_token_file=tmp_path / "missing")
