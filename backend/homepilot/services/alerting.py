"""Alert evaluation and a small SQLite-backed notification outbox."""

import http.client
import ipaddress
import json
import logging
import socket
import urllib.error
import urllib.request
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from urllib.parse import quote, urlsplit

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from homepilot.core.config import Settings
from homepilot.db.models import (
    AlertRule,
    AlertRuleState,
    HostMetric,
    Incident,
    MaintenanceWindow,
    Notification,
    NotificationChannel,
    NotificationDelivery,
    Service,
    ServiceEvent,
    ServiceObservation,
    utc_now,
)
from homepilot.services.worker_heartbeat import touch_worker_heartbeat

logger = logging.getLogger(__name__)
MAX_DELIVERY_ATTEMPTS = 5


def _condition(rule: AlertRule, session: Session, settings: Settings, now: datetime):
    """Return (level, observed value, data timestamp, cause); None means unknown."""
    if rule.rule_type in {"CPU", "MEMORY", "DISK", "COLLECTOR", "DATA_FRESHNESS"}:
        metric = session.scalar(
            select(HostMetric)
            .where(HostMetric.host_id == (rule.target_id or settings.observed_host_id))
            .order_by(HostMetric.measured_at.desc())
            .limit(1)
        )
        if metric is None:
            return None
        freshness_limit = max(30, settings.collection_interval_seconds * 3)
        stale = (now - metric.measured_at).total_seconds() > freshness_limit
        if rule.rule_type == "DATA_FRESHNESS":
            return (
                "CRITICAL" if stale else "OK",
                None,
                now if stale else metric.measured_at,
                "Host metric is stale",
            )
        if rule.rule_type == "COLLECTOR":
            level = "CRITICAL" if stale or metric.collection_status != "SUCCESS" else "OK"
            return (
                level,
                None,
                now if stale else metric.measured_at,
                "Host collector is unavailable" if level != "OK" else "Host collector is available",
            )
        if (
            stale
            or metric.quality not in {"GOOD", "PARTIAL", "MOCK"}
            or metric.collection_status != "SUCCESS"
        ):
            return None
        value = {
            "CPU": metric.cpu_percent,
            "MEMORY": metric.memory_percent,
            "DISK": metric.disk_percent,
        }[rule.rule_type]
        if value is None:
            return None
        level = (
            "CRITICAL"
            if rule.critical_threshold is not None and value >= rule.critical_threshold
            else "WARNING"
            if rule.warning_threshold is not None and value >= rule.warning_threshold
            else "OK"
        )
        return level, value, metric.measured_at, f"{rule.rule_type} measured {value:.1f}%"

    if not rule.target_id:
        return None
    service = session.get(Service, rule.target_id)
    if service is None or not service.enabled:
        return None
    observation = session.scalar(
        select(ServiceObservation)
        .where(ServiceObservation.service_id == service.id)
        .order_by(ServiceObservation.observed_at.desc())
        .limit(1)
    )
    if observation is None:
        return None
    age = (now - observation.observed_at).total_seconds()
    stale = age > max(60, service.check_interval_seconds * 3)
    if rule.rule_type == "DATA_FRESHNESS":
        return (
            "CRITICAL" if stale else "OK",
            age,
            now if stale else observation.observed_at,
            "Service observation is stale",
        )
    if stale or observation.quality in {
        "UNKNOWN",
        "STALE",
        "UNAVAILABLE",
        "NOT_CONFIGURED",
        "UNOBSERVED",
    }:
        return None
    if rule.rule_type == "SERVICE_HEALTH":
        level = (
            "CRITICAL"
            if observation.health_state in {"UNHEALTHY", "OFFLINE"}
            else "WARNING"
            if observation.health_state == "DEGRADED"
            else "OK"
            if observation.health_state == "HEALTHY"
            else None
        )
        return (
            (level, None, observation.observed_at, f"Service health is {observation.health_state}")
            if level
            else None
        )
    if rule.rule_type == "SERVICE_EXECUTION":
        level = (
            "CRITICAL"
            if observation.execution_state in {"STOPPED", "EXITED", "FAILED"}
            else "OK"
            if observation.execution_state in {"RUNNING", "STARTED"}
            else None
        )
        return (
            (
                level,
                None,
                observation.observed_at,
                f"Service execution is {observation.execution_state}",
            )
            if level
            else None
        )
    if rule.rule_type == "RESPONSE_TIME":
        if observation.response_ms is None:
            return None
        level = (
            "CRITICAL"
            if rule.critical_threshold is not None
            and observation.response_ms >= rule.critical_threshold
            else "WARNING"
            if rule.warning_threshold is not None
            and observation.response_ms >= rule.warning_threshold
            else "OK"
        )
        return (
            level,
            observation.response_ms,
            observation.observed_at,
            f"Response time measured {observation.response_ms:.1f} ms",
        )
    if rule.rule_type == "TASK_FAILURE":
        level = (
            "CRITICAL"
            if observation.task_state == "FAILED"
            else "OK"
            if observation.task_state in {"SUCCESS", "IDLE", "RUNNING"}
            else None
        )
        return (level, None, observation.observed_at, "Service task failed") if level else None
    return None


