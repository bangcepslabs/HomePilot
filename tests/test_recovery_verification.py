import json
import secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Lock, Thread
from time import sleep, time

from fastapi.testclient import TestClient
from homepilot.core.auth import hash_password
from homepilot.core.config import RecoveryExecutorMode, Settings
from homepilot.db.database import make_engine, make_session_factory
from homepilot.db.models import (
    ActionRequest,
    Admin,
    AlertRule,
    AuditLog,
    Base,
    Incident,
    Notification,
    NotificationChannel,
    NotificationDelivery,
    RecoveryPolicy,
    Service,
    ServiceObservation,
)
from homepilot.main import create_app
from homepilot.services.executor_boundary import (
    ExecutorAllowlist,
    ExecutorRequestGuard,
    SignedControllerApprovalVerifier,
    SQLiteReplayStore,
)
from homepilot.services.executor_transport import GuardedExecutorHTTPHandler
from homepilot.services.recovery import service_target_snapshot
from homepilot.services.recovery_worker import evaluate_recovery_verifications
from sqlalchemy import func, select


def make_verification_store(tmp_path, *, action_type="RESTART", timeout=60, threshold=2):
    tmp_path.mkdir(parents=True, exist_ok=True)
    settings = Settings(
        _env_file=None,
        environment="test",
        database_url=f"sqlite:///{tmp_path / 'verification.db'}",
        metrics_enabled=False,
        recovery_executor_mode=RecoveryExecutorMode.DISABLED,
    )
    engine = make_engine(settings)
    Base.metadata.create_all(engine)
    factory = make_session_factory(engine)
    now = datetime.now(UTC)
    with factory.begin() as session:
        admin = Admin(username="verification-admin", password_hash=hash_password("phase6c test"))
        channel = NotificationChannel(
            id="verification-in-app", name="In app", channel_type="IN_APP", enabled=True
        )
        service = Service(
            id="verification-service",
            name="Verification fixture",
            service_type="APPLICATION",
            adapter_type="HTTP",
            target_url="http://127.0.0.1:18994/health",
            enabled=True,
            check_interval_seconds=10,
            recovery_threshold=threshold,
        )
        session.add_all([admin, channel, service])
        session.flush()
        session.add(
            ActionRequest(
                id="verification-action",
                service_id=service.id,
                target_snapshot=service_target_snapshot(service),
                action_type=action_type,
                execution_mode="MANUAL_APPROVAL",
                status="VERIFYING",
                request_admin_id=admin.id,
                idempotency_key="phase6c-verification-action-001",
                completed_at=now,
                execution_result="SUCCESS",
                verification_state="VERIFYING",
                verification_started_at=now,
                verification_deadline_at=now + timedelta(seconds=timeout),
                verification_reason="awaiting_post_action_observation",
            )
        )
    return engine, factory, now


def add_observation(
    factory,
    service_id,
    target_snapshot,
    *,
    started_at,
    observed_at,
    health="HEALTHY",
    execution="UNKNOWN",
    quality="OBSERVED",
    source="HTTP",
):
    row = ServiceObservation(
        service_id=service_id,
        observed_at=observed_at,
        collection_started_at=started_at,
        target_snapshot=target_snapshot,
        execution_state=execution,
        health_state=health,
        task_state="UNKNOWN",
        source=source,
        quality=quality,
        consecutive_successes=1 if health == "HEALTHY" else 0,
        consecutive_failures=1 if health in {"UNHEALTHY", "OFFLINE"} else 0,
    )
    with factory.begin() as session:
        session.add(row)
    return row.id


