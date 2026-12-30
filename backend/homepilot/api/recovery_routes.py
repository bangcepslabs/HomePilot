from datetime import UTC, datetime, timedelta
from hashlib import sha256

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from homepilot.api.recovery_schemas import (
    ActionRequestInput,
    ActionRequestResponse,
    AuditLogResponse,
    CircuitBreakerResetInput,
    ExecutionMode,
    MaintenanceInput,
    MaintenanceResponse,
    RecoveryDecisionResponse,
    RecoveryPolicyInput,
)
from homepilot.api.routes import _require_same_origin
from homepilot.core.auth import get_session, require_admin, token_digest
from homepilot.core.config import RecoveryExecutorMode
from homepilot.db.models import (
    ActionApproval,
    ActionAttempt,
    ActionRequest,
    Admin,
    AuditLog,
    AuthSession,
    MaintenanceWindow,
    Notification,
    RecoveryPolicy,
    RecoveryPolicyEvaluation,
    Service,
    utc_now,
)
from homepilot.services.dependencies import dependency_fingerprint
from homepilot.services.recovery import (
    assess_service_action,
    claim_action_approval,
    service_health_state,
    service_target_snapshot,
    target_snapshot_matches,
    write_audit,
)

router = APIRouter(prefix="/api/v1/recovery", dependencies=[Depends(require_admin)])


def _recent_reauth(request: Request, session: Session) -> None:
    token = request.cookies.get(request.app.state.settings.session_cookie_name)
    row = session.get(AuthSession, token_digest(token or ""))
    now = utc_now()
    allowed_age = timedelta(minutes=request.app.state.settings.recovery_recent_reauth_minutes)
    if (
        row is None
        or row.last_reauthenticated_at is None
        or now - row.last_reauthenticated_at > allowed_age
    ):
        raise HTTPException(
            status_code=403, detail="Recent administrator reauthentication required"
        )


def _service_or_404(session: Session, service_id: str) -> Service:
    service = session.get(Service, service_id)
    if service is None:
        raise HTTPException(status_code=404, detail="Registered service not found")
    return service


def _executor_available(request: Request) -> bool:
    return request.app.state.settings.recovery_executor_mode is not RecoveryExecutorMode.DISABLED


def _decision(
    session: Session,
    request: Request,
    service_id: str,
    action: str,
    mode: str,
    *,
    ignore_action_id: str | None = None,
):
    service = _service_or_404(session, service_id)
    policy = session.scalar(select(RecoveryPolicy).where(RecoveryPolicy.service_id == service.id))
    result, health, incident = assess_service_action(
        session,
        service,
        policy,
        action,
        mode=mode,
        executor_available=_executor_available(request),
        automatic_enabled=request.app.state.settings.recovery_automatic_enabled,
        ignore_action_id=ignore_action_id,
    )
    return service, policy, result, health, incident


def _decision_response(service, policy, decision, health, action, mode):
    return RecoveryDecisionResponse(
        service_id=service.id,
        action=action,
        mode=mode,
        allowed=decision.allowed,
        requires_approval=decision.requires_approval,
        execution_available=decision.execution_available,
        service_health=health,
        target_snapshot=service_target_snapshot(service),
        policy_version=policy.version if policy else None,
        reasons=list(decision.reasons),
        expected_impact=(
            "현재 관측값만 조회합니다. 서비스 상태는 변경하지 않습니다."
            if action == "HEALTH_CHECK"
            else "Dry Run은 실행하지 않습니다. 승인 및 실행기가 별도로 필요합니다."
        ),
    )


def _fingerprint(row: ActionRequest) -> str:
    source = (
        f"{row.service_id}|{row.target_snapshot}|{row.action_type}|"
        f"{row.policy_version}|{row.incident_id}|{row.dependency_fingerprint}"
    )
    return sha256(source.encode()).hexdigest()


def _action_response(row: ActionRequest) -> ActionRequestResponse:
    return ActionRequestResponse.model_validate(row, from_attributes=True)


