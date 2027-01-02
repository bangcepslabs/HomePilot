"""Manual 90-minute GitHub-hosted container soak; never connects to a user daemon."""

from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

import psutil
from fastapi.testclient import TestClient
from homepilot.core.auth import hash_password
from homepilot.core.config import Settings
from homepilot.db.models import Admin, HostMetric, HostMetricAggregate, Service, ServiceEvent
from homepilot.main import create_app
from homepilot.services.aggregation import aggregate_host_metrics
from sqlalchemy import func, select, text


def run(*args: str) -> str:
    return subprocess.run(
        ["docker", *args], check=True, capture_output=True, text=True, timeout=60
    ).stdout.strip()


def percentile(values: list[float], percentile_value: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = min(len(ordered) - 1, round((len(ordered) - 1) * percentile_value / 100))
    return ordered[index]


def stats_for(names: list[str]) -> dict:
    output = run("stats", "--no-stream", "--format", "{{json .}}", *names)
    result = {}
    for line in output.splitlines():
        row = json.loads(line)
        result[row["Name"]] = {"cpu": row["CPUPerc"], "memory": row["MemUsage"]}
    return result


def memory_bytes(value: str) -> int:
    match = re.fullmatch(r"\s*([0-9]+(?:\.[0-9]+)?)\s*([A-Za-z]+)\s*", value)
    if match is None:
        raise ValueError("invalid docker stats memory value")
    amount, unit = match.groups()
    scale = {
        "B": 1,
        "kB": 1000,
        "MB": 1000**2,
        "GB": 1000**3,
        "KiB": 1024,
        "MiB": 1024**2,
        "GiB": 1024**3,
    }.get(unit)
    if scale is None:
        raise ValueError("unknown docker stats memory unit")
    return int(float(amount) * scale)


def collector_ready(port: int) -> bool:
    try:
        with urlopen(f"http://127.0.0.1:{port}/ready", timeout=1) as response:
            return response.status == 200
    except (URLError, TimeoutError, OSError):
        return False


def gateway_ready(port: int) -> bool:
    try:
        with urlopen(f"http://127.0.0.1:{port}/ready", timeout=1) as response:
            return response.status == 200 and json.load(response).get("status") == "ready"
    except (URLError, TimeoutError, OSError, ValueError):
        return False


def wait_for_container_state(client, container_name: str, state: str, timeout: float = 30) -> dict:
    """Wait for the collector's next cached projection of a Docker state change."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        response = client.get("/api/v1/docker/containers")
        if response.status_code == 200:
            items = response.json().get("items", [])
            match = next(
                (
                    item
                    for item in items
                    if item.get("container_name") == container_name
                    and item.get("execution_state") == state
                ),
                None,
            )
            if match is not None:
                return match
        time.sleep(0.25)
    raise TimeoutError(f"container state {state} was not observed")


def record_collector_state(evidence: dict, phase: dict, payload: dict, sampled_at: str) -> None:
    source = payload.get("source") or "UNKNOWN"
    quality = payload.get("quality") or "UNKNOWN"
    state_key = f"{source}:{quality}"
    counts = phase.setdefault("collector_state_counts", {})
    counts[state_key] = counts.get(state_key, 0) + 1
    if source == "DOCKER_COLLECTOR" and quality == "OBSERVED":
        return
    evidence["collector_errors"] += 1
    error_samples = evidence["collector_error_samples"]
    if len(error_samples) < 100:
        error_samples.append(
            {
                "at": sampled_at,
                "services": phase["services"],
                "source": source,
                "quality": quality,
                "observed_at": payload.get("observed_at"),
                "age_seconds": payload.get("age_seconds"),
            }
        )


def stop_process(process: subprocess.Popen | None) -> None:
    if process is not None and process.poll() is None:
        process.terminate()
        process.wait(timeout=5)


def write_evidence(evidence: dict) -> None:
    output = Path(os.environ.get("HOMEPILOT_EVIDENCE_PATH", "artifacts/soak-results.json"))
    output.parent.mkdir(parents=True, exist_ok=True)
    content = json.dumps(evidence, indent=2)
    output.write_text(content, encoding="utf-8")
    output.with_suffix(".md").write_text(
        "# HomePilot soak result\n\n```json\n" + content + "\n```\n", encoding="utf-8"
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("smoke", "full"), required=True)
    args = parser.parse_args()
    if args.mode == "smoke":
        subprocess.run([sys.executable, "scripts/ci_docker_integration.py"], check=True)
        return

    run_id = secrets.token_hex(5)
    project = f"homepilot-soak-{run_id}"
    names: list[str] = []
    token = secrets.token_urlsafe(32)
    gateway_token = secrets.token_urlsafe(32)
    password = secrets.token_urlsafe(24)
    phase_specs = ((5, 15 * 60), (10, 15 * 60), (30, 60 * 60))
    evidence: dict = {
        "schema": 1,
        "mode": "full",
        "started_at": datetime.now(UTC).isoformat(),
        "planned_phases": [
            {"services": count, "duration_seconds": duration}
            for count, duration in phase_specs
        ],
        "phases": [],
        "samples": [],
        "collector_errors": 0,
        "collector_error_samples": [],
        "duplicate_logical_ids": 0,
    }
    collector = None
    gateway = None
    app = None
    with tempfile.TemporaryDirectory(prefix="homepilot-soak-") as temp_dir:
        data_dir = Path(temp_dir)
        port = 20000 + int(run_id[:3], 16) % 1000
        gateway_port = 21000 + int(run_id[3:6], 16) % 1000
        gateway_env = os.environ.copy()
        gateway_env.update(
            DOCKER_GATEWAY_TOKEN=gateway_token,
            DOCKER_GATEWAY_BIND_HOST="127.0.0.1",
            DOCKER_GATEWAY_BIND_PORT=str(gateway_port),
            DOCKER_SOCKET_PATH="/var/run/docker.sock",
            DOCKER_GATEWAY_ALLOW_UNIX_SOCKET_FOR_TESTS="1",
        )
        startup_stage = "docker_gateway"
        try:
            gateway_started = time.perf_counter()
            gateway = subprocess.Popen(
                [sys.executable, "-m", "homepilot.services.docker_gateway"],
                env=gateway_env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            gateway_deadline = time.monotonic() + 30
            while time.monotonic() < gateway_deadline:
                if gateway.poll() is not None:
                    raise RuntimeError("Docker Gateway exited before readiness")
                if gateway_ready(gateway_port):
                    break
                time.sleep(0.1)
            else:
                raise TimeoutError("Docker Gateway did not become ready")
            evidence["docker_gateway_startup_ready_ms"] = round(
                (time.perf_counter() - gateway_started) * 1000, 3
            )
            startup_stage = "docker_collector"
            collector_env = os.environ.copy()
            collector_env.update(
                DOCKER_COLLECTOR_TOKEN=token,
                DOCKER_COLLECTOR_BIND_HOST="127.0.0.1",
                DOCKER_COLLECTOR_BIND_PORT=str(port),
                DOCKER_GATEWAY_HOST="127.0.0.1",
                DOCKER_GATEWAY_PORT=str(gateway_port),
                DOCKER_GATEWAY_TOKEN=gateway_token,
            )
            collector_started = time.perf_counter()
            collector = subprocess.Popen(
                [sys.executable, "-m", "homepilot.services.docker_collector"],
                env=collector_env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            ready_deadline = time.monotonic() + 30
            while time.monotonic() < ready_deadline:
                if collector.poll() is not None:
                    raise RuntimeError("Docker Collector exited before readiness")
                if collector_ready(port):
                    break
                time.sleep(0.1)
            else:
                raise TimeoutError("Docker Collector did not become ready")
            evidence["collector_startup_ready_ms"] = round(
                (time.perf_counter() - collector_started) * 1000, 3
            )
        except BaseException as exc:
            stop_process(collector)
            stop_process(gateway)
            evidence["result"] = "failed"
            evidence["failure_stage"] = startup_stage
            evidence["failure_type"] = type(exc).__name__
            evidence["ended_at"] = datetime.now(UTC).isoformat()
            write_evidence(evidence)
            print(json.dumps(evidence, indent=2))
            raise
        settings = Settings(
            _env_file=None,
            environment="test",
            database_url=f"sqlite:///{data_dir / 'homepilot.db'}",
            data_directory=data_dir,
            host_id=f"soak-{run_id}",
            collection_mode="LOCAL_PROCESS",
            collection_interval_seconds=5,
            history_interval_seconds=60,
            docker_collector_url=f"http://127.0.0.1:{port}",
            docker_collector_token=token,
            session_cookie_secure=False,
        )
        app = create_app(settings, initialize_schema=True)
        process = psutil.Process()
        cpu_samples: list[float] = []
        ram_samples: list[int] = []
        api_ms: list[float] = []
        health_ms: list[float] = []
        container_cpu_totals: list[float] = []
        container_ram_totals: list[int] = []
        sample_period = 6
        tick = 0
        try:
            with TestClient(app) as client:
                with app.state.session_factory.begin() as session:
                    session.add(Admin(username="soak-admin", password_hash=hash_password(password)))
                    session.add(
                        Service(
                            id="soak-persistent-service",
                            name="Soak marker service",
                            service_type="CUSTOM",
                            host_id=settings.host_id,
                            adapter_type="MOCK",
                            enabled=False,
                        )
                    )
                    session.add(
                        ServiceEvent(
                            service_id="soak-persistent-service",
                            occurred_at=datetime.now(UTC),
                            event_type="SOAK_MARKER",
                            previous_state="UNKNOWN",
                            new_state="HEALTHY",
                            source="SOAK_TEST",
                        )
                    )
                login = client.post(
                    "/api/v1/auth/login",
                    json={"username": "soak-admin", "password": password},
                    headers={"Origin": "http://testserver"},
                )
                assert login.status_code == 200

                for target_count, duration in phase_specs:
                    while len(names) < target_count:
                        index = len(names)
                        name = f"hp-soak-{run_id}-{index:02d}"
                        run(
                            "run",
                            "--detach",
                            "--name",
                            name,
                            "--label",
                            f"com.docker.compose.project={project}",
                            "--label",
                            f"com.docker.compose.service=worker-{index:02d}",
                            "alpine:3.21@sha256:bc21487101ae47172509130ee1092cc273a831968d64b617776d1f69c81e42ab",
                            "sh",
                            "-c",
                            "while :; do sleep 1; done",
                        )
                        names.append(name)
                    readiness_started = time.perf_counter()
                    readiness_deadline = time.monotonic() + 60
                    first_api_ms = None
                    while time.monotonic() < readiness_deadline:
                        request_started = time.perf_counter()
                        response = client.get("/api/v1/docker/containers")
                        elapsed_ms = (time.perf_counter() - request_started) * 1000
                        payload = response.json()
                        items = [
                            item
                            for item in payload.get("items", [])
                            if item.get("compose_project") == project
                        ]
                        evidence["last_api_response"] = {
                            "status_code": response.status_code,
                            "duration_ms": round(elapsed_ms, 3),
                            "source": payload.get("source"),
                            "quality": payload.get("quality"),
                            "candidate_count": len(items),
                            "response_bytes": len(response.content),
                        }
                        if (
                            response.status_code == 200
                            and payload.get("source") == "DOCKER_COLLECTOR"
                            and payload.get("quality") == "OBSERVED"
                            and len(items) == target_count
                        ):
                            first_api_ms = elapsed_ms
                            break
                        time.sleep(0.25)
                    else:
                        raise TimeoutError(f"Docker candidates did not reach {target_count}")
                    phase_start = time.monotonic()
                    phase = {
                        "services": target_count,
                        "duration_seconds": duration,
                        "started_at": datetime.now(UTC).isoformat(),
                        "candidate_ready_ms": round(
                            (time.perf_counter() - readiness_started) * 1000, 3
                        ),
                        "first_api_ms": round(first_api_ms, 3),
                        "collector_state_counts": {},
                    }
                    while time.monotonic() - phase_start < duration:
                        tick += 1
                        started = time.perf_counter()
                        health = client.get("/health")
                        health_ms.append((time.perf_counter() - started) * 1000)
                        assert health.status_code == 200
                        started = time.perf_counter()
                        response = client.get("/api/v1/docker/containers")
                        api_ms.append((time.perf_counter() - started) * 1000)
                        assert response.status_code == 200
                        payload = response.json()
                        evidence["last_api_response"] = {
                            "status_code": response.status_code,
                            "duration_ms": round(api_ms[-1], 3),
                            "source": payload.get("source"),
                            "quality": payload.get("quality"),
                            "candidate_count": sum(
                                item.get("compose_project") == project
                                for item in payload.get("items", [])
                            ),
                            "response_bytes": len(response.content),
                        }
                        items = [
                            item
                            for item in payload["items"]
                            if item.get("compose_project") == project
                        ]
                        expected_ids = {item["logical_service_id"] for item in items}
                        evidence["duplicate_logical_ids"] += len(items) - len(expected_ids)
                        record_collector_state(
                            evidence, phase, payload, datetime.now(UTC).isoformat()
                        )
                        assert len(items) == target_count
                        cpu_samples.append(process.cpu_percent(interval=None))
                        ram_samples.append(process.memory_info().rss)
                        if tick % sample_period == 0:
                            container_stats = stats_for(names)
                            cpu_total = sum(
                                float(item["cpu"].removesuffix("%"))
                                for item in container_stats.values()
                            )
                            ram_total = sum(
                                memory_bytes(item["memory"].split(" / ", 1)[0])
                                for item in container_stats.values()
                            )
                            container_cpu_totals.append(cpu_total)
                            container_ram_totals.append(ram_total)
                            evidence["samples"].append(
                                {
                                    "at": datetime.now(UTC).isoformat(),
                                    "services": target_count,
                                    "process_cpu_percent": cpu_samples[-1],
                                    "process_ram_bytes": ram_samples[-1],
                                    "api_ms": api_ms[-1],
                                    "container_cpu_total_percent": cpu_total,
                                    "container_ram_total_bytes": ram_total,
                                    "container_stats": container_stats,
                                }
                            )
                        time.sleep(5)
                    phase["ended_at"] = datetime.now(UTC).isoformat()
                    phase["observed_seconds"] = round(time.monotonic() - phase_start)
                    phase["samples"] = tick
                    evidence["phases"].append(phase)

                failed_name = names[0]
                run("stop", failed_name)
                stopped = wait_for_container_state(client, failed_name, "STOPPED")
                assert stopped["metrics_state"] == "NOT_RUNNING"
                run("start", failed_name)
                recovered = wait_for_container_state(client, failed_name, "RUNNING")
                assert recovered["metrics_state"] == "OBSERVED"

                aggregate_host_metrics(app.state.session_factory, settings)
                with app.state.session_factory() as session:
                    raw_rows = session.scalar(select(func.count()).select_from(HostMetric)) or 0
                    aggregate_rows = (
                        session.scalar(select(func.count()).select_from(HostMetricAggregate)) or 0
                    )
                    service_rows = session.scalar(select(func.count()).select_from(Service)) or 0
                    event_rows = session.scalar(select(func.count()).select_from(ServiceEvent)) or 0
                database_path = data_dir / "homepilot.db"
                wal_path = data_dir / "homepilot.db-wal"
                with app.state.engine.connect() as connection:
                    page_count = connection.execute(text("PRAGMA page_count")).scalar_one()
                    free_pages = connection.execute(text("PRAGMA freelist_count")).scalar_one()
                    page_size = connection.execute(text("PRAGMA page_size")).scalar_one()
                    checkpoint_before = connection.exec_driver_sql(
                        "PRAGMA wal_checkpoint(PASSIVE)"
                    ).one()
                    wal_before = wal_path.stat().st_size if wal_path.exists() else 0
                    checkpoint_after = connection.exec_driver_sql(
                        "PRAGMA wal_checkpoint(TRUNCATE)"
                    ).one()
                    wal_after = wal_path.stat().st_size if wal_path.exists() else 0
                evidence["storage"] = {
                    "raw_metric_rows": raw_rows,
                    "aggregate_rows": aggregate_rows,
                    "registered_service_rows": service_rows,
                    "event_rows": event_rows,
                    "db_bytes": database_path.stat().st_size,
                    "wal_bytes_before_checkpoint": wal_before,
                    "wal_bytes_after_checkpoint": wal_after,
                    "page_count": page_count,
                    "freelist_pages": free_pages,
                    "page_size": page_size,
                    "checkpoint_before": list(checkpoint_before),
                    "checkpoint_after": list(checkpoint_after),
                    "expected_raw_rows_approx": sum(
                        item["duration_seconds"] for item in phase_specs
                    )
                    // 60
                    + 1,
                }
                evidence["latency_ms"] = {
                    "average": sum(api_ms) / len(api_ms),
                    "p95": percentile(api_ms, 95),
                    "p99": percentile(api_ms, 99),
                }
                evidence["health_latency_ms"] = {
                    "average": sum(health_ms) / len(health_ms),
                    "p95": percentile(health_ms, 95),
                    "p99": percentile(health_ms, 99),
                }
                evidence["container_resources"] = {
                    "total_cpu_average_percent": sum(container_cpu_totals)
                    / len(container_cpu_totals),
                    "total_cpu_max_percent": max(container_cpu_totals),
                    "total_cpu_p95_percent": percentile(container_cpu_totals, 95),
                    "total_ram_average_bytes": sum(container_ram_totals)
                    / len(container_ram_totals),
                    "total_ram_max_bytes": max(container_ram_totals),
                }
                evidence["process"] = {
                    "cpu_average_percent": sum(cpu_samples) / len(cpu_samples),
                    "cpu_max_percent": max(cpu_samples),
                    "cpu_p95_percent": percentile(cpu_samples, 95),
                    "ram_average_bytes": sum(ram_samples) / len(ram_samples),
                    "ram_max_bytes": max(ram_samples),
                }
                expected = sum(item["duration_seconds"] for item in phase_specs)
                observed = sum(item["observed_seconds"] for item in evidence["phases"])
                evidence["expected_collector_cycles"] = expected // 5
                evidence["observed_api_cycles"] = tick
                expected_rows = observed // 60 + 1
                evidence["metric_samples"] = {
                    "expected_raw_rows_approx": expected_rows,
                    "actual_raw_rows": raw_rows,
                    "missing_or_extra_rows": expected_rows - raw_rows,
                }
                states = [
                    json.loads(line)
                    for line in run("inspect", "--format", "{{json .State}}", *names).splitlines()
                ]
                restart_counts = [
                    int(line)
                    for line in run("inspect", "--format", "{{.RestartCount}}", *names).splitlines()
                ]
                evidence["container_termination"] = {
                    "restart_counts": restart_counts,
                    "oom_killed": [state["OOMKilled"] for state in states],
                }
                assert not any(evidence["container_termination"]["oom_killed"])
                assert evidence["duplicate_logical_ids"] == 0
                assert evidence["collector_errors"] == 0
                assert raw_rows >= 80
                assert aggregate_rows > 0
                assert service_rows == 1 and event_rows == 1
                assert observed >= 90 * 60
                evidence["persistence"] = {
                    "registered_service": service_rows == 1,
                    "event": event_rows == 1,
                    "raw_metrics": raw_rows,
                    "aggregates": aggregate_rows,
                    "verification": "restart verification follows",
                }
                evidence["docker_lifecycle_event_duplicates"] = "not_applicable_no_event_pipeline"

            # Close and reopen the application against the same SQLite file.
            app2 = create_app(settings, initialize_schema=True)
            with TestClient(app2):
                with app2.state.session_factory() as session:
                    evidence["persistence"]["after_restart"] = {
                        "services": session.scalar(select(func.count()).select_from(Service)),
                        "events": session.scalar(select(func.count()).select_from(ServiceEvent)),
                        "raw_metrics": session.scalar(select(func.count()).select_from(HostMetric)),
                        "aggregates": session.scalar(
                            select(func.count()).select_from(HostMetricAggregate)
                        ),
                    }
                assert evidence["persistence"]["after_restart"]["services"] == 1
                assert evidence["persistence"]["after_restart"]["events"] == 1
                assert evidence["persistence"]["after_restart"]["aggregates"] > 0
            app2.state.engine.dispose()
            evidence["result"] = "passed"
        finally:
            active_exception = sys.exc_info()[1]
            if active_exception is not None:
                evidence["result"] = "failed"
                evidence["failure_type"] = type(active_exception).__name__
            evidence["ended_at"] = datetime.now(UTC).isoformat()
            stop_process(collector)
            stop_process(gateway)
            if app is not None:
                app.state.engine.dispose()
            for name in names:
                subprocess.run(["docker", "rm", "--force", name], capture_output=True, timeout=20)
            write_evidence(evidence)
            print(json.dumps(evidence, indent=2))


if __name__ == "__main__":
    main()