def test_fresh_distinct_observations_confirm_recovery_once(tmp_path):
    engine, factory, completed_at = make_verification_store(tmp_path)
    try:
        with factory() as session:
            service = session.get(Service, "verification-service")
            snapshot = service_target_snapshot(service)
        add_observation(
            factory,
            "verification-service",
            snapshot,
            started_at=completed_at - timedelta(seconds=1),
            observed_at=completed_at + timedelta(seconds=1),
        )
        first_id = add_observation(
            factory,
            "verification-service",
            snapshot,
            started_at=completed_at + timedelta(seconds=2),
            observed_at=completed_at + timedelta(seconds=3),
        )
        evaluation_time = completed_at + timedelta(seconds=4)
        assert evaluate_recovery_verifications(factory, now=evaluation_time) == 1
        assert evaluate_recovery_verifications(factory, now=evaluation_time) == 0
        with factory() as session:
            action = session.get(ActionRequest, "verification-action")
            assert action.status == "VERIFYING"
            assert action.execution_result == "SUCCESS"
            assert action.verification_consecutive_successes == 1
            assert action.verification_last_observation_id == first_id

        second_id = add_observation(
            factory,
            "verification-service",
            snapshot,
            started_at=completed_at + timedelta(seconds=5),
            observed_at=completed_at + timedelta(seconds=6),
        )
        assert evaluate_recovery_verifications(
            factory, now=completed_at + timedelta(seconds=7)
        ) == 1
        assert evaluate_recovery_verifications(
            factory, now=completed_at + timedelta(seconds=7)
        ) == 0
        with factory() as session:
            action = session.get(ActionRequest, "verification-action")
            assert action.status == "SUCCEEDED"
            assert action.execution_result == "SUCCESS"
            assert action.verification_state == "SUCCEEDED"
            assert action.verification_consecutive_successes == 2
            assert action.verification_last_observation_id == second_id
            assert action.verification_completed_at is not None
            assert (
                session.scalar(
                    select(func.count(AuditLog.id)).where(
                        AuditLog.action_request_id == action.id,
                        AuditLog.action_type == "RECOVERY_VERIFICATION_SUCCEEDED",
                    )
                )
                == 1
            )
            notification = session.scalar(
                select(Notification).where(
                    Notification.notification_type == "RECOVERY_VERIFICATION_SUCCEEDED"
                )
            )
            assert notification is not None
            assert (
                session.scalar(
                    select(func.count(NotificationDelivery.id)).where(
                        NotificationDelivery.notification_id == notification.id
                    )
                )
                == 1
            )
    finally:
        engine.dispose()


def test_unknown_stale_mock_and_old_collection_are_not_recovery_evidence(tmp_path):
    engine, factory, completed_at = make_verification_store(tmp_path)
    try:
        with factory() as session:
            snapshot = service_target_snapshot(session.get(Service, "verification-service"))
        rows = [
            ("UNKNOWN", "OBSERVED", "HTTP", completed_at + timedelta(seconds=1)),
            ("STALE", "OBSERVED", "HTTP", completed_at + timedelta(seconds=2)),
            ("HEALTHY", "MOCK", "MOCK", completed_at + timedelta(seconds=3)),
            # The probe began before the executor completed, then was saved later.
            ("HEALTHY", "OBSERVED", "HTTP", completed_at - timedelta(seconds=1)),
        ]
        ids = []
        for index, (health, quality, source, started_at) in enumerate(rows):
            ids.append(
                add_observation(
                    factory,
                    "verification-service",
                    snapshot,
                    started_at=started_at,
                    observed_at=completed_at + timedelta(seconds=index + 4),
                    health=health,
                    quality=quality,
                    source=source,
                )
            )
            expected_processed = 0 if started_at <= completed_at else 1
            assert evaluate_recovery_verifications(
                factory, now=completed_at + timedelta(seconds=index + 5)
            ) == expected_processed
        with factory() as session:
            action = session.get(ActionRequest, "verification-action")
            assert action.status == "VERIFYING"
            assert action.verification_consecutive_successes == 0
            assert action.verification_last_observation_id == ids[-2]
            assert action.verification_reason == "observation_stale_or_unavailable"
    finally:
        engine.dispose()


