from dataclasses import dataclass
from datetime import datetime, timedelta
from hashlib import sha256

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from homepilot.db.models import (
    ActionAttempt,
    ActionRequest,
    AlertRule,
    AuditLog,
    Incident,
    MaintenanceWindow,
    RecoveryPolicy,
    Service,
    ServiceObservation,
    utc_now,
)


@dataclass(frozen=True)
class RecoveryContext:
    action: str
    health_state: str
    service_enabled: bool
    incident_type: str | None
    incident_age_seconds: int
    consecutive_failures: int
    maintenance_active: bool
    action_in_progress: bool
    cooldown_remaining_seconds: int
    attempts_in_window: int
    executor_available: bool
    allowlisted_target: bool
    mode: str = "DRY_RUN"
    automatic_enabled: bool = False


@dataclass(frozen=True)
class RecoveryDecision:
    allowed: bool
    requires_approval: bool
    execution_available: bool
    reasons: tuple[str, ...]


def assess_recovery(policy, context: RecoveryContext) -> RecoveryDecision:
    reasons: list[str] = []
    if not policy.enabled:
        reasons.append("policy_disabled")
    if context.action not in policy.allowed_actions:
        reasons.append("action_not_allowed")
    if context.incident_type not in policy.allowed_incident_types:
        reasons.append("incident_type_not_allowed")
    if context.health_state in {"UNKNOWN", "STALE", "NOT_CONFIGURED", "UNAVAILABLE"}:
        reasons.append(context.health_state)
    elif context.health_state not in {"UNHEALTHY", "OFFLINE"}:
        reasons.append("no_confirmed_outage")
    if not context.service_enabled:
        reasons.append("service_disabled")
    if context.maintenance_active:
        reasons.append("maintenance_active")
    if context.action_in_progress:
        reasons.append("action_in_progress")
    if context.incident_age_seconds < policy.minimum_incident_seconds:
        reasons.append("incident_too_recent")
    if context.consecutive_failures < policy.minimum_consecutive_failures:
        reasons.append("insufficient_failure_evidence")
    if context.cooldown_remaining_seconds > 0:
        reasons.append("cooldown_active")
    if context.attempts_in_window >= policy.maximum_attempts:
        reasons.append("attempt_limit_reached")
    if not context.allowlisted_target:
        reasons.append("target_not_allowlisted")
    if context.mode == "AUTOMATIC":
        if not context.automatic_enabled:
            reasons.append("automatic_recovery_disabled")
        if policy.approval_required:
            reasons.append("approval_required")
        if context.action == "STOP":
            reasons.append("stop_requires_manual_approval")
    return RecoveryDecision(
        allowed=not reasons,
        requires_approval=policy.approval_required or context.action == "STOP",
        execution_available=context.executor_available,
        reasons=tuple(dict.fromkeys(reasons)),
    )


_TRANSITIONS = {
    ("REQUESTED", "DRY_RUN"): "SIMULATED",
    ("REQUESTED", "REQUIRE_APPROVAL"): "AWAITING_APPROVAL",
    ("REQUESTED", "BLOCK"): "BLOCKED",
    ("AWAITING_APPROVAL", "APPROVE"): "APPROVED",
    ("AWAITING_APPROVAL", "REJECT"): "REJECTED",
    ("AWAITING_APPROVAL", "EXPIRE"): "EXPIRED",
    ("AWAITING_APPROVAL", "CANCEL"): "CANCELLED",
    ("APPROVED", "QUEUE"): "QUEUED",
    ("APPROVED", "EXPIRE"): "EXPIRED",
    ("APPROVED", "BLOCK"): "BLOCKED",
    ("QUEUED", "START"): "RUNNING",
    ("QUEUED", "CANCEL"): "CANCELLED",
    ("RUNNING", "VERIFY"): "VERIFYING",
    ("RUNNING", "FAIL"): "FAILED",
    ("RUNNING", "UNKNOWN"): "UNKNOWN_OUTCOME",
    ("VERIFYING", "SUCCEED"): "SUCCEEDED",
    ("VERIFYING", "FAIL"): "FAILED",
    ("VERIFYING", "UNKNOWN"): "UNKNOWN_OUTCOME",
    ("UNKNOWN_OUTCOME", "VERIFY_SUCCEED"): "SUCCEEDED",
    ("UNKNOWN_OUTCOME", "VERIFY_FAIL"): "FAILED",
}


def transition_action(state: str, event: str) -> str | None:
    return _TRANSITIONS.get((state, event))


def service_target_snapshot(service: Service) -> str:
    """Fingerprint the stable service target configuration captured at approval."""
    value = f"{service.id}|{service.adapter_type}|{service.target_url or ''}|{service.host_id}"
    return sha256(value.encode()).hexdigest()


