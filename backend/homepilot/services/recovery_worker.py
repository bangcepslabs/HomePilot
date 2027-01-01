"""SQLite-backed recovery queue and test-only execution adapters."""

import asyncio
import http.client
import json
import logging
from datetime import timedelta
from hashlib import sha256
from threading import Event, Thread
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from sqlalchemy import and_, func, or_, select, update

from homepilot.core.config import RecoveryExecutorMode, RuntimeEnvironment, Settings
from homepilot.db.models import (
    ActionApproval,
    ActionAttempt,
    ActionRequest,
    Incident,
    Notification,
    NotificationChannel,
    NotificationDelivery,
    RecoveryPolicy,
    Service,
    ServiceObservation,
    utc_now,
)
from homepilot.services.dependencies import dependency_blockers, dependency_fingerprint
from homepilot.services.executor_boundary import ExecutorAction, ExecutorEnvelope, sign
from homepilot.services.executor_transport import EXECUTOR_ACTION_PATH
from homepilot.services.recovery import (
    assess_service_action,
    target_snapshot_matches,
    write_audit,
)
from homepilot.services.worker_heartbeat import touch_worker_heartbeat

logger = logging.getLogger("homepilot.recovery")
FIXTURE_SERVICE_ID = "phase6-fixture"
FIXTURE_ACTION_PATH = "/__homepilot_fixture__/v1/recovery"


