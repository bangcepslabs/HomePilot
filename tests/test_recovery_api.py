from datetime import UTC, datetime, timedelta
from time import monotonic, sleep

from fastapi.testclient import TestClient
from homepilot.core.auth import hash_password, token_digest
from homepilot.core.config import RecoveryExecutorMode, Settings
from homepilot.db.models import (
    ActionApproval,
    ActionAttempt,
    ActionRequest,
    Admin,
    AlertRule,
    AuditLog,
    AuthSession,
    Base,
    Incident,
    RecoveryPolicy,
    Service,
    ServiceObservation,
)
from homepilot.main import create_app
from sqlalchemy import select


def make_app(tmp_path, *, executor=RecoveryExecutorMode.DISABLED):
    settings = Settings(
        _env_file=None,
        environment="test",
        database_url=f"sqlite:///{tmp_path / 'recovery-api.db'}",
        metrics_enabled=False,
        recovery_executor_mode=executor,
    )
    app = create_app(settings, initialize_schema=True)
    Base.metadata.create_all(app.state.engine)
    with app.state.session_factory.begin() as session:
        session.add(Admin(username="admin", password_hash=hash_password("test admin password")))
    return app


def login(client):
    return client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "test admin password"},
        headers={"Origin": "http://testserver"},
    )


def test_reauthentication_requires_current_password_and_updates_session(tmp_path):
    app = make_app(tmp_path)
    with TestClient(app) as client:
        assert login(client).status_code == 200
        denied = client.post(
            "/api/v1/auth/reauth",
            json={"password": "wrong"},
            headers={"Origin": "http://testserver"},
        )
        assert denied.status_code == 401
        accepted = client.post(
            "/api/v1/auth/reauth",
            json={"password": "test admin password"},
            headers={"Origin": "http://testserver"},
        )
        assert accepted.status_code == 200
        token = client.cookies.get(app.state.settings.session_cookie_name)
        with app.state.session_factory() as session:
            auth_session = session.get(AuthSession, token_digest(token))
            assert auth_session is not None
            assert auth_session.last_reauthenticated_at is not None


def test_dry_run_is_audited_but_does_not_enqueue_or_change_service(tmp_path):
    app = make_app(tmp_path)
    now = datetime.now(UTC)
    with app.state.session_factory.begin() as session:
        session.add(
            Service(
                id="fixture-service",
                name="Fixture service",
                service_type="APPLICATION",
                adapter_type="HTTP",
                target_url="http://127.0.0.1:18095/health",
                enabled=True,
            )
        )
        session.add(
            AlertRule(
                id="fixture-rule",
                name="Fixture health",
                rule_type="SERVICE_HEALTH",
                target_type="SERVICE",
                target_id="fixture-service",
                enabled=True,
                channel_ids=[],
            )
        )
        session.add(
            ServiceObservation(
                service_id="fixture-service",
                observed_at=now,
                execution_state="RUNNING",
                health_state="UNHEALTHY",
                task_state="UNKNOWN",
                source="HTTP",
                quality="OBSERVED",
                consecutive_failures=3,
            )
        )
        session.add(
            Incident(
                id="fixture-incident",
                rule_id="fixture-rule",
                rule_name="Fixture health",
                target_type="SERVICE",
                target_id="fixture-service",
                target_key="fixture-service",
                status="OPEN",
                severity="CRITICAL",
                first_seen_at=now - timedelta(minutes=2),
                last_observed_at=now,
                cause="test fixture failure",
            )
        )

    with TestClient(app) as client:
        assert login(client).status_code == 200
        policy = client.put(
            "/api/v1/recovery/policies/fixture-service",
            json={
                "enabled": True,
                "allowed_actions": ["RESTART"],
                "allowed_incident_types": ["SERVICE_HEALTH"],
                "minimum_consecutive_failures": 3,
                "minimum_incident_seconds": 60,
                "approval_required": True,
            },
            headers={"Origin": "http://testserver"},
        )
        assert policy.status_code == 200
        response = client.post(
            "/api/v1/recovery/dry-run",
            json={"service_id": "fixture-service", "action": "RESTART"},
            headers={"Origin": "http://testserver"},
        )
        assert response.status_code == 200
        assert response.json()["allowed"] is True
        assert response.json()["execution_available"] is False

    with app.state.session_factory() as session:
        action = session.scalar(select(ActionRequest))
        assert action is not None and action.status == "SIMULATED"
        assert session.scalar(select(ActionAttempt)) is None
        assert session.scalar(select(AuditLog)) is not None
        assert session.get(RecoveryPolicy, action.policy_id).enabled is True
        observation = session.scalar(select(ServiceObservation))
        assert observation is not None and observation.health_state == "UNHEALTHY"