def target_snapshot_matches(service: Service, snapshot: str) -> bool:
    # Legacy service-id-only rows cannot prove that their approved target is unchanged.
    return snapshot == service_target_snapshot(service)


def claim_action_approval(
    session: Session,
    action_id: str,
    admin_id: str,
    approved_at: datetime,
    expires_at: datetime,
) -> bool:
    """Atomically allow one approver to move a request into APPROVED."""
    changed = session.execute(
        update(ActionRequest)
        .where(ActionRequest.id == action_id, ActionRequest.status == "AWAITING_APPROVAL")
        .values(
            status="APPROVED",
            approver_admin_id=admin_id,
            approved_at=approved_at,
            approval_expires_at=expires_at,
        )
    ).rowcount
    return changed == 1


def latest_service_observation(session: Session, service: Service) -> ServiceObservation | None:
    return session.scalar(
        select(ServiceObservation)
        .where(ServiceObservation.service_id == service.id)
        .order_by(ServiceObservation.observed_at.desc())
        .limit(1)
    )


def service_health_state(
    session: Session, service: Service, now: datetime | None = None
) -> tuple[str, ServiceObservation | None]:
    observation = latest_service_observation(session, service)
    if observation is None:
        return "UNKNOWN", None
    now = now or utc_now()
    if (now - observation.observed_at).total_seconds() > max(
        60, service.check_interval_seconds * 3
    ):
        return "STALE", observation
    return observation.health_state, observation


def active_incident(session: Session, service_id: str) -> tuple[Incident | None, str | None]:
    incident = session.scalar(
        select(Incident)
        .where(
            Incident.target_id == service_id,
            Incident.target_type == "SERVICE",
            Incident.status.in_(("OPEN", "ACKNOWLEDGED")),
        )
        .order_by(Incident.first_seen_at.desc(), Incident.id)
        .limit(1)
    )
    if incident is None:
        return None, None
    rule_type = (
        session.scalar(select(AlertRule.rule_type).where(AlertRule.id == incident.rule_id))
        if incident.rule_id
        else None
    )
    return incident, rule_type


def maintenance_active(session: Session, service_id: str, now: datetime | None = None) -> bool:
    now = now or utc_now()
    return (
        session.scalar(
            select(MaintenanceWindow.id)
            .where(
                MaintenanceWindow.service_id == service_id,
                MaintenanceWindow.enabled.is_(True),
                MaintenanceWindow.starts_at <= now,
                MaintenanceWindow.ends_at > now,
            )
            .limit(1)
        )
        is not None
    )


ACTIVE_ACTION_STATUSES = (
    "AWAITING_APPROVAL",
    "APPROVED",
    "QUEUED",
    "RUNNING",
    "VERIFYING",
    "UNKNOWN_OUTCOME",
)