def _queue_notification(
    session: Session, incident: Incident, kind: str, channel_ids: list[str]
) -> None:
    # Maintenance suppresses notifications only. Rule evaluation and incident
    # state continue so recovery remains visible and auditable.
    now = utc_now()
    if incident.target_type == "SERVICE" and incident.target_id:
        suppressed = session.scalar(
            select(MaintenanceWindow.id)
            .where(
                MaintenanceWindow.service_id == incident.target_id,
                MaintenanceWindow.enabled.is_(True),
                MaintenanceWindow.suppress_alerts.is_(True),
                MaintenanceWindow.starts_at <= now,
                MaintenanceWindow.ends_at > now,
            )
            .limit(1)
        )
        if suppressed is not None:
            return
    severity = incident.severity if kind == "TRIGGERED" else "INFO"
    title = f"{kind}: {incident.rule_name}"
    message = (
        f"{incident.target_type} {incident.target_id or incident.target_key}: {incident.cause}"
    )
    notification = Notification(
        incident_id=incident.id,
        notification_type=kind,
        severity=severity,
        title=title[:160],
        message=message[:1000],
    )
    session.add(notification)
    session.flush()
    query = select(NotificationChannel).where(NotificationChannel.enabled.is_(True))
    if channel_ids:
        query = query.where(NotificationChannel.id.in_(channel_ids))
    else:
        query = query.where(NotificationChannel.channel_type == "IN_APP")
    channels = list(session.scalars(query))
    for channel in channels:
        session.add(NotificationDelivery(notification_id=notification.id, channel_id=channel.id))


