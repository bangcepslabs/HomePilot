import json
import secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Lock, Thread
from time import sleep, time

from fastapi.testclient import TestClient
from homepilot.core.auth import hash_password, token_digest
from homepilot.core.config import RecoveryExecutorMode, Settings
from homepilot.db.database import make_engine, make_session_factory
from homepilot.db.models import (
    ActionAttempt,
    ActionRequest,
    Admin,
    AlertRule,
    AuditLog,
    AuthSession,
    Base,
    Incident,
    MaintenanceWindow,
    Notification,
    RecoveryPolicy,
    RecoveryPolicyEvaluation,
    Service,
    ServiceDependency,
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
from homepilot.services.recovery import active_incident, service_target_snapshot
from homepilot.services.recovery_automation import _active_incident, evaluate_automatic_recovery
from homepilot.services.recovery_worker import process_next_action
from sqlalchemy import func, select


def make_store(tmp_path, *, automatic=True, executor=RecoveryExecutorMode.MOCK):
    token = secrets.token_urlsafe(32)
    settings = Settings(
        _env_file=None,
        environment="test",
        database_url=f"sqlite:///{tmp_path / 'automation.db'}",
        metrics_enabled=False,
        recovery_executor_mode=executor,
        recovery_automatic_enabled=automatic,
        recovery_fixture_token=token if executor is RecoveryExecutorMode.LOOPBACK_FIXTURE else None,
        recovery_fixture_port=18094,
    )
    engine = make_engine(settings)
    Base.metadata.create_all(engine)
    factory = make_session_factory(engine)
    now = datetime.now(UTC)
    with factory.begin() as session:
        admin = Admin(username="automation-admin", password_hash=hash_password("one-time test"))
        service = Service(
            id="phase6-fixture",
            name="Phase 6 isolated application fixture",
            service_type="APPLICATION",
            adapter_type="HTTP",
            target_url="http://127.0.0.1:19094/health",
            enabled=True,
            check_interval_seconds=5,
            failure_threshold=1,
            recovery_threshold=2,
        )
        rule = AlertRule(
            id="automation-health-rule",
            name="Fixture health",
            rule_type="SERVICE_HEALTH",
            target_type="SERVICE",
            target_id=service.id,
            enabled=True,
            consecutive_failures=1,
            recovery_successes=2,
            channel_ids=[],
        )
        incident = Incident(
            id="automation-incident",
            rule_id=rule.id,
            rule_name=rule.name,
            target_type="SERVICE",
            target_id=service.id,
            target_key=service.id,
            status="OPEN",
            severity="CRITICAL",
            first_seen_at=now - timedelta(minutes=2),
            last_observed_at=now,
            cause="isolated fixture health failure",
        )
        policy = RecoveryPolicy(
            id="automation-policy",
            service_id=service.id,
            enabled=True,
            allowed_actions=["RESTART"],
            allowed_incident_types=["SERVICE_HEALTH"],
            minimum_consecutive_failures=2,
            minimum_incident_seconds=0,
            maximum_attempts=2,
            cooldown_seconds=60,
            execution_timeout_seconds=2,
            verification_timeout_seconds=2,
            hourly_limit=2,
            daily_limit=3,
            approval_required=False,
            automatic_dependencies_verified=True,
            version=1,
        )
        session.add_all([admin, service, rule])
        session.flush()
        session.add_all([incident, policy])
        session.flush()
        snapshot = service_target_snapshot(service)
        session.add(
            ServiceObservation(
                service_id=service.id,
                observed_at=now - timedelta(seconds=2),
                collection_started_at=now - timedelta(seconds=3),
                target_snapshot=snapshot,
                execution_state="UNKNOWN",
                health_state="UNHEALTHY",
                task_state="UNKNOWN",
                source="HTTP",
                quality="OBSERVED",
                consecutive_failures=2,
            )
        )
    return engine, factory, settings, now


def test_automatic_recovery_blocks_when_declared_dependency_is_unobserved(tmp_path):
    engine, factory, settings, _ = make_store(tmp_path)
    with factory.begin() as session:
        session.add(
            Service(
                id="phase6-prerequisite",
                name="Fixture prerequisite",
                service_type="APPLICATION",
                adapter_type="HTTP",
                target_url="http://127.0.0.1:19095/health",
                enabled=True,
                check_interval_seconds=5,
            )
        )
        session.add(
            ServiceDependency(
                service_id="phase6-fixture", dependency_id="phase6-prerequisite"
            )
        )
    assert evaluate_automatic_recovery(factory, settings) == 0
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(ActionRequest)) == 0
        evaluation = session.scalar(select(RecoveryPolicyEvaluation))
        assert evaluation.last_reason == "service_dependency_not_ready"
    engine.dispose()


def add_observation(factory, *, started_at, observed_at, health="UNHEALTHY", source="HTTP"):
    with factory.begin() as session:
        service = session.get(Service, "phase6-fixture")
        row = ServiceObservation(
            service_id=service.id,
            observed_at=observed_at,
            collection_started_at=started_at,
            target_snapshot=service_target_snapshot(service),
            execution_state="UNKNOWN",
            health_state=health,
            task_state="UNKNOWN",
            source=source,
            quality="OBSERVED",
            consecutive_failures=2 if health in {"UNHEALTHY", "OFFLINE"} else 0,
        )
        session.add(row)
        session.flush()
        return row.id


