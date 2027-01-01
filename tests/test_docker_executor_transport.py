import json
import os
import socket
import ssl
import subprocess
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from homepilot.services import docker_executor
from homepilot.services.docker_executor import DockerExecutorTarget, DockerTLSExecutor
from homepilot.services.executor_boundary import ExecutorAction, ExecutorEnvelope

CONTAINER_ID = "abcdef0123456789"
FINGERPRINT = "a" * 64


def test_security_file_replacement_between_stat_and_open_is_rejected(tmp_path, monkeypatch):
    path = tmp_path / "allowlist.json"
    replacement = tmp_path / "replacement.json"
    path.write_text("[]", encoding="utf-8")
    replacement.write_text("[{}]", encoding="utf-8")
    real_open = os.open
    replaced = False

    def replace_then_open(target, flags, mode=0o777, *, dir_fd=None):
        nonlocal replaced
        if os.fspath(target) == os.fspath(path) and not replaced:
            replacement.replace(path)
            replaced = True
        return real_open(target, flags, mode, dir_fd=dir_fd)

    monkeypatch.setattr(docker_executor.os, "open", replace_then_open)
    with pytest.raises(ValueError, match="must be regular"):
        DockerTLSExecutor._open_verified_file(str(path), private=False)
    assert replaced


def test_executor_process_refuses_to_start_outside_test_mode():
    environment = os.environ.copy()
    environment["HOMEPILOT_EXECUTOR_PROCESS_MODE"] = "PRODUCTION"
    repository_root = Path(__file__).resolve().parents[1]
    environment["PYTHONPATH"] = str(repository_root / "backend")
    result = subprocess.run(
        [sys.executable, "-m", "homepilot.services.executor_process"],
        cwd=repository_root,
        env=environment,
        capture_output=True,
        text=True,
        timeout=5,
        check=False,
    )

    assert result.returncode == 78
    assert result.stderr.strip() == "executor_process_test_mode_required"


class FakeResponse:
    def __init__(self, status: int, body: bytes = b""):
        self.status = status
        self._body = body

    def read(self, limit: int) -> bytes:
        assert limit == 8193
        return self._body


class FakeConnection:
    def __init__(self, response: FakeResponse):
        self.response = response
        self.request_details = None
        self.closed = False

    def request(self, method, path, body=None, headers=None):
        self.request_details = method, path, body, headers

    def getresponse(self):
        return self.response

    def close(self):
        self.closed = True


def envelope(action: ExecutorAction, *, fingerprint: str = FINGERPRINT, mode="MANUAL"):
    now = datetime.now(UTC)
    return ExecutorEnvelope(
        request_id=uuid4(),
        issued_at=now,
        expires_at=now + timedelta(seconds=30),
        action=action,
        execution_mode=mode,
        compose_project="fixture-lab",
        service_id="web",
        target_fingerprint=fingerprint,
        approval_id=uuid4() if mode == "MANUAL" else None,
    )


def executor(response: FakeResponse):
    connections = []

    def connect(host, port, *, context, timeout):
        assert host == "127.0.0.1"
        assert port == 2376
        assert isinstance(context, ssl.SSLContext)
        assert timeout == 2
        item = FakeConnection(response)
        connections.append(item)
        return item

    adapter = DockerTLSExecutor(
        "https://127.0.0.1:2376",
        ssl_context=ssl.create_default_context(),
        targets={("fixture-lab", "web"): DockerExecutorTarget(CONTAINER_ID, FINGERPRINT)},
        connection_factory=connect,
        timeout_seconds=2,
    )
    return adapter, connections


def test_restart_uses_tls_and_only_the_exact_allowlisted_container():
    adapter, connections = executor(FakeResponse(204))

    result = adapter.execute(envelope(ExecutorAction.RESTART))

    assert result == "executed"
    assert connections[0].request_details == (
        "POST",
        f"/v1.41/containers/{CONTAINER_ID}/restart?t=10",
        None,
        {"Accept": "application/json"},
    )
    assert connections[0].closed


