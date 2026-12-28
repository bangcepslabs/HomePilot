"""SQLite-backed recovery queue and test-only execution adapters."""

import asyncio
import http.client
import json
import logging
from datetime import timedelta
from hashlib import sha256
from threading import Event, Thread
from uuid import uuid4

from sqlalchemy import select, update

from homepilot.core.config import RecoveryExecutorMode, RuntimeEnvironment, Settings
from homepilot.db.models import (
    ActionApproval,
    ActionAttempt,
    ActionRequest,
    Notification,
    RecoveryPolicy,
    Service,
    utc_now,
)
from homepilot.services.recovery import (
    assess_service_action,
    target_snapshot_matches,
    write_audit,
)

logger = logging.getLogger("homepilot.recovery")
FIXTURE_SERVICE_ID = "phase6-fixture"
FIXTURE_ACTION_PATH = "/__homepilot_fixture__/v1/recovery"


class LoopbackFixtureExecutor:
    """Calls one fixed loopback endpoint for the fixed test fixture service."""

    def __init__(self, settings: Settings):
        self._port = settings.recovery_fixture_port
        self._timeout = settings.recovery_fixture_timeout_seconds
        self._token = settings.recovery_fixture_token.get_secret_value()

    def execute(self, action: str, target_snapshot: str, *, timeout_seconds: float):
        if target_snapshot != FIXTURE_SERVICE_ID or action != "RESTART":
            return "DENIED", "fixture_target_or_action_not_allowed"
        connection = http.client.HTTPConnection(
            "127.0.0.1", self._port, timeout=min(self._timeout, timeout_seconds)
        )
        try:
            connection.request(
                "POST",
                FIXTURE_ACTION_PATH,
                body=json.dumps({"action": action, "fixture_id": FIXTURE_SERVICE_ID}),
                headers={
                    "Content-Type": "application/json",
                    "Connection": "close",
                    "X-HomePilot-Fixture-Token": self._token,
                },
            )
            response = connection.getresponse()
            body = response.read(4096)
            if response.status in {401, 403}:
                return "DENIED", "fixture_permission_denied"
            if response.status >= 500:
                return "FAILED", f"fixture_http_{response.status}"
            if response.status < 200 or response.status >= 300:
                return "DENIED", f"fixture_http_{response.status}"
            try:
                result = json.loads(body)
            except (ValueError, UnicodeDecodeError):
                return "UNKNOWN_OUTCOME", "fixture_response_unreadable"
            if result == {"result": "executed"}:
                return "VERIFYING", "fixture_execution_accepted"
            if result == {"result": "failed"}:
                return "FAILED", "fixture_execution_failed"
            if result == {"result": "denied"}:
                return "DENIED", "fixture_permission_denied"
            return "UNKNOWN_OUTCOME", "fixture_response_unrecognized"
        except (TimeoutError, http.client.HTTPException, OSError):
            # The request may have reached the fixture before the connection failed.
            return "UNKNOWN_OUTCOME", "fixture_transport_outcome_unknown"
        finally:
            connection.close()


def renew_lease(session_factory, action_id: str, worker_id: str, lease_seconds: int) -> bool:
    now = utc_now()
    with session_factory.begin() as session:
        result = session.execute(
            update(ActionRequest)
            .where(
                ActionRequest.id == action_id,
                ActionRequest.status == "RUNNING",
                ActionRequest.worker_id == worker_id,
                ActionRequest.lease_expires_at > now,
            )
            .values(lease_expires_at=now + timedelta(seconds=lease_seconds))
        )
        return result.rowcount == 1


def expire_worker_leases(session_factory) -> int:
    now = utc_now()
    expired = 0
    with session_factory.begin() as session:
        rows = list(
            session.scalars(
                select(ActionRequest).where(
                    ActionRequest.status == "RUNNING",
                    ActionRequest.lease_expires_at <= now,
                )
            )
        )
        for row in rows:
            changed = session.execute(
                update(ActionRequest)
                .where(
                    ActionRequest.id == row.id,
                    ActionRequest.status == "RUNNING",
                    ActionRequest.worker_id == row.worker_id,
                    ActionRequest.lease_expires_at <= now,
                )
                .values(
                    status="UNKNOWN_OUTCOME",
                    worker_id=None,
                    result_code="WORKER_LEASE_EXPIRED",
                    result_summary="Worker 소유권 만료로 실행 결과 확인이 필요합니다.",
                )
            ).rowcount
            if changed:
                expired += 1
                session.execute(
                    update(ActionAttempt)
                    .where(
                        ActionAttempt.action_request_id == row.id,
                        ActionAttempt.status == "RUNNING",
                    )
                    .values(
                        status="UNKNOWN_OUTCOME",
                        completed_at=now,
                        result_code="WORKER_LEASE_EXPIRED",
                    )
                )
                write_audit(
                    session,
                    action_type="RECOVERY_WORKER_LEASE_EXPIRED",
                    outcome="UNKNOWN_OUTCOME",
                    action_request=row,
                    reason_code="worker_lease_expired",
                )
        return expired