def evaluate_rules(session_factory, settings: Settings, now: datetime | None = None) -> int:
    """Evaluate only newly stored observations; unknown data never becomes healthy/zero."""
    now = now or utc_now()
    changed = 0
    with session_factory.begin() as session:
        rules = list(session.scalars(select(AlertRule).where(AlertRule.enabled.is_(True))))
        for rule in rules:
            result = _condition(rule, session, settings, now)
            if result is None:
                continue
            level, value, data_at, cause = result
            target_key = rule.target_id or settings.observed_host_id
            state = session.scalar(
                select(AlertRuleState).where(
                    AlertRuleState.rule_id == rule.id, AlertRuleState.target_key == target_key
                )
            )
            if state is None:
                state = AlertRuleState(rule_id=rule.id, target_key=target_key)
                session.add(state)
                session.flush()
            if state.last_data_at is not None and data_at <= state.last_data_at:
                continue
            if state.last_data_at is not None and (
                data_at - state.last_data_at
            ).total_seconds() > max(60, settings.collection_interval_seconds * 3):
                # Do not count an unobserved gap as continuous time above a threshold.
                state.condition_level = "OK"
                state.breach_started_at = None
                state.consecutive_breaches = 0
                state.consecutive_recoveries = 0
            state.last_data_at = data_at
            state.last_evaluated_at = now
            active = session.scalar(
                select(Incident).where(
                    Incident.rule_id == rule.id,
                    Incident.target_key == target_key,
                    Incident.status != "RESOLVED",
                )
            )
            if level in {"WARNING", "CRITICAL"}:
                if state.condition_level == "OK":
                    state.breach_started_at = data_at
                    state.consecutive_breaches = 0
                state.condition_level = level
                state.consecutive_breaches += 1
                state.consecutive_recoveries = 0
                duration_seconds = (
                    rule.critical_duration_seconds if level == "CRITICAL" else rule.duration_seconds
                )
                duration_met = (
                    state.breach_started_at is not None
                    and (data_at - state.breach_started_at).total_seconds() >= duration_seconds
                )
                samples_met = state.consecutive_breaches >= rule.consecutive_failures
                if not duration_met or not samples_met:
                    continue
                if active is None:
                    active = Incident(
                        rule_id=rule.id,
                        rule_name=rule.name,
                        target_type=rule.target_type,
                        target_id=rule.target_id,
                        target_key=target_key,
                        status="OPEN",
                        severity=level,
                        first_seen_at=data_at,
                        last_observed_at=data_at,
                        observed_value=value,
                        cause=cause,
                    )
                    session.add(active)
                    session.flush()
                    _queue_notification(session, active, "TRIGGERED", rule.channel_ids)
                    state.last_notification_at = now
                    changed += 1
                    if rule.target_type == "SERVICE":
                        session.add(
                            ServiceEvent(
                                service_id=rule.target_id,
                                event_type="INCIDENT_OPENED",
                                new_state=level,
                                occurred_at=now,
                                source="ALERT_ENGINE",
                            )
                        )
                else:
                    active.last_observed_at = data_at
                    active.observed_value = value
                    active.cause = cause
                    if active.severity != level:
                        active.severity = level
                        if (
                            state.last_notification_at is None
                            or (now - state.last_notification_at).total_seconds()
                            >= rule.cooldown_seconds
                        ):
                            _queue_notification(session, active, "ESCALATED", rule.channel_ids)
                            state.last_notification_at = now
                        changed += 1
                    elif (
                        state.last_notification_at is None
                        or (now - state.last_notification_at).total_seconds()
                        >= rule.cooldown_seconds
                    ):
                        _queue_notification(session, active, "REMINDER", rule.channel_ids)
                        state.last_notification_at = now
                continue
            state.condition_level = "OK"
            state.consecutive_breaches = 0
            state.breach_started_at = None
            if active is not None:
                state.consecutive_recoveries += 1
                if state.consecutive_recoveries >= rule.recovery_successes:
                    active.status = "RESOLVED"
                    active.resolved_at = data_at
                    active.closure_reason = "RECOVERED"
                    _queue_notification(session, active, "RECOVERED", rule.channel_ids)
                    state.consecutive_recoveries = 0
                    changed += 1
                    if rule.target_type == "SERVICE":
                        session.add(
                            ServiceEvent(
                                service_id=rule.target_id,
                                event_type="INCIDENT_RESOLVED",
                                previous_state=active.severity,
                                new_state="HEALTHY",
                                occurred_at=now,
                                source="ALERT_ENGINE",
                            )
                        )
            else:
                state.consecutive_recoveries = 0
    return changed


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _validate_ntfy_url(url: str, settings: Settings) -> tuple[str, str, str]:
    parsed = urlsplit(url)
    host = (parsed.hostname or "").casefold()
    if (
        parsed.scheme != "https"
        or not host
        or parsed.username
        or parsed.password
        or parsed.port not in (None, 443)
    ):
        raise ValueError("ntfy requires a credential-free HTTPS URL on port 443")
    allowed_public = {name.casefold() for name in settings.notification_allowed_hosts}
    allowed_private = {name.casefold() for name in settings.notification_allowed_private_hosts}
    if host not in allowed_public | allowed_private:
        raise ValueError("ntfy host is not allowlisted")
    addresses = {answer[4][0] for answer in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)}
    if not addresses:
        raise ValueError("ntfy host did not resolve")
    private_is_explicit = host in allowed_private
    for address in addresses:
        ip = ipaddress.ip_address(address)
        if (
            ip.is_loopback
            or ip.is_link_local
            or ip.is_multicast
            or ip.is_unspecified
            or ip.is_reserved
        ):
            raise ValueError("ntfy host resolves to a blocked address")
        if not ip.is_global and not private_is_explicit:
            raise ValueError(
                "ntfy host resolves to a private address without private-host approval"
            )
    # Pin the connection to the checked address to prevent DNS rebinding before connect.
    return url.rstrip("/"), host, sorted(addresses)[0]


def validate_ntfy_configuration(url: str, settings: Settings) -> str:
    parsed = urlsplit(url)
    host = (parsed.hostname or "").casefold()
    allowed = {
        name.casefold()
        for name in settings.notification_allowed_hosts
        + settings.notification_allowed_private_hosts
    }
    if (
        parsed.scheme != "https"
        or not host
        or parsed.username
        or parsed.password
        or parsed.port not in (None, 443)
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("ntfy URL must be credential-free HTTPS on port 443 without a query")
    if host not in allowed:
        raise ValueError("ntfy host must be explicitly allowlisted")
    return url.rstrip("/")


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, host: str, address: str, timeout: float):
        super().__init__(host, port=443, timeout=timeout)
        self._address = address

    def connect(self):
        raw = socket.create_connection((self._address, 443), self.timeout)
        self.sock = self._context.wrap_socket(raw, server_hostname=self.host)


