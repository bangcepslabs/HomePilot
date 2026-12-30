"""Fail-closed automatic recovery policy evaluation for isolated TEST workers."""

from datetime import datetime, timedelta
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from homepilot.core.config import RecoveryExecutorMode, RuntimeEnvironment, Settings
from homepilot.db.models import (
    ActionAttempt,
    ActionRequest,
    AlertRule,
    AuditLog,
    Incident,
    MaintenanceWindow,
    Notification,
    RecoveryPolicy,
    RecoveryPolicyEvaluation,
    Service,
    ServiceObservation,
    utc_now,
)
from homepilot.services.dependencies import dependency_blockers, dependency_fingerprint
from homepilot.services.recovery import service_target_snapshot

PROTECTED_TARGET_WORDS = (
    "homepilot",
    "docker",
    "db",
    "database",
    "mssql",
    "mysql",
    "postgres",
    "postgresql",
    "sqlite",
    "redis",
)


def evaluate_automatic_recovery(
    session_factory,
    settings: Settings,
    *,
    now: datetime | None = None,
) -> int:
    """Evaluate active policies and enqueue eligible actions without executing them."""
    if not _automatic_runtime_allowed(settings):
        return 0
    now = now or utc_now()
    with session_factory() as session:
        policy_ids = list(
            session.scalars(
                select(RecoveryPolicy.id)
                .where(RecoveryPolicy.enabled.is_(True))
                .order_by(RecoveryPolicy.updated_at, RecoveryPolicy.id)
            )
        )
    created = 0
    for policy_id in policy_ids:
        try:
            if _evaluate_policy(session_factory, settings, policy_id, now):
                created += 1
        except IntegrityError:
            # A competing evaluator may win the unique active-action/idempotency claim.
            continue
    return created


def _automatic_runtime_allowed(settings: Settings) -> bool:
    return (
        settings.environment is RuntimeEnvironment.TEST
        and settings.recovery_automatic_enabled
        and settings.recovery_executor_mode
        in {RecoveryExecutorMode.MOCK, RecoveryExecutorMode.LOOPBACK_FIXTURE}
    )


