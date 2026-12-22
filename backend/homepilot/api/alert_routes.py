from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from homepilot.api.alert_schemas import (
    AlertRuleInput,
    AlertRuleResponse,
    ChannelInput,
    ChannelResponse,
    DeliveryResponse,
    IncidentAcknowledge,
    IncidentListResponse,
    IncidentResponse,
    NotificationListResponse,
    NotificationResponse,
)
from homepilot.api.routes import _require_same_origin
from homepilot.core.auth import get_session, require_admin
from homepilot.db.models import (
    AlertRule,
    Incident,
    Notification,
    NotificationChannel,
    NotificationDelivery,
    utc_now,
)
from homepilot.services.alerting import validate_ntfy_configuration

router = APIRouter(prefix="/api/v1", dependencies=[Depends(require_admin)])


def _rule(row: AlertRule) -> AlertRuleResponse:
    return AlertRuleResponse.model_validate(row, from_attributes=True)


def _channel(row: NotificationChannel) -> ChannelResponse:
    return ChannelResponse(
        id=row.id,
        name=row.name,
        channel_type=row.channel_type,
        enabled=row.enabled,
        config={
            "server_url": row.config.get("server_url"),
            "topic_configured": bool(row.config.get("topic")),
        }
        if row.channel_type == "NTFY"
        else {},
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


@router.get("/alert-rules", response_model=list[AlertRuleResponse])
def list_rules(session: Session = Depends(get_session)):
    return [_rule(row) for row in session.scalars(select(AlertRule).order_by(AlertRule.name))]


@router.post("/alert-rules", response_model=AlertRuleResponse, status_code=status.HTTP_201_CREATED)
def create_rule(payload: AlertRuleInput, request: Request, session: Session = Depends(get_session)):
    _require_same_origin(request)
    row = AlertRule(**payload.model_dump())
    session.add(row)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail="Alert rule could not be created") from exc
    session.refresh(row)
    return _rule(row)