def _send_delivery(
    channel: NotificationChannel, notification: Notification, settings: Settings
) -> tuple[bool, int | None, str | None, int | None]:
    """Send one delivery with redirects disabled and bounded payload/time."""
    try:
        if channel.channel_type != "IN_APP" and not settings.external_notifications_enabled:
            raise ValueError("external notification sending is disabled")
        if channel.channel_type == "TELEGRAM":
            if not settings.telegram_bot_token or not settings.telegram_chat_id:
                raise ValueError("Telegram credentials are not configured")
            token = settings.telegram_bot_token.get_secret_value()
            url = f"https://api.telegram.org/bot{token}/sendMessage"
            body = json.dumps(
                {
                    "chat_id": settings.telegram_chat_id.get_secret_value(),
                    "text": f"{notification.title}\n{notification.message}",
                }
            ).encode()
            request = urllib.request.Request(
                url, data=body, headers={"Content-Type": "application/json"}, method="POST"
            )
        elif channel.channel_type == "NTFY":
            base, host, address = _validate_ntfy_url(
                str(channel.config.get("server_url", "")), settings
            )
            topic = str(channel.config.get("topic", ""))
            if (
                not topic
                or len(topic) > 128
                or any(
                    ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-"
                    for ch in topic
                )
            ):
                raise ValueError("ntfy topic is invalid")
            headers = {
                "Title": notification.title,
                "Priority": "urgent" if notification.severity == "CRITICAL" else "default",
                "Content-Type": "text/plain; charset=utf-8",
            }
            if settings.ntfy_token:
                headers["Authorization"] = f"Bearer {settings.ntfy_token.get_secret_value()}"
            parsed = urlsplit(base)
            path = f"{parsed.path.rstrip('/')}/{quote(topic, safe='')}"
            connection = _PinnedHTTPSConnection(host, address, 5)
            try:
                connection.request(
                    "POST", path, body=notification.message.encode()[:4096], headers=headers
                )
                response = connection.getresponse()
                response.read(1024)
                return 200 <= response.status < 300, response.status, None, None
            finally:
                connection.close()
        else:
            return True, 200, None, None
        opener = urllib.request.build_opener(_NoRedirect)
        with opener.open(request, timeout=5) as response:
            return 200 <= response.status < 300, response.status, None, None
    except urllib.error.HTTPError as exc:
        retry_after = None
        if exc.code == 429:
            try:
                retry_after = min(3600, max(1, int(exc.headers.get("Retry-After", "1"))))
            except (TypeError, ValueError):
                try:
                    retry_at = parsedate_to_datetime(exc.headers.get("Retry-After", ""))
                    if retry_at.tzinfo is None:
                        retry_at = retry_at.replace(tzinfo=UTC)
                    retry_after = min(3600, max(1, int((retry_at - utc_now()).total_seconds())))
                except (TypeError, ValueError, OverflowError):
                    retry_after = 60
        return False, exc.code, "http_error", retry_after
    except TimeoutError:
        return False, None, "timeout", None
    except Exception as exc:
        return False, None, type(exc).__name__, None


def process_delivery_queue(session_factory, settings: Settings, now: datetime | None = None) -> int:
    """Claim a bounded batch; retries stop after five attempts and back off exponentially."""
    now = now or utc_now()
    completed = 0
    with session_factory.begin() as session:
        rows = list(
            session.scalars(
                select(NotificationDelivery)
                .where(
                    NotificationDelivery.status.in_(["PENDING", "FAILED"]),
                    NotificationDelivery.next_attempt_at <= now,
                    NotificationDelivery.attempts < MAX_DELIVERY_ATTEMPTS,
                )
                .order_by(NotificationDelivery.created_at)
                .limit(10)
            )
        )
        payloads = []
        since = now - timedelta(seconds=60)
        global_count = (
            session.scalar(
                select(func.count())
                .select_from(NotificationDelivery)
                .where(NotificationDelivery.last_attempt_at >= since)
            )
            or 0
        )
        channel_counts: dict[str, int] = {}
        for row in rows:
            notification = session.get(Notification, row.notification_id)
            channel = session.get(NotificationChannel, row.channel_id)
            if notification is None or channel is None or not channel.enabled:
                row.status = "FAILED"
                row.last_error = "channel_unavailable"
                row.next_attempt_at = now + timedelta(days=3650)
                continue
            if channel.channel_type != "IN_APP" and not settings.external_notifications_enabled:
                row.status = "FAILED"
                row.last_error = "external_notifications_disabled"
                row.next_attempt_at = now + timedelta(days=3650)
                continue
            if channel.id not in channel_counts:
                channel_counts[channel.id] = (
                    session.scalar(
                        select(func.count())
                        .select_from(NotificationDelivery)
                        .where(
                            NotificationDelivery.channel_id == channel.id,
                            NotificationDelivery.last_attempt_at >= since,
                        )
                    )
                    or 0
                )
            if (
                global_count >= settings.notification_global_limit_per_minute
                or channel_counts[channel.id] >= settings.notification_channel_limit_per_minute
            ):
                continue
            row.status = "SENDING"
            row.attempts += 1
            row.last_attempt_at = now
            global_count += 1
            channel_counts[channel.id] += 1
            payloads.append((row.id, channel, notification, row.attempts))
    for delivery_id, channel, notification, attempt in payloads:
        ok, status_code, error_type, retry_after = _send_delivery(channel, notification, settings)
        with session_factory.begin() as session:
            delivery = session.get(NotificationDelivery, delivery_id)
            if delivery is None:
                continue
            if ok:
                delivery.status = "SENT"
                delivery.sent_at = now
                delivery.last_error = None
                completed += 1
            else:
                delivery.status = "FAILED"
                delivery.last_error = f"{error_type or 'http_error'}:{status_code or 'none'}"[:128]
                delay = retry_after or min(3600, 2 ** min(attempt, 10))
                delivery.next_attempt_at = now + timedelta(seconds=delay)
                if attempt >= MAX_DELIVERY_ATTEMPTS:
                    delivery.next_attempt_at = now + timedelta(days=3650)
    return completed


