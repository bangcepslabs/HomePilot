import json
import secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Event, Lock, Thread
from time import sleep

import pytest
from homepilot.api.recovery_routes import _fingerprint
from homepilot.core.auth import hash_password
from homepilot.core.config import RecoveryExecutorMode, Settings
from homepilot.db.database import make_engine, make_session_factory
from homepilot.db.models import (
    ActionApproval,
    ActionRequest,
    Admin,
    AlertRule,
    Base,
    Incident,
    MaintenanceWindow,
    RecoveryPolicy,
    Service,
    ServiceObservation,
)
from homepilot.services.recovery import claim_action_approval, service_target_snapshot
from homepilot.services.recovery_worker import (
    expire_worker_leases,
    process_next_action,
    renew_lease,
)
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError


def running_fixture(handler_type):
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler_type)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


def setup_action(tmp_path, port, *, timeout=2, service_id="phase6-fixture"):
    database_url = f"sqlite:///{tmp_path / 'worker.db'}"
    settings = Settings(
        _env_file=None,
        environment="test",
        database_url=database_url,
        metrics_enabled=False,
        recovery_executor_mode=RecoveryExecutorMode.LOOPBACK_FIXTURE,
        recovery_fixture_port=port,
        recovery_fixture_timeout_seconds=timeout,
        recovery_fixture_token=FixtureHandler.expected_token,
    )
    engine = make_engine(settings)
    Base.metadata.create_all(engine)
    factory = make_session_factory(engine)
    now = datetime.now(UTC)
    with factory.begin() as session:
        admin = Admin(username="worker-admin", password_hash=hash_password("worker-test-password"))
        session.add(admin)
        session.flush()
        service = Service(
            id=service_id,
            name="Phase 6 isolated fixture",
            service_type="APPLICATION",
            adapter_type="HTTP",
            target_url="http://127.0.0.1/health",
            timeout_seconds=timeout,
            enabled=True,
        )
        rule = AlertRule(
            id="worker-rule",
            name="Fixture health",
            rule_type="SERVICE_HEALTH",
            target_type="SERVICE",
            target_id=service_id,
            channel_ids=[],
        )
        session.add_all([service, rule])
        session.flush()
        session.add_all(
            [
                ServiceObservation(
                    service_id=service_id,
                    observed_at=now,
                    execution_state="RUNNING",
                    health_state="UNHEALTHY",
                    task_state="UNKNOWN",
                    source="FIXTURE",
                    quality="OBSERVED",
                    consecutive_failures=5,
                ),
                Incident(
                    id="worker-incident",
                    rule_id=rule.id,
                    rule_name=rule.name,
                    target_type="SERVICE",
                    target_id=service_id,
                    target_key=service_id,
                    status="OPEN",
                    severity="CRITICAL",
                    first_seen_at=now - timedelta(minutes=3),
                    last_observed_at=now,
                    cause="isolated fixture outage",
                ),
            ]
        )
        policy = RecoveryPolicy(
            id="worker-policy",
            service_id=service_id,
            enabled=True,
            allowed_actions=["RESTART"],
            allowed_incident_types=["SERVICE_HEALTH"],
            minimum_consecutive_failures=3,
            minimum_incident_seconds=30,
            maximum_attempts=2,
            cooldown_seconds=900,
            execution_timeout_seconds=timeout,
            verification_timeout_seconds=120,
            hourly_limit=2,
            daily_limit=3,
            approval_required=True,
            version=1,
        )
        session.add(policy)
        session.flush()
        action = ActionRequest(
            id="worker-action",
            service_id=service_id,
            target_snapshot=service_target_snapshot(service),
            action_type="RESTART",
            execution_mode="MANUAL_APPROVAL",
            status="QUEUED",
            policy_id=policy.id,
            policy_version=policy.version,
            incident_id="worker-incident",
            request_admin_id=admin.id,
            approver_admin_id=admin.id,
            approved_at=now,
            approval_expires_at=now + timedelta(minutes=5),
            idempotency_key="phase6b-worker-action-001",
        )
        session.add(action)
        session.flush()
        session.add(
            ActionApproval(
                action_request_id=action.id,
                admin_id=admin.id,
                approved_at=now,
                expires_at=now + timedelta(minutes=5),
                action_fingerprint=_fingerprint(action),
            )
        )
    return engine, factory, settings