class LoopbackFixtureExecutor:
    """Calls one fixed loopback endpoint for the fixed test fixture service."""

    def __init__(self, settings: Settings):
        self._port = settings.recovery_fixture_port
        self._timeout = settings.recovery_fixture_timeout_seconds
        self._token = settings.recovery_fixture_token.get_secret_value()
        self._compose_project = settings.recovery_fixture_compose_project

    def execute(
        self,
        action: str,
        target_snapshot: str,
        *,
        service_id: str,
        request_id: str,
        execution_mode: str,
        approval_id: str | None,
        timeout_seconds: float,
    ):
        if service_id != FIXTURE_SERVICE_ID or action != "RESTART":
            return "DENIED", "fixture_target_or_action_not_allowed"
        try:
            normalized_approval_id = UUID(approval_id) if approval_id else None
        except ValueError:
            return "DENIED", "fixture_approval_reference_invalid"
        envelope = ExecutorEnvelope(
            request_id=uuid5(NAMESPACE_URL, f"homepilot-action:{request_id}"),
            issued_at=utc_now(),
            expires_at=utc_now() + timedelta(seconds=60),
            action=ExecutorAction(action),
            execution_mode="AUTOMATIC" if execution_mode == "AUTOMATIC" else "MANUAL",
            compose_project=self._compose_project,
            service_id=service_id,
            target_fingerprint=target_snapshot,
            approval_id=normalized_approval_id,
        )
        signed = sign(envelope, self._token.encode())
        connection = http.client.HTTPConnection(
            "127.0.0.1", self._port, timeout=min(self._timeout, timeout_seconds)
        )
        try:
            connection.request(
                "POST",
                EXECUTOR_ACTION_PATH,
                body=json.dumps(
                    {"envelope": envelope.model_dump(mode="json"), "signature": signed}
                ),
                headers={
                    "Content-Type": "application/json",
                    "Connection": "close",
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
        failure = _execution_block_reason(session, row, approval, service, policy, settings, now)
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

        if row.execution_mode != "AUTOMATIC":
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
        # The claim transaction commits before any transport call. Read the
        # target and dependency context again after that commit so a registry
        # edit in the hand-off window cannot silently reuse the old approval.
        with session_factory.begin() as session:
            row = session.get(ActionRequest, action_id)
            approval = session.scalar(
                select(ActionApproval).where(ActionApproval.action_request_id == action_id)
            )
            service = session.get(Service, row.service_id) if row is not None else None
            policy = session.get(RecoveryPolicy, row.policy_id) if row and row.policy_id else None
            failure = (
                _execution_block_reason(
                    session,
                    row,
                    approval,
                    service,
                    policy,
                    settings,
                    utc_now(),
                    approval_consumed=True,
                )
                if row is not None
                else "ACTION_CONTEXT_MISSING"
            )
            if failure:
                now = utc_now()
                changed = session.execute(
                    update(ActionRequest)
                    .where(
                        ActionRequest.id == action_id,
                        ActionRequest.status == "RUNNING",
                        ActionRequest.worker_id == worker_id,
                    )
                    .values(
                        status="BLOCKED",
                        worker_id=None,
                        lease_expires_at=None,
                        completed_at=now,
                        execution_result="BLOCKED",
                        result_code=failure,
                    )
                ).rowcount
                if changed:
                    attempt = session.scalar(
                        select(ActionAttempt).where(ActionAttempt.action_request_id == action_id)
                    )
                    if attempt is not None:
                        attempt.status = "BLOCKED"
                        attempt.completed_at = now
                        attempt.result_code = failure
                    write_audit(
                        session,
                        action_type="RECOVERY_WORKER_BLOCKED",
                        outcome="BLOCKED",
                        action_request=session.get(ActionRequest, action_id),
                        reason_code=failure.casefold(),
                    )
                return True
        if settings.recovery_executor_mode is RecoveryExecutorMode.MOCK:
            from homepilot.services.recovery import MockExecutor

            executor_status, result_code = MockExecutor().execute(row.action_type, row.service_id)
        else:
            executor_status, result_code = LoopbackFixtureExecutor(settings).execute(
                row.action_type,
                row.target_snapshot,
                service_id=row.service_id,
                request_id=row.id,
                execution_mode="AUTOMATIC" if row.execution_mode == "AUTOMATIC" else "MANUAL",
                approval_id=approval.id if approval is not None else None,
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
                completed_at=now,
                execution_result=_execution_result(executor_status),
                result_code=result_code,
                result_summary=_result_summary(executor_status),
                verification_state="VERIFYING" if executor_status == "VERIFYING" else None,
                verification_started_at=now if executor_status == "VERIFYING" else None,
                verification_deadline_at=(
                    now + timedelta(seconds=policy.verification_timeout_seconds)
                    if executor_status == "VERIFYING"
                    else None
                ),
                verification_last_observation_id=None,
                verification_last_observed_at=None,
                verification_consecutive_successes=0,
                verification_reason="awaiting_post_action_observation"
                if executor_status == "VERIFYING"
                else None,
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
            attempt.verification_state = "VERIFYING" if executor_status == "VERIFYING" else None
        write_audit(
            session,
            actor_admin_id=row.approver_admin_id,
            action_type="RECOVERY_WORKER_FINISHED",
            outcome=executor_status,
            action_request=row,
            reason_code=result_code,
        )
        if executor_status == "VERIFYING":
            write_audit(
                session,
                actor_admin_id=row.approver_admin_id,
                action_type="RECOVERY_VERIFICATION_STARTED",
                outcome="VERIFYING",
                action_request=row,
                reason_code="awaiting_post_action_observation",
            )
        if executor_status == "VERIFYING":
            _queue_verification_notification(session, row, "VERIFYING", row.result_summary)
        else:
            session.add(
                Notification(
                    incident_id=row.incident_id,
                    notification_type="RECOVERY_ADMIN_REQUIRED"
                    if executor_status in {"FAILED", "DENIED", "UNKNOWN_OUTCOME"}
                    else "RECOVERY_SIMULATED",
                    severity="WARNING"
                    if executor_status in {"FAILED", "DENIED", "UNKNOWN_OUTCOME"}
                    else "INFO",
                    title="복구 작업 확인 필요"
                    if executor_status in {"FAILED", "DENIED", "UNKNOWN_OUTCOME"}
                    else "복구 Mock 작업 완료",
                    message=row.result_summary,
                )
            )
    return True


def evaluate_recovery_verifications(session_factory, *, now=None, limit: int = 100) -> int:
    """Consume fresh stored service observations without probing or executing actions."""
    now = now or utc_now()
    with session_factory() as session:
        action_ids = list(
            session.scalars(
                select(ActionRequest.id)
                .where(ActionRequest.status == "VERIFYING")
                .order_by(ActionRequest.verification_deadline_at, ActionRequest.id)
                .limit(limit)
            )
        )
    processed = 0
    for action_id in action_ids:
        if _evaluate_one_verification(session_factory, action_id, now):
            processed += 1
    return processed


def _evaluate_one_verification(session_factory, action_id: str, now) -> bool:
    with session_factory.begin() as session:
        action = session.get(ActionRequest, action_id)
        if action is None or action.status != "VERIFYING":
            return False
        service = session.get(Service, action.service_id)
        if service is None or not target_snapshot_matches(service, action.target_snapshot):
            return _finish_verification(
                session,
                action,
                old_observation_id=action.verification_last_observation_id,
                old_success_count=action.verification_consecutive_successes,
                now=now,
                status="BLOCKED",
                state="BLOCKED",
                reason="verification_target_changed",
                summary="복구 검증 중 대상 설정이 달라져 결과를 확정하지 않았습니다.",
            )
        if not service.enabled:
            return _finish_verification(
                session,
                action,
                old_observation_id=action.verification_last_observation_id,
                old_success_count=action.verification_consecutive_successes,
                now=now,
                status="BLOCKED",
                state="BLOCKED",
                reason="service_disabled_during_verification",
                summary="검증 도중 서비스가 비활성화되어 결과 확인이 중단됐습니다.",
            )
        if (
            action.completed_at is None
            or action.verification_deadline_at is None
            or action.verification_started_at is None
        ):
            return _finish_verification(
                session,
                action,
                old_observation_id=action.verification_last_observation_id,
                old_success_count=action.verification_consecutive_successes,
                now=now,
                status="UNKNOWN_OUTCOME",
                state="UNKNOWN_OUTCOME",
                reason="verification_schedule_missing",
                summary="복구 검증 시간 정보가 없어 결과를 확정할 수 없습니다.",
            )

        cursor_at = action.verification_last_observed_at
        observation_query = select(ServiceObservation).where(
            ServiceObservation.service_id == action.service_id,
            ServiceObservation.collection_started_at.is_not(None),
            ServiceObservation.collection_started_at > action.completed_at,
            ServiceObservation.collection_started_at <= action.verification_deadline_at,
            ServiceObservation.observed_at > action.completed_at,
            ServiceObservation.observed_at <= action.verification_deadline_at,
        )
        if cursor_at is not None:
            observation_query = observation_query.where(
                or_(
                    ServiceObservation.observed_at > cursor_at,
                    and_(
                        ServiceObservation.observed_at == cursor_at,
                        ServiceObservation.id > action.verification_last_observation_id,
                    ),
                )
            )
        observation = session.scalar(
            observation_query.order_by(ServiceObservation.observed_at, ServiceObservation.id).limit(
                1
            )
        )
        if observation is not None:
            return _evaluate_observation(session, action, service, observation, now)
        if now < action.verification_deadline_at:
            return False
        last_observation = (
            session.get(ServiceObservation, action.verification_last_observation_id)
            if action.verification_last_observation_id is not None
            else None
        )
        fresh_limit = max(60, service.check_interval_seconds * 3)
        confirmed_failure = _observation_confirms_failure(
            action, last_observation, now, fresh_limit
        )
        return _finish_verification(
            session,
            action,
            old_observation_id=action.verification_last_observation_id,
            old_success_count=action.verification_consecutive_successes,
            now=now,
            status="FAILED" if confirmed_failure else "UNKNOWN_OUTCOME",
            state="FAILED" if confirmed_failure else "UNKNOWN_OUTCOME",
            reason="health_not_recovered_by_deadline"
            if confirmed_failure
            else "fresh_verification_evidence_insufficient",
            summary="검증 기한까지 장애 관측이 지속됐습니다."
            if confirmed_failure
            else "검증 기한까지 충분한 최신 관측이 없어 결과를 확정하지 않았습니다.",
        )


def _evaluate_observation(session, action, service, observation, now) -> bool:
    old_id = action.verification_last_observation_id
    old_count = action.verification_consecutive_successes
    age_seconds = (now - observation.observed_at).total_seconds()
    fresh_limit = max(60, service.check_interval_seconds * 3)
    reason = "fresh_observation_not_healthy"
    next_count = 0
    successful = False
    valid = (
        observation.target_snapshot == action.target_snapshot
        and observation.quality == "OBSERVED"
        and observation.source not in {"MOCK", "UNAVAILABLE", "NONE"}
        and observation.health_state not in {"STALE", "UNKNOWN", "NOT_CONFIGURED", "UNAVAILABLE"}
        and age_seconds <= fresh_limit
    )
    if not valid:
        reason = (
            "observation_target_mismatch"
            if observation.target_snapshot != action.target_snapshot
            else "observation_stale_or_unavailable"
        )
    elif action.action_type == "HEALTH_CHECK":
        return _finish_verification(
            session,
            action,
            old_observation_id=old_id,
            old_success_count=old_count,
            now=now,
            status="SUCCEEDED",
            state=observation.health_state,
            reason="health_observation_completed",
            summary=f"새 Health 관측을 완료했습니다. 서비스 상태: {observation.health_state}.",
            observation=observation,
        )
    elif action.action_type == "STOP":
        successful = observation.execution_state == "STOPPED"
        reason = "execution_stopped_confirmed" if successful else "execution_not_stopped"
    elif action.action_type == "START":
        execution_supported = service.adapter_type == "DOCKER"
        successful = (
            not execution_supported or observation.execution_state in {"RUNNING", "STARTED"}
        ) and observation.health_state == "HEALTHY"
        reason = "running_and_healthy_confirmed" if successful else "start_state_not_confirmed"
    elif action.action_type == "RESTART":
        execution_supported = service.adapter_type == "DOCKER"
        execution_ok = observation.execution_state in {"RUNNING", "STARTED"}
        successful = observation.health_state == "HEALTHY" and (
            not execution_supported or execution_ok
        )
        reason = "healthy_after_restart" if successful else "health_not_recovered"
    else:
        reason = "action_verification_not_supported"

    if successful:
        next_count = old_count + 1
    required_count = service.recovery_threshold if action.action_type in {"START", "RESTART"} else 1
    if successful and next_count >= required_count:
        return _finish_verification(
            session,
            action,
            old_observation_id=old_id,
            old_success_count=old_count,
            now=now,
            status="SUCCEEDED",
            state="SUCCEEDED",
            reason=reason
            if action.action_type in {"STOP", "HEALTH_CHECK"}
            else "consecutive_healthy_observations_confirmed",
            summary=(
                f"신규 정상 관측 {next_count}회를 확인했습니다. "
                "실행 결과와 별도로 복구가 확인됐습니다."
            ),
            observation=observation,
            next_count=next_count,
        )
    changed = session.execute(
        update(ActionRequest)
        .where(
            ActionRequest.id == action.id,
            ActionRequest.status == "VERIFYING",
            ActionRequest.verification_last_observation_id == old_id,
            ActionRequest.verification_consecutive_successes == old_count,
        )
        .values(
            verification_last_observation_id=observation.id,
            verification_last_observed_at=observation.observed_at,
            verification_consecutive_successes=next_count,
            verification_reason=reason,
        )
    ).rowcount
    return changed == 1


def _observation_confirms_failure(action, observation, now, fresh_limit: int) -> bool:
    if (
        observation is None
        or observation.target_snapshot != action.target_snapshot
        or observation.quality != "OBSERVED"
        or observation.health_state in {"STALE", "UNKNOWN", "NOT_CONFIGURED", "UNAVAILABLE"}
        or (now - observation.observed_at).total_seconds() > fresh_limit
    ):
        return False
    if action.action_type == "STOP":
        return observation.execution_state not in {"UNKNOWN", "STOPPED"}
    if action.action_type == "START":
        return observation.execution_state not in {"RUNNING", "STARTED"} or (
            observation.health_state in {"UNHEALTHY", "OFFLINE", "DEGRADED"}
        )
    return observation.health_state in {"UNHEALTHY", "OFFLINE", "DEGRADED"}


def _finish_verification(
    session,
    action,
    *,
    old_observation_id,
    old_success_count,
    now,
    status,
    state,
    reason,
    summary,
    observation=None,
    next_count=None,
) -> bool:
    values = {
        "status": status,
        "verification_state": state,
        "verification_completed_at": now,
        "verification_reason": reason,
        "result_summary": summary,
        "verification_last_observation_id": observation.id
        if observation is not None
        else old_observation_id,
        "verification_last_observed_at": observation.observed_at
        if observation is not None
        else action.verification_last_observed_at,
        "verification_consecutive_successes": (
            old_success_count if next_count is None else next_count
        ),
    }
    changed = session.execute(
        update(ActionRequest)
        .where(
            ActionRequest.id == action.id,
            ActionRequest.status == "VERIFYING",
            ActionRequest.verification_last_observation_id == old_observation_id,
            ActionRequest.verification_consecutive_successes == old_success_count,
        )
        .values(**values)
    ).rowcount
    if changed != 1:
        return False
    action = session.get(ActionRequest, action.id)
    attempt = session.scalar(
        select(ActionAttempt).where(ActionAttempt.action_request_id == action.id)
    )
    if attempt is not None:
        attempt.verification_state = state
    write_audit(
        session,
        action_type=f"RECOVERY_VERIFICATION_{status}",
        outcome=status,
        action_request=action,
        reason_code=reason,
    )
    _queue_verification_notification(session, action, status, summary)
    return True


def _queue_verification_notification(session, action, status: str, summary: str) -> None:
    notification = Notification(
        incident_id=action.incident_id,
        notification_type="RECOVERY_VERIFYING"
        if status == "VERIFYING"
        else f"RECOVERY_VERIFICATION_{status}",
        severity="WARNING" if status in {"FAILED", "UNKNOWN_OUTCOME", "BLOCKED"} else "INFO",
        title="복구 검증 완료"
        if status == "SUCCEEDED"
        else "복구 검증 실패"
        if status == "FAILED"
        else "복구 상태 검증 중"
        if status == "VERIFYING"
        else "복구 결과 확인 필요",
        message=summary,
    )
    session.add(notification)
    session.flush()
    channels = list(
        session.scalars(
            select(NotificationChannel).where(
                NotificationChannel.enabled.is_(True),
                NotificationChannel.channel_type == "IN_APP",
            )
        )
    )
    for channel in channels:
        session.add(NotificationDelivery(notification_id=notification.id, channel_id=channel.id))


def _execution_block_reason(
    session,
    row,
    approval,
    service,
    policy,
    settings,
    now,
    *,
    approval_consumed: bool = False,
) -> str | None:
    automatic = row.execution_mode == "AUTOMATIC"
    if service is None or not target_snapshot_matches(service, row.target_snapshot):
        return "EXECUTION_TARGET_CHANGED"
    if row.dependency_fingerprint != dependency_fingerprint(session, row.service_id):
        return "DEPENDENCY_CONTEXT_CHANGED"
    if dependency_blockers(session, row.service_id):
        return "DEPENDENCY_NOT_READY"
    if automatic:
        if (
            row.request_source != "AUTOMATIC_POLICY"
            or not settings.recovery_automatic_enabled
            or settings.environment is not RuntimeEnvironment.TEST
        ):
            return "AUTOMATIC_EXECUTION_DISABLED"
        if approval is not None or row.request_admin_id is not None:
            return "AUTOMATIC_REQUEST_HAS_ADMIN_APPROVAL_CONTEXT"
        if policy is None or policy.approval_required:
            return "AUTOMATIC_POLICY_REQUIRES_APPROVAL"
        if not policy.automatic_dependencies_verified:
            return "AUTOMATIC_DEPENDENCIES_UNVERIFIED"
        if row.action_type != "RESTART" or "STOP" in policy.allowed_actions:
            return "AUTOMATIC_ACTION_NOT_ALLOWLISTED"
        if policy.circuit_open:
            return "CIRCUIT_BREAKER_OPEN"
    else:
        if (
            approval is None
            or (approval.consumed_at is not None and not approval_consumed)
            or approval.expires_at <= now
            or approval.admin_id != row.approver_admin_id
        ):
            return "APPROVAL_INVALID"
        if approval.action_fingerprint != _fingerprint(row):
            return "APPROVAL_CONTEXT_CHANGED"
    if policy is None or policy.version != row.policy_version:
        return "EXECUTION_POLICY_CHANGED"
    if settings.recovery_executor_mode is RecoveryExecutorMode.LOOPBACK_FIXTURE:
        if service.id != FIXTURE_SERVICE_ID or row.action_type != "RESTART":
            return "FIXTURE_TARGET_NOT_ALLOWLISTED"
    elif settings.recovery_executor_mode is not RecoveryExecutorMode.MOCK:
        return "EXECUTOR_NOT_CONFIGURED"
    if not service.enabled:
        return "SERVICE_DISABLED"
    if automatic:
        evidence = session.get(ServiceObservation, row.evaluation_observation_id)
        incident = session.get(Incident, row.incident_id) if row.incident_id else None
        if (
            evidence is None
            or incident is None
            or incident.status not in {"OPEN", "ACKNOWLEDGED"}
            or evidence.service_id != service.id
            or evidence.target_snapshot != row.target_snapshot
            or evidence.quality != "OBSERVED"
            or evidence.source in {"MOCK", "NONE", "UNAVAILABLE"}
            or evidence.health_state not in {"UNHEALTHY", "OFFLINE"}
            or evidence.collection_started_at is None
            or evidence.collection_started_at < incident.first_seen_at
            or (now - evidence.observed_at).total_seconds()
            > max(60, service.check_interval_seconds * 3)
        ):
            return "AUTOMATIC_EVIDENCE_INVALID"
        limit_reason = _automatic_execution_limit_reason(
            session, row, policy, now, ignore_action_id=row.id
        )
        if limit_reason:
            return limit_reason
    decision, health, incident = assess_service_action(
        session,
        service,
        policy,
        row.action_type,
        mode=row.execution_mode,
        executor_available=True,
        automatic_enabled=settings.recovery_automatic_enabled,
        now=now,
        ignore_action_id=row.id,
        ignore_attempt_action_id=row.id,
    )
    if row.incident_id and (incident is None or incident.id != row.incident_id):
        return "INCIDENT_CHANGED"
    if not decision.allowed:
        reason = decision.reasons[0] if decision.reasons else health
        return f"EXECUTION_REVALIDATION_FAILED:{reason}"
    return None


def _automatic_execution_limit_reason(
    session, row, policy, now, *, ignore_action_id: str | None = None
) -> str | None:
    if policy is None or row.incident_id is None:
        return "AUTOMATIC_POLICY_CONTEXT_MISSING"
    attempt_query = select(ActionAttempt.started_at).where(
        ActionAttempt.service_id == row.service_id
    )
    if ignore_action_id is not None:
        attempt_query = attempt_query.where(ActionAttempt.action_request_id != ignore_action_id)
    attempts = list(session.scalars(attempt_query.order_by(ActionAttempt.started_at.desc())))
    if sum(started >= now - timedelta(hours=1) for started in attempts) >= policy.hourly_limit:
        return "HOURLY_LIMIT_REACHED"
    if sum(started >= now - timedelta(days=1) for started in attempts) >= policy.daily_limit:
        return "DAILY_LIMIT_REACHED"
    if attempts and now < attempts[0] + timedelta(seconds=policy.cooldown_seconds):
        return "COOLDOWN_ACTIVE"
    incident_query = (
        select(func.count(ActionAttempt.id))
        .join(ActionRequest, ActionRequest.id == ActionAttempt.action_request_id)
        .where(
            ActionAttempt.service_id == row.service_id,
            ActionRequest.incident_id == row.incident_id,
        )
    )
    if ignore_action_id is not None:
        incident_query = incident_query.where(ActionAttempt.action_request_id != ignore_action_id)
    incident_attempts = session.scalar(incident_query) or 0
    if incident_attempts >= policy.maximum_attempts:
        return "INCIDENT_ATTEMPT_LIMIT_REACHED"
    return None


def _heartbeat_loop(session_factory, action_id, worker_id, lease_seconds, stop_event):
    delay = max(0.2, lease_seconds / 3)
    while not stop_event.wait(delay):
        if not renew_lease(session_factory, action_id, worker_id, lease_seconds):
            return


def _fingerprint(row: ActionRequest) -> str:
    value = (
        f"{row.service_id}|{row.target_snapshot}|{row.action_type}|"
        f"{row.policy_version}|{row.incident_id}|{row.dependency_fingerprint}"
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


def _execution_result(status: str) -> str:
    return {
        "VERIFYING": "SUCCESS",
        "SIMULATED": "SIMULATED",
        "FAILED": "FAILED",
        "DENIED": "DENIED",
        "UNKNOWN_OUTCOME": "UNKNOWN_OUTCOME",
    }.get(status, status)


async def recovery_worker_loop(app) -> None:
    next_policy_evaluation = 0.0
    while True:
        touch_worker_heartbeat(app, "recovery_worker")
        try:
            await asyncio.to_thread(expire_worker_leases, app.state.session_factory)
            now_monotonic = asyncio.get_running_loop().time()
            if now_monotonic >= next_policy_evaluation:
                from homepilot.services.recovery_automation import evaluate_automatic_recovery

                await asyncio.to_thread(
                    evaluate_automatic_recovery,
                    app.state.session_factory,
                    app.state.settings,
                )
                next_policy_evaluation = (
                    now_monotonic + app.state.settings.recovery_policy_interval_seconds
                )
            did_work = await asyncio.to_thread(
                process_next_action, app.state.session_factory, app.state.settings
            )
            verified = await asyncio.to_thread(
                evaluate_recovery_verifications, app.state.session_factory
            )
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.error(
                "recovery worker iteration failed",
                extra={"error_type": type(exc).__name__},
            )
            did_work = False
            verified = 0
        if not did_work and not verified:
            await asyncio.sleep(0.25)