def test_policy_evaluator_counts_distinct_observations_and_enqueues_once(tmp_path):
    engine, factory, settings, base = make_store(tmp_path)
    try:
        first = add_observation(
            factory,
            started_at=base + timedelta(seconds=1),
            observed_at=base + timedelta(seconds=2),
        )
        evaluation_time = base + timedelta(seconds=3)
        assert evaluate_automatic_recovery(factory, settings, now=evaluation_time) == 0
        assert evaluate_automatic_recovery(factory, settings, now=evaluation_time) == 0
        with factory() as session:
            state = session.scalar(select(RecoveryPolicyEvaluation))
            assert state.last_observation_id == first
            assert state.consecutive_failures == 1

        second = add_observation(
            factory,
            started_at=base + timedelta(seconds=4),
            observed_at=base + timedelta(seconds=5),
        )
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(
                pool.map(
                    lambda _: evaluate_automatic_recovery(
                        factory, settings, now=base + timedelta(seconds=6)
                    ),
                    range(2),
                )
            )
        assert sum(results) == 1
        assert evaluate_automatic_recovery(
            factory, settings, now=base + timedelta(seconds=7)
        ) == 0
        with factory() as session:
            action = session.scalar(select(ActionRequest))
            state = session.scalar(select(RecoveryPolicyEvaluation))
            assert action.status == "QUEUED"
            assert action.execution_mode == "AUTOMATIC"
            assert action.request_source == "AUTOMATIC_POLICY"
            assert action.request_admin_id is None
            assert action.approver_admin_id is None
            assert action.evaluation_observation_id == second
            assert state.last_result == "BLOCKED"
            assert state.last_reason == "action_in_progress_or_unknown"
            assert session.scalar(
                select(func.count(AuditLog.id)).where(
                    AuditLog.action_type == "RECOVERY_AUTOMATIC_ENQUEUED"
                )
            ) == 1
            assert session.scalar(
                select(func.count(Notification.id)).where(
                    Notification.notification_type == "RECOVERY_AUTOMATIC_QUEUED"
                )
            ) == 1
    finally:
        engine.dispose()


def test_active_incident_selection_is_deterministic_for_tied_timestamps(tmp_path):
    engine, factory, _, base = make_store(tmp_path)
    try:
        with factory.begin() as session:
            test_target = "fixture"
            rule = AlertRule(
                id="aaa-tied-rule",
                name="Tied timestamp fixture rule",
                rule_type="SERVICE_HEALTH",
                target_type="SERVICE",
                target_id="phase6-fixture",
                enabled=True,
                channel_ids=[],
            )
            session.add(rule)
            session.add(
                Incident(
                    id="aaa-tied-incident",
                    rule_id=rule.id,
                    rule_name=rule.name,
                    target_type="SERVICE",
                    target_id="phase6-fixture",
                    target_key=test_target,
                    status="OPEN",
                    severity="CRITICAL",
                    first_seen_at=base - timedelta(minutes=2),
                    last_observed_at=base,
                    cause="isolated tied timestamp fixture",
                )
            )
        with factory() as session:
            service_incident = active_incident(session, "phase6-fixture")[0]
            policy_incident = _active_incident(session, "phase6-fixture")
            assert service_incident.id == "aaa-tied-incident"
            assert policy_incident.id == service_incident.id
    finally:
        engine.dispose()


def test_automatic_policy_fail_closed_gates_and_duplicate_evaluator_race(tmp_path):
    engine, factory, settings, base = make_store(tmp_path)
    try:
        add_observation(
            factory,
            started_at=base + timedelta(seconds=1),
            observed_at=base + timedelta(seconds=2),
        )
        add_observation(
            factory,
            started_at=base + timedelta(seconds=3),
            observed_at=base + timedelta(seconds=4),
        )
        with factory.begin() as session:
            policy = session.get(RecoveryPolicy, "automation-policy")
            policy.approval_required = True
            policy.version += 1
        assert evaluate_automatic_recovery(
            factory, settings, now=base + timedelta(seconds=5)
        ) == 0
        with factory.begin() as session:
            state = session.scalar(select(RecoveryPolicyEvaluation))
            assert state.last_reason == "approval_required"
            policy = session.get(RecoveryPolicy, "automation-policy")
            policy.approval_required = False
            policy.automatic_dependencies_verified = False
            policy.version += 1
        assert evaluate_automatic_recovery(
            factory, settings, now=base + timedelta(seconds=6)
        ) == 0
        with factory.begin() as session:
            assert session.scalar(select(RecoveryPolicyEvaluation)).last_reason == (
                "dependency_safety_unverified"
            )

        with factory.begin() as session:
            policy = session.get(RecoveryPolicy, "automation-policy")
            policy.automatic_dependencies_verified = True
            policy.version += 1
            session.add(
                MaintenanceWindow(
                    service_id="phase6-fixture",
                    starts_at=base - timedelta(seconds=1),
                    ends_at=base + timedelta(minutes=1),
                    reason="automated test window",
                    created_by_admin_id=session.scalar(select(Admin.id)),
                )
            )
        assert evaluate_automatic_recovery(
            factory, settings, now=base + timedelta(seconds=7)
        ) == 0
        with factory() as session:
            assert session.scalar(select(RecoveryPolicyEvaluation)).last_reason == (
                "maintenance_active"
            )
    finally:
        engine.dispose()


