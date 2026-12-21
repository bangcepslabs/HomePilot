"""Idempotent UTC rollups for host gauge and cumulative-counter metrics."""

from __future__ import annotations

import math
from collections import defaultdict
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert

from homepilot.core.config import Settings
from homepilot.db.models import Host, HostMetric, HostMetricAggregate, utc_now

RESOLUTIONS = {"5m": 300, "1h": 3600, "1d": 86400}


def _floor(moment: datetime, seconds: int) -> datetime:
    timestamp = math.floor(moment.astimezone(UTC).timestamp() / seconds) * seconds
    return datetime.fromtimestamp(timestamp, UTC)


def _ceil(moment: datetime, seconds: int) -> datetime:
    floored = _floor(moment, seconds)
    return floored if floored == moment.astimezone(UTC) else floored + timedelta(seconds=seconds)


def _stats(
    values: list[int | float],
) -> tuple[int, float | None, int | float | None, int | float | None]:
    if not values:
        return 0, None, None, None
    return len(values), sum(values) / len(values), min(values), max(values)


def _quality(observed: int, expected: int, valid_gauges: int) -> str:
    if observed == 0:
        return "MISSING"
    return "COMPLETE" if observed >= expected and valid_gauges == observed else "PARTIAL"


def _raw_record(
    host_id: str,
    bucket: datetime,
    rows: list[HostMetric],
    expected: int,
    deltas: dict[datetime, list[int | None]],
) -> dict:
    cpu = [row.cpu_percent for row in rows if row.cpu_percent is not None]
    memory = [row.memory_used_bytes for row in rows if row.memory_used_bytes is not None]
    swap = [row.swap_used_bytes for row in rows if row.swap_used_bytes is not None]
    disk = [row.disk_used_bytes for row in rows if row.disk_used_bytes is not None]
    cpu_count, cpu_avg, cpu_min, cpu_max = _stats(cpu)
    memory_count, memory_avg, memory_min, memory_max = _stats(memory)
    swap_count, swap_avg, swap_min, swap_max = _stats(swap)
    disk_count, disk_avg, disk_min, disk_max = _stats(disk)
    counter_pairs = deltas.get(bucket, [])
    valid_counters = [pair for pair in counter_pairs if pair[0] is not None and pair[1] is not None]
    resets = sum(pair[0] is None or pair[1] is None for pair in counter_pairs)
    observed = len(rows)
    return {
        "host_id": host_id,
        "resolution": "5m",
        "bucket_start": bucket,
        "observed_samples": observed,
        "expected_samples": expected,
        "missing_samples": max(0, expected - observed),
        "quality": _quality(observed, expected, min(cpu_count, memory_count, disk_count)),
        "cpu_valid_samples": cpu_count,
        "cpu_avg": cpu_avg,
        "cpu_min": cpu_min,
        "cpu_max": cpu_max,
        "memory_valid_samples": memory_count,
        "memory_avg_bytes": memory_avg,
        "memory_min_bytes": memory_min,
        "memory_max_bytes": memory_max,
        "swap_valid_samples": swap_count,
        "swap_avg_bytes": swap_avg,
        "swap_min_bytes": swap_min,
        "swap_max_bytes": swap_max,
        "disk_valid_samples": disk_count,
        "disk_avg_bytes": disk_avg,
        "disk_min_bytes": disk_min,
        "disk_max_bytes": disk_max,
        "counter_valid_samples": len(valid_counters),
        "counter_reset_count": resets,
        "network_sent_delta_bytes": sum(pair[0] for pair in valid_counters)
        if valid_counters
        else None,
        "network_received_delta_bytes": sum(pair[1] for pair in valid_counters)
        if valid_counters
        else None,
    }


