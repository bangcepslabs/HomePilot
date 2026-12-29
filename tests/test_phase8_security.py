import secrets
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient
from homepilot.core.auth import hash_password
from homepilot.core.config import CollectionMode, Settings
from homepilot.db.models import Admin
from homepilot.main import create_app
from homepilot.services.executor_boundary import (
    ExecutorAction,
    ExecutorEnvelope,
    ExecutorPolicyError,
    ExecutorRequestGuard,
    MemoryReplayStore,
    sign,
)
from pydantic import ValidationError


def _observation(**overrides):
    payload = {
        "observation_id": str(uuid4()),
        "agent_id": "agent-test",
        "host_id": "host-test",
        "source": "HOST_AGENT",
        "measured_at": datetime.now(UTC).isoformat(),
        "agent_version": "0.1.0",
        "sequence": 1,
        "quality": "PARTIAL",
        "unsupported": {"temperatures_celsius": "not available"},
        "host_name": "fixture-host",
        "os_name": "Linux fixture",
        "kernel_version": "6.0-test",
        "cpu_model": "Fixture CPU",
        "logical_cores": 4,
        "physical_cores": 2,
        "memory_total_bytes": 1024,
        "memory_available_bytes": 512,
        "cpu_percent": 20.0,
        "cpu_per_core_percent": [20.0, 30.0, 10.0, 20.0],
        "cpu_load_average": [0.1, 0.2, 0.3],
        "memory_used_bytes": 512,
        "memory_percent": 50.0,
        "swap_total_bytes": 0,
        "swap_used_bytes": 0,
        "swap_percent": 0.0,
        "disk_total_bytes": 2048,
        "disk_used_bytes": 1024,
        "disk_free_bytes": 1024,
        "disk_percent": 50.0,
        "disk_read_bytes": 100,
        "disk_write_bytes": 200,
        "network_bytes_sent": 300,
        "network_bytes_received": 400,
        "boot_time": (datetime.now(UTC) - timedelta(days=1)).isoformat(),
        "uptime_seconds": 86400.0,
        "temperatures_celsius": {},
    }
    payload.update(overrides)
    return payload


def test_host_agent_authentication_dedupe_and_observation_scope(tmp_path) -> None:
    token_file = tmp_path / "agent-token"
    token = secrets.token_urlsafe(48)
    invalid_token = secrets.token_urlsafe(48)
    token_file.write_text(token, encoding="ascii")
    admin_password = secrets.token_urlsafe(32)
    settings = Settings(
        _env_file=None,
        environment="test",
        database_url=f"sqlite:///{tmp_path / 'host-agent.db'}",
        collection_mode=CollectionMode.HOST_AGENT,
        host_agent_enabled=True,
        host_agent_id="agent-test",
        host_agent_host_id="host-test",
        host_agent_token_file=token_file,
    )
    app = create_app(settings, initialize_schema=True)
    with TestClient(app) as client:
        with app.state.session_factory.begin() as session:
            session.add(
                Admin(username="admin", password_hash=hash_password(admin_password))
            )
        endpoint = "/internal/v1/host-agent/observations"
        payload = _observation()
        assert client.post(endpoint, json=payload).status_code == 401
        rejected = client.post(
            endpoint,
            json=payload,
            headers={"Authorization": f"Bearer {invalid_token}"},
        )
        assert rejected.status_code == 401
        first = client.post(
            endpoint,
            json=payload,
            headers={"Authorization": f"Bearer {token}"},
        )
        repeated = client.post(
            endpoint,
            json=payload,
            headers={"Authorization": f"Bearer {token}"},
        )
        login = client.post(
            "/api/v1/auth/login",
            json={"username": "admin", "password": admin_password},
            headers={"Origin": "http://testserver"},
        )
        current = client.get("/api/v1/host/metrics/current")
        agent_status = client.get("/api/v1/system/status")

    assert first.status_code == 200
    assert first.json() == {"accepted": True, "duplicate": False}
    assert repeated.json() == {"accepted": True, "duplicate": True}
    assert login.status_code == 200
    assert current.status_code == 200
    assert current.json()["collection_mode"] == "HOST_AGENT"
    assert current.json()["observed_scope"] == "linux-host-agent"
    assert current.json()["cpu_load_average"] == [0.1, 0.2, 0.3]
    assert current.json()["disk_read_bytes"] == 100
    assert agent_status.json()["host_agent_status"] == "CONNECTED"