def recover_inflight_deliveries(session_factory) -> int:
    """A worker crash may replay a sent HTTP request because remote exactly-once is impossible."""
    with session_factory.begin() as session:
        rows = list(
            session.scalars(
                select(NotificationDelivery).where(NotificationDelivery.status == "SENDING")
            )
        )
        for row in rows:
            row.status = "PENDING"
        return len(rows)


def ensure_default_channels(session_factory) -> None:
    with session_factory.begin() as session:
        exists = session.scalar(
            select(NotificationChannel.id)
            .where(NotificationChannel.channel_type == "IN_APP")
            .limit(1)
        )
        if exists is None:
            session.add(
                NotificationChannel(
                    name="HomePilot 내부 알림", channel_type="IN_APP", enabled=True, config={}
                )
            )


def ensure_default_rules(session_factory, now: datetime | None = None) -> None:
    now = now or utc_now()
    defaults = (
        ("호스트 CPU 사용률", "CPU", 80.0, 95.0, 300, 180, 1),
        ("호스트 메모리 사용률", "MEMORY", 85.0, 95.0, 300, 180, 1),
        ("호스트 디스크 사용률", "DISK", 85.0, 95.0, 0, 0, 1),
    )
    with session_factory.begin() as session:
        count = session.scalar(select(AlertRule.id).where(AlertRule.target_type == "HOST").limit(1))
        if count is None:
            for (
                name,
                kind,
                warning,
                critical,
                warning_duration,
                critical_duration,
                samples,
            ) in defaults:
                session.add(
                    AlertRule(
                        name=name,
                        rule_type=kind,
                        target_type="HOST",
                        target_id=None,
                        enabled=True,
                        warning_threshold=warning,
                        critical_threshold=critical,
                        duration_seconds=warning_duration,
                        critical_duration_seconds=critical_duration,
                        consecutive_failures=samples,
                        recovery_successes=2,
                        cooldown_seconds=300,
                        channel_ids=[],
                        created_at=now,
                        updated_at=now,
                    )
                )
        enabled_services = list(session.scalars(select(Service).where(Service.enabled.is_(True))))
        for service in enabled_services:
            exists = session.scalar(
                select(AlertRule.id)
                .where(
                    AlertRule.rule_type == "SERVICE_HEALTH",
                    AlertRule.target_type == "SERVICE",
                    AlertRule.target_id == service.id,
                )
                .limit(1)
            )
            if exists is None:
                session.add(
                    AlertRule(
                        name=f"{service.name} Health 상태",
                        rule_type="SERVICE_HEALTH",
                        target_type="SERVICE",
                        target_id=service.id,
                        enabled=True,
                        consecutive_failures=service.failure_threshold,
                        recovery_successes=service.recovery_threshold,
                        cooldown_seconds=300,
                        channel_ids=[],
                        created_at=now,
                        updated_at=now,
                    )
                )


async def alert_loop(app) -> None:
    import asyncio

    while True:
        touch_worker_heartbeat(app, "alert_engine")
        try:
            await asyncio.to_thread(evaluate_rules, app.state.session_factory, app.state.settings)
            await asyncio.to_thread(
                process_delivery_queue, app.state.session_factory, app.state.settings
            )
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.error("alert evaluation failed", extra={"error_type": type(exc).__name__})
        await asyncio.sleep(2)