def test_unknown_stale_and_healthy_observations_break_failure_continuity(tmp_path):
    engine, factory, settings, base = make_store(tmp_path)
    try:
        with factory.begin() as session:
            session.get(RecoveryPolicy, "automation-policy").minimum_consecutive_failures = 3
        sequence = [
            ("UNHEALTHY", "HTTP"),
            ("UNHEALTHY", "HTTP"),
            ("HEALTHY", "HTTP"),
            ("UNHEALTHY", "HTTP"),
            ("STALE", "HTTP"),
            ("UNHEALTHY", "HTTP"),
            ("UNHEALTHY", "MOCK"),
        ]
        for index, (health, source) in enumerate(sequence):
            started = base + timedelta(seconds=index + 1)
            add_observation(
                factory,
                started_at=started,
                observed_at=started + timedelta(milliseconds=50),
                health=health,
                source=source,
            )
            assert evaluate_automatic_recovery(
                factory, settings, now=started + timedelta(seconds=1)
            ) == 0
            with factory() as session:
                state = session.scalar(select(RecoveryPolicyEvaluation))
                expected_counts = (1, 2, 0, 1, 0, 1, 0)
                assert state.consecutive_failures == expected_counts[index]
        with factory() as session:
            assert session.scalar(select(ActionRequest)) is None
    finally:
        engine.dispose()


def test_hourly_daily_and_cooldown_limits_are_independent(tmp_path):
    engine, factory, settings, base = make_store(tmp_path)
    try:
        add_observation(
            factory,
            started_at=base + timedelta(seconds=1),
            observed_at=base + timedelta(seconds=2),
        )
        add_observation(
            factory,
            started_at=base + timedelta(seconds=3),
            observed_at=base + timedelta(seconds=4),
        )
        eval_time = base + timedelta(seconds=10)
        with factory.begin() as session:
            admin = session.scalar(select(Admin))
            service = session.get(Service, "phase6-fixture")
            policy = session.get(RecoveryPolicy, "automation-policy")
            action = ActionRequest(
                id="limit-prior-action",
                service_id=service.id,
                target_snapshot=service_target_snapshot(service),
                action_type="RESTART",
                execution_mode="MANUAL_APPROVAL",
                status="FAILED",
                policy_id=policy.id,
                policy_version=policy.version,
                incident_id="automation-incident",
                request_admin_id=admin.id,
                request_source="MANUAL",
                requested_at=eval_time - timedelta(seconds=30),
                completed_at=eval_time - timedelta(seconds=20),
                idempotency_key="limit-prior-action-key",
            )
            session.add(action)
            session.flush()
            attempt = ActionAttempt(
                action_request_id=action.id,
                service_id=service.id,
                attempt_number=1,
                status="FAILED",
                started_at=eval_time - timedelta(seconds=30),
            )
            session.add(attempt)
        assert evaluate_automatic_recovery(factory, settings, now=eval_time) == 0
        with factory() as session:
            assert session.scalar(select(RecoveryPolicyEvaluation)).last_reason == "cooldown_active"
        with factory.begin() as session:
            session.get(ActionAttempt, attempt.id).started_at = eval_time - timedelta(seconds=61)
            session.get(RecoveryPolicy, "automation-policy").hourly_limit = 1
        assert evaluate_automatic_recovery(factory, settings, now=eval_time) == 0
        with factory() as session:
            evaluation = session.scalar(select(RecoveryPolicyEvaluation))
            assert evaluation.last_reason == "hourly_limit_reached"
        with factory.begin() as session:
            session.get(ActionAttempt, attempt.id).started_at = eval_time - timedelta(hours=2)
            policy = session.get(RecoveryPolicy, "automation-policy")
            policy.hourly_limit = 2
            policy.daily_limit = 1
        assert evaluate_automatic_recovery(factory, settings, now=eval_time) == 0
        with factory() as session:
            state = session.scalar(select(RecoveryPolicyEvaluation))
            assert state.last_reason == "daily_limit_reached"
            assert state.incident_attempt_count == 1
            assert state.hourly_attempt_count == 0
            assert state.daily_attempt_count == 1
    finally:
        engine.dispose()


def test_worker_rechecks_limits_before_reserving_executor_attempt(tmp_path):
    engine, factory, settings, base = make_store(tmp_path)
    try:
        with factory.begin() as session:
            service = session.get(Service, "phase6-fixture")
            policy = session.get(RecoveryPolicy, "automation-policy")
            prior = ActionRequest(
                id="worker-limit-prior",
                service_id=service.id,
                target_snapshot=service_target_snapshot(service),
                action_type="RESTART",
                execution_mode="AUTOMATIC",
                status="FAILED",
                policy_id=policy.id,
                policy_version=policy.version,
                incident_id="automation-incident",
                request_admin_id=None,
                request_source="AUTOMATIC_POLICY",
                requested_at=base - timedelta(seconds=10),
                completed_at=base - timedelta(seconds=9),
                result_code="FAILED",
                idempotency_key="worker-limit-prior-key",
            )
            session.add(prior)
            session.flush()
            session.add(
                ActionAttempt(
                    action_request_id=prior.id,
                    service_id=service.id,
                    attempt_number=1,
                    status="FAILED",
                    started_at=base - timedelta(seconds=5),
                )
            )
            evidence = session.scalar(
                select(ServiceObservation).where(
                    ServiceObservation.service_id == service.id
                )
            )
            session.add(
                ActionRequest(
                    id="worker-limit-queued",
                    service_id=service.id,
                    target_snapshot=service_target_snapshot(service),
                    action_type="RESTART",
                    execution_mode="AUTOMATIC",
                    status="QUEUED",
                    policy_id=policy.id,
                    policy_version=policy.version,
                    incident_id="automation-incident",
                    request_admin_id=None,
                    request_source="AUTOMATIC_POLICY",
                    evaluation_observation_id=evidence.id,
                    requested_at=base,
                    result_code="AUTOMATIC_POLICY_ELIGIBLE",
                    idempotency_key="worker-limit-queued-key",
                )
            )
        assert process_next_action(factory, settings) is True
        with factory() as session:
            queued = session.get(ActionRequest, "worker-limit-queued")
            assert queued.status == "BLOCKED"
            assert queued.result_code == "COOLDOWN_ACTIVE"
            assert session.scalar(select(func.count(ActionAttempt.id))) == 1
            assert session.scalar(
                select(func.count(AuditLog.id)).where(
                    AuditLog.action_type == "RECOVERY_WORKER_CLAIMED"
                )
            ) == 0
    finally:
        engine.dispose()