def test_host_agent_stale_invalid_and_disabled_requests_do_not_create_data(tmp_path) -> None:
    token_file = tmp_path / "agent-token"
    token = secrets.token_urlsafe(48)
    token_file.write_text(token, encoding="ascii")
    settings = Settings(
        _env_file=None,
        environment="test",
        database_url=f"sqlite:///{tmp_path / 'host-agent-invalid.db'}",
        collection_mode="HOST_AGENT",
        host_agent_enabled=True,
        host_agent_id="agent-test",
        host_agent_host_id="host-test",
        host_agent_token_file=token_file,
    )
    app = create_app(settings, initialize_schema=True)
    with TestClient(app) as client:
        headers = {"Authorization": f"Bearer {token}"}
        endpoint = "/internal/v1/host-agent/observations"
        stale = _observation(measured_at=(datetime.now(UTC) - timedelta(minutes=5)).isoformat())
        malformed = _observation(cpu_percent=101)
        assert client.post(endpoint, json=stale, headers=headers).status_code == 422
        assert client.post(endpoint, json=malformed, headers=headers).status_code == 422
        assert client.get("/internal/v1/host-agent/observations").status_code == 405


def test_host_validation_and_proxy_settings_fail_closed(tmp_path) -> None:
    settings = Settings(
        _env_file=None, environment="test", database_url=f"sqlite:///{tmp_path / 'host.db'}"
    )
    app = create_app(settings, initialize_schema=True)
    with TestClient(app) as client:
        invalid_host = client.get("/health", headers={"Host": "attacker.invalid"})
        forged_forwarded = client.get(
            "/health",
            headers={
                "Host": "testserver",
                "X-Forwarded-Proto": "https",
                "X-Forwarded-For": "127.0.0.1",
            },
        )
    assert invalid_host.status_code == 400
    assert "Strict-Transport-Security" not in forged_forwarded.headers
    try:
        Settings(_env_file=None, trusted_proxy_ips="10.0.0.0/8")
    except ValidationError:
        pass
    else:
        raise AssertionError("proxy CIDR range should be rejected; exact peer IPs are required")


def test_host_agent_body_limit_and_token_expiry(tmp_path) -> None:
    token_file = tmp_path / "agent-token"
    token = secrets.token_urlsafe(48)
    token_file.write_text(token, encoding="ascii")
    settings = Settings(
        _env_file=None,
        environment="test",
        database_url=f"sqlite:///{tmp_path / 'host-agent-expired.db'}",
        collection_mode="HOST_AGENT",
        host_agent_enabled=True,
        host_agent_id="agent-test",
        host_agent_host_id="host-test",
        host_agent_token_file=token_file,
        host_agent_token_expires_at=datetime.now(UTC) - timedelta(seconds=1),
    )
    app = create_app(settings, initialize_schema=True)
    with TestClient(app) as client:
        endpoint = "/internal/v1/host-agent/observations"
        too_large = client.post(
            endpoint,
            content=b"x" * 65_537,
            headers={"Content-Type": "application/json"},
        )
        expired = client.post(
            endpoint,
            json=_observation(),
            headers={"Authorization": f"Bearer {token}"},
        )
    assert too_large.status_code == 413
    assert expired.status_code == 401