def test_target_fingerprint_and_container_allowlist_are_checked_before_connecting():
    adapter, connections = executor(FakeResponse(204))

    assert adapter.execute(envelope(ExecutorAction.RESTART, fingerprint="b" * 64)) == "denied"
    assert (
        adapter.execute(
            ExecutorEnvelope(
                **{
                    **envelope(ExecutorAction.RESTART).model_dump(),
                    "service_id": "other",
                }
            )
        )
        == "denied"
    )
    assert connections == []


def test_automatic_stop_is_denied_even_if_the_transport_is_called_directly():
    adapter, connections = executor(FakeResponse(204))

    result = adapter.execute(envelope(ExecutorAction.STOP, mode="AUTOMATIC"))

    assert result == "denied"
    assert connections == []


def test_transport_errors_are_unknown_and_http_denial_is_denied():
    adapter, connections = executor(FakeResponse(403))
    assert adapter.execute(envelope(ExecutorAction.RESTART)) == "denied"
    assert connections[0].closed

    def unavailable(*_args, **_kwargs):
        raise OSError("sensitive connection detail")

    adapter = DockerTLSExecutor(
        "https://127.0.0.1:2376",
        ssl_context=ssl.create_default_context(),
        targets={("fixture-lab", "web"): DockerExecutorTarget(CONTAINER_ID, FINGERPRINT)},
        connection_factory=unavailable,
        timeout_seconds=2,
    )
    assert adapter.execute(envelope(ExecutorAction.RESTART)) == "unknown"


def test_http_endpoint_and_invalid_target_are_rejected():
    context = ssl.create_default_context()
    target = DockerExecutorTarget(CONTAINER_ID, FINGERPRINT)
    with pytest.raises(ValueError, match="HTTPS"):
        DockerTLSExecutor(
            "http://127.0.0.1:2376",
            ssl_context=context,
            targets={("fixture-lab", "web"): target},
        )
    with pytest.raises(ValueError, match="target"):
        DockerTLSExecutor(
            "https://127.0.0.1:2376",
            ssl_context=context,
            targets={("fixture-lab", "web"): DockerExecutorTarget("../bad", FINGERPRINT)},
        )