def test_dry_run_without_policy_returns_blocked_decision(tmp_path):
    app = make_app(tmp_path)
    now = datetime.now(UTC)
    with app.state.session_factory.begin() as session:
        session.add(
            Service(
                id="no-policy-service",
                name="No policy",
                service_type="APPLICATION",
                adapter_type="HTTP",
                enabled=True,
            )
        )
        session.add(
            ServiceObservation(
                service_id="no-policy-service",
                observed_at=now,
                execution_state="RUNNING",
                health_state="UNHEALTHY",
                task_state="UNKNOWN",
                source="FIXTURE",
                quality="OBSERVED",
                consecutive_failures=4,
            )
        )
    with TestClient(app) as client:
        assert login(client).status_code == 200
        response = client.post(
            "/api/v1/recovery/dry-run",
            json={"service_id": "no-policy-service", "action": "RESTART"},
            headers={"Origin": "http://testserver"},
        )
        assert response.status_code == 200, response.text
        assert response.json()["allowed"] is False
        assert "policy_disabled" in response.json()["reasons"]


def test_manual_action_approval_is_single_use_and_mock_is_non_operational(tmp_path):
    app = make_app(tmp_path, executor=RecoveryExecutorMode.MOCK)
    now = datetime.now(UTC)
    with app.state.session_factory.begin() as session:
        session.add(
            Service(
                id="fixture-service",
                name="Fixture",
                service_type="APPLICATION",
                adapter_type="HTTP",
                enabled=True,
            )
        )
        session.add(
            AlertRule(
                id="fixture-rule",
                name="Fixture",
                rule_type="SERVICE_HEALTH",
                target_type="SERVICE",
                target_id="fixture-service",
                enabled=True,
                channel_ids=[],
            )
        )
        session.add(
            ServiceObservation(
                service_id="fixture-service",
                observed_at=now,
                execution_state="RUNNING",
                health_state="UNHEALTHY",
                task_state="UNKNOWN",
                source="HTTP",
                quality="OBSERVED",
                consecutive_failures=3,
            )
        )
        session.add(
            Incident(
                id="fixture-incident",
                rule_id="fixture-rule",
                rule_name="Fixture",
                target_type="SERVICE",
                target_id="fixture-service",
                target_key="fixture-service",
                status="OPEN",
                severity="CRITICAL",
                first_seen_at=now - timedelta(minutes=2),
                last_observed_at=now,
                cause="test fixture failure",
            )
        )

    with TestClient(app) as client:
        assert login(client).status_code == 200
        policy = client.put(
            "/api/v1/recovery/policies/fixture-service",
            json={
                "enabled": True,
                "allowed_actions": ["RESTART"],
                "allowed_incident_types": ["SERVICE_HEALTH"],
                "minimum_consecutive_failures": 3,
                "minimum_incident_seconds": 60,
                "approval_required": True,
            },
            headers={"Origin": "http://testserver"},
        )
        assert policy.status_code == 200
        payload = {
            "service_id": "fixture-service",
            "action": "RESTART",
            "mode": "MANUAL_APPROVAL",
            "incident_id": "fixture-incident",
        }
        headers = {"Origin": "http://testserver", "Idempotency-Key": "fixture-action-request-0001"}
        created = client.post("/api/v1/recovery/actions", json=payload, headers=headers)
        assert created.status_code == 201
        action_id = created.json()["id"]
        duplicate = client.post("/api/v1/recovery/actions", json=payload, headers=headers)
        assert duplicate.status_code == 200
        assert duplicate.json()["id"] == action_id
        approved = client.post(
            f"/api/v1/recovery/actions/{action_id}/approve", headers={"Origin": "http://testserver"}
        )
        assert approved.status_code == 200, approved.text
        assert approved.json()["status"] == "APPROVED"
        executed = client.post(
            f"/api/v1/recovery/actions/{action_id}/execute", headers={"Origin": "http://testserver"}
        )
        assert executed.status_code == 200
        assert executed.json()["status"] == "QUEUED"
        assert executed.json()["result_code"] is None
        assert (
            client.post(
                f"/api/v1/recovery/actions/{action_id}/execute",
                headers={"Origin": "http://testserver"},
            ).status_code
            == 409
        )
        deadline = monotonic() + 5
        while monotonic() < deadline:
            with app.state.session_factory() as session:
                action = session.get(ActionRequest, action_id)
                if action is not None and action.status == "SIMULATED":
                    break
            sleep(0.01)

    with app.state.session_factory() as session:
        action = session.get(ActionRequest, action_id)
        assert action is not None and action.status == "SIMULATED"
        assert session.scalar(select(ActionAttempt)).status == "SIMULATED"
        assert session.scalar(select(ActionApproval)).consumed_at is not None