class FixtureHandler(BaseHTTPRequestHandler):
    calls = 0
    delay_seconds = 0.0
    response_status = 200
    result_value = "executed"
    expected_token = ""
    guard = Lock()

    def do_POST(self):
        with self.guard:
            type(self).calls += 1
        if self.headers.get("X-HomePilot-Fixture-Token") != type(self).expected_token:
            self.send_response(403)
            self.end_headers()
            return
        sleep(type(self).delay_seconds)
        observer = getattr(self.server, "owner_observer", None)
        if observer is not None:
            observer()
        body = json.dumps({"result": type(self).result_value}).encode()
        try:
            self.send_response(type(self).response_status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def log_message(self, _format, *_args):
        pass


def reset_fixture_handler(*, delay=0.0, status=200, result="executed"):
    FixtureHandler.calls = 0
    FixtureHandler.delay_seconds = delay
    FixtureHandler.response_status = status
    FixtureHandler.result_value = result
    FixtureHandler.expected_token = secrets.token_urlsafe(32)


def current_worker_id(factory, action_id):
    with factory() as session:
        row = session.get(ActionRequest, action_id)
        return row.worker_id if row else None


def test_loopback_fixture_executes_once_and_enters_verifying(tmp_path):
    reset_fixture_handler()
    server, thread = running_fixture(FixtureHandler)
    engine, factory, settings = setup_action(tmp_path, server.server_port)
    observed_workers = []
    server.owner_observer = lambda: observed_workers.append(
        current_worker_id(factory, "worker-action")
    )
    try:
        assert process_next_action(factory, settings) is True
        assert FixtureHandler.calls == 1
        assert process_next_action(factory, settings) is False
        with factory() as session:
            action = session.get(ActionRequest, "worker-action")
            approval = session.scalar(select(ActionApproval))
            assert action.status == "VERIFYING"
            assert approval.consumed_at is not None
            assert observed_workers and observed_workers[0]
            assert action.worker_id is None
            assert action.lease_expires_at is None
    finally:
        server.shutdown()
        thread.join(timeout=2)
        engine.dispose()


def test_two_sqlite_workers_cannot_execute_one_action_twice(tmp_path):
    reset_fixture_handler(delay=0.1)
    server, thread = running_fixture(FixtureHandler)
    engine, factory, settings = setup_action(tmp_path, server.server_port)
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: process_next_action(factory, settings), range(2)))
        assert sum(results) == 1
        assert FixtureHandler.calls == 1
        with factory() as session:
            assert session.get(ActionRequest, "worker-action").status == "VERIFYING"
    finally:
        server.shutdown()
        thread.join(timeout=2)
        engine.dispose()


def test_one_service_cannot_have_two_active_recovery_actions(tmp_path):
    reset_fixture_handler()
    server, thread = running_fixture(FixtureHandler)
    engine, factory, _settings = setup_action(tmp_path, server.server_port)
    try:
        with factory() as session:
            original = session.get(ActionRequest, "worker-action")
            duplicate = ActionRequest(
                id="worker-action-duplicate",
                service_id=original.service_id,
                target_snapshot=original.target_snapshot,
                action_type=original.action_type,
                execution_mode=original.execution_mode,
                status="QUEUED",
                policy_id=original.policy_id,
                policy_version=original.policy_version,
                incident_id=original.incident_id,
                request_admin_id=original.request_admin_id,
                idempotency_key="phase6b-worker-action-duplicate",
            )
        with pytest.raises(IntegrityError):
            with factory.begin() as session:
                session.add(duplicate)
        with factory() as session:
            assert session.get(ActionRequest, "worker-action-duplicate") is None
    finally:
        server.shutdown()
        thread.join(timeout=2)
        engine.dispose()


def test_loopback_timeout_becomes_unknown_and_is_never_retried(tmp_path):
    reset_fixture_handler(delay=0.2)
    server, thread = running_fixture(FixtureHandler)
    engine, factory, settings = setup_action(tmp_path, server.server_port, timeout=0.05)
    try:
        assert process_next_action(factory, settings) is True
        assert process_next_action(factory, settings) is False
        assert FixtureHandler.calls == 1
        with factory() as session:
            action = session.get(ActionRequest, "worker-action")
            assert action.status == "UNKNOWN_OUTCOME"
    finally:
        server.shutdown()
        thread.join(timeout=2)
        engine.dispose()


@pytest.mark.parametrize(
    ("response_status", "expected_status"),
    [(403, "DENIED"), (500, "FAILED")],
)
def test_fixture_permission_and_execution_failures_are_persisted(
    tmp_path, response_status, expected_status
):
    reset_fixture_handler(status=response_status)
    server, thread = running_fixture(FixtureHandler)
    engine, factory, settings = setup_action(tmp_path, server.server_port)
    try:
        assert process_next_action(factory, settings) is True
        with factory() as session:
            assert session.get(ActionRequest, "worker-action").status == expected_status
        assert FixtureHandler.calls == 1
    finally:
        server.shutdown()
        thread.join(timeout=2)
        engine.dispose()