def test_other_service_and_target_fingerprint_change_cannot_confirm(tmp_path):
    engine, factory, completed_at = make_verification_store(tmp_path)
    try:
        with factory.begin() as session:
            service = session.get(Service, "verification-service")
            target_snapshot = service_target_snapshot(service)
            action = session.get(ActionRequest, "verification-action")
            other = Service(
                id="other-verification-service",
                name="Other",
                service_type="APPLICATION",
                adapter_type="HTTP",
                target_url="http://127.0.0.1:18995/health",
                enabled=True,
            )
            session.add(other)
        add_observation(
            factory,
            "other-verification-service",
            target_snapshot,
            started_at=completed_at + timedelta(seconds=1),
            observed_at=completed_at + timedelta(seconds=2),
        )
        assert evaluate_recovery_verifications(
            factory, now=completed_at + timedelta(seconds=3)
        ) == 0
        with factory.begin() as session:
            session.get(Service, "verification-service").target_url = (
                "http://127.0.0.1:18996/health"
            )
        assert evaluate_recovery_verifications(
            factory, now=completed_at + timedelta(seconds=4)
        ) == 1
        with factory() as session:
            action = session.get(ActionRequest, "verification-action")
            assert action.status == "BLOCKED"
            assert action.verification_reason == "verification_target_changed"
    finally:
        engine.dispose()


def test_timeout_distinguishes_confirmed_failure_from_missing_evidence(tmp_path):
    engine, factory, completed_at = make_verification_store(tmp_path, timeout=5)
    try:
        with factory() as session:
            snapshot = service_target_snapshot(session.get(Service, "verification-service"))
        add_observation(
            factory,
            "verification-service",
            snapshot,
            started_at=completed_at + timedelta(seconds=1),
            observed_at=completed_at + timedelta(seconds=2),
            health="UNHEALTHY",
        )
        deadline_time = completed_at + timedelta(seconds=6)
        assert evaluate_recovery_verifications(factory, now=deadline_time) == 1
        assert evaluate_recovery_verifications(factory, now=deadline_time) == 1
        with factory() as session:
            action = session.get(ActionRequest, "verification-action")
            assert action.status == "FAILED"
            assert action.verification_reason == "health_not_recovered_by_deadline"

        engine2, factory2, completed2 = make_verification_store(
            tmp_path / "uncertain", timeout=5
        )
        try:
            add_observation(
                factory2,
                "verification-service",
                "wrong-snapshot",
                started_at=completed2 + timedelta(seconds=1),
                observed_at=completed2 + timedelta(seconds=2),
                health="HEALTHY",
            )
            assert evaluate_recovery_verifications(
                factory2, now=completed2 + timedelta(seconds=6)
            ) == 1
            assert evaluate_recovery_verifications(
                factory2, now=completed2 + timedelta(seconds=6)
            ) == 1
            with factory2() as session:
                action = session.get(ActionRequest, "verification-action")
                assert action.status == "UNKNOWN_OUTCOME"
                assert action.execution_result == "SUCCESS"
                assert action.verification_reason == "fresh_verification_evidence_insufficient"
        finally:
            engine2.dispose()
    finally:
        engine.dispose()


def test_stop_requires_stopped_but_does_not_require_healthy(tmp_path):
    engine, factory, completed_at = make_verification_store(
        tmp_path, action_type="STOP", threshold=2
    )
    try:
        with factory() as session:
            snapshot = service_target_snapshot(session.get(Service, "verification-service"))
        add_observation(
            factory,
            "verification-service",
            snapshot,
            started_at=completed_at + timedelta(seconds=1),
            observed_at=completed_at + timedelta(seconds=2),
            health="UNHEALTHY",
            execution="STOPPED",
        )
        assert evaluate_recovery_verifications(
            factory, now=completed_at + timedelta(seconds=3)
        ) == 1
        with factory() as session:
            action = session.get(ActionRequest, "verification-action")
            assert action.status == "SUCCEEDED"
            assert action.verification_state == "SUCCEEDED"
            assert action.verification_reason == "execution_stopped_confirmed"
    finally:
        engine.dispose()