def test_unknown_outcome_reconcile_requires_observation_after_action_start(tmp_path):
    app = make_app(tmp_path)
    started = datetime.now(UTC)
    with app.state.session_factory.begin() as session:
        service = Service(
            id="unknown-service",
            name="Unknown result",
            service_type="APPLICATION",
            adapter_type="HTTP",
            enabled=True,
        )
        session.add(service)
        session.add(
            ServiceObservation(
                service_id=service.id,
                observed_at=started - timedelta(seconds=1),
                execution_state="RUNNING",
                health_state="HEALTHY",
                task_state="UNKNOWN",
                source="FIXTURE",
                quality="OBSERVED",
                consecutive_failures=0,
            )
        )
        session.flush()
        admin = session.scalar(select(Admin).where(Admin.username == "admin"))
        session.add(
            ActionRequest(
                id="unknown-action",
                service_id=service.id,
                target_snapshot=service.id,
                action_type="RESTART",
                execution_mode="MANUAL_APPROVAL",
                status="UNKNOWN_OUTCOME",
                request_admin_id=admin.id,
                idempotency_key="unknown-outcome-fixture-0001",
                started_at=started,
            )
        )
    with TestClient(app) as client:
        assert login(client).status_code == 200
        result = client.post(
            "/api/v1/recovery/actions/unknown-action/reconcile",
            headers={"Origin": "http://testserver"},
        )
        assert result.status_code == 200
        assert result.json()["status"] == "UNKNOWN_OUTCOME"
        assert result.json()["verification_state"] == "UNKNOWN"
        assert "새 관측이 없습니다" in result.json()["result_summary"]


