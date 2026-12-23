from datetime import UTC, datetime, timedelta

import pytest
from homepilot.core.config import Settings
from homepilot.db.database import make_engine, make_session_factory
from homepilot.db.models import (
    Admin,
    AlertRule,
    Base,
    Host,
    HostMetric,
    Incident,
    MaintenanceWindow,
    Notification,
    NotificationChannel,
    NotificationDelivery,
    Service,
)
from homepilot.services.alerting import (
    _queue_notification,
    _send_delivery,
    _validate_ntfy_url,
    ensure_default_channels,
    evaluate_rules,
    process_delivery_queue,
    recover_inflight_deliveries,
)
from sqlalchemy import select


@pytest.fixture
def alert_db(tmp_path):
    settings = Settings(
        _env_file=None, environment="test", database_url=f"sqlite:///{tmp_path / 'alerts.db'}"
    )
    engine = make_engine(settings)
    Base.metadata.create_all(engine)
    factory = make_session_factory(engine)
    with factory.begin() as session:
        session.add(Host(id="local"))
    ensure_default_channels(factory)
    try:
        yield settings, factory
    finally:
        engine.dispose()


def _metric(measured_at: datetime, cpu: float, memory: float = 50, disk: float = 50):
    return HostMetric(
        host_id="local",
        measured_at=measured_at,
        collection_mode="LOCAL_PROCESS",
        host_scope="LOCAL_PROCESS",
        collection_status="SUCCESS",
        quality="GOOD",
        cpu_percent=cpu,
        memory_percent=memory,
        disk_percent=disk,
    )


def test_duration_deduplication_acknowledgement_and_recovery(alert_db):
    settings, factory = alert_db
    start = datetime(2026, 12, 22, tzinfo=UTC)
    with factory.begin() as session:
        rule = AlertRule(
            id="cpu-rule",
            name="CPU high",
            rule_type="CPU",
            target_type="HOST",
            warning_threshold=80,
            critical_threshold=95,
            duration_seconds=120,
            critical_duration_seconds=120,
            consecutive_failures=1,
            recovery_successes=2,
            cooldown_seconds=300,
            channel_ids=[],
        )
        session.add(rule)
        session.add(_metric(start, 97))
    assert evaluate_rules(factory, settings, start) == 0
    with factory.begin() as session:
        session.add(_metric(start + timedelta(minutes=1), 98))
    assert evaluate_rules(factory, settings, start + timedelta(minutes=1)) == 0
    with factory.begin() as session:
        session.add(_metric(start + timedelta(minutes=2), 96))
    assert evaluate_rules(factory, settings, start + timedelta(minutes=2)) == 1
    assert evaluate_rules(factory, settings, start + timedelta(minutes=2)) == 0
    with factory() as session:
        incident = session.scalar(select(Incident))
        assert (
            incident is not None and incident.status == "OPEN" and incident.severity == "CRITICAL"
        )
        assert session.scalar(
            select(Notification).where(Notification.notification_type == "TRIGGERED")
        )

    with factory.begin() as session:
        session.add(_metric(start + timedelta(minutes=3), 40))
    assert evaluate_rules(factory, settings, start + timedelta(minutes=3)) == 0
    with factory.begin() as session:
        session.add(_metric(start + timedelta(minutes=4), 41))
    assert evaluate_rules(factory, settings, start + timedelta(minutes=4)) == 1
    with factory() as session:
        incident = session.scalar(select(Incident))
        assert incident.status == "RESOLVED"
        assert incident.closure_reason == "RECOVERED"
        assert session.scalar(
            select(Notification).where(Notification.notification_type == "RECOVERED")
        )


def test_unknown_and_missing_metric_are_not_treated_as_zero_or_healthy(alert_db):
    settings, factory = alert_db
    with factory.begin() as session:
        session.add(
            AlertRule(
                id="cpu",
                name="CPU",
                rule_type="CPU",
                target_type="HOST",
                warning_threshold=80,
                critical_threshold=95,
            )
        )
        session.add(
            AlertRule(id="fresh", name="Freshness", rule_type="DATA_FRESHNESS", target_type="HOST")
        )
        session.add(
            HostMetric(
                host_id="local",
                measured_at=datetime(2026, 12, 22, tzinfo=UTC),
                collection_mode="LOCAL_PROCESS",
                host_scope="LOCAL_PROCESS",
                collection_status="SUCCESS",
                quality="UNAVAILABLE",
                cpu_percent=None,
                memory_percent=None,
                disk_percent=None,
            )
        )
    assert evaluate_rules(factory, settings, datetime(2026, 12, 22, tzinfo=UTC)) == 0
    with factory() as session:
        assert session.scalar(select(Incident)) is None