def test_verification_processing_is_atomic_across_workers(tmp_path):
    engine, factory, completed_at = make_verification_store(tmp_path, threshold=1)
    try:
        with factory() as session:
            snapshot = service_target_snapshot(session.get(Service, "verification-service"))
        add_observation(
            factory,
            "verification-service",
            snapshot,
            started_at=completed_at + timedelta(seconds=1),
            observed_at=completed_at + timedelta(seconds=2),
        )
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(
                pool.map(
                    lambda _: evaluate_recovery_verifications(
                        factory, now=completed_at + timedelta(seconds=3)
                    ),
                    range(2),
                )
            )
        assert sum(results) == 1
        with factory() as session:
            action = session.get(ActionRequest, "verification-action")
            assert action.status == "SUCCEEDED"
            assert (
                session.scalar(
                    select(func.count(AuditLog.id)).where(
                        AuditLog.action_request_id == action.id,
                        AuditLog.action_type == "RECOVERY_VERIFICATION_SUCCEEDED",
                    )
                )
                == 1
            )
            assert (
                session.scalar(
                    select(func.count(Notification.id)).where(
                        Notification.notification_type == "RECOVERY_VERIFICATION_SUCCEEDED"
                    )
                )
                == 1
            )
    finally:
        engine.dispose()


def test_health_check_job_success_does_not_claim_healthy_service(tmp_path):
    engine, factory, completed_at = make_verification_store(
        tmp_path, action_type="HEALTH_CHECK"
    )
    try:
        with factory() as session:
            snapshot = service_target_snapshot(session.get(Service, "verification-service"))
        add_observation(
            factory,
            "verification-service",
            snapshot,
            started_at=completed_at + timedelta(seconds=1),
            observed_at=completed_at + timedelta(seconds=2),
            health="UNHEALTHY",
        )
        assert evaluate_recovery_verifications(
            factory, now=completed_at + timedelta(seconds=3)
        ) == 1
        with factory() as session:
            action = session.get(ActionRequest, "verification-action")
            assert action.status == "SUCCEEDED"
            assert action.execution_result == "SUCCESS"
            assert action.verification_state == "UNHEALTHY"
    finally:
        engine.dispose()


def test_start_uses_health_when_adapter_cannot_report_execution_state(tmp_path):
    engine, factory, completed_at = make_verification_store(
        tmp_path, action_type="START", threshold=1
    )
    try:
        with factory() as session:
            snapshot = service_target_snapshot(session.get(Service, "verification-service"))
        add_observation(
            factory,
            "verification-service",
            snapshot,
            started_at=completed_at + timedelta(seconds=1),
            observed_at=completed_at + timedelta(seconds=2),
            health="HEALTHY",
            execution="UNKNOWN",
        )
        assert evaluate_recovery_verifications(
            factory, now=completed_at + timedelta(seconds=3)
        ) == 1
        with factory() as session:
            action = session.get(ActionRequest, "verification-action")
            assert action.status == "SUCCEEDED"
            assert action.verification_state == "SUCCEEDED"
    finally:
        engine.dispose()