def test_unknown_outcome_opens_persistent_breaker_without_retry(tmp_path):
    engine, factory, settings, base = make_store(tmp_path)
    try:
        with factory.begin() as session:
            policy = session.get(RecoveryPolicy, "automation-policy")
            action = ActionRequest(
                id="unknown-automatic-action",
                service_id="phase6-fixture",
                target_snapshot=service_target_snapshot(
                    session.get(Service, "phase6-fixture")
                ),
                action_type="RESTART",
                execution_mode="AUTOMATIC",
                status="UNKNOWN_OUTCOME",
                policy_id=policy.id,
                policy_version=policy.version,
                incident_id="automation-incident",
                request_admin_id=None,
                request_source="AUTOMATIC_POLICY",
                requested_at=base - timedelta(seconds=10),
                completed_at=base - timedelta(seconds=5),
                execution_result="UNKNOWN_OUTCOME",
                verification_state="UNKNOWN_OUTCOME",
                idempotency_key="unknown-automatic-action-key",
            )
            session.add(action)
            session.flush()
            session.add(
                ActionAttempt(
                    action_request_id=action.id,
                    service_id=action.service_id,
                    attempt_number=1,
                    status="UNKNOWN_OUTCOME",
                    started_at=base - timedelta(seconds=10),
                )
            )
        assert evaluate_automatic_recovery(
            factory, settings, now=base + timedelta(seconds=1)
        ) == 0
        with factory() as session:
            policy = session.get(RecoveryPolicy, "automation-policy")
            assert policy.circuit_open is True
            assert policy.circuit_open_reason == "unknown_outcome_requires_admin_review"
            assert session.scalar(select(func.count(ActionRequest.id))) == 1
        engine.dispose()
        restarted_engine = make_engine(settings)
        try:
            restarted_factory = make_session_factory(restarted_engine)
            with restarted_factory() as session:
                policy = session.get(RecoveryPolicy, "automation-policy")
                action = session.get(ActionRequest, "unknown-automatic-action")
                assert policy.circuit_open is True
                assert action.status == "UNKNOWN_OUTCOME"
            assert evaluate_automatic_recovery(
                restarted_factory, settings, now=base + timedelta(seconds=2)
            ) == 0
            with restarted_factory() as session:
                assert session.scalar(select(func.count(ActionRequest.id))) == 1
        finally:
            restarted_engine.dispose()
    finally:
        if engine:
            engine.dispose()


def test_execution_limits_are_durable_and_open_breaker_on_max_attempts(tmp_path):
    engine, factory, settings, base = make_store(tmp_path)
    try:
        with factory.begin() as session:
            service = session.get(Service, "phase6-fixture")
            incident = session.get(Incident, "automation-incident")
            policy = session.get(RecoveryPolicy, "automation-policy")
            for index in range(2):
                action = ActionRequest(
                    id=f"prior-auto-{index}",
                    service_id=service.id,
                    target_snapshot=service_target_snapshot(service),
                    action_type="RESTART",
                    execution_mode="AUTOMATIC",
                    status="FAILED",
                    policy_id=policy.id,
                    policy_version=policy.version,
                    incident_id=incident.id,
                    request_admin_id=None,
                    request_source="AUTOMATIC_POLICY",
                    requested_at=base - timedelta(minutes=20 + index),
                    completed_at=base - timedelta(minutes=19 + index),
                    execution_result="SUCCESS",
                    verification_state="FAILED",
                    idempotency_key=f"prior-auto-idem-{index}",
                )
                session.add(action)
                session.flush()
                session.add(
                    ActionAttempt(
                        action_request_id=action.id,
                        service_id=service.id,
                        attempt_number=index + 1,
                        status="VERIFYING",
                        started_at=base - timedelta(minutes=20 + index),
                    )
                )
        assert evaluate_automatic_recovery(
            factory, settings, now=base + timedelta(seconds=1)
        ) == 0
        with factory() as session:
            policy = session.get(RecoveryPolicy, "automation-policy")
            assert policy.circuit_open is True
            assert policy.circuit_open_reason == "incident_attempt_limit_reached"
            assert policy.circuit_failure_count == 2
            assert policy.circuit_incident_id == "automation-incident"
            assert session.scalar(
                select(func.count(AuditLog.id)).where(
                    AuditLog.action_type == "RECOVERY_CIRCUIT_OPENED"
                )
            ) == 1
            assert session.scalar(
                select(func.count(Notification.id)).where(
                    Notification.notification_type == "RECOVERY_ADMIN_REQUIRED"
                )
            ) == 1

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(
                pool.map(
                    lambda _: evaluate_automatic_recovery(
                        factory, settings, now=base + timedelta(seconds=2)
                    ),
                    range(2),
                )
            )
        assert sum(results) == 0
        assert settings.recovery_automatic_enabled is True
    finally:
        engine.dispose()


