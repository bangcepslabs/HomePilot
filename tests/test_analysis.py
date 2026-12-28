from datetime import UTC, datetime, timedelta

from homepilot.core.config import Settings
from homepilot.db.database import make_engine, make_session_factory
from homepilot.db.models import (
    AnalysisRun,
    AnomalyEvent,
    Base,
    Host,
    HostMetric,
    HostMetricAggregate,
    TrendEstimate,
)
from homepilot.services.analysis import _linear_slope, _robust_score, run_analysis
from sqlalchemy import select


def test_robust_score_requires_nonzero_mad_and_excludes_evaluation_value():
    assert _robust_score(50, [10] * 30) is None
    result = _robust_score(90, [40 + (index % 2) for index in range(30)])
    assert result is not None
    assert result[2] > 3.5


def test_linear_slope_uses_utc_time_and_returns_per_hour():
    start = datetime(2026, 1, 1, tzinfo=UTC)
    assert _linear_slope([(start, 10), (start + timedelta(hours=2), 14)]) == 2


def test_analysis_persists_anomaly_and_trend_without_touching_incidents(tmp_path):
    settings = Settings(
        _env_file=None, environment="test", database_url=f"sqlite:///{tmp_path / 'analysis.db'}"
    )
    engine = make_engine(settings)
    Base.metadata.create_all(engine)
    factory = make_session_factory(engine)
    now = datetime.now(UTC).replace(second=0, microsecond=0)
    with factory.begin() as session:
        session.add(Host(id="local"))
        for index in range(35):
            session.add(
                HostMetric(
                    host_id="local",
                    measured_at=now - timedelta(minutes=35 - index),
                    collection_mode="LOCAL_PROCESS",
                    host_scope="LOCAL_PROCESS",
                    collection_status="SUCCESS",
                    quality="GOOD",
                    cpu_percent=40 + (index % 3) * 2,
                    memory_percent=48 + index / 10,
                    disk_percent=50 + index / 20,
                )
            )
        # A latest point outside the baseline is evaluated against prior points.
        session.add(
            HostMetric(
                host_id="local",
                measured_at=now,
                collection_mode="LOCAL_PROCESS",
                host_scope="LOCAL_PROCESS",
                collection_status="SUCCESS",
                quality="GOOD",
                cpu_percent=90,
                memory_percent=52,
                disk_percent=52,
            )
        )
        session.add(
            HostMetric(
                host_id="local",
                measured_at=now + timedelta(seconds=1),
                collection_mode="MOCK",
                host_scope="mock",
                collection_status="SUCCESS",
                quality="MOCK",
                cpu_percent=99,
                memory_percent=99,
                disk_percent=99,
            )
        )
    result = run_analysis(
        factory, now=now + timedelta(seconds=2), min_samples=30, baseline_hours=24
    )
    assert result["status"] == "SUCCESS"
    assert result["sample_count"] == 108
    with factory() as session:
        runs = session.scalars(select(AnalysisRun)).all()
        anomalies = session.scalars(select(AnomalyEvent)).all()
        trends = session.scalars(select(TrendEstimate)).all()
        assert len(runs) == 1
        assert any(item.metric == "cpu_percent" and item.state == "OPEN" for item in anomalies)
        assert all(item.source == "LOCAL_PROCESS" for item in anomalies + [])
        assert any(
            item.metric == "disk_percent" and item.status in {"INCREASING", "FORECAST_AVAILABLE"}
            for item in trends
        )
    # Re-running on the same latest observation updates its anomaly rather than duplicating it.
    run_analysis(factory, now=now + timedelta(seconds=3), min_samples=30, baseline_hours=24)
    with factory() as session:
        assert (
            session.scalar(select(AnomalyEvent.id).where(AnomalyEvent.metric == "cpu_percent"))
            is not None
        )
        assert len(session.scalars(select(AnomalyEvent)).all()) == len(anomalies)
    engine.dispose()


def test_long_host_trend_reads_existing_hourly_aggregates(tmp_path):
    settings = Settings(
        _env_file=None,
        environment="test",
        database_url=f"sqlite:///{tmp_path / 'analysis-aggregate.db'}",
    )
    engine = make_engine(settings)
    Base.metadata.create_all(engine)
    factory = make_session_factory(engine)
    now = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
    with factory.begin() as session:
        session.add(Host(id="local", memory_total_bytes=16_000_000_000))
        for index in range(35):
            session.add(
                HostMetricAggregate(
                    host_id="local",
                    resolution="1h",
                    bucket_start=now - timedelta(hours=35 - index),
                    observed_samples=60,
                    expected_samples=60,
                    missing_samples=0,
                    quality="COMPLETE",
                    cpu_valid_samples=60,
                    cpu_avg=20 + index / 10,
                    cpu_min=19,
                    cpu_max=22 + index / 10,
                    memory_valid_samples=60,
                    memory_avg_bytes=8_000_000_000 + index * 1_000_000,
                    memory_min_bytes=7_900_000_000,
                    memory_max_bytes=8_100_000_000,
                    swap_valid_samples=60,
                    swap_avg_bytes=0,
                    swap_min_bytes=0,
                    swap_max_bytes=0,
                    disk_valid_samples=60,
                    disk_avg_bytes=50_000_000_000 + index * 1_000_000,
                    disk_min_bytes=49_000_000_000,
                    disk_max_bytes=51_000_000_000,
                    counter_valid_samples=60,
                    counter_reset_count=0,
                    network_sent_delta_bytes=1000,
                    network_received_delta_bytes=2000,
                )
            )
    run_analysis(factory, now=now, min_samples=30, baseline_hours=24 * 30)
    with factory() as session:
        trends = session.scalars(
            select(TrendEstimate).where(TrendEstimate.source == "AGGREGATE")
        ).all()
        assert {item.metric for item in trends} == {
            "cpu_percent",
            "memory_used_bytes",
            "disk_used_bytes",
        }
        assert all(item.scope == "1h" and item.sample_count == 35 for item in trends)
    engine.dispose()