def _policy_response(
    session: Session, row: RecoveryPolicy, *, automatic_runtime_enabled=False
) -> dict:
    result = {column.key: getattr(row, column.key) for column in row.__table__.columns}
    evaluation = session.scalar(
        select(RecoveryPolicyEvaluation).where(RecoveryPolicyEvaluation.policy_id == row.id)
    )
    result["evaluation"] = (
        {
            "last_evaluated_at": evaluation.last_evaluated_at,
            "last_result": evaluation.last_result,
            "last_reason": evaluation.last_reason,
            "last_observation_id": evaluation.last_observation_id,
            "consecutive_failures": evaluation.consecutive_failures,
            "incident_attempt_count": evaluation.incident_attempt_count,
            "hourly_attempt_count": evaluation.hourly_attempt_count,
            "daily_attempt_count": evaluation.daily_attempt_count,
            "cooldown_until": evaluation.cooldown_until,
            "last_action_id": evaluation.last_action_id,
        }
        if evaluation
        else None
    )
    result["automatic_runtime_enabled"] = automatic_runtime_enabled
    return result


def _internal_notification(
    session: Session, action_request: ActionRequest, kind: str, title: str, message: str
) -> None:
    session.add(
        Notification(
            incident_id=action_request.incident_id,
            notification_type=kind,
            severity="WARNING"
            if kind in {"RECOVERY_FAILED", "RECOVERY_LIMIT", "RECOVERY_ADMIN_REQUIRED"}
            else "INFO",
            title=title[:160],
            message=message[:1000],
        )
    )


@router.get("/policies")
def list_policies(
    request: Request,
    limit: int = Query(default=100, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_session),
):
    rows = list(
        session.scalars(
            select(RecoveryPolicy)
            .order_by(RecoveryPolicy.updated_at.desc())
            .limit(limit)
            .offset(offset)
        )
    )
    return {
        "items": [
            _policy_response(
                session,
                row,
                automatic_runtime_enabled=(
                    request.app.state.settings.environment.value == "test"
                    and request.app.state.settings.recovery_automatic_enabled
                    and request.app.state.settings.recovery_executor_mode
                    is not RecoveryExecutorMode.DISABLED
                ),
            )
            for row in rows
        ],
        "limit": limit,
        "offset": offset,
    }


@router.put("/policies/{service_id}")
def upsert_policy(
    service_id: str,
    payload: RecoveryPolicyInput,
    request: Request,
    admin: Admin = Depends(require_admin),
    session: Session = Depends(get_session),
):
    _require_same_origin(request)
    _recent_reauth(request, session)
    service = _service_or_404(session, service_id)
    row = session.scalar(select(RecoveryPolicy).where(RecoveryPolicy.service_id == service.id))
    values = payload.model_dump(mode="json")
    values["allowed_actions"] = [value.value for value in payload.allowed_actions]
    if row is None:
        row = RecoveryPolicy(service_id=service.id, **values)
        session.add(row)
    else:
        for key, value in values.items():
            setattr(row, key, value)
        row.version += 1
        row.updated_at = utc_now()
    session.flush()
    write_audit(
        session,
        actor_admin_id=admin.id,
        action_type="RECOVERY_POLICY_UPDATED",
        outcome="RECORDED",
        reason_code="policy_version_changed",
    )
    session.commit()
    session.refresh(row)
    return _policy_response(
        session,
        row,
        automatic_runtime_enabled=(
            request.app.state.settings.environment.value == "test"
            and request.app.state.settings.recovery_automatic_enabled
            and request.app.state.settings.recovery_executor_mode
            is not RecoveryExecutorMode.DISABLED
        ),
    )


@router.post("/policies/{service_id}/circuit-breaker/reset")
def reset_circuit_breaker(
    service_id: str,
    payload: CircuitBreakerResetInput,
    request: Request,
    admin: Admin = Depends(require_admin),
    session: Session = Depends(get_session),
):
    _require_same_origin(request)
    _recent_reauth(request, session)
    row = session.scalar(select(RecoveryPolicy).where(RecoveryPolicy.service_id == service_id))
    if row is None:
        raise HTTPException(status_code=404, detail="Recovery policy not found")
    if not row.circuit_open:
        raise HTTPException(status_code=409, detail="Circuit breaker is already closed")
    now = utc_now()
    row.circuit_open = False
    row.circuit_last_reset_at = now
    row.circuit_last_reset_admin_id = admin.id
    row.circuit_reset_reason = payload.reason.strip()
    service = session.get(Service, service_id)
    write_audit(
        session,
        actor_admin_id=admin.id,
        action_type="RECOVERY_CIRCUIT_RESET",
        outcome="CLOSED",
        reason_code="administrator_manual_reset",
        service_id=service_id,
        target_snapshot=service_target_snapshot(service) if service else None,
        policy_version=row.version,
        incident_id=row.circuit_incident_id,
        execution_mode="AUTOMATIC",
    )
    session.add(
        Notification(
            incident_id=row.circuit_incident_id,
            notification_type="RECOVERY_CIRCUIT_RESET",
            severity="WARNING",
            title="Circuit breaker를 관리자가 해제했습니다",
            message=payload.reason.strip(),
        )
    )
    session.commit()
    session.refresh(row)
    return _policy_response(
        session,
        row,
        automatic_runtime_enabled=(
            request.app.state.settings.environment.value == "test"
            and request.app.state.settings.recovery_automatic_enabled
            and request.app.state.settings.recovery_executor_mode
            in {RecoveryExecutorMode.MOCK, RecoveryExecutorMode.LOOPBACK_FIXTURE}
        ),
    )