def _evaluate_policy(session_factory, settings: Settings, policy_id: str, now: datetime) -> bool:
    created_action = False
    with session_factory.begin() as session:
        policy = session.get(RecoveryPolicy, policy_id)
        if policy is None or not policy.enabled:
            return False
        service = session.get(Service, policy.service_id)
        if service is None:
            return False
        snapshot = service_target_snapshot(service)
        state = session.scalar(
            select(RecoveryPolicyEvaluation).where(RecoveryPolicyEvaluation.policy_id == policy.id)
        )
        if state is None:
            state = RecoveryPolicyEvaluation(
                policy_id=policy.id,
                service_id=service.id,
                policy_version=policy.version,
                target_snapshot=snapshot,
                last_evaluated_at=now,
                last_result="BLOCKED",
                last_reason="awaiting_new_observation",
            )
            session.add(state)
            session.flush()

        incident = _active_incident(session, service.id)
        context_changed = (
            state.policy_version != policy.version or state.target_snapshot != snapshot
        )
        incident_changed = state.incident_id != (incident.id if incident else None)
        if context_changed or incident_changed:
            state.policy_version = policy.version
            state.target_snapshot = snapshot
            state.incident_id = incident.id if incident else None
            state.consecutive_failures = 0
            state.first_failure_at = None
            state.last_observation_id = None
            state.last_collection_started_at = max(
                policy.updated_at,
                incident.first_seen_at if incident else policy.updated_at,
            )
            state.last_observed_at = None

        observations = _new_observations(session, service, state, incident, now)
        for observation in observations:
            state.last_observation_id = observation.id
            state.last_collection_started_at = observation.collection_started_at
            state.last_observed_at = observation.observed_at
            valid = _valid_failure_observation(observation, snapshot, service, now)
            if valid and observation.health_state in {"UNHEALTHY", "OFFLINE"}:
                state.consecutive_failures += 1
                if state.first_failure_at is None:
                    state.first_failure_at = observation.collection_started_at
            else:
                state.consecutive_failures = 0
                state.first_failure_at = None

        attempt_count = _incident_attempt_count(
            session, service.id, incident.id if incident else None
        )
        hourly_count, daily_count, latest_attempt = _service_attempt_window(
            session, service.id, now
        )
        cooldown_until = (
            latest_attempt + timedelta(seconds=policy.cooldown_seconds)
            if latest_attempt is not None
            else None
        )
        state.cooldown_until = cooldown_until if cooldown_until and cooldown_until > now else None
        state.incident_attempt_count = attempt_count
        state.hourly_attempt_count = hourly_count
        state.daily_attempt_count = daily_count

        failure_action = _latest_automatic_outcome(
            session, policy.id, incident.id if incident else None
        )
        if failure_action is not None:
            policy.circuit_last_result = failure_action.verification_state or failure_action.status
            if failure_action.status == "UNKNOWN_OUTCOME":
                _open_circuit(
                    session,
                    policy,
                    incident,
                    failure_action,
                    now,
                    "unknown_outcome_requires_admin_review",
                    attempt_count,
                )
            elif attempt_count >= policy.maximum_attempts:
                _open_circuit(
                    session,
                    policy,
                    incident,
                    failure_action,
                    now,
                    "incident_attempt_limit_reached",
                    attempt_count,
                )
        elif (
            incident is not None
            and attempt_count >= policy.maximum_attempts
            and (last_action := _latest_incident_action(session, incident.id)) is not None
            and last_action.status in {"FAILED", "UNKNOWN_OUTCOME"}
        ):
            _open_circuit(
                session,
                policy,
                incident,
                last_action,
                now,
                "incident_attempt_limit_reached",
                attempt_count,
            )

        reason = _blocked_reason(
            session,
            settings,
            policy,
            service,
            incident,
            state,
            snapshot,
            attempt_count,
            hourly_count,
            daily_count,
            cooldown_until,
            now,
        )
        if reason is None:
            attempt_number = attempt_count + 1
            request_id = str(uuid4())
            action = ActionRequest(
                id=request_id,
                service_id=service.id,
                target_snapshot=snapshot,
                dependency_fingerprint=dependency_fingerprint(session, service.id),
                action_type="RESTART",
                execution_mode="AUTOMATIC",
                status="QUEUED",
                policy_id=policy.id,
                policy_version=policy.version,
                incident_id=incident.id,
                request_admin_id=None,
                request_source="AUTOMATIC_POLICY",
                evaluation_observation_id=state.last_observation_id,
                requested_at=now,
                result_code="AUTOMATIC_POLICY_ELIGIBLE",
                result_summary=(
                    "격리 TEST 자동 정책이 조건을 충족해 기존 action queue에 등록했습니다."
                ),
                idempotency_key=(
                    f"auto:{policy.id}:{incident.id}:{policy.version}:{attempt_number}"
                ),
            )
            session.add(action)
            session.flush()
            state.last_action_id = action.id
            state.last_result = "QUEUED"
            state.last_reason = "automatic_action_enqueued"
            state.last_evaluated_at = now
            session.add(
                AuditLog(
                    service_id=service.id,
                    target_snapshot=snapshot,
                    action_request_id=action.id,
                    action_type="RECOVERY_AUTOMATIC_ENQUEUED",
                    policy_version=policy.version,
                    incident_id=incident.id,
                    execution_mode="AUTOMATIC",
                    outcome="QUEUED",
                    reason_code="eligible_observation_threshold_met",
                    occurred_at=now,
                )
            )
            session.add(
                Notification(
                    incident_id=incident.id,
                    notification_type="RECOVERY_AUTOMATIC_QUEUED",
                    severity="WARNING",
                    title="격리 자동 복구 작업 대기",
                    message=(
                        f"{service.name}의 새 장애 관측 {state.consecutive_failures}회를 "
                        "근거로 복구 작업을 격리 queue에 등록했습니다."
                    ),
                )
            )
            created_action = True
            return created_action

        _record_block_state(
            session,
            state,
            policy,
            service,
            incident,
            snapshot,
            now,
            reason,
            attempt_count,
            hourly_count,
            daily_count,
        )
    return created_action


def _active_incident(session, service_id: str) -> Incident | None:
    return session.scalar(
        select(Incident)
        .where(
            Incident.target_type == "SERVICE",
            Incident.target_id == service_id,
            Incident.status.in_(("OPEN", "ACKNOWLEDGED")),
        )
        .order_by(Incident.first_seen_at.desc(), Incident.id)
        .limit(1)
    )