def process_next_action(session_factory, settings: Settings, worker_id: str | None = None) -> bool:
    """Atomically claim and process one action in an isolated TEST application."""
    if (
        settings.environment is not RuntimeEnvironment.TEST
        or settings.recovery_executor_mode
        not in {RecoveryExecutorMode.MOCK, RecoveryExecutorMode.LOOPBACK_FIXTURE}
    ):
        return False

    worker_id = worker_id or uuid4().hex
    action_id = None
    lease_seconds = 15
    attempt_number = 0
    with session_factory.begin() as session:
        candidate = session.scalar(
            select(ActionRequest.id)
            .where(ActionRequest.status == "QUEUED")
            .order_by(ActionRequest.requested_at, ActionRequest.id)
            .limit(1)
        )
        if candidate is None:
            return False
        now = utc_now()
        changed = session.execute(
            update(ActionRequest)
            .where(ActionRequest.id == candidate, ActionRequest.status == "QUEUED")
            .values(
                status="RUNNING",
                worker_id=worker_id,
                started_at=now,
                lease_expires_at=now + timedelta(seconds=lease_seconds),
            )
        ).rowcount
        if changed != 1:
            return False

        action_id = candidate
        row = session.get(ActionRequest, action_id)
        approval = session.scalar(
            select(ActionApproval).where(ActionApproval.action_request_id == row.id)
        )
        service = session.get(Service, row.service_id)
        policy = session.get(RecoveryPolicy, row.policy_id) if row.policy_id else None
        failure = _execution_block_reason(
            session, row, approval, service, policy, settings, now
        )
        if failure:
            row.status = "EXPIRED" if failure == "APPROVAL_INVALID" else "BLOCKED"
            row.completed_at = now
            row.worker_id = None
            row.lease_expires_at = None
            row.result_code = failure
            row.result_summary = "승인 또는 실행 조건을 다시 확인할 수 없어 작업을 차단했습니다."
            write_audit(
                session,
                action_type="RECOVERY_WORKER_BLOCKED",
                outcome=row.status,
                action_request=row,
                reason_code=failure.casefold(),
            )
            return True

        approval.consumed_at = now
        lease_seconds = max(
            settings.recovery_worker_lease_seconds,
            min(policy.execution_timeout_seconds, 60),
        )
        row.lease_expires_at = now + timedelta(seconds=lease_seconds)
        attempt_number = (
            session.scalar(
                select(ActionAttempt.attempt_number)
                .where(ActionAttempt.service_id == service.id)
                .order_by(ActionAttempt.attempt_number.desc())
                .limit(1)
            )
            or 0
        ) + 1
        session.add(
            ActionAttempt(
                action_request_id=row.id,
                service_id=service.id,
                attempt_number=attempt_number,
                status="RUNNING",
                started_at=now,
            )
        )
        write_audit(
            session,
            actor_admin_id=row.approver_admin_id,
            action_type="RECOVERY_WORKER_CLAIMED",
            outcome="RUNNING",
            action_request=row,
        )

    stop_heartbeat = Event()
    heartbeat_thread = Thread(
        target=_heartbeat_loop,
        args=(session_factory, action_id, worker_id, lease_seconds, stop_heartbeat),
        daemon=True,
    )
    heartbeat_thread.start()
    try:
        if settings.recovery_executor_mode is RecoveryExecutorMode.MOCK:
            from homepilot.services.recovery import MockExecutor

            executor_status, result_code = MockExecutor().execute(
                row.action_type, row.service_id
            )
        else:
            executor_status, result_code = LoopbackFixtureExecutor(settings).execute(
                row.action_type,
                row.service_id,
                timeout_seconds=min(
                    settings.recovery_fixture_timeout_seconds,
                    max(0.05, policy.execution_timeout_seconds),
                ),
            )
    except Exception as exc:
        executor_status, result_code = "UNKNOWN_OUTCOME", type(exc).__name__
    finally:
        stop_heartbeat.set()
        heartbeat_thread.join(timeout=2)

    now = utc_now()
    with session_factory.begin() as session:
        changed = session.execute(
            update(ActionRequest)
            .where(
                ActionRequest.id == action_id,
                ActionRequest.status == "RUNNING",
                ActionRequest.worker_id == worker_id,
                ActionRequest.lease_expires_at > now,
            )
            .values(
                status=executor_status,
                worker_id=None,
                lease_expires_at=None,
                completed_at=now if executor_status in {"SIMULATED", "FAILED", "DENIED"} else None,
                result_code=result_code,
                result_summary=_result_summary(executor_status),
            )
        ).rowcount
        if changed != 1:
            return True
        row = session.get(ActionRequest, action_id)
        attempt = session.scalar(
            select(ActionAttempt).where(
                ActionAttempt.action_request_id == action_id,
                ActionAttempt.attempt_number == attempt_number,
            )
        )
        if attempt:
            attempt.status = executor_status
            attempt.completed_at = now
            attempt.result_code = result_code
        write_audit(
            session,
            actor_admin_id=row.approver_admin_id,
            action_type="RECOVERY_WORKER_FINISHED",
            outcome=executor_status,
            action_request=row,
            reason_code=result_code,
        )
        session.add(
            Notification(
                incident_id=row.incident_id,
                notification_type="RECOVERY_ADMIN_REQUIRED"
                if executor_status in {"FAILED", "DENIED", "UNKNOWN_OUTCOME"}
                else "RECOVERY_SIMULATED"
                if executor_status == "SIMULATED"
                else "RECOVERY_VERIFYING",
                severity="WARNING"
                if executor_status in {"FAILED", "DENIED", "UNKNOWN_OUTCOME"}
                else "INFO",
                title="복구 작업 확인 필요"
                if executor_status in {"FAILED", "DENIED", "UNKNOWN_OUTCOME"}
                else "복구 Mock 작업 완료"
                if executor_status == "SIMULATED"
                else "fixture 작업 실행 완료",
                message=row.result_summary,
            )
        )
    return True