@router.put("/alert-rules/{rule_id}", response_model=AlertRuleResponse)
def update_rule(
    rule_id: str, payload: AlertRuleInput, request: Request, session: Session = Depends(get_session)
):
    _require_same_origin(request)
    row = session.get(AlertRule, rule_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Alert rule not found")
    for key, value in payload.model_dump().items():
        setattr(row, key, value)
    row.updated_at = utc_now()
    session.commit()
    session.refresh(row)
    return _rule(row)


@router.delete("/alert-rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_rule(rule_id: str, request: Request, session: Session = Depends(get_session)):
    _require_same_origin(request)
    row = session.get(AlertRule, rule_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Alert rule not found")
    session.delete(row)
    session.commit()
    return None


@router.get("/incidents", response_model=IncidentListResponse)
def list_incidents(
    status_filter: str | None = Query(
        default=None, alias="status", pattern=r"^(OPEN|ACKNOWLEDGED|RESOLVED)$"
    ),
    severity: str | None = Query(default=None, pattern=r"^(INFO|WARNING|CRITICAL)$"),
    target_id: str | None = Query(default=None, max_length=128),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_session),
):
    query = select(Incident)
    count_query = select(func.count()).select_from(Incident)
    filters = []
    if status_filter:
        filters.append(Incident.status == status_filter)
    if severity:
        filters.append(Incident.severity == severity)
    if target_id:
        filters.append(Incident.target_id == target_id)
    query = query.where(*filters)
    count_query = count_query.where(*filters)
    rows = session.scalars(
        query.order_by(Incident.first_seen_at.desc()).offset(offset).limit(limit)
    )
    return {
        "items": list(rows),
        "total": session.scalar(count_query) or 0,
        "limit": limit,
        "offset": offset,
    }


@router.post("/incidents/{incident_id}/acknowledge", response_model=IncidentResponse)
def acknowledge_incident(
    incident_id: str,
    payload: IncidentAcknowledge,
    request: Request,
    session: Session = Depends(get_session),
):
    _require_same_origin(request)
    row = session.get(Incident, incident_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    if row.status == "RESOLVED":
        raise HTTPException(status_code=409, detail="Resolved incidents cannot be acknowledged")
    row.status = "ACKNOWLEDGED"
    row.acknowledgement_note = payload.note
    session.commit()
    session.refresh(row)
    return row


@router.get("/incidents/{incident_id}", response_model=IncidentResponse)
def incident_detail(incident_id: str, session: Session = Depends(get_session)):
    row = session.get(Incident, incident_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    return row


@router.get("/notifications", response_model=NotificationListResponse)
def list_notifications(
    unread_only: bool = False,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_session),
):
    query = select(Notification)
    count_query = select(func.count()).select_from(Notification)
    if unread_only:
        query = query.where(Notification.read_at.is_(None))
        count_query = count_query.where(Notification.read_at.is_(None))
    rows = list(
        session.scalars(query.order_by(Notification.created_at.desc()).offset(offset).limit(limit))
    )
    return {
        "items": rows,
        "total": session.scalar(count_query) or 0,
        "unread_count": session.scalar(
            select(func.count()).select_from(Notification).where(Notification.read_at.is_(None))
        )
        or 0,
        "limit": limit,
        "offset": offset,
    }


@router.post("/notifications/{notification_id}/read", response_model=NotificationResponse)
def mark_read(notification_id: str, request: Request, session: Session = Depends(get_session)):
    _require_same_origin(request)
    row = session.get(Notification, notification_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Notification not found")
    row.read_at = row.read_at or datetime.now(UTC)
    session.commit()
    session.refresh(row)
    return row


@router.post("/notifications/read-all")
def mark_all_read(request: Request, session: Session = Depends(get_session)):
    _require_same_origin(request)
    result = session.execute(
        update(Notification).where(Notification.read_at.is_(None)).values(read_at=utc_now())
    )
    session.commit()
    return {"updated": result.rowcount or 0}


@router.get("/notification-channels", response_model=list[ChannelResponse])
def list_channels(session: Session = Depends(get_session)):
    return [
        _channel(row)
        for row in session.scalars(
            select(NotificationChannel).order_by(NotificationChannel.created_at)
        )
    ]


@router.post(
    "/notification-channels", response_model=ChannelResponse, status_code=status.HTTP_201_CREATED
)
def create_channel(
    payload: ChannelInput, request: Request, session: Session = Depends(get_session)
):
    _require_same_origin(request)
    if payload.channel_type == "IN_APP":
        raise HTTPException(
            status_code=422, detail="The built-in in-app channel cannot be duplicated"
        )
    if payload.channel_type == "NTFY":
        if not payload.topic:
            raise HTTPException(status_code=422, detail="ntfy channel requires topic")
        try:
            payload.server_url = validate_ntfy_configuration(
                payload.server_url or "", request.app.state.settings
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="ntfy host is not allowed") from exc
    row = NotificationChannel(
        name=payload.name,
        channel_type=payload.channel_type,
        enabled=payload.enabled,
        config={"server_url": payload.server_url, "topic": payload.topic}
        if payload.channel_type == "NTFY"
        else {},
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return _channel(row)


@router.put("/notification-channels/{channel_id}", response_model=ChannelResponse)
def update_channel(
    channel_id: str,
    payload: ChannelInput,
    request: Request,
    session: Session = Depends(get_session),
):
    _require_same_origin(request)
    row = session.get(NotificationChannel, channel_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Notification channel not found")
    if row.channel_type != payload.channel_type:
        raise HTTPException(status_code=422, detail="Channel type cannot be changed")
    if payload.channel_type == "NTFY":
        try:
            payload.server_url = validate_ntfy_configuration(
                payload.server_url or "", request.app.state.settings
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="ntfy host is not allowed") from exc
    row.name = payload.name
    row.enabled = payload.enabled
    if payload.channel_type == "NTFY":
        row.config = {
            "server_url": payload.server_url,
            "topic": payload.topic or row.config.get("topic"),
        }
    else:
        row.config = {}
    row.updated_at = utc_now()
    session.commit()
    session.refresh(row)
    return _channel(row)


@router.delete("/notification-channels/{channel_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_channel(channel_id: str, request: Request, session: Session = Depends(get_session)):
    _require_same_origin(request)
    row = session.get(NotificationChannel, channel_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Notification channel not found")
    if row.channel_type == "IN_APP":
        raise HTTPException(status_code=409, detail="Built-in in-app channel cannot be deleted")
    row.enabled = False
    session.commit()
    return None


@router.post("/notification-channels/{channel_id}/test")
def test_channel(channel_id: str, request: Request, session: Session = Depends(get_session)):
    _require_same_origin(request)
    row = session.get(NotificationChannel, channel_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Notification channel not found")
    # Tests are queued like other deliveries and never reveal credentials.
    now = utc_now()
    notification = Notification(
        notification_type="TEST",
        severity="INFO",
        title="HomePilot 테스트 알림",
        message="알림 채널 연결 테스트입니다.",
    )
    session.add(notification)
    session.flush()
    session.add(NotificationDelivery(notification_id=notification.id, channel_id=row.id))
    session.commit()
    return {"status": "QUEUED", "notification_id": notification.id, "created_at": now}


@router.get("/notification-deliveries", response_model=list[DeliveryResponse])
def list_deliveries(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_session),
):
    return list(
        session.scalars(
            select(NotificationDelivery)
            .order_by(NotificationDelivery.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
    )
