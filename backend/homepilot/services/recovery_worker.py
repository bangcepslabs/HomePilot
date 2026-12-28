"""Persistent recovery action queue processing for isolated TEST applications."""

import asyncio
import logging
from datetime import timedelta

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
from homepilot.services.recovery import MockExecutor, service_health_state, write_audit

logger = logging.getLogger("homepilot.recovery")


def process_next_action(session_factory, settings: Settings) -> bool:
    """Claim and process one queued action. Returns false when no job is available."""
    if (
        settings.environment is not RuntimeEnvironment.TEST
        or settings.recovery_executor_mode is not RecoveryExecutorMode.MOCK
    ):
        return False

    action_id = None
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
        claimed = session.execute(
            update(ActionRequest)
            .where(ActionRequest.id == candidate, ActionRequest.status == "QUEUED")
            .values(
                status="RUNNING",
                started_at=now,
                lease_expires_at=now + timedelta(seconds=30),
            )
        ).rowcount
        if claimed != 1:
            return False
        action_id = candidate
        row = session.get(ActionRequest, action_id)
        approval = session.scalar(
            select(ActionApproval).where(ActionApproval.action_request_id == row.id)
        )
        service = session.get(Service, row.service_id)
        policy = session.get(RecoveryPolicy, row.policy_id) if row.policy_id else None
        failure = None
        if approval is None or approval.consumed_at is not None or approval.expires_at <= now:
            failure = "APPROVAL_INVALID"
        elif approval.action_fingerprint != _fingerprint(row):
            failure = "APPROVAL_CONTEXT_CHANGED"
        elif (
            service is None
            or service.id != row.target_snapshot
            or not service.enabled
            or policy is None
            or not policy.enabled
            or policy.version != row.policy_version
            or row.action_type not in policy.allowed_actions
            or policy.circuit_open
        ):
            failure = "EXECUTION_CONTEXT_CHANGED"
        else:
            health, _ = service_health_state(session, service, now)
            if health not in {"UNHEALTHY", "OFFLINE"}:
                failure = "EXECUTION_REVALIDATION_FAILED"
        if failure:
            row.status = "BLOCKED" if failure != "APPROVAL_INVALID" else "EXPIRED"
            row.completed_at = now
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

    # The executor runs after the claim transaction commits. A process crash here is
    # reconciled as UNKNOWN_OUTCOME on startup and never causes an automatic retry.
    try:
        outcome, result_code = MockExecutor().execute(row.action_type, row.target_snapshot)
    except Exception as exc:  # executor result can be uncertain after invocation
        outcome, result_code = "UNKNOWN_OUTCOME", type(exc).__name__

    with session_factory.begin() as session:
        row = session.get(ActionRequest, action_id)
        attempt = session.scalar(
            select(ActionAttempt).where(
                ActionAttempt.action_request_id == action_id,
                ActionAttempt.attempt_number == attempt_number,
            )
        )
        finished = utc_now()
        row.status = "SIMULATED" if outcome == "SIMULATED" else outcome
        row.completed_at = finished if row.status != "UNKNOWN_OUTCOME" else None
        row.lease_expires_at = None
        row.result_code = result_code
        row.result_summary = (
            "Mock 실행기는 서비스를 변경하지 않았습니다. 실제 복구를 의미하지 않습니다."
            if row.status == "SIMULATED"
            else "실행 결과가 불명확합니다. 자동 재실행 없이 관리자 확인이 필요합니다."
        )
        attempt.status = row.status
        attempt.completed_at = finished
        attempt.result_code = result_code
        row.verification_state, _ = service_health_state(
            session, session.get(Service, row.service_id), finished
        )
        attempt.verification_state = row.verification_state
        write_audit(
            session,
            actor_admin_id=row.approver_admin_id,
            action_type="RECOVERY_WORKER_FINISHED",
            outcome=row.status,
            action_request=row,
            reason_code=result_code,
        )
        session.add(
            Notification(
                incident_id=row.incident_id,
                notification_type="RECOVERY_SIMULATED"
                if row.status == "SIMULATED"
                else "RECOVERY_ADMIN_REQUIRED",
                severity="INFO" if row.status == "SIMULATED" else "WARNING",
                title="복구 모의 작업 완료"
                if row.status == "SIMULATED"
                else "복구 작업 확인 필요",
                message=row.result_summary,
            )
        )
    return True


def _fingerprint(row: ActionRequest) -> str:
    from hashlib import sha256

    source = (
        f"{row.service_id}|{row.target_snapshot}|{row.action_type}|"
        f"{row.policy_version}|{row.incident_id}"
    )
    return sha256(source.encode()).hexdigest()


async def recovery_worker_loop(app) -> None:
    while True:
        try:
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