def test_verifying_state_and_deadline_survive_same_sqlite_restart(tmp_path):
    settings = Settings(
        _env_file=None,
        environment="test",
        database_url=f"sqlite:///{tmp_path / 'restart.db'}",
        metrics_enabled=False,
        collection_mode="CONTAINER",
        recovery_executor_mode=RecoveryExecutorMode.LOOPBACK_FIXTURE,
        recovery_fixture_token=secrets.token_urlsafe(32),
    )
    app = create_app(settings, initialize_schema=True)
    Base.metadata.create_all(app.state.engine)
    started = datetime.now(UTC) - timedelta(seconds=1)
    deadline = datetime.now(UTC) + timedelta(seconds=30)
    with app.state.session_factory.begin() as session:
        admin = Admin(
            username="restart-admin",
            password_hash=hash_password("phase6c one-time restart fixture"),
        )
        service = Service(
            id="phase6-fixture",
            name="Restart fixture",
            service_type="APPLICATION",
            adapter_type="DOCKER",
            enabled=True,
            check_interval_seconds=1,
        )
        session.add_all([admin, service])
        session.flush()
        session.add(
            ActionRequest(
                id="restart-verifying-action",
                service_id=service.id,
                target_snapshot=service_target_snapshot(service),
                action_type="RESTART",
                execution_mode="MANUAL_APPROVAL",
                status="VERIFYING",
                request_admin_id=admin.id,
                idempotency_key="phase6c-restart-verification-001",
                completed_at=started,
                execution_result="SUCCESS",
                verification_state="VERIFYING",
                verification_started_at=started,
                verification_deadline_at=deadline,
                verification_reason="awaiting_post_action_observation",
            )
        )
    with TestClient(app):
        sleep(0.35)
    engine = app.state.engine
    engine.dispose()
    restarted_app = create_app(settings, initialize_schema=True)
    try:
        with TestClient(restarted_app):
            sleep(0.35)
            with restarted_app.state.session_factory() as session:
                action = session.get(ActionRequest, "restart-verifying-action")
                assert action.status == "VERIFYING"
                assert action.verification_started_at == started
                assert action.verification_deadline_at == deadline
                assert action.execution_result == "SUCCESS"
                assert action.verification_reason is not None
    finally:
        restarted_app.state.engine.dispose()


class LiveFixtureHandler(GuardedExecutorHTTPHandler):
    healthy = False
    executor_calls = 0
    token = ""
    lock = Lock()

    def do_GET(self):
        if self.path != "/health":
            return super().do_GET()
        with self.lock:
            healthy = type(self).healthy
        self.send_response(200 if healthy else 503)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def execute_envelope(self, _envelope):
        with self.lock:
            type(self).executor_calls += 1
            type(self).healthy = True
        return "executed"