@router.post("/dry-run", response_model=RecoveryDecisionResponse)
def dry_run(
    payload: ActionRequestInput,
    request: Request,
    session: Session = Depends(get_session),
    admin: Admin = Depends(require_admin),
):
    _require_same_origin(request)
    if payload.mode is not ExecutionMode.DRY_RUN:
        raise HTTPException(status_code=400, detail="Dry Run endpoint only accepts DRY_RUN mode")
    service, policy, decision, health, incident = _decision(
        session, request, payload.service_id, payload.action.value, "DRY_RUN"
    )
    row = ActionRequest(
        service_id=service.id,
        target_snapshot=service_target_snapshot(service),
        dependency_fingerprint=dependency_fingerprint(session, service.id),
        action_type=payload.action.value,
        execution_mode="DRY_RUN",
        status="SIMULATED",
        policy_id=policy.id if policy else None,
        policy_version=policy.version if policy else None,
        incident_id=payload.incident_id or (incident.id if incident else None),
        request_admin_id=admin.id,
        idempotency_key=f"dry-run:{admin.id}:{service.id}:{payload.action.value}:{datetime.now(UTC).timestamp()}",
        result_code="NO_OPERATION",
        result_summary="Dry Run only; no service operation was attempted.",
        verification_state=health,
        completed_at=utc_now(),
    )
    session.add(row)
    session.flush()
    write_audit(
        session,
        actor_admin_id=admin.id,
        action_type=f"DRY_RUN_{payload.action.value}",
        outcome="SIMULATED" if decision.allowed else "BLOCKED",
        action_request=row,
        reason_code=decision.reasons[0] if decision.reasons else None,
    )
    session.commit()
    return _decision_response(
        service, policy, decision, health, payload.action, ExecutionMode.DRY_RUN
    )


@router.post("/actions", response_model=ActionRequestResponse, status_code=status.HTTP_201_CREATED)
def create_action(
    payload: ActionRequestInput,
    request: Request,
    response: Response,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    session: Session = Depends(get_session),
    admin: Admin = Depends(require_admin),
):
    _require_same_origin(request)
    if not idempotency_key or len(idempotency_key) < 16 or len(idempotency_key) > 128:
        raise HTTPException(
            status_code=400, detail="A 16–128 character Idempotency-Key is required"
        )
    existing = session.scalar(
        select(ActionRequest).where(ActionRequest.idempotency_key == idempotency_key)
    )
    if existing:
        if (existing.service_id, existing.action_type, existing.execution_mode) != (
            payload.service_id,
            payload.action.value,
            payload.mode.value,
        ):
            raise HTTPException(
                status_code=409, detail="Idempotency key was used for another action"
            )
        response.status_code = status.HTTP_200_OK
        return _action_response(existing)
    if payload.mode is ExecutionMode.DRY_RUN:
        raise HTTPException(status_code=400, detail="Use the dry-run endpoint for DRY_RUN mode")
    if payload.mode is ExecutionMode.AUTOMATIC:
        raise HTTPException(status_code=409, detail="Automatic recovery is disabled")
    _recent_reauth(request, session)
    service, policy, decision, _health, incident = _decision(
        session, request, payload.service_id, payload.action.value, payload.mode.value
    )
    status_value = "AWAITING_APPROVAL" if decision.allowed else "BLOCKED"
    row = ActionRequest(
        service_id=service.id,
        target_snapshot=service_target_snapshot(service),
        dependency_fingerprint=dependency_fingerprint(session, service.id),
        action_type=payload.action.value,
        execution_mode=payload.mode.value,
        status=status_value,
        policy_id=policy.id if policy else None,
        policy_version=policy.version if policy else None,
        incident_id=payload.incident_id or (incident.id if incident else None),
        request_admin_id=admin.id,
        requested_at=utc_now(),
        approval_expires_at=utc_now()
        + timedelta(minutes=request.app.state.settings.recovery_approval_ttl_minutes)
        if decision.allowed
        else None,
        result_code=None if decision.allowed else "POLICY_BLOCKED",
        result_summary="승인 대기" if decision.allowed else ";".join(decision.reasons)[:500],
        idempotency_key=idempotency_key,
    )
    session.add(row)
    try:
        session.flush()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(
            status_code=409, detail="An action is already active for this service"
        ) from exc
    if decision.allowed:
        _internal_notification(
            session,
            row,
            "RECOVERY_APPROVAL",
            "복구 작업 승인 요청",
            f"서비스 {service.id}의 {payload.action.value} 작업이 관리자 승인을 기다립니다.",
        )
    write_audit(
        session,
        actor_admin_id=admin.id,
        action_type=f"ACTION_REQUESTED_{payload.action.value}",
        outcome=status_value,
        action_request=row,
        reason_code=decision.reasons[0] if decision.reasons else None,
    )
    session.commit()
    session.refresh(row)
    return _action_response(row)