def _weighted(children: list[HostMetricAggregate], stem: str):
    pairs = [
        (
            getattr(child, f"{stem}_avg" if stem == "cpu" else f"{stem}_avg_bytes"),
            getattr(child, f"{stem}_valid_samples"),
        )
        for child in children
    ]
    valid = [(value, count) for value, count in pairs if value is not None and count > 0]
    count = sum(sample_count for _, sample_count in valid)
    avg = sum(value * sample_count for value, sample_count in valid) / count if count else None
    min_field = f"{stem}_min" if stem == "cpu" else f"{stem}_min_bytes"
    max_field = f"{stem}_max" if stem == "cpu" else f"{stem}_max_bytes"
    mins = [
        getattr(child, min_field) for child in children if getattr(child, min_field) is not None
    ]
    maxs = [
        getattr(child, max_field) for child in children if getattr(child, max_field) is not None
    ]
    return count, avg, min(mins) if mins else None, max(maxs) if maxs else None


def _child_record(
    host_id: str,
    resolution: str,
    bucket: datetime,
    children: list[HostMetricAggregate],
    expected: int,
) -> dict:
    cpu = _weighted(children, "cpu")
    memory = _weighted(children, "memory")
    swap = _weighted(children, "swap")
    disk = _weighted(children, "disk")
    observed = sum(child.observed_samples for child in children)
    counter_count = sum(child.counter_valid_samples for child in children)
    resets = sum(child.counter_reset_count for child in children)
    sent_values = [
        child.network_sent_delta_bytes
        for child in children
        if child.network_sent_delta_bytes is not None
    ]
    received_values = [
        child.network_received_delta_bytes
        for child in children
        if child.network_received_delta_bytes is not None
    ]
    quality = _quality(observed, expected, min(cpu[0], memory[0], disk[0]))
    return {
        "host_id": host_id,
        "resolution": resolution,
        "bucket_start": bucket,
        "observed_samples": observed,
        "expected_samples": expected,
        "missing_samples": max(0, expected - observed),
        "quality": quality,
        "cpu_valid_samples": cpu[0],
        "cpu_avg": cpu[1],
        "cpu_min": cpu[2],
        "cpu_max": cpu[3],
        "memory_valid_samples": memory[0],
        "memory_avg_bytes": memory[1],
        "memory_min_bytes": memory[2],
        "memory_max_bytes": memory[3],
        "swap_valid_samples": swap[0],
        "swap_avg_bytes": swap[1],
        "swap_min_bytes": swap[2],
        "swap_max_bytes": swap[3],
        "disk_valid_samples": disk[0],
        "disk_avg_bytes": disk[1],
        "disk_min_bytes": disk[2],
        "disk_max_bytes": disk[3],
        "counter_valid_samples": counter_count,
        "counter_reset_count": resets,
        "network_sent_delta_bytes": sum(sent_values) if sent_values else None,
        "network_received_delta_bytes": sum(received_values) if received_values else None,
    }


def _upsert(session, records: list[dict]) -> None:
    if not records:
        return
    statement = insert(HostMetricAggregate).values(records)
    excluded = statement.excluded
    mutable = [
        column.name
        for column in HostMetricAggregate.__table__.columns
        if column.name not in {"host_id", "resolution", "bucket_start"}
    ]
    session.execute(
        statement.on_conflict_do_update(
            index_elements=["host_id", "resolution", "bucket_start"],
            set_={name: getattr(excluded, name) for name in mutable},
        )
    )


def _changed_records(existing_rows: list[HostMetricAggregate], records: list[dict]) -> list[dict]:
    existing = {row.bucket_start: row for row in existing_rows}
    changed = []
    for record in records:
        row = existing.get(record["bucket_start"])
        if row is None or any(
            getattr(row, key) != value
            for key, value in record.items()
            if key not in {"host_id", "resolution", "bucket_start"}
        ):
            changed.append(record)
    return changed