def start_live_fixture():
    LiveFixtureHandler.healthy = False
    LiveFixtureHandler.executor_calls = 0
    LiveFixtureHandler.token = secrets.token_urlsafe(32)
    server = ThreadingHTTPServer(("127.0.0.1", 0), LiveFixtureHandler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


def wait_until(predicate, timeout=20):
    deadline = time() + timeout
    while time() < deadline:
        if predicate():
            return True
        sleep(0.1)
    return predicate()


def test_real_fastapi_worker_health_collector_and_incident_recovery(tmp_path):
    server, thread = start_live_fixture()
    port = server.server_port
    settings = Settings(
        _env_file=None,
        environment="test",
        database_url=f"sqlite:///{tmp_path / 'live-recovery.db'}",
        metrics_enabled=False,
        collection_interval_seconds=30,
        collection_mode="MOCK",
        health_allowed_targets=[f"127.0.0.1:{port}"],
        recovery_executor_mode=RecoveryExecutorMode.LOOPBACK_FIXTURE,
        recovery_fixture_port=port,
        recovery_fixture_timeout_seconds=2,
        recovery_worker_lease_seconds=5,
        recovery_fixture_token=LiveFixtureHandler.token,
    )
    app = create_app(settings, initialize_schema=True)
    Base.metadata.create_all(app.state.engine)
    with app.state.session_factory.begin() as session:
        admin = Admin(username="phase6c-admin", password_hash=hash_password("phase6c password"))
        service = Service(
            id="phase6-fixture",
            name="Phase 6-C isolated HTTP fixture",
            service_type="APPLICATION",
            adapter_type="HTTP",
            target_url=f"http://127.0.0.1:{port}/health",
            check_interval_seconds=1,
            timeout_seconds=1,
            failure_threshold=1,
            recovery_threshold=2,
            enabled=True,
        )
        rule = AlertRule(
            id="phase6c-health-rule",
            name="Fixture health",
            rule_type="SERVICE_HEALTH",
            target_type="SERVICE",
            target_id=service.id,
            enabled=True,
            consecutive_failures=1,
            recovery_successes=2,
            channel_ids=[],
        )
        policy = RecoveryPolicy(
            id="phase6c-policy",
            service_id=service.id,
            enabled=True,
            allowed_actions=["RESTART"],
            allowed_incident_types=["SERVICE_HEALTH"],
            minimum_consecutive_failures=1,
            minimum_incident_seconds=0,
            maximum_attempts=2,
            cooldown_seconds=60,
            execution_timeout_seconds=2,
            verification_timeout_seconds=30,
            hourly_limit=2,
            daily_limit=3,
            approval_required=True,
            version=1,
        )
        session.add_all([admin, service, rule])
        session.flush()
        session.add(policy)
    with app.state.session_factory() as session:
        service = session.get(Service, "phase6-fixture")
        fingerprint = service_target_snapshot(service)
    allowlist_path = tmp_path / "live-executor-allowlist.json"
    allowlist_path.write_text(
        json.dumps(
            [
                {
                    "compose_project": settings.recovery_fixture_compose_project,
                    "service_id": service.id,
                    "fingerprint": fingerprint,
                }
            ]
        ),
        encoding="utf-8",
    )
    server.executor_guard = ExecutorRequestGuard(
        key=LiveFixtureHandler.token.encode(),
        allowed_targets=ExecutorAllowlist.load(str(allowlist_path)).as_mapping(),
        replay_store=SQLiteReplayStore(str(tmp_path / "live-executor-replay.sqlite3")),
        approval_verifier=SignedControllerApprovalVerifier(),
    )
    try:
        with TestClient(app) as client:
            assert client.post(
                "/api/v1/auth/login",
                json={"username": "phase6c-admin", "password": "phase6c password"},
                headers={"Origin": "http://testserver"},
            ).status_code == 200
            assert wait_until(
                lambda: _incident_status(app.state.session_factory, "phase6-fixture") == "OPEN"
            )
            open_incident_id = _incident_id(app.state.session_factory, "phase6-fixture")
            acknowledged = client.post(
                f"/api/v1/incidents/{open_incident_id}/acknowledge",
                json={"note": "격리 복구 E2E 확인"},
                headers={"Origin": "http://testserver"},
            )
            assert acknowledged.status_code == 200, acknowledged.text
            assert acknowledged.json()["status"] == "ACKNOWLEDGED"
            assert client.post(
                "/api/v1/auth/reauth",
                json={"password": "phase6c password"},
                headers={"Origin": "http://testserver"},
            ).status_code == 200
            created = client.post(
                "/api/v1/recovery/actions",
                json={
                    "service_id": "phase6-fixture",
                    "action": "RESTART",
                    "mode": "MANUAL_APPROVAL",
                },
                headers={
                    "Origin": "http://testserver",
                    "Idempotency-Key": "phase6c-live-recovery-action-001",
                },
            )
            assert created.status_code == 201, created.text
            action_id = created.json()["id"]
            incident_id = created.json()["incident_id"]
            assert client.post(
                f"/api/v1/recovery/actions/{action_id}/approve",
                headers={"Origin": "http://testserver"},
            ).status_code == 200
            queued = client.post(
                f"/api/v1/recovery/actions/{action_id}/execute",
                headers={"Origin": "http://testserver"},
            )
            assert queued.status_code == 200 and queued.json()["status"] == "QUEUED"
            assert wait_until(
                lambda: _action_status(app.state.session_factory, action_id) == "SUCCEEDED"
            )
            assert wait_until(
                lambda: _incident_status_by_id(app.state.session_factory, incident_id) == "RESOLVED"
            )
            final = client.get(f"/api/v1/recovery/actions/{action_id}").json()
            character_states = client.get("/api/v1/characters/states").json()
            with app.state.session_factory() as session:
                observations = list(
                    session.scalars(
                        select(ServiceObservation)
                        .where(
                            ServiceObservation.service_id == "phase6-fixture",
                            ServiceObservation.collection_started_at > _action_completed_at(
                                app.state.session_factory, action_id
                            ),
                        )
                        .order_by(ServiceObservation.observed_at)
                    )
                )
                terminal_audits = session.scalar(
                    select(func.count(AuditLog.id)).where(
                        AuditLog.action_request_id == action_id,
                        AuditLog.action_type == "RECOVERY_VERIFICATION_SUCCEEDED",
                    )
                )
                terminal_notifications = session.scalar(
                    select(func.count(Notification.id)).where(
                        Notification.incident_id == incident_id,
                        Notification.notification_type == "RECOVERY_VERIFICATION_SUCCEEDED",
                    )
                )
            assert final["execution_result"] == "SUCCESS"
            assert final["status"] == "SUCCEEDED"
            assert final["verification_state"] == "SUCCEEDED"
            assert final["verification_consecutive_successes"] == 2
            assert len([row for row in observations if row.health_state == "HEALTHY"]) >= 2
            assert LiveFixtureHandler.executor_calls == 1
            assert terminal_audits == 1
            assert terminal_notifications == 1
            assert any(
                item["service_id"] == "phase6-fixture"
                and item["recovery_status"] == "SUCCEEDED"
                for item in character_states
            )
            assert evaluate_recovery_verifications(app.state.session_factory) == 0
            evidence = {
                "scenario": "isolated_real_fastapi_health_collector_recovery",
                "action_id": action_id,
                "incident_id": incident_id,
                "executor_calls": LiveFixtureHandler.executor_calls,
                "action_status": final["status"],
                "execution_result": final["execution_result"],
                "verification_state": final["verification_state"],
                "verification_started_at": final["verification_started_at"],
                "verification_deadline_at": final["verification_deadline_at"],
                "verification_completed_at": final["verification_completed_at"],
                "verification_consecutive_successes": final[
                    "verification_consecutive_successes"
                ],
                "observations": [
                    {
                        "id": row.id,
                        "collection_started_at": row.collection_started_at.isoformat(),
                        "observed_at": row.observed_at.isoformat(),
                        "health_state": row.health_state,
                        "source": row.source,
                        "quality": row.quality,
                    }
                    for row in observations
                ],
                "incident_status": _incident_status_by_id(
                    app.state.session_factory, incident_id
                ),
                "terminal_audit_count": terminal_audits,
                "terminal_notification_count": terminal_notifications,
                "duplicate_re_evaluation_count": evaluate_recovery_verifications(
                    app.state.session_factory
                ),
            }
            artifact_dir = Path("artifacts/verification/phase6/verification")
            artifact_dir.mkdir(parents=True, exist_ok=True)
            (artifact_dir / "phase6c-live-recovery.json").write_text(
                json.dumps(evidence, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
            )
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def _action_status(factory, action_id):
    with factory() as session:
        action = session.get(ActionRequest, action_id)
        return action.status if action else None


def _action_completed_at(factory, action_id):
    with factory() as session:
        action = session.get(ActionRequest, action_id)
        return action.completed_at


def _incident_status(factory, service_id):
    with factory() as session:
        incident = session.scalar(
            select(Incident)
            .where(Incident.target_id == service_id, Incident.status != "RESOLVED")
            .order_by(Incident.first_seen_at.desc())
            .limit(1)
        )
        return incident.status if incident else None


def _incident_id(factory, service_id):
    with factory() as session:
        incident = session.scalar(
            select(Incident)
            .where(Incident.target_id == service_id, Incident.status != "RESOLVED")
            .order_by(Incident.first_seen_at.desc())
            .limit(1)
        )
        return incident.id if incident else None


def _incident_status_by_id(factory, incident_id):
    with factory() as session:
        incident = session.get(Incident, incident_id)
        return incident.status if incident else None