def test_guarded_loopback_transport_invokes_tls_adapter_once_and_rejects_replay(tmp_path):
    import http.client
    import threading

    from homepilot.services.executor_boundary import (
        ExecutorRequestGuard,
        SignedControllerApprovalVerifier,
        SQLiteReplayStore,
        sign,
    )
    from homepilot.services.executor_transport import EXECUTOR_ACTION_PATH, serve_executor

    adapter, connections = executor(FakeResponse(204))
    key = b"isolated-test-hmac-key-material-32-bytes"
    guard = ExecutorRequestGuard(
        key=key,
        allowed_targets={("fixture-lab", "web"): FINGERPRINT},
        replay_store=SQLiteReplayStore(str(tmp_path / "executor-replay.sqlite3")),
        approval_verifier=SignedControllerApprovalVerifier(),
    )
    server = serve_executor(guard, adapter)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    command = envelope(ExecutorAction.RESTART, mode="AUTOMATIC")
    body = json.dumps(
        {"envelope": command.model_dump(mode="json"), "signature": sign(command, key)}
    )

    def send(payload):
        connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=2)
        try:
            connection.request("POST", EXECUTOR_ACTION_PATH, body=payload)
            response = connection.getresponse()
            return response.status, json.loads(response.read())
        finally:
            connection.close()

    try:
        assert send(body) == (200, {"result": "executed"})
        assert connections[0].request_details[0:2] == (
            "POST",
            f"/v1.41/containers/{CONTAINER_ID}/restart?t=10",
        )
        assert send(body) == (403, {"result": "denied", "reason": "policy_rejected"})
        assert len(connections) == 1
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_from_files_uses_verified_mutual_tls_and_fixed_restart_route(tmp_path):
    import http.client
    import shutil
    import subprocess
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    from homepilot.services.executor_boundary import sign
    from homepilot.services.executor_transport import EXECUTOR_ACTION_PATH

    if shutil.which("openssl") is None:
        pytest.skip("OpenSSL is required to create isolated TLS certificates")

    def openssl(*args):
        subprocess.run(
            ["openssl", *args],
            check=True,
            capture_output=True,
            timeout=15,
        )

    ca_key = tmp_path / "ca.key"
    ca_cert = tmp_path / "ca.pem"
    openssl(
        "req",
        "-x509",
        "-newkey",
        "rsa:2048",
        "-nodes",
        "-keyout",
        str(ca_key),
        "-out",
        str(ca_cert),
        "-days",
        "1",
        "-subj",
        "/CN=HomePilot test CA",
        "-addext",
        "basicConstraints=critical,CA:TRUE",
        "-addext",
        "keyUsage=critical,keyCertSign,cRLSign",
    )
    ca_key.chmod(0o600)
    server_key = tmp_path / "server.key"
    server_csr = tmp_path / "server.csr"
    server_cert = tmp_path / "server.pem"
    server_ext = tmp_path / "server.ext"
    server_ext.write_text(
        "subjectAltName=IP:127.0.0.1\nextendedKeyUsage=serverAuth\n", encoding="ascii"
    )
    openssl(
        "req",
        "-newkey",
        "rsa:2048",
        "-nodes",
        "-keyout",
        str(server_key),
        "-out",
        str(server_csr),
        "-subj",
        "/CN=127.0.0.1",
    )
    openssl(
        "x509",
        "-req",
        "-in",
        str(server_csr),
        "-CA",
        str(ca_cert),
        "-CAkey",
        str(ca_key),
        "-CAcreateserial",
        "-out",
        str(server_cert),
        "-days",
        "1",
        "-sha256",
        "-extfile",
        str(server_ext),
    )
    client_key = tmp_path / "client.key"
    client_csr = tmp_path / "client.csr"
    client_cert = tmp_path / "client.pem"
    client_ext = tmp_path / "client.ext"
    client_ext.write_text("extendedKeyUsage=clientAuth\n", encoding="ascii")
    openssl(
        "req",
        "-newkey",
        "rsa:2048",
        "-nodes",
        "-keyout",
        str(client_key),
        "-out",
        str(client_csr),
        "-subj",
        "/CN=homepilot-executor",
    )
    openssl(
        "x509",
        "-req",
        "-in",
        str(client_csr),
        "-CA",
        str(ca_cert),
        "-CAkey",
        str(ca_key),
        "-CAcreateserial",
        "-out",
        str(client_cert),
        "-days",
        "1",
        "-sha256",
        "-extfile",
        str(client_ext),
    )
    client_key.chmod(0o600)

    class Handler(BaseHTTPRequestHandler):
        requested: list[str] = []

        def do_POST(self):
            type(self).requested.append(self.path)
            self.send_response(204)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, _format, *_args):
            return

    server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_context.load_cert_chain(server_cert, server_key)
    server_context.verify_mode = ssl.CERT_REQUIRED
    server_context.load_verify_locations(cafile=ca_cert)
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.socket = server_context.wrap_socket(server.socket, server_side=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    allowlist_path = tmp_path / "allowlist.json"
    allowlist_path.write_text(
        json.dumps(
            [
                {
                    "compose_project": "fixture-lab",
                    "service_id": "web",
                    "container_id": CONTAINER_ID,
                    "target_fingerprint": FINGERPRINT,
                }
            ]
        ),
        encoding="utf-8",
    )
    allowlist_path.chmod(0o600)
    executor_allowlist_path = tmp_path / "executor-targets.json"
    executor_allowlist_path.write_text(
        json.dumps(
            [
                {
                    "compose_project": "fixture-lab",
                    "service_id": "web",
                    "fingerprint": FINGERPRINT,
                }
            ]
        ),
        encoding="utf-8",
    )
    executor_allowlist_path.chmod(0o600)

    controller_key = b"isolated-controller-key-material-32-bytes"
    key_file = tmp_path / "controller.key"
    key_file.write_bytes(controller_key)
    key_file.chmod(0o600)
    replay_db = tmp_path / "executor-replay.sqlite3"
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        executor_port = probe.getsockname()[1]

    process_env = os.environ.copy()
    process_env.update(
        {
            "HOMEPILOT_EXECUTOR_PROCESS_MODE": "TEST",
            "HOMEPILOT_EXECUTOR_LISTEN_PORT": str(executor_port),
            "HOMEPILOT_EXECUTOR_HMAC_KEY_FILE": str(key_file),
            "HOMEPILOT_EXECUTOR_REPLAY_DB": str(replay_db),
            "HOMEPILOT_EXECUTOR_TARGET_ALLOWLIST_FILE": str(executor_allowlist_path),
            "HOMEPILOT_EXECUTOR_DOCKER_ENDPOINT": f"https://127.0.0.1:{server.server_port}",
            "HOMEPILOT_EXECUTOR_DOCKER_CA_FILE": str(ca_cert),
            "HOMEPILOT_EXECUTOR_DOCKER_CERT_FILE": str(client_cert),
            "HOMEPILOT_EXECUTOR_DOCKER_KEY_FILE": str(client_key),
            "HOMEPILOT_EXECUTOR_DOCKER_ALLOWLIST_FILE": str(allowlist_path),
            "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "backend"),
        }
    )

    def start_executor_process():
        process = subprocess.Popen(
            [sys.executable, "-m", "homepilot.services.executor_process"],
            cwd=Path(__file__).resolve().parents[1],
            env=process_env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and process.poll() is None:
            connection = http.client.HTTPConnection(
                "127.0.0.1", executor_port, timeout=0.2
            )
            try:
                connection.request("GET", "/health")
                response = connection.getresponse()
                if response.status == 200 and json.loads(response.read()) == {"status": "ok"}:
                    return process
            except OSError:
                time.sleep(0.05)
            finally:
                connection.close()
        process.terminate()
        process.wait(timeout=2)
        raise AssertionError("isolated executor process did not become ready")

    def stop_executor_process(process):
        process.terminate()
        process.wait(timeout=3)

    command = envelope(ExecutorAction.RESTART, mode="AUTOMATIC")

    def signed_payload(item):
        return json.dumps(
            {
                "envelope": item.model_dump(mode="json"),
                "signature": sign(item, controller_key),
            }
        )

    request_body = signed_payload(command)

    def send(payload):
        connection = http.client.HTTPConnection(
            "127.0.0.1", executor_port, timeout=3
        )
        try:
            connection.request(
                "POST",
                EXECUTOR_ACTION_PATH,
                body=payload,
                headers={"Content-Type": "application/json", "Connection": "close"},
            )
            response = connection.getresponse()
            return response.status, json.loads(response.read())
        finally:
            connection.close()

    process = start_executor_process()
    try:
        assert send(request_body) == (200, {"result": "executed"})
        docker_route = f"/v1.41/containers/{CONTAINER_ID}/restart?t=10"
        assert Handler.requested == [docker_route]
        unlisted_service = command.model_copy(update={"service_id": "other-service"})
        assert send(signed_payload(unlisted_service)) == (
            403,
            {"result": "denied", "reason": "policy_rejected"},
        )
        stale_fingerprint = command.model_copy(update={"target_fingerprint": "b" * 64})
        assert send(signed_payload(stale_fingerprint)) == (
            403,
            {"result": "denied", "reason": "policy_rejected"},
        )
        assert Handler.requested == [docker_route]
    finally:
        stop_executor_process(process)

    process = start_executor_process()
    try:
        assert send(request_body) == (403, {"result": "denied", "reason": "policy_rejected"})
        assert Handler.requested == [docker_route]
    finally:
        stop_executor_process(process)
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