def test_worker_restart_marks_only_running_action_unknown(tmp_path):
    app = make_app(tmp_path)
    now = datetime.now(UTC)
    with app.state.session_factory.begin() as session:
        admin_id = session.scalar(select(Admin.id).where(Admin.username == "admin"))
        session.add_all(
            [
                Service(
                    id="restart-fixture-running",
                    name="Running",
                    service_type="APPLICATION",
                    adapter_type="HTTP",
                ),
                Service(
                    id="restart-fixture-verifying",
                    name="Verifying",
                    service_type="APPLICATION",
                    adapter_type="HTTP",
                ),
            ]
        )
        session.flush()
        for action_id, state in (("running-action", "RUNNING"), ("verifying-action", "VERIFYING")):
            service_id = f"restart-fixture-{state.casefold()}"
            session.add(
                ActionRequest(
                    id=action_id,
                    service_id=service_id,
                    target_snapshot=service_id,
                    action_type="RESTART",
                    execution_mode="MANUAL_APPROVAL",
                    status=state,
                    request_admin_id=admin_id,
                    idempotency_key=f"restart-{action_id}",
                    started_at=now,
                )
            )

    from homepilot.services.recovery import mark_interrupted_actions_unknown

    mark_interrupted_actions_unknown(app.state.session_factory)
    with app.state.session_factory() as session:
        assert session.get(ActionRequest, "running-action").status == "UNKNOWN_OUTCOME"
        assert session.get(ActionRequest, "running-action").worker_id is None
        assert session.get(ActionRequest, "verifying-action").status == "VERIFYING"
        audit = session.scalar(
            select(AuditLog).where(AuditLog.action_request_id == "running-action")
        )
        assert audit.action_type == "PROCESS_RESTART_RECONCILIATION"
        assert audit.outcome == "UNKNOWN_OUTCOME"


def test_maintenance_window_expires_by_utc_time_without_clearing_incidents(tmp_path):
    app = make_app(tmp_path)
    now = datetime.now(UTC)
    with app.state.session_factory.begin() as session:
        session.add(
            Service(
                id="maintenance-service",
                name="Maintenance",
                service_type="APPLICATION",
                adapter_type="HTTP",
            )
        )
    with TestClient(app) as client:
        assert login(client).status_code == 200
        response = client.post(
            "/api/v1/recovery/maintenance?service_id=maintenance-service",
            json={
                "starts_at": (now - timedelta(minutes=10)).isoformat(),
                "ends_at": (now - timedelta(minutes=1)).isoformat(),
                "reason": "expired fixture",
                "suppress_alerts": True,
            },
            headers={"Origin": "http://testserver"},
        )
        assert response.status_code == 201
        assert response.json()["active_now"] is False
        listing = client.get("/api/v1/recovery/maintenance")
        assert listing.status_code == 200
        assert listing.json()["items"][0]["enabled"] is True
        assert listing.json()["items"][0]["active_now"] is False


def test_stale_observation_blocks_recovery_dry_run(tmp_path):
    app = make_app(tmp_path)
    observed_at = datetime.now(UTC) - timedelta(minutes=2)
    with app.state.session_factory.begin() as session:
        session.add(
            Service(
                id="fixture-service",
                name="Fixture",
                service_type="APPLICATION",
                adapter_type="HTTP",
                enabled=False,
            )
        )
        session.add(
            AlertRule(
                id="fixture-rule",
                name="Fixture",
                rule_type="SERVICE_HEALTH",
                target_type="SERVICE",
                target_id="fixture-service",
                enabled=True,
                channel_ids=[],
            )
        )
        session.add(
            ServiceObservation(
                service_id="fixture-service",
                observed_at=observed_at,
                execution_state="RUNNING",
                health_state="UNHEALTHY",
                task_state="UNKNOWN",
                source="HTTP",
                quality="OBSERVED",
                consecutive_failures=3,
            )
        )
        session.add(
            Incident(
                id="fixture-incident",
                rule_id="fixture-rule",
                rule_name="Fixture",
                target_type="SERVICE",
                target_id="fixture-service",
                target_key="fixture-service",
                status="OPEN",
                severity="CRITICAL",
                first_seen_at=observed_at - timedelta(minutes=2),
                last_observed_at=observed_at,
                cause="test fixture failure",
            )
        )
        session.flush()
        session.add(
            RecoveryPolicy(
                service_id="fixture-service",
                enabled=True,
                allowed_actions=["RESTART"],
                allowed_incident_types=["SERVICE_HEALTH"],
            )
        )
    with TestClient(app) as client:
        assert login(client).status_code == 200
        response = client.post(
            "/api/v1/recovery/dry-run",
            json={"service_id": "fixture-service", "action": "RESTART"},
            headers={"Origin": "http://testserver"},
        )
    assert response.status_code == 200
    assert response.json()["allowed"] is False
    assert "STALE" in response.json()["reasons"]