def test_fixture_explicit_execution_failure_is_failed(tmp_path):
    reset_fixture_handler(result="failed")
    server, thread = running_fixture(FixtureHandler)
    engine, factory, settings = setup_action(tmp_path, server.server_port)
    try:
        assert process_next_action(factory, settings) is True
        with factory() as session:
            action = session.get(ActionRequest, "worker-action")
            assert action.status == "FAILED"
            assert action.result_code == "fixture_execution_failed"
    finally:
        server.shutdown()
        thread.join(timeout=2)
        engine.dispose()


def test_fixture_connection_failure_is_unknown_and_not_retried(tmp_path):
    reset_fixture_handler()
    server, thread = running_fixture(FixtureHandler)
    engine, factory, settings = setup_action(tmp_path, server.server_port)
    server.shutdown()
    server.server_close()
    thread.join(timeout=2)
    try:
        assert process_next_action(factory, settings) is True
        assert process_next_action(factory, settings) is False
        with factory() as session:
            assert session.get(ActionRequest, "worker-action").status == "UNKNOWN_OUTCOME"
        assert FixtureHandler.calls == 0
    finally:
        engine.dispose()


@pytest.mark.parametrize("changed_field", ["target_url", "policy_version", "legacy_snapshot"])
def test_approval_context_change_blocks_before_fixture_call(tmp_path, changed_field):
    reset_fixture_handler()
    server, thread = running_fixture(FixtureHandler)
    engine, factory, settings = setup_action(tmp_path, server.server_port)
    try:
        with factory.begin() as session:
            if changed_field == "target_url":
                session.get(Service, "phase6-fixture").target_url = "http://127.0.0.1/changed"
            elif changed_field == "policy_version":
                session.get(RecoveryPolicy, "worker-policy").version = 2
            else:
                action = session.get(ActionRequest, "worker-action")
                action.target_snapshot = action.service_id
                session.scalar(select(ActionApproval)).action_fingerprint = _fingerprint(action)
        assert process_next_action(factory, settings) is True
        assert FixtureHandler.calls == 0
        with factory() as session:
            assert session.get(ActionRequest, "worker-action").status == "BLOCKED"
            if changed_field == "legacy_snapshot":
                assert session.get(ActionRequest, "worker-action").result_code == (
                    "EXECUTION_TARGET_CHANGED"
                )
    finally:
        server.shutdown()
        thread.join(timeout=2)
        engine.dispose()


@pytest.mark.parametrize("block_reason", ["expired_approval", "maintenance"])
def test_expired_or_maintenance_action_never_reaches_fixture(tmp_path, block_reason):
    reset_fixture_handler()
    server, thread = running_fixture(FixtureHandler)
    engine, factory, settings = setup_action(tmp_path, server.server_port)
    try:
        with factory.begin() as session:
            if block_reason == "expired_approval":
                session.scalar(select(ActionApproval)).expires_at = datetime.now(UTC) - timedelta(
                    seconds=1
                )
            else:
                admin_id = session.scalar(select(Admin.id))
                now = datetime.now(UTC)
                session.add(
                    MaintenanceWindow(
                        service_id="phase6-fixture",
                        starts_at=now - timedelta(seconds=1),
                        ends_at=now + timedelta(minutes=1),
                        reason="isolated worker test",
                        created_by_admin_id=admin_id,
                    )
                )
        assert process_next_action(factory, settings) is True
        assert FixtureHandler.calls == 0
        with factory() as session:
            expected = "EXPIRED" if block_reason == "expired_approval" else "BLOCKED"
            assert session.get(ActionRequest, "worker-action").status == expected
    finally:
        server.shutdown()
        thread.join(timeout=2)
        engine.dispose()


def test_expired_lease_becomes_unknown_and_cannot_be_claimed_again(tmp_path):
    reset_fixture_handler()
    server, thread = running_fixture(FixtureHandler)
    engine, factory, settings = setup_action(tmp_path, server.server_port)
    try:
        with factory.begin() as session:
            action = session.get(ActionRequest, "worker-action")
            action.status = "RUNNING"
            action.worker_id = "worker-owner"
            action.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)
        assert expire_worker_leases(factory) == 1
        assert renew_lease(factory, "worker-action", "worker-owner", 5) is False
        assert process_next_action(factory, settings) is False
        assert FixtureHandler.calls == 0
        with factory() as session:
            assert session.get(ActionRequest, "worker-action").status == "UNKNOWN_OUTCOME"
    finally:
        server.shutdown()
        thread.join(timeout=2)
        engine.dispose()


def test_fixture_timeout_uses_policy_bound_and_records_uncertain_result(tmp_path):
    reset_fixture_handler(delay=0.2)
    server, thread = running_fixture(FixtureHandler)
    engine, factory, settings = setup_action(tmp_path, server.server_port, timeout=0.05)
    try:
        assert process_next_action(factory, settings) is True
        with factory() as session:
            action = session.get(ActionRequest, "worker-action")
            assert action.status == "UNKNOWN_OUTCOME"
            assert action.result_code == "fixture_transport_outcome_unknown"
    finally:
        server.shutdown()
        thread.join(timeout=2)
        engine.dispose()