def test_maintenance_suppresses_notifications_without_mutating_incident(alert_db):
    _, factory = alert_db
    now = datetime.now(UTC)
    with factory.begin() as session:
        session.add(
            Service(
                id="fixture-service",
                name="Fixture",
                service_type="APPLICATION",
                adapter_type="HTTP",
                host_id="local",
                target_url="http://127.0.0.1/health",
            )
        )
        session.add(Admin(id="fixture-admin", username="fixture", password_hash="unused"))
        session.flush()
        incident = Incident(
            id="fixture-incident",
            rule_name="Fixture health",
            target_type="SERVICE",
            target_id="fixture-service",
            target_key="fixture-service",
            status="OPEN",
            severity="CRITICAL",
            first_seen_at=now,
            last_observed_at=now,
            cause="fixture failure",
        )
        session.add(incident)
        session.flush()
        session.add(
            MaintenanceWindow(
                service_id="fixture-service",
                starts_at=now - timedelta(minutes=1),
                ends_at=now + timedelta(minutes=10),
                reason="isolated test maintenance",
                created_by_admin_id="fixture-admin",
                suppress_alerts=True,
            )
        )
        session.flush()
        _queue_notification(session, incident, "TRIGGERED", [])
    with factory() as session:
        assert session.get(Incident, "fixture-incident").status == "OPEN"
        assert session.scalar(select(Notification)) is None


def test_outbox_recovery_is_bounded_and_does_not_store_channel_secrets(alert_db):
    _, factory = alert_db
    with factory.begin() as session:
        channel = NotificationChannel(
            id="tg", name="Telegram", channel_type="TELEGRAM", enabled=True, config={}
        )
        notification = Notification(
            id="n1", notification_type="TEST", severity="INFO", title="test", message="safe"
        )
        session.add_all([channel, notification])
        session.flush()
        session.add(
            NotificationDelivery(
                notification_id=notification.id, channel_id=channel.id, status="SENDING", attempts=1
            )
        )
    assert recover_inflight_deliveries(factory) == 1
    with factory() as session:
        delivery = session.scalar(select(NotificationDelivery))
        assert delivery.status == "PENDING"
        assert "token" not in str(session.get(NotificationChannel, "tg").config).casefold()


def test_ntfy_url_requires_allowlisted_host_and_rejects_loopback(alert_db, monkeypatch):
    settings, _ = alert_db
    settings.notification_allowed_hosts = ["notify.example"]
    monkeypatch.setattr(
        "homepilot.services.alerting.socket.getaddrinfo",
        lambda *_args, **_kwargs: [(None, None, None, None, ("127.0.0.1", 443))],
    )
    with pytest.raises(ValueError, match="blocked address"):
        _validate_ntfy_url("https://notify.example", settings)


def test_telegram_429_retry_after_is_preserved_without_logging_token(alert_db, monkeypatch):
    settings, _ = alert_db
    settings = Settings(
        _env_file=None,
        environment="test",
        database_url=settings.database_url,
        telegram_bot_token="x" * 45,
        telegram_chat_id="fixture-chat",
        external_notifications_enabled=True,
    )

    class FakeOpener:
        def open(self, _request, timeout):
            assert timeout == 5
            raise __import__("urllib.error").error.HTTPError(
                "https://api.telegram.org/", 429, "limited", {"Retry-After": "37"}, None
            )

    monkeypatch.setattr(
        "homepilot.services.alerting.urllib.request.build_opener", lambda *_args: FakeOpener()
    )
    result = _send_delivery(
        NotificationChannel(
            id="tg", name="Telegram", channel_type="TELEGRAM", enabled=True, config={}
        ),
        Notification(
            id="n", notification_type="TEST", severity="INFO", title="test", message="safe"
        ),
        settings,
    )
    assert result == (False, 429, "http_error", 37)