def _execution_block_reason(session, row, approval, service, policy, settings, now) -> str | None:
    if (
        approval is None
        or approval.consumed_at is not None
        or approval.expires_at <= now
        or approval.admin_id != row.approver_admin_id
    ):
        return "APPROVAL_INVALID"
    if approval.action_fingerprint != _fingerprint(row):
        return "APPROVAL_CONTEXT_CHANGED"
    if service is None or not target_snapshot_matches(service, row.target_snapshot):
        return "EXECUTION_TARGET_CHANGED"
    if policy is None or policy.version != row.policy_version:
        return "EXECUTION_POLICY_CHANGED"
    if settings.recovery_executor_mode is RecoveryExecutorMode.LOOPBACK_FIXTURE:
        if service.id != FIXTURE_SERVICE_ID or row.action_type != "RESTART":
            return "FIXTURE_TARGET_NOT_ALLOWLISTED"
    elif settings.recovery_executor_mode is not RecoveryExecutorMode.MOCK:
        return "EXECUTOR_NOT_CONFIGURED"
    if not service.enabled:
        return "SERVICE_DISABLED"
    decision, health, incident = assess_service_action(
        session,
        service,
        policy,
        row.action_type,
        mode=row.execution_mode,
        executor_available=True,
        now=now,
        ignore_action_id=row.id,
    )
    if row.incident_id and (incident is None or incident.id != row.incident_id):
        return "INCIDENT_CHANGED"
    if not decision.allowed:
        reason = decision.reasons[0] if decision.reasons else health
        return f"EXECUTION_REVALIDATION_FAILED:{reason}"
    return None


def _heartbeat_loop(session_factory, action_id, worker_id, lease_seconds, stop_event):
    delay = max(0.2, lease_seconds / 3)
    while not stop_event.wait(delay):
        if not renew_lease(session_factory, action_id, worker_id, lease_seconds):
            return


def _fingerprint(row: ActionRequest) -> str:
    value = (
        f"{row.service_id}|{row.target_snapshot}|{row.action_type}|"
        f"{row.policy_version}|{row.incident_id}"
    )
    return sha256(value.encode()).hexdigest()


def _result_summary(status: str) -> str:
    return {
        "VERIFYING": "격리 fixture 작업이 응답했습니다. 실제 복구는 아직 확인되지 않았습니다.",
        "SIMULATED": "Mock 실행기는 서비스를 변경하지 않았습니다.",
        "FAILED": "fixture 실행기가 작업 실패를 반환했습니다.",
        "DENIED": "fixture 실행기가 요청을 거부했습니다.",
        "UNKNOWN_OUTCOME": "실행 결과를 확정할 수 없습니다. 자동 재실행하지 않습니다.",
    }.get(status, "복구 작업 처리가 완료됐습니다.")


async def recovery_worker_loop(app) -> None:
    while True:
        try:
            await asyncio.to_thread(expire_worker_leases, app.state.session_factory)
            did_work = await asyncio.to_thread(
                process_next_action, app.state.session_factory, app.state.settings
            )
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.error(
                "recovery worker iteration failed",
                extra={"error_type": type(exc).__name__},
            )
            did_work = False
        if not did_work:
            await asyncio.sleep(0.25)