def test_fixture_target_outside_allowlist_is_never_called(tmp_path):
    reset_fixture_handler()
    server, thread = running_fixture(FixtureHandler)
    engine, factory, settings = setup_action(
        tmp_path, server.server_port, service_id="other-service"
    )
    try:
        assert process_next_action(factory, settings) is True
        assert FixtureHandler.calls == 0
        with factory() as session:
            assert session.get(ActionRequest, "worker-action").status == "BLOCKED"
            assert (
                session.get(ActionRequest, "worker-action").result_code
                == "FIXTURE_TARGET_NOT_ALLOWLISTED"
            )
    finally:
        server.shutdown()
        thread.join(timeout=2)
        engine.dispose()


def test_worker_renews_lease_during_slow_fixture_execution(tmp_path):
    reset_fixture_handler(delay=3.5)
    server, thread = running_fixture(FixtureHandler)
    engine, factory, settings = setup_action(tmp_path, server.server_port, timeout=5)
    settings.recovery_worker_lease_seconds = 3
    observed_expirations = []
    server.owner_observer = lambda: observed_expirations.append(
        _lease_expiration(factory, "worker-action")
    )
    started = datetime.now(UTC)
    try:
        assert process_next_action(factory, settings) is True
        assert observed_expirations
        assert (observed_expirations[0] - started).total_seconds() > 5
        with factory() as session:
            assert session.get(ActionRequest, "worker-action").status == "VERIFYING"
    finally:
        server.shutdown()
        thread.join(timeout=2)
        engine.dispose()


def _lease_expiration(factory, action_id):
    with factory() as session:
        row = session.get(ActionRequest, action_id)
        return row.lease_expires_at


def test_lost_lease_fences_late_executor_result(tmp_path):
    entered = Event()
    release = Event()

    class PausedFixtureHandler(FixtureHandler):
        def do_POST(self):
            with self.guard:
                type(self).calls += 1
            entered.set()
            release.wait(timeout=3)
            body = b'{"result":"executed"}'
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

    reset_fixture_handler()
    server, thread = running_fixture(PausedFixtureHandler)
    engine, factory, settings = setup_action(tmp_path, server.server_port, timeout=5)
    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(process_next_action, factory, settings, "lease-owner")
            assert entered.wait(timeout=2)
            with factory.begin() as session:
                action = session.get(ActionRequest, "worker-action")
                action.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)
            assert expire_worker_leases(factory) == 1
            release.set()
            assert future.result(timeout=3) is True
        with factory() as session:
            assert session.get(ActionRequest, "worker-action").status == "UNKNOWN_OUTCOME"
        assert PausedFixtureHandler.calls == 1
    finally:
        release.set()
        server.shutdown()
        thread.join(timeout=2)
        engine.dispose()


def test_loopback_fixture_mode_is_rejected_outside_test_environment():
    with pytest.raises(ValueError, match="disabled outside tests"):
        Settings(
            _env_file=None,
            environment="development",
            recovery_executor_mode=RecoveryExecutorMode.LOOPBACK_FIXTURE,
        )


def test_two_managers_cannot_approve_the_same_request(tmp_path):
    reset_fixture_handler()
    server, thread = running_fixture(FixtureHandler)
    engine, factory, settings = setup_action(tmp_path, server.server_port)
    try:
        with factory.begin() as session:
            row = session.get(ActionRequest, "worker-action")
            row.status = "AWAITING_APPROVAL"
            admin_id = row.request_admin_id

        def approve_once(_index):
            now = datetime.now(UTC)
            with factory.begin() as session:
                return claim_action_approval(
                    session,
                    "worker-action",
                    admin_id,
                    now,
                    now + timedelta(minutes=5),
                )

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(approve_once, range(2)))
        assert sum(results) == 1
        with factory() as session:
            assert session.get(ActionRequest, "worker-action").status == "APPROVED"
    finally:
        server.shutdown()
        thread.join(timeout=2)
        engine.dispose()


def test_lease_renewal_requires_current_worker_ownership(tmp_path):
    reset_fixture_handler()
    server, thread = running_fixture(FixtureHandler)
    engine, factory, settings = setup_action(tmp_path, server.server_port)
    try:
        assert process_next_action(factory, settings) is True
        with factory.begin() as session:
            action = session.get(ActionRequest, "worker-action")
            action.status = "RUNNING"
            action.worker_id = "owner-a"
            action.lease_expires_at = datetime.now(UTC) + timedelta(seconds=5)
        assert renew_lease(factory, "worker-action", "owner-a", 5) is True
        assert renew_lease(factory, "worker-action", "owner-b", 5) is False
    finally:
        server.shutdown()
        thread.join(timeout=2)
        engine.dispose()