def test_telegram_payload_uses_isolated_local_mock_http_server(alert_db, monkeypatch):
    import threading
    from http.client import HTTPConnection
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    settings, _ = alert_db
    settings = Settings(
        _env_file=None,
        environment="test",
        database_url=settings.database_url,
        telegram_bot_token="x" * 45,
        telegram_chat_id="fixture-chat",
        external_notifications_enabled=True,
    )
    received: list[tuple[str, bytes]] = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("Content-Length", "0")))
            received.append((self.path, body))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"ok":true}')

        def log_message(self, _format, *_args):
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    class LocalOnlyOpener:
        def open(self, request, timeout):
            assert timeout == 5
            connection = HTTPConnection("127.0.0.1", server.server_port, timeout=timeout)
            connection.request(
                "POST",
                "/mock-telegram",
                body=request.data,
                headers={"Content-Type": "application/json"},
            )
            return connection.getresponse()

    monkeypatch.setattr(
        "homepilot.services.alerting.urllib.request.build_opener", lambda *_args: LocalOnlyOpener()
    )
    try:
        result = _send_delivery(
            NotificationChannel(
                id="tg", name="Telegram", channel_type="TELEGRAM", enabled=True, config={}
            ),
            Notification(
                id="n", notification_type="TEST", severity="INFO", title="Fixture", message="safe"
            ),
            settings,
        )
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)

    assert result == (True, 200, None, None)
    expected_body = b'{"chat_id": "fixture-chat", "text": "Fixture\\nsafe"}'
    assert received == [("/mock-telegram", expected_body)]


def test_notification_outbox_obeys_global_and_channel_limits(alert_db, monkeypatch):
    settings, factory = alert_db
    settings.notification_global_limit_per_minute = 1
    settings.notification_channel_limit_per_minute = 1
    settings.external_notifications_enabled = True
    now = datetime(2026, 12, 22, tzinfo=UTC)
    with factory.begin() as session:
        notification = Notification(
            id="limit-test", notification_type="TEST", severity="INFO", title="test", message="safe"
        )
        channel_a = NotificationChannel(
            id="a", name="A", channel_type="TELEGRAM", enabled=True, config={}
        )
        channel_b = NotificationChannel(
            id="b", name="B", channel_type="NTFY", enabled=True, config={}
        )
        session.add_all([notification, channel_a, channel_b])
        session.flush()
        session.add_all(
            [
                NotificationDelivery(
                    notification_id=notification.id,
                    channel_id=channel_a.id,
                    created_at=now,
                    next_attempt_at=now,
                ),
                NotificationDelivery(
                    notification_id=notification.id,
                    channel_id=channel_b.id,
                    created_at=now,
                    next_attempt_at=now,
                ),
            ]
        )
    sent: list[str] = []

    def fake_send(channel, _notification, _settings):
        sent.append(channel.id)
        return True, 200, None, None

    monkeypatch.setattr("homepilot.services.alerting._send_delivery", fake_send)
    assert process_delivery_queue(factory, settings, now) == 1
    assert process_delivery_queue(factory, settings, now) == 0
    assert len(sent) == 1
    assert process_delivery_queue(factory, settings, now + timedelta(seconds=61)) == 1
    assert len(sent) == 2


def test_delivery_queue_schedules_bounded_429_retry(alert_db, monkeypatch):
    settings, factory = alert_db
    settings.external_notifications_enabled = True
    now = datetime(2026, 12, 22, tzinfo=UTC)
    with factory.begin() as session:
        session.add(
            NotificationChannel(
                id="retry-channel", name="fixture", channel_type="TELEGRAM", enabled=True
            )
        )
        session.add(
            Notification(
                id="retry-notification",
                notification_type="TEST",
                severity="INFO",
                title="fixture",
                message="safe",
            )
        )
        session.flush()
        session.add(
            NotificationDelivery(
                notification_id="retry-notification",
                channel_id="retry-channel",
                next_attempt_at=now,
            )
        )

    monkeypatch.setattr(
        "homepilot.services.alerting._send_delivery",
        lambda *_args: (False, 429, "http_error", 37),
    )
    assert process_delivery_queue(factory, settings, now) == 0
    with factory() as session:
        delivery = session.scalar(select(NotificationDelivery))
        assert delivery.status == "FAILED"
        assert delivery.attempts == 1
        assert delivery.next_attempt_at == now + timedelta(seconds=37)
        assert delivery.last_error == "http_error:429"


def test_ntfy_configuration_needs_explicit_exact_host_allowlist(alert_db):
    settings, _ = alert_db
    settings.notification_allowed_hosts = ["notify.example"]
    from homepilot.services.alerting import validate_ntfy_configuration

    assert (
        validate_ntfy_configuration("https://notify.example/base", settings)
        == "https://notify.example/base"
    )
    for url in [
        "http://notify.example",
        "https://attacker.example",
        "https://user:secret@notify.example",
        "https://notify.example?token=secret",
        "https://notify.example:8443",
    ]:
        with pytest.raises(ValueError):
            validate_ntfy_configuration(url, settings)