@router.get("/actions", response_model=dict)
def list_actions(
    status_filter: str | None = Query(default=None, alias="status"),
    service_id: str | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_session),
):
    query = select(ActionRequest)
    count_query = select(ActionRequest.id)
    if status_filter:
        query = query.where(ActionRequest.status == status_filter)
        count_query = count_query.where(ActionRequest.status == status_filter)
    if service_id:
        query = query.where(ActionRequest.service_id == service_id)
        count_query = count_query.where(ActionRequest.service_id == service_id)
    rows = list(
        session.scalars(
            query.order_by(ActionRequest.requested_at.desc()).limit(limit).offset(offset)
        )
    )
    return {
        "items": [_action_response(row) for row in rows],
        "total": len(list(session.scalars(count_query))),
        "limit": limit,
        "offset": offset,
    }


@router.get("/actions/{action_id}", response_model=ActionRequestResponse)
def get_action(action_id: str, session: Session = Depends(get_session)):
    row = session.get(ActionRequest, action_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Action request not found")
    return _action_response(row)


@router.get("/actions/{action_id}/attempts")
def list_attempts(action_id: str, session: Session = Depends(get_session)):
    if session.get(ActionRequest, action_id) is None:
        raise HTTPException(status_code=404, detail="Action request not found")
    rows = list(
        session.scalars(
            select(ActionAttempt)
            .where(ActionAttempt.action_request_id == action_id)
            .order_by(ActionAttempt.attempt_number)
        )
    )
    return {"items": rows}


@router.post("/actions/{action_id}/approve", response_model=ActionRequestResponse)
def approve_action(
    action_id: str,
    request: Request,
    session: Session = Depends(get_session),
    admin: Admin = Depends(require_admin),
):
    _require_same_origin(request)
    _recent_reauth(request, session)
    row = session.get(ActionRequest, action_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Action request not found")
    if row.status != "AWAITING_APPROVAL":
        raise HTTPException(status_code=409, detail="Action is not awaiting approval")
    now = utc_now()
    if row.approval_expires_at is None or row.approval_expires_at <= now:
        row.status = "EXPIRED"
        write_audit(
            session,
            actor_admin_id=admin.id,
            action_type="ACTION_APPROVAL_EXPIRED",
            outcome="EXPIRED",
            action_request=row,
            reason_code="approval_expired",
        )
        session.commit()
        raise HTTPException(status_code=409, detail="Approval request expired")
    service = _service_or_404(session, row.service_id)
    policy = session.get(RecoveryPolicy, row.policy_id) if row.policy_id else None
    if (
        not target_snapshot_matches(service, row.target_snapshot)
        or policy is None
        or policy.version != row.policy_version
    ):
        row.status = "BLOCKED"
        row.result_code = "APPROVAL_CONTEXT_CHANGED"
        write_audit(
            session,
            actor_admin_id=admin.id,
            action_type="ACTION_APPROVAL_BLOCKED",
            outcome="BLOCKED",
            action_request=row,
            reason_code="target_or_policy_changed",
        )
        session.commit()
        raise HTTPException(status_code=409, detail="Approved action context changed")
    _service, _policy, decision, _health, incident = _decision(
        session,
        request,
        row.service_id,
        row.action_type,
        row.execution_mode,
        ignore_action_id=row.id,
    )
    if not decision.allowed or (
        row.incident_id and (incident is None or incident.id != row.incident_id)
    ):
        row.status = "BLOCKED"
        row.result_code = "APPROVAL_REVALIDATION_FAILED"
        write_audit(
            session,
            actor_admin_id=admin.id,
            action_type="ACTION_APPROVAL_BLOCKED",
            outcome="BLOCKED",
            action_request=row,
            reason_code=decision.reasons[0] if decision.reasons else "incident_changed",
        )
        session.commit()
        raise HTTPException(status_code=409, detail="Action is no longer eligible")
    expires_at = now + timedelta(minutes=request.app.state.settings.recovery_approval_ttl_minutes)
    if not claim_action_approval(session, row.id, admin.id, now, expires_at):
        session.rollback()
        raise HTTPException(status_code=409, detail="Action approval was already consumed")
    session.refresh(row)
    approval = ActionApproval(
        action_request_id=row.id,
        admin_id=admin.id,
        approved_at=now,
        expires_at=expires_at,
        action_fingerprint=_fingerprint(row),
    )
    session.add(approval)
    write_audit(
        session,
        actor_admin_id=admin.id,
        action_type="ACTION_APPROVED",
        outcome="APPROVED",
        action_request=row,
    )
    session.commit()
    session.refresh(row)
    return _action_response(row)


@router.post("/actions/{action_id}/reject", response_model=ActionRequestResponse)
def reject_action(
    action_id: str,
    request: Request,
    session: Session = Depends(get_session),
    admin: Admin = Depends(require_admin),
):
    _require_same_origin(request)
    _recent_reauth(request, session)
    row = session.get(ActionRequest, action_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Action request not found")
    if row.status != "AWAITING_APPROVAL":
        raise HTTPException(status_code=409, detail="Action is not awaiting approval")
    row.status = "REJECTED"
    row.approver_admin_id = admin.id
    row.completed_at = utc_now()
    write_audit(
        session,
        actor_admin_id=admin.id,
        action_type="ACTION_REJECTED",
        outcome="REJECTED",
        action_request=row,
    )
    session.commit()
    session.refresh(row)
    return _action_response(row)


@router.post("/actions/{action_id}/cancel", response_model=ActionRequestResponse)
def cancel_action(
    action_id: str,
    request: Request,
    session: Session = Depends(get_session),
    admin: Admin = Depends(require_admin),
):
    _require_same_origin(request)
    _recent_reauth(request, session)
    row = session.get(ActionRequest, action_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Action request not found")
    if row.status not in {"AWAITING_APPROVAL", "APPROVED", "QUEUED"}:
        raise HTTPException(status_code=409, detail="Action can no longer be cancelled")
    row.status = "CANCELLED"
    row.completed_at = utc_now()
    write_audit(
        session,
        actor_admin_id=admin.id,
        action_type="ACTION_CANCELLED",
        outcome="CANCELLED",
        action_request=row,
    )
    session.commit()
    session.refresh(row)
    return _action_response(row)


@router.post("/actions/{action_id}/execute", response_model=ActionRequestResponse)
def execute_mock_action(
    action_id: str,
    request: Request,
    session: Session = Depends(get_session),
    admin: Admin = Depends(require_admin),
):
    _require_same_origin(request)
    _recent_reauth(request, session)
    if not _executor_available(request) or request.app.state.settings.environment.value != "test":
        raise HTTPException(status_code=409, detail="No recovery executor is configured")
    row = session.get(ActionRequest, action_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Action request not found")
    if row.status != "APPROVED":
        raise HTTPException(status_code=409, detail="Action is not approved")
    row.status = "QUEUED"
    write_audit(
        session,
        actor_admin_id=admin.id,
        action_type="RECOVERY_ACTION_QUEUED",
        outcome="QUEUED",
        action_request=row,
        reason_code="approved_action_enqueued",
    )
    session.commit()
    session.refresh(row)
    return _action_response(row)


@router.post("/actions/{action_id}/reconcile", response_model=ActionRequestResponse)
def reconcile_action(
    action_id: str,
    request: Request,
    session: Session = Depends(get_session),
    admin: Admin = Depends(require_admin),
):
    _require_same_origin(request)
    _recent_reauth(request, session)
    row = session.get(ActionRequest, action_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Action request not found")
    if row.status != "UNKNOWN_OUTCOME":
        raise HTTPException(status_code=409, detail="Action does not have an unknown outcome")
    service = _service_or_404(session, row.service_id)
    health, observation = service_health_state(session, service)
    if observation is None or row.started_at is None or observation.observed_at <= row.started_at:
        health = "UNKNOWN"
    row.verification_state = health
    row.result_summary = (
        "작업 이후 새 관측이 없습니다. 결과를 확정하지 않았습니다."
        if health == "UNKNOWN"
        else "대상 상태를 다시 관측했습니다. 실행 결과는 자동 확정하지 않았습니다."
    )
    write_audit(
        session,
        actor_admin_id=admin.id,
        action_type="ACTION_RECONCILED",
        outcome="UNKNOWN_OUTCOME",
        action_request=row,
        reason_code=(
            "no_post_action_observation" if health == "UNKNOWN" else f"observed_{health.casefold()}"
        ),
    )
    session.commit()
    session.refresh(row)
    return _action_response(row)


@router.get("/maintenance", response_model=dict)
def list_maintenance(
    service_id: str | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_session),
):
    query = select(MaintenanceWindow)
    if service_id:
        query = query.where(MaintenanceWindow.service_id == service_id)
    rows = list(
        session.scalars(
            query.order_by(MaintenanceWindow.starts_at.desc()).limit(limit).offset(offset)
        )
    )
    now = utc_now()
    items = [
        MaintenanceResponse.model_validate(row, from_attributes=True).model_copy(
            update={"active_now": row.enabled and row.starts_at <= now < row.ends_at}
        )
        for row in rows
    ]
    return {
        "items": items,
        "limit": limit,
        "offset": offset,
    }


@router.post(
    "/maintenance", response_model=MaintenanceResponse, status_code=status.HTTP_201_CREATED
)
def create_maintenance(
    service_id: str,
    payload: MaintenanceInput,
    request: Request,
    session: Session = Depends(get_session),
    admin: Admin = Depends(require_admin),
):
    _require_same_origin(request)
    _recent_reauth(request, session)
    service = _service_or_404(session, service_id)
    row = MaintenanceWindow(
        service_id=service.id,
        starts_at=payload.starts_at.astimezone(UTC),
        ends_at=payload.ends_at.astimezone(UTC),
        reason=payload.reason,
        created_by_admin_id=admin.id,
        suppress_alerts=payload.suppress_alerts,
    )
    session.add(row)
    session.flush()
    write_audit(
        session,
        actor_admin_id=admin.id,
        action_type="MAINTENANCE_CREATED",
        outcome="RECORDED",
        reason_code="maintenance_window",
    )
    session.commit()
    session.refresh(row)
    return MaintenanceResponse.model_validate(row, from_attributes=True).model_copy(
        update={"active_now": row.enabled and row.starts_at <= utc_now() < row.ends_at}
    )


@router.delete("/maintenance/{window_id}", status_code=status.HTTP_204_NO_CONTENT)
def end_maintenance(
    window_id: str,
    request: Request,
    session: Session = Depends(get_session),
    admin: Admin = Depends(require_admin),
):
    _require_same_origin(request)
    _recent_reauth(request, session)
    row = session.get(MaintenanceWindow, window_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Maintenance window not found")
    row.enabled = False
    write_audit(
        session,
        actor_admin_id=admin.id,
        action_type="MAINTENANCE_ENDED",
        outcome="RECORDED",
        reason_code="maintenance_disabled",
    )
    session.commit()
    return None


@router.get("/audit", response_model=dict)
def list_audit(
    service_id: str | None = None,
    action_type: str | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_session),
):
    query = select(AuditLog)
    if service_id:
        query = query.where(AuditLog.service_id == service_id)
    if action_type:
        query = query.where(AuditLog.action_type == action_type)
    rows = list(
        session.scalars(query.order_by(AuditLog.occurred_at.desc()).limit(limit).offset(offset))
    )
    return {
        "items": [AuditLogResponse.model_validate(row, from_attributes=True) for row in rows],
        "limit": limit,
        "offset": offset,
    }