def aggregate_host_metrics(session_factory, settings: Settings, now: datetime | None = None) -> int:
    """Roll up complete buckets. Re-running replaces the same bucket keys safely."""
    now = (now or utc_now()).astimezone(UTC)
    inserted = 0
    with session_factory.begin() as session:
        hosts = list(session.scalars(select(Host)))
        for host in hosts:
            cutoff = now - timedelta(days=settings.history_retention_days)
            start = max(
                _floor(cutoff, RESOLUTIONS["5m"]),
                _ceil(host.first_seen_at, RESOLUTIONS["5m"]),
            )
            end = _floor(now, RESOLUTIONS["5m"])
            if start >= end:
                continue
            existing = list(
                session.scalars(
                    select(HostMetricAggregate).where(
                        HostMetricAggregate.host_id == host.id,
                        HostMetricAggregate.resolution == "5m",
                        HostMetricAggregate.bucket_start >= start,
                        HostMetricAggregate.bucket_start < end,
                    )
                )
            )
            rows = list(
                session.scalars(
                    select(HostMetric)
                    .where(
                        HostMetric.host_id == host.id,
                        HostMetric.measured_at
                        >= start - timedelta(seconds=settings.history_interval_seconds),
                        HostMetric.measured_at < end,
                    )
                    .order_by(HostMetric.measured_at)
                )
            )
            buckets: dict[datetime, list[HostMetric]] = defaultdict(list)
            deltas: dict[datetime, list[int | None]] = defaultdict(list)
            previous = None
            for row in rows:
                bucket = _floor(row.measured_at, RESOLUTIONS["5m"])
                if bucket < start:
                    previous = row
                    continue
                buckets[bucket].append(row)
                if previous is not None:
                    sent, received = row.network_bytes_sent, row.network_bytes_received
                    old_sent, old_received = (
                        previous.network_bytes_sent,
                        previous.network_bytes_received,
                    )
                    if (
                        sent is not None
                        and received is not None
                        and old_sent is not None
                        and old_received is not None
                    ):
                        deltas[bucket].append(
                            (
                                sent - old_sent if sent >= old_sent else None,
                                received - old_received if received >= old_received else None,
                            )
                        )
                previous = row
            expected = max(1, math.ceil(RESOLUTIONS["5m"] / settings.history_interval_seconds))
            records = []
            bucket = start
            while bucket < end:
                records.append(
                    _raw_record(host.id, bucket, buckets.get(bucket, []), expected, deltas)
                )
                bucket += timedelta(seconds=RESOLUTIONS["5m"])
            records = _changed_records(existing, records)
            _upsert(session, records)
            inserted += len(records)
            if records:
                session.expire_all()

            for child_resolution, parent_resolution in (("5m", "1h"), ("1h", "1d")):
                child_seconds, parent_seconds = (
                    RESOLUTIONS[child_resolution],
                    RESOLUTIONS[parent_resolution],
                )
                retention_days = (
                    settings.aggregate_5m_retention_days
                    if child_resolution == "5m"
                    else settings.aggregate_1h_retention_days
                )
                child_start = _floor(
                    max(host.first_seen_at, now - timedelta(days=retention_days)), child_seconds
                )
                parent_end = _floor(now, parent_seconds)
                parent_start = _floor(child_start, parent_seconds)
                existing_parent = list(
                    session.scalars(
                        select(HostMetricAggregate).where(
                            HostMetricAggregate.host_id == host.id,
                            HostMetricAggregate.resolution == parent_resolution,
                            HostMetricAggregate.bucket_start >= parent_start,
                            HostMetricAggregate.bucket_start < parent_end,
                        )
                    )
                )
                children = list(
                    session.scalars(
                        select(HostMetricAggregate)
                        .where(
                            HostMetricAggregate.host_id == host.id,
                            HostMetricAggregate.resolution == child_resolution,
                            HostMetricAggregate.bucket_start >= child_start,
                            HostMetricAggregate.bucket_start < parent_end,
                        )
                        .order_by(HostMetricAggregate.bucket_start)
                    )
                )
                grouped: dict[datetime, list[HostMetricAggregate]] = defaultdict(list)
                for child in children:
                    grouped[_floor(child.bucket_start, parent_seconds)].append(child)
                expected_parent = max(
                    1, math.ceil(parent_seconds / settings.history_interval_seconds)
                )
                records = []
                bucket = parent_start
                while bucket < parent_end:
                    records.append(
                        _child_record(
                            host.id,
                            parent_resolution,
                            bucket,
                            grouped.get(bucket, []),
                            expected_parent,
                        )
                    )
                    bucket += timedelta(seconds=parent_seconds)
                records = _changed_records(existing_parent, records)
                _upsert(session, records)
                inserted += len(records)
                if records:
                    session.expire_all()
    return inserted