def test_circuit_reset_requires_admin_csrf_reauth_and_preserves_limits(tmp_path):
    engine, factory, settings, base = make_store(tmp_path)
    with factory.begin() as session:
        policy = session.get(RecoveryPolicy, "automation-policy")
        policy.circuit_open = True
        policy.circuit_opened_at = base - timedelta(minutes=1)
        policy.circuit_open_reason = "incident_attempt_limit_reached"
        policy.circuit_incident_id = "automation-incident"
        policy.circuit_failure_count = 2
        policy.circuit_last_result = "FAILED"
        action = ActionRequest(
            id="prior-circuit-action",
            service_id="phase6-fixture",
            target_snapshot=service_target_snapshot(session.get(Service, "phase6-fixture")),
            action_type="RESTART",
            execution_mode="AUTOMATIC",
            status="FAILED",
            policy_id=policy.id,
            policy_version=policy.version,
            incident_id="automation-incident",
            request_admin_id=None,
            request_source="AUTOMATIC_POLICY",
            requested_at=base - timedelta(minutes=2),
            completed_at=base - timedelta(minutes=1),
            result_code="test",
            idempotency_key="prior-circuit-action-key",
        )
        session.add(action)
        session.flush()
        session.add(
            ActionAttempt(
                action_request_id=action.id,
                service_id=action.service_id,
                attempt_number=1,
                status="FAILED",
                started_at=base - timedelta(seconds=10),
            )
        )
    app = create_app(settings, initialize_schema=True)
    try:
        with TestClient(app) as client:
            reset_url = "/api/v1/recovery/policies/phase6-fixture/circuit-breaker/reset"
            assert (
                client.post(reset_url, json={"reason": "incident manually reviewed"}).status_code
                == 401
            )
            assert client.post(
                "/api/v1/auth/login",
                json={"username": "automation-admin", "password": "one-time test"},
                headers={"Origin": "http://testserver"},
            ).status_code == 200
            assert client.post(
                reset_url,
                json={"reason": "incident manually reviewed"},
                headers={"Origin": "http://attacker.example"},
            ).status_code == 403
            token = client.cookies.get(app.state.settings.session_cookie_name)
            with app.state.session_factory.begin() as session:
                auth_session = session.get(AuthSession, token_digest(token))
                auth_session.last_reauthenticated_at = None
            assert client.post(
                reset_url,
                json={"reason": "incident manually reviewed"},
                headers={"Origin": "http://testserver"},
            ).status_code == 403
            assert client.post(
                "/api/v1/auth/reauth",
                json={"password": "one-time test"},
                headers={"Origin": "http://testserver"},
            ).status_code == 200
            reset = client.post(
                reset_url,
                json={"reason": "incident manually reviewed"},
                headers={"Origin": "http://testserver"},
            )
            assert reset.status_code == 200, reset.text
            assert reset.json()["circuit_open"] is False
            assert reset.json()["circuit_failure_count"] == 2
            assert reset.json()["circuit_open_reason"] == "incident_attempt_limit_reached"
        with app.state.session_factory() as session:
            policy = session.get(RecoveryPolicy, "automation-policy")
            assert policy.circuit_last_reset_admin_id is not None
            assert policy.circuit_reset_reason == "incident manually reviewed"
            assert session.scalar(
                select(func.count(AuditLog.id)).where(
                    AuditLog.action_type == "RECOVERY_CIRCUIT_RESET"
                )
            ) == 1
            assert session.scalar(
                select(ActionAttempt.started_at).where(
                    ActionAttempt.action_request_id == "prior-circuit-action"
                )
            ) == base - timedelta(seconds=10)
    finally:
        app.state.engine.dispose()
        engine.dispose()


class AutomaticFixtureHandler(GuardedExecutorHTTPHandler):
    healthy = False
    restart_calls = 0
    recover_on_restart = True
    delay_response_seconds = 0
    token = ""
    lock = Lock()

    def do_GET(self):
        if self.path != "/health":
            return super().do_GET()
        with type(self).lock:
            healthy = type(self).healthy
        self.send_response(200 if healthy else 503)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def execute_envelope(self, _envelope):
        with type(self).lock:
            type(self).restart_calls += 1
            if type(self).recover_on_restart:
                type(self).healthy = True
        if type(self).delay_response_seconds:
            sleep(type(self).delay_response_seconds)
        return "executed"


def configure_automatic_executor(server, settings, session_factory, tmp_path):
    with session_factory() as session:
        service = session.get(Service, "phase6-fixture")
        target_fingerprint = service_target_snapshot(service)
    allowlist_path = tmp_path / "automatic-executor-allowlist.json"
    allowlist_path.write_text(
        json.dumps(
            [
                {
                    "compose_project": settings.recovery_fixture_compose_project,
                    "service_id": service.id,
                    "fingerprint": target_fingerprint,
                }
            ]
        ),
        encoding="utf-8",
    )
    allowlist = ExecutorAllowlist.load(str(allowlist_path))
    server.executor_guard = ExecutorRequestGuard(
        key=AutomaticFixtureHandler.token.encode(),
        allowed_targets=allowlist.as_mapping(),
        replay_store=SQLiteReplayStore(str(tmp_path / "automatic-executor-replay.db")),
        approval_verifier=SignedControllerApprovalVerifier(),
    )


def wait_until(predicate, timeout=25):
    deadline = time() + timeout
    while time() < deadline:
        if predicate():
            return True
        sleep(0.1)
    return predicate()