def assess_service_action(
    session: Session,
    service: Service,
    policy: RecoveryPolicy | None,
    action: str,
    *,
    mode: str = "DRY_RUN",
    executor_available: bool = False,
    automatic_enabled: bool = False,
    now: datetime | None = None,
    ignore_action_id: str | None = None,
    ignore_attempt_action_id: str | None = None,
) -> tuple[RecoveryDecision, str, Incident | None]:
    now = now or utc_now()
    health, observation = service_health_state(session, service, now)
    incident, incident_type = active_incident(session, service.id)
    if action == "HEALTH_CHECK":
        reasons = []
        if not service.enabled:
            reasons.append("service_disabled")
        return (
            RecoveryDecision(not reasons, False, True, tuple(reasons)),
            health,
            incident,
        )

    policy_or_default = policy or RecoveryPolicy(
        service_id=service.id,
        enabled=False,
        allowed_actions=[],
        allowed_incident_types=["SERVICE_HEALTH"],
        minimum_consecutive_failures=3,
        minimum_incident_seconds=60,
        maximum_attempts=2,
        cooldown_seconds=900,
        execution_timeout_seconds=60,
        verification_timeout_seconds=120,
        hourly_limit=2,
        daily_limit=3,
        approval_required=True,
    )
    attempts_query = select(func.count(ActionAttempt.id)).where(
        ActionAttempt.service_id == service.id,
        ActionAttempt.started_at >= now - timedelta(hours=1),
    )
    latest_attempt_query = select(ActionAttempt.started_at).where(
        ActionAttempt.service_id == service.id
    )
    if ignore_attempt_action_id is not None:
        attempts_query = attempts_query.where(
            ActionAttempt.action_request_id != ignore_attempt_action_id
        )
        latest_attempt_query = latest_attempt_query.where(
            ActionAttempt.action_request_id != ignore_attempt_action_id
        )
    attempt_count = session.scalar(attempts_query) or 0
    latest_attempt = session.scalar(
        latest_attempt_query.order_by(ActionAttempt.started_at.desc()).limit(1)
    )
    cooldown_remaining = (
        max(0, policy_or_default.cooldown_seconds - int((now - latest_attempt).total_seconds()))
        if latest_attempt is not None
        else 0
    )
    active_query = select(ActionRequest.id).where(
        ActionRequest.service_id == service.id,
        ActionRequest.status.in_(ACTIVE_ACTION_STATUSES),
    )
    if ignore_action_id:
        active_query = active_query.where(ActionRequest.id != ignore_action_id)
    in_progress = session.scalar(active_query.limit(1)) is not None
    age = int((now - incident.first_seen_at).total_seconds()) if incident is not None else 0
    failures = observation.consecutive_failures if observation is not None else 0
    decision = assess_recovery(
        policy_or_default,
        RecoveryContext(
            action=action,
            health_state=health,
            service_enabled=service.enabled,
            incident_type=incident_type,
            incident_age_seconds=age,
            consecutive_failures=failures,
            maintenance_active=maintenance_active(session, service.id, now),
            action_in_progress=in_progress,
            cooldown_remaining_seconds=cooldown_remaining,
            attempts_in_window=attempt_count,
            executor_available=executor_available,
            allowlisted_target=service.adapter_type in {"HTTP", "BLOGPILOT", "PUBLICHUB", "IMMICH"},
            mode=mode,
            automatic_enabled=automatic_enabled,
        ),
    )
    reasons = list(decision.reasons)
    daily_count = (
        session.scalar(
            select(func.count(ActionAttempt.id)).where(
                ActionAttempt.service_id == service.id,
                ActionAttempt.started_at >= now - timedelta(days=1),
            )
        )
        or 0
    )
    if attempt_count >= policy_or_default.hourly_limit:
        reasons.append("hourly_limit_reached")
    if daily_count >= policy_or_default.daily_limit:
        reasons.append("daily_limit_reached")
    if policy_or_default.circuit_open:
        reasons.append("circuit_breaker_open")
    if incident is None:
        reasons.append("active_incident_required")
    if action == "STOP" and mode == "AUTOMATIC":
        reasons.append("stop_requires_manual_approval")
    reasons = list(dict.fromkeys(reasons))
    return (
        RecoveryDecision(
            allowed=not reasons,
            requires_approval=policy_or_default.approval_required or action == "STOP",
            execution_available=executor_available,
            reasons=tuple(reasons),
        ),
        health,
        incident,
    )


def write_audit(
    session: Session,
    *,
    action_type: str,
    outcome: str,
    actor_admin_id: str | None = None,
    action_request: ActionRequest | None = None,
    reason_code: str | None = None,
    service_id: str | None = None,
    target_snapshot: str | None = None,
    policy_version: int | None = None,
    incident_id: str | None = None,
    execution_mode: str | None = None,
) -> AuditLog:
    row = AuditLog(
        actor_admin_id=actor_admin_id,
        action_request_id=action_request.id if action_request else None,
        service_id=action_request.service_id if action_request else service_id,
        target_snapshot=action_request.target_snapshot if action_request else target_snapshot,
        action_type=action_type,
        policy_version=action_request.policy_version if action_request else policy_version,
        incident_id=action_request.incident_id if action_request else incident_id,
        execution_mode=action_request.execution_mode if action_request else execution_mode,
        outcome=outcome,
        reason_code=reason_code,
    )
    session.add(row)
    return row


class MockExecutor:
    """A no-op executor for isolated TEST applications; never controls a service."""

    def execute(self, action: str, target_snapshot: str) -> tuple[str, str]:
        if action not in {"START", "STOP", "RESTART", "HEALTH_CHECK"}:
            return "DENIED", "unsupported_action"
        if not target_snapshot:
            return "DENIED", "target_missing"
        return "SIMULATED", "mock_executor_performed_no_service_operation"


def mark_interrupted_actions_unknown(session_factory) -> int:
    changed = 0
    with session_factory.begin() as session:
        rows = session.scalars(
            select(ActionRequest).where(ActionRequest.status == "RUNNING")
        )
        for row in rows:
            row.status = "UNKNOWN_OUTCOME"
            row.result_code = "PROCESS_RESTARTED"
            row.result_summary = "실행 결과를 확인할 수 없어 자동 재실행하지 않았습니다."
            row.lease_expires_at = None
            row.worker_id = None
            session.execute(
                update(ActionAttempt)
                .where(
                    ActionAttempt.action_request_id == row.id,
                    ActionAttempt.status == "RUNNING",
                )
                .values(
                    status="UNKNOWN_OUTCOME",
                    completed_at=utc_now(),
                    result_code="PROCESS_RESTARTED",
                )
            )
            write_audit(
                session,
                action_type="PROCESS_RESTART_RECONCILIATION",
                outcome="UNKNOWN_OUTCOME",
                action_request=row,
                reason_code="process_restarted_during_action",
            )
            changed += 1
    return changed