def _new_observations(session, service, state, incident, now):
    query = select(ServiceObservation).where(
        ServiceObservation.service_id == service.id,
        ServiceObservation.collection_started_at.is_not(None),
        ServiceObservation.collection_started_at <= now,
        ServiceObservation.observed_at <= now,
    )
    if state.last_collection_started_at is not None:
        query = query.where(
            ServiceObservation.collection_started_at > state.last_collection_started_at
        )
    elif incident is not None:
        query = query.where(ServiceObservation.collection_started_at >= incident.first_seen_at)
    return list(
        session.scalars(
            query.order_by(
                ServiceObservation.collection_started_at,
                ServiceObservation.observed_at,
                ServiceObservation.id,
            ).limit(500)
        )
    )


def _valid_failure_observation(observation, snapshot, service, now) -> bool:
    age = (now - observation.observed_at).total_seconds()
    return (
        observation.target_snapshot == snapshot
        and observation.quality == "OBSERVED"
        and observation.source not in {"MOCK", "NONE", "UNAVAILABLE"}
        and observation.health_state not in {"UNKNOWN", "STALE", "NOT_CONFIGURED", "UNAVAILABLE"}
        and 0 <= age <= max(60, service.check_interval_seconds * 3)
    )


def _incident_attempt_count(session, service_id, incident_id) -> int:
    if incident_id is None:
        return 0
    return (
        session.scalar(
            select(func.count(ActionAttempt.id))
            .join(ActionRequest, ActionRequest.id == ActionAttempt.action_request_id)
            .where(
                ActionAttempt.service_id == service_id,
                ActionRequest.incident_id == incident_id,
            )
        )
        or 0
    )


def _service_attempt_window(session, service_id, now):
    times = list(
        session.scalars(
            select(ActionAttempt.started_at)
            .where(ActionAttempt.service_id == service_id)
            .order_by(ActionAttempt.started_at.desc())
        )
    )
    return (
        sum(1 for started in times if started >= now - timedelta(hours=1)),
        sum(1 for started in times if started >= now - timedelta(days=1)),
        times[0] if times else None,
    )


def _latest_automatic_outcome(session, policy_id, incident_id):
    if incident_id is None:
        return None
    return session.scalar(
        select(ActionRequest)
        .where(
            ActionRequest.policy_id == policy_id,
            ActionRequest.incident_id == incident_id,
            ActionRequest.request_source == "AUTOMATIC_POLICY",
            ActionRequest.status.in_(("FAILED", "UNKNOWN_OUTCOME")),
        )
        .order_by(ActionRequest.completed_at.desc(), ActionRequest.requested_at.desc())
        .limit(1)
    )


def _latest_incident_action(session, incident_id):
    return session.scalar(
        select(ActionRequest)
        .where(ActionRequest.incident_id == incident_id)
        .order_by(ActionRequest.requested_at.desc(), ActionRequest.id)
        .limit(1)
    )