def test_real_automatic_recovery_uses_incident_worker_and_new_health(tmp_path):
    AutomaticFixtureHandler.healthy = False
    AutomaticFixtureHandler.restart_calls = 0
    AutomaticFixtureHandler.recover_on_restart = True
    AutomaticFixtureHandler.token = secrets.token_urlsafe(32)
    server = ThreadingHTTPServer(("127.0.0.1", 0), AutomaticFixtureHandler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    port = server.server_port
    settings = Settings(
        _env_file=None,
        environment="test",
        database_url=f"sqlite:///{tmp_path / 'automatic-live.db'}",
        metrics_enabled=False,
        collection_mode="MOCK",
        health_allowed_targets=[f"127.0.0.1:{port}"],
        recovery_executor_mode=RecoveryExecutorMode.LOOPBACK_FIXTURE,
        recovery_automatic_enabled=True,
        recovery_policy_interval_seconds=1,
        recovery_fixture_port=port,
        recovery_fixture_timeout_seconds=1,
        recovery_worker_lease_seconds=3,
        recovery_fixture_token=AutomaticFixtureHandler.token,
    )
    app = create_app(settings, initialize_schema=True)
    Base.metadata.create_all(app.state.engine)
    with app.state.session_factory.begin() as session:
        session.add(Admin(username="live-auto-admin", password_hash=hash_password("one time")))
        service = Service(
            id="phase6-fixture",
            name="Phase 6 isolated automatic fixture",
            service_type="APPLICATION",
            adapter_type="HTTP",
            target_url=f"http://127.0.0.1:{port}/health",
            enabled=True,
            check_interval_seconds=1,
            timeout_seconds=1,
            failure_threshold=1,
            recovery_threshold=2,
        )
        rule = AlertRule(
            id="live-auto-rule",
            name="Live automatic fixture health",
            rule_type="SERVICE_HEALTH",
            target_type="SERVICE",
            target_id=service.id,
            enabled=True,
            consecutive_failures=1,
            recovery_successes=2,
            channel_ids=[],
        )
        policy = RecoveryPolicy(
            id="live-auto-policy",
            service_id=service.id,
            enabled=True,
            allowed_actions=["RESTART"],
            allowed_incident_types=["SERVICE_HEALTH"],
            minimum_consecutive_failures=2,
            minimum_incident_seconds=0,
            maximum_attempts=2,
            cooldown_seconds=60,
            execution_timeout_seconds=2,
            verification_timeout_seconds=10,
            hourly_limit=2,
            daily_limit=3,
            approval_required=False,
            automatic_dependencies_verified=True,
        )
        session.add_all([service, rule])
        session.flush()
        session.add(policy)
    configure_automatic_executor(server, settings, app.state.session_factory, tmp_path)
    try:
        with TestClient(app):
            assert wait_until(
                lambda: _live_complete(app.state.session_factory)
            ), _live_state(app.state.session_factory)
            with app.state.session_factory() as session:
                action = session.scalar(select(ActionRequest))
                incident = session.scalar(select(Incident))
                terminal_audits = session.scalar(
                    select(func.count(AuditLog.id)).where(
                        AuditLog.action_type == "RECOVERY_VERIFICATION_SUCCEEDED"
                    )
                )
                queued_notifications = session.scalar(
                    select(func.count(Notification.id)).where(
                        Notification.notification_type == "RECOVERY_AUTOMATIC_QUEUED"
                    )
                )
            assert action.request_source == "AUTOMATIC_POLICY"
            assert action.request_admin_id is None
            assert action.execution_mode == "AUTOMATIC"
            assert action.evaluation_observation_id is not None
            assert action.execution_result == "SUCCESS"
            assert action.verification_state == "SUCCEEDED"
            assert incident.status == "RESOLVED"
            assert AutomaticFixtureHandler.restart_calls == 1
            assert terminal_audits == 1
            assert queued_notifications == 1
            _write_live_evidence(app.state.session_factory, AutomaticFixtureHandler.restart_calls)
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
        app.state.engine.dispose()


def test_real_recovery_failures_apply_cooldown_then_open_breaker(tmp_path):
    AutomaticFixtureHandler.healthy = False
    AutomaticFixtureHandler.restart_calls = 0
    AutomaticFixtureHandler.recover_on_restart = False
    AutomaticFixtureHandler.token = secrets.token_urlsafe(32)
    server = ThreadingHTTPServer(("127.0.0.1", 0), AutomaticFixtureHandler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    port = server.server_port
    settings = Settings(
        _env_file=None,
        environment="test",
        database_url=f"sqlite:///{tmp_path / 'automatic-failure.db'}",
        metrics_enabled=False,
        collection_mode="MOCK",
        health_allowed_targets=[f"127.0.0.1:{port}"],
        recovery_executor_mode=RecoveryExecutorMode.LOOPBACK_FIXTURE,
        recovery_automatic_enabled=True,
        recovery_policy_interval_seconds=1,
        recovery_fixture_port=port,
        recovery_fixture_timeout_seconds=1,
        recovery_worker_lease_seconds=3,
        recovery_fixture_token=AutomaticFixtureHandler.token,
    )
    app = create_app(settings, initialize_schema=True)
    Base.metadata.create_all(app.state.engine)
    with app.state.session_factory.begin() as session:
        session.add(Admin(username="live-failure-admin", password_hash=hash_password("one time")))
        service = Service(
            id="phase6-fixture",
            name="Phase 6 isolated failing fixture",
            service_type="APPLICATION",
            adapter_type="HTTP",
            target_url=f"http://127.0.0.1:{port}/health",
            enabled=True,
            check_interval_seconds=1,
            timeout_seconds=1,
            failure_threshold=1,
            recovery_threshold=2,
        )
        rule = AlertRule(
            id="live-failure-rule",
            name="Live failing fixture health",
            rule_type="SERVICE_HEALTH",
            target_type="SERVICE",
            target_id=service.id,
            enabled=True,
            consecutive_failures=1,
            recovery_successes=2,
            channel_ids=[],
        )
        session.add_all([service, rule])
        session.flush()
        session.add(
            RecoveryPolicy(
                id="live-failure-policy",
                service_id=service.id,
                enabled=True,
                allowed_actions=["RESTART"],
                allowed_incident_types=["SERVICE_HEALTH"],
                minimum_consecutive_failures=2,
                minimum_incident_seconds=0,
                maximum_attempts=2,
                cooldown_seconds=60,
                execution_timeout_seconds=2,
                verification_timeout_seconds=2,
                hourly_limit=2,
                daily_limit=3,
                approval_required=False,
                automatic_dependencies_verified=True,
            )
        )
    configure_automatic_executor(server, settings, app.state.session_factory, tmp_path)
    try:
        with TestClient(app):
            assert wait_until(lambda: _live_action_status(app.state.session_factory) == "FAILED")
            with app.state.session_factory.begin() as session:
                first_attempt = session.scalar(
                    select(ActionAttempt).order_by(ActionAttempt.started_at).limit(1)
                )
                first_attempt.started_at = datetime.now(UTC) - timedelta(seconds=61)
            assert wait_until(
                lambda: _live_action_count(app.state.session_factory) == 2
                and _live_circuit_open(app.state.session_factory)
            ), _live_automation_snapshot(app.state.session_factory)
            sleep(1.5)
            with app.state.session_factory() as session:
                actions = list(session.scalars(select(ActionRequest)))
                policy = session.scalar(select(RecoveryPolicy))
                circuit_audits = session.scalar(
                    select(func.count(AuditLog.id)).where(
                        AuditLog.action_type == "RECOVERY_CIRCUIT_OPENED"
                    )
                )
                admin_notifications = session.scalar(
                    select(func.count(Notification.id)).where(
                        Notification.notification_type == "RECOVERY_ADMIN_REQUIRED"
                    )
                )
            assert len(actions) == 2
            assert all(action.status == "FAILED" for action in actions)
            assert AutomaticFixtureHandler.restart_calls == 2
            assert policy.circuit_open is True
            assert policy.circuit_failure_count == 2
            assert policy.circuit_open_reason == "incident_attempt_limit_reached"
            assert circuit_audits == 1
            assert admin_notifications == 1
            evidence = {
                "scenario": "isolated_real_recovery_failure_cooldown_and_circuit",
                "action_count": len(actions),
                "action_statuses": [action.status for action in actions],
                "verification_states": [action.verification_state for action in actions],
                "executor_calls": AutomaticFixtureHandler.restart_calls,
                "circuit_open": policy.circuit_open,
                "circuit_open_reason": policy.circuit_open_reason,
                "circuit_failure_count": policy.circuit_failure_count,
                "circuit_audit_count": circuit_audits,
                "admin_notification_count": admin_notifications,
                "no_third_executor_call_after_open": True,
            }
            path = Path("artifacts/verification/phase6/automation")
            path.mkdir(parents=True, exist_ok=True)
            (path / "phase6d-repeated-failure-circuit.json").write_text(
                json.dumps(evidence, indent=2) + "\n", encoding="utf-8"
            )
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
        app.state.engine.dispose()


def test_real_unknown_executor_outcome_blocks_retry_across_restart(tmp_path):
    AutomaticFixtureHandler.healthy = False
    AutomaticFixtureHandler.restart_calls = 0
    AutomaticFixtureHandler.recover_on_restart = True
    AutomaticFixtureHandler.delay_response_seconds = 0.5
    AutomaticFixtureHandler.token = secrets.token_urlsafe(32)
    server = ThreadingHTTPServer(("127.0.0.1", 0), AutomaticFixtureHandler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    port = server.server_port
    settings = Settings(
        _env_file=None,
        environment="test",
        database_url=f"sqlite:///{tmp_path / 'automatic-unknown.db'}",
        metrics_enabled=False,
        collection_mode="MOCK",
        health_allowed_targets=[f"127.0.0.1:{port}"],
        recovery_executor_mode=RecoveryExecutorMode.LOOPBACK_FIXTURE,
        recovery_automatic_enabled=True,
        recovery_policy_interval_seconds=1,
        recovery_fixture_port=port,
        recovery_fixture_timeout_seconds=0.1,
        recovery_worker_lease_seconds=3,
        recovery_fixture_token=AutomaticFixtureHandler.token,
    )
    app = create_app(settings, initialize_schema=True)
    Base.metadata.create_all(app.state.engine)
    with app.state.session_factory.begin() as session:
        session.add(Admin(username="live-unknown-admin", password_hash=hash_password("one time")))
        service = Service(
            id="phase6-fixture",
            name="Phase 6 isolated unknown outcome fixture",
            service_type="APPLICATION",
            adapter_type="HTTP",
            target_url=f"http://127.0.0.1:{port}/health",
            enabled=True,
            check_interval_seconds=1,
            timeout_seconds=1,
            failure_threshold=1,
            recovery_threshold=2,
        )
        rule = AlertRule(
            id="live-unknown-rule",
            name="Live unknown fixture health",
            rule_type="SERVICE_HEALTH",
            target_type="SERVICE",
            target_id=service.id,
            enabled=True,
            consecutive_failures=1,
            recovery_successes=2,
            channel_ids=[],
        )
        session.add_all([service, rule])
        session.flush()
        session.add(
            RecoveryPolicy(
                id="live-unknown-policy",
                service_id=service.id,
                enabled=True,
                allowed_actions=["RESTART"],
                allowed_incident_types=["SERVICE_HEALTH"],
                minimum_consecutive_failures=2,
                minimum_incident_seconds=0,
                maximum_attempts=2,
                cooldown_seconds=60,
                execution_timeout_seconds=1,
                verification_timeout_seconds=2,
                hourly_limit=2,
                daily_limit=3,
                approval_required=False,
                automatic_dependencies_verified=True,
            )
        )
    configure_automatic_executor(server, settings, app.state.session_factory, tmp_path)
    restarted_app = None
    try:
        with TestClient(app):
            assert wait_until(
                lambda: _live_action_status(app.state.session_factory) == "UNKNOWN_OUTCOME"
                and _live_circuit_open(app.state.session_factory)
            ), _live_automation_snapshot(app.state.session_factory)
        app.state.engine.dispose()
        restarted_app = create_app(settings, initialize_schema=True)
        Base.metadata.create_all(restarted_app.state.engine)
        with TestClient(restarted_app):
            sleep(1.5)
            with restarted_app.state.session_factory() as session:
                action = session.scalar(select(ActionRequest))
                policy = session.scalar(select(RecoveryPolicy))
                assert action.status == "UNKNOWN_OUTCOME"
                assert policy.circuit_open is True
                assert session.scalar(select(func.count(ActionRequest.id))) == 1
                attempts = session.scalar(select(func.count(ActionAttempt.id)))
            assert attempts == 1
            assert AutomaticFixtureHandler.restart_calls == 1
            evidence = {
                "scenario": "isolated_real_unknown_outcome_restart_persistence",
                "action_status": action.status,
                "circuit_open": policy.circuit_open,
                "circuit_open_reason": policy.circuit_open_reason,
                "action_count_after_restart": 1,
                "attempt_count_after_restart": attempts,
                "executor_calls_after_restart": AutomaticFixtureHandler.restart_calls,
            }
            path = Path("artifacts/verification/phase6/automation")
            path.mkdir(parents=True, exist_ok=True)
            (path / "phase6d-unknown-outcome-restart.json").write_text(
                json.dumps(evidence, indent=2) + "\n", encoding="utf-8"
            )
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
        if restarted_app is not None:
            restarted_app.state.engine.dispose()
        app.state.engine.dispose()
        AutomaticFixtureHandler.delay_response_seconds = 0


def _live_action_status(factory):
    with factory() as session:
        action = session.scalar(select(ActionRequest))
        return action.status if action else None


def _live_complete(factory):
    with factory() as session:
        action = session.scalar(select(ActionRequest))
        incident = session.scalar(select(Incident))
        return (
            action is not None
            and action.status == "SUCCEEDED"
            and incident is not None
            and incident.status == "RESOLVED"
        )


def _live_state(factory):
    with factory() as session:
        action = session.scalar(select(ActionRequest))
        evaluation = session.scalar(select(RecoveryPolicyEvaluation))
        incident = session.scalar(select(Incident))
        return {
            "action_status": action.status if action else None,
            "action_result": action.result_code if action else None,
            "verification": action.verification_state if action else None,
            "evaluation_result": evaluation.last_result if evaluation else None,
            "evaluation_reason": evaluation.last_reason if evaluation else None,
            "failure_count": evaluation.consecutive_failures if evaluation else None,
            "incident_status": incident.status if incident else None,
            "executor_calls": AutomaticFixtureHandler.restart_calls,
        }


def _live_action_count(factory):
    with factory() as session:
        return session.scalar(select(func.count(ActionRequest.id)))


def _live_circuit_open(factory):
    with factory() as session:
        policy = session.scalar(select(RecoveryPolicy))
        return bool(policy and policy.circuit_open)


def _live_automation_snapshot(factory):
    with factory() as session:
        actions = list(session.scalars(select(ActionRequest)))
        policy = session.scalar(select(RecoveryPolicy))
        state = session.scalar(select(RecoveryPolicyEvaluation))
        return {
            "actions": [(action.status, action.verification_state) for action in actions],
            "circuit_open": policy.circuit_open if policy else None,
            "circuit_reason": policy.circuit_open_reason if policy else None,
            "evaluation": (state.last_result, state.last_reason) if state else None,
            "executor_calls": AutomaticFixtureHandler.restart_calls,
        }


def _write_live_evidence(factory, executor_calls):
    with factory() as session:
        action = session.scalar(select(ActionRequest))
        incident = session.scalar(select(Incident))
        evidence = {
            "scenario": "isolated_real_automatic_recovery_success",
            "action_id": action.id,
            "incident_id": incident.id,
            "request_source": action.request_source,
            "execution_mode": action.execution_mode,
            "action_status": action.status,
            "execution_result": action.execution_result,
            "verification_state": action.verification_state,
            "evaluation_observation_id": action.evaluation_observation_id,
            "incident_status": incident.status,
            "executor_calls": executor_calls,
            "duplicate_actions": session.scalar(
                select(func.count(ActionRequest.id)).where(
                    ActionRequest.request_source == "AUTOMATIC_POLICY"
                )
            )
            - 1,
        }
    path = Path("artifacts/verification/phase6/automation")
    path.mkdir(parents=True, exist_ok=True)
    (path / "phase6d-automatic-success.json").write_text(
        json.dumps(evidence, indent=2) + "\n", encoding="utf-8"
    )