def test_hsts_is_only_sent_for_https_when_explicitly_enabled(tmp_path) -> None:
    settings = Settings(
        _env_file=None,
        environment="production",
        database_url=f"sqlite:///{tmp_path / 'https.db'}",
        session_cookie_secure=True,
        hsts_enabled=True,
        allowed_hosts=["localhost"],
    )
    app = create_app(settings, initialize_schema=True)
    with TestClient(app, base_url="http://localhost") as client:
        plain = client.get("/health")
    with TestClient(app, base_url="https://localhost") as client:
        secure = client.get("/health")
    assert "Strict-Transport-Security" not in plain.headers
    assert secure.headers["Strict-Transport-Security"] == "max-age=31536000"


def test_executor_guard_enforces_signature_target_expiry_replay_and_auto_stop() -> None:
    now = datetime.now(UTC)
    key = secrets.token_bytes(48)
    fingerprint = "f" * 64
    approval_id = uuid4()

    class FixtureApprovalVerifier:
        def approves(self, request: ExecutorEnvelope) -> bool:
            return (
                request.approval_id == approval_id
                and request.action is ExecutorAction.RESTART
                and request.compose_project == "fixture-project"
                and request.service_id == "fixture-service"
                and request.target_fingerprint == fingerprint
            )

    guard = ExecutorRequestGuard(
        key=key,
        allowed_targets={("fixture-project", "fixture-service"): fingerprint},
        replay_store=MemoryReplayStore(),
        approval_verifier=FixtureApprovalVerifier(),
    )
    envelope = ExecutorEnvelope(
        request_id=uuid4(),
        issued_at=now,
        expires_at=now + timedelta(seconds=30),
        action=ExecutorAction.RESTART,
        execution_mode="MANUAL",
        compose_project="fixture-project",
        service_id="fixture-service",
        target_fingerprint=fingerprint,
        approval_id=approval_id,
    )
    signature = sign(envelope, key)
    guard.verify(envelope, signature, now=now)
    try:
        guard.verify(envelope, signature, now=now)
    except ExecutorPolicyError:
        pass
    else:
        raise AssertionError("replayed request was accepted")

    wrong_approval = envelope.model_copy(update={"request_id": uuid4(), "approval_id": uuid4()})
    try:
        guard.verify(wrong_approval, sign(wrong_approval, key), now=now)
    except ExecutorPolicyError as exc:
        assert "approval" in str(exc)
    else:
        raise AssertionError("approval outside the expected scope was accepted")

    automatic_stop = envelope.model_copy(
        update={"request_id": uuid4(), "action": ExecutorAction.STOP, "execution_mode": "AUTOMATIC"}
    )
    try:
        guard.verify(automatic_stop, sign(automatic_stop, key), now=now)
    except ExecutorPolicyError as exc:
        assert "automatic STOP" in str(exc)
    else:
        raise AssertionError("automatic STOP was accepted")

    changed_target = envelope.model_copy(
        update={"request_id": uuid4(), "target_fingerprint": "0" * 64}
    )
    try:
        guard.verify(changed_target, sign(changed_target, key), now=now)
    except ExecutorPolicyError as exc:
        assert "fingerprint" in str(exc)
    else:
        raise AssertionError("changed target fingerprint was accepted")

    expired = envelope.model_copy(
        update={
            "request_id": uuid4(),
            "issued_at": now - timedelta(minutes=5),
            "expires_at": now - timedelta(seconds=1),
        }
    )
    try:
        guard.verify(expired, sign(expired, key), now=now)
    except ExecutorPolicyError as exc:
        assert "valid time" in str(exc)
    else:
        raise AssertionError("expired request was accepted")

    no_approval = envelope.model_copy(update={"request_id": uuid4(), "approval_id": None})
    try:
        guard.verify(no_approval, sign(no_approval, key), now=now)
    except ExecutorPolicyError as exc:
        assert "approval" in str(exc)
    else:
        raise AssertionError("unapproved control request was accepted")

    assert guard.try_acquire()
    assert not guard.try_acquire()
    guard.release()
    assert guard.try_acquire()
    guard.release()