def _blocked_reason(
    session,
    settings,
    policy,
    service,
    incident,
    state,
    snapshot,
    attempt_count,
    hourly_count,
    daily_count,
    cooldown_until,
    now,
):
    if (
        not settings.recovery_automatic_enabled
        or settings.environment is not RuntimeEnvironment.TEST
    ):
        return "automatic_recovery_disabled"
    if settings.recovery_executor_mode is RecoveryExecutorMode.DISABLED:
        return "executor_not_configured"
    if not policy.enabled:
        return "policy_disabled"
    if policy.approval_required:
        return "approval_required"
    if not policy.automatic_dependencies_verified:
        return "dependency_safety_unverified"
    if dependency_blockers(session, service.id):
        return "service_dependency_not_ready"
    if not service.enabled:
        return "service_disabled"
    normalized_target = (
        f"{service.id} {service.name}".casefold()
        .replace("_", " ")
        .replace("-", " ")
        .replace(".", " ")
    )
    target_tokens = set(normalized_target.split())
    if target_tokens.intersection(PROTECTED_TARGET_WORDS):
        return "protected_core_target"
    if settings.recovery_executor_mode is RecoveryExecutorMode.LOOPBACK_FIXTURE:
        if service.id != "phase6-fixture" or service.adapter_type != "HTTP":
            return "fixture_target_not_allowlisted"
    elif service.adapter_type in {"MOCK", "DOCKER"}:
        return "adapter_not_allowlisted"
    if set(policy.allowed_actions) != {"RESTART"}:
        return "automatic_action_must_be_restart_only"
    if incident is None:
        return "active_incident_required"
    actual_type = (
        session.scalar(select(AlertRule.rule_type).where(AlertRule.id == incident.rule_id))
        if incident.rule_id
        else None
    )
    if actual_type not in policy.allowed_incident_types:
        return "incident_type_not_allowed"
    if policy.circuit_open:
        return "circuit_breaker_open"
    if attempt_count >= policy.maximum_attempts:
        return "incident_attempt_limit_reached"
    if hourly_count >= policy.hourly_limit:
        return "hourly_limit_reached"
    if daily_count >= policy.daily_limit:
        return "daily_limit_reached"
    if cooldown_until and cooldown_until > now:
        return "cooldown_active"
    if service_target_snapshot(service) != snapshot:
        return "target_context_changed"
    if incident.status not in {"OPEN", "ACKNOWLEDGED"}:
        return "incident_not_active"
    if session.scalar(
        select(MaintenanceWindow.id)
        .where(
            MaintenanceWindow.service_id == service.id,
            MaintenanceWindow.enabled.is_(True),
            MaintenanceWindow.starts_at <= now,
            MaintenanceWindow.ends_at > now,
        )
        .limit(1)
    ):
        return "maintenance_active"
    evidence = (
        session.get(ServiceObservation, state.last_observation_id)
        if state.last_observation_id
        else None
    )
    if evidence is None or not _valid_failure_observation(evidence, snapshot, service, now):
        return "fresh_failure_evidence_required"
    if evidence.health_state not in {"UNHEALTHY", "OFFLINE"}:
        return "current_observation_not_failed"
    active_statuses = (
        "AWAITING_APPROVAL",
        "APPROVED",
        "QUEUED",
        "RUNNING",
        "VERIFYING",
        "UNKNOWN_OUTCOME",
    )
    if session.scalar(
        select(ActionRequest.id)
        .where(
            ActionRequest.service_id == service.id,
            ActionRequest.status.in_(active_statuses),
        )
        .limit(1)
    ):
        return "action_in_progress_or_unknown"
    if state.consecutive_failures < policy.minimum_consecutive_failures:
        return "insufficient_failure_evidence"
    failure_start = state.first_failure_at or incident.first_seen_at
    incident_age = (now - max(failure_start, incident.first_seen_at)).total_seconds()
    if incident_age < policy.minimum_incident_seconds:
        return "incident_too_recent"
    return None


def _open_circuit(session, policy, incident, action, now, reason, failure_count):
    if policy.circuit_open:
        return
    policy.circuit_open = True
    policy.circuit_opened_at = now
    policy.circuit_open_reason = reason
    policy.circuit_incident_id = incident.id if incident else action.incident_id
    policy.circuit_action_id = action.id
    policy.circuit_failure_count = failure_count
    policy.circuit_last_result = action.verification_state or action.status
    session.add(
        AuditLog(
            service_id=policy.service_id,
            action_request_id=action.id,
            target_snapshot=action.target_snapshot,
            action_type="RECOVERY_CIRCUIT_OPENED",
            policy_version=policy.version,
            incident_id=policy.circuit_incident_id,
            execution_mode="AUTOMATIC",
            outcome="OPEN",
            reason_code=reason,
            occurred_at=now,
        )
    )
    session.add(
        Notification(
            incident_id=policy.circuit_incident_id,
            notification_type="RECOVERY_ADMIN_REQUIRED",
            severity="CRITICAL",
            title="자동 복구 차단 및 관리자 확인 필요",
            message=f"자동 복구 circuit breaker가 열렸습니다. 사유: {reason}.",
        )
    )


def _record_block_state(
    session,
    state,
    policy,
    service,
    incident,
    snapshot,
    now,
    reason,
    attempt_count,
    hourly_count,
    daily_count,
):
    result = "BLOCKED"
    changed_state = state.last_result != result or state.last_reason != reason
    state.policy_version = policy.version
    state.target_snapshot = snapshot
    state.incident_id = incident.id if incident else None
    state.last_result = result
    state.last_reason = reason
    state.last_evaluated_at = now
    state.incident_attempt_count = attempt_count
    state.hourly_attempt_count = hourly_count
    state.daily_attempt_count = daily_count
    if changed_state:
        session.add(
            AuditLog(
                service_id=service.id,
                target_snapshot=snapshot,
                action_type="RECOVERY_POLICY_BLOCKED",
                policy_version=policy.version,
                incident_id=incident.id if incident else None,
                execution_mode="AUTOMATIC",
                outcome=result,
                reason_code=reason,
                occurred_at=now,
            )
        )
