"""GitHub-hosted Docker daemon integration smoke; only manages its own marker container."""

from __future__ import annotations

import json
import os
import secrets
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from statistics import mean
from urllib.error import URLError
from urllib.request import Request, urlopen

from fastapi.testclient import TestClient
from homepilot.core.auth import hash_password
from homepilot.core.config import Settings
from homepilot.db.models import Admin
from homepilot.main import create_app
from homepilot.services import docker_collector
from homepilot.services.docker_collector import get_projection


def docker(*args: str) -> str:
    return subprocess.run(
        ["docker", *args], check=True, capture_output=True, text=True, timeout=30
    ).stdout.strip()


def projection_by_name(name: str) -> dict | None:
    try:
        items = get_projection()
    except RuntimeError as error:
        # Docker can briefly list a container after rm while inspect returns 404.
        # Treat only the collector's fail-closed incomplete snapshot as a retryable
        # transition in removal/recreation predicates; other failures still fail.
        if str(error) != "docker_projection_incomplete":
            raise
        return None
    return next((item for item in items if item.get("container_name") == name), None)


def wait_for(predicate, timeout: float = 30):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(0.5)
    raise TimeoutError("Docker integration condition timed out")


def gateway_process(token: str, port: int) -> subprocess.Popen:
    env = os.environ.copy()
    env.update(
        DOCKER_GATEWAY_TOKEN=token,
        DOCKER_GATEWAY_BIND_HOST="127.0.0.1",
        DOCKER_GATEWAY_BIND_PORT=str(port),
        DOCKER_SOCKET_PATH="/var/run/docker.sock",
        DOCKER_GATEWAY_ALLOW_UNIX_SOCKET_FOR_TESTS="1",
    )
    return subprocess.Popen(
        [sys.executable, "-m", "homepilot.services.docker_gateway"],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def collector_process(
    token: str, gateway_token: str, gateway_port: int, port: int
) -> subprocess.Popen:
    env = os.environ.copy()
    env.update(
        DOCKER_COLLECTOR_TOKEN=token,
        DOCKER_COLLECTOR_BIND_HOST="127.0.0.1",
        DOCKER_COLLECTOR_BIND_PORT=str(port),
        DOCKER_GATEWAY_HOST="127.0.0.1",
        DOCKER_GATEWAY_PORT=str(gateway_port),
        DOCKER_GATEWAY_TOKEN=gateway_token,
    )
    return subprocess.Popen(
        [sys.executable, "-m", "homepilot.services.docker_collector"],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def collector_payload(port: int, token: str | None) -> tuple[int, dict]:
    headers = {} if token is None else {"Authorization": f"Bearer {token}"}
    request = Request(f"http://127.0.0.1:{port}/v1/containers", headers=headers)
    try:
        with urlopen(request, timeout=3) as response:
            return response.status, json.load(response)
    except Exception as exc:
        from urllib.error import HTTPError

        if isinstance(exc, HTTPError):
            return exc.code, {}
        raise


def collector_ready(port: int) -> bool:
    try:
        request = Request(f"http://127.0.0.1:{port}/ready")
        with urlopen(request, timeout=1) as response:
            return response.status == 200
    except (URLError, TimeoutError, OSError):
        return False


def gateway_ready(port: int) -> bool:
    try:
        request = Request(f"http://127.0.0.1:{port}/ready")
        with urlopen(request, timeout=1) as response:
            return response.status == 200 and json.load(response).get("status") == "ready"
    except (URLError, TimeoutError, OSError, ValueError):
        return False


def measured_api_snapshot(client, project: str, evidence: dict) -> tuple[dict, float]:
    started = time.perf_counter()
    response = client.get("/api/v1/docker/containers")
    elapsed_ms = (time.perf_counter() - started) * 1000
    try:
        payload = response.json()
    except ValueError:
        payload = {}
    items = [item for item in payload.get("items", []) if item.get("compose_project") == project]
    evidence["last_api_response"] = {
        "status_code": response.status_code,
        "duration_ms": round(elapsed_ms, 3),
        "source": payload.get("source"),
        "quality": payload.get("quality"),
        "candidate_count": len(items),
        "response_bytes": len(response.content),
    }
    return payload, elapsed_ms


def create_test_container(name: str, project: str, service: str) -> None:
    docker(
        "run",
        "--detach",
        "--name",
        name,
        "--label",
        f"com.docker.compose.project={project}",
        "--label",
        f"com.docker.compose.service={service}",
        "alpine:3.21@sha256:bc21487101ae47172509130ee1092cc273a831968d64b617776d1f69c81e42ab",
        "sh",
        "-c",
        "while :; do sleep 1; done",
    )


def latency_summary(samples: list[float]) -> dict:
    ordered = sorted(samples)
    p95_index = min(len(ordered) - 1, int((len(ordered) - 1) * 0.95 + 0.999))
    return {
        "count": len(samples),
        "average_ms": round(mean(samples), 3),
        "p95_ms": round(ordered[p95_index], 3),
        "max_ms": round(ordered[-1], 3),
    }


def api_container_state(client, name: str, expected_state: str) -> dict | None:
    items = client.get("/api/v1/docker/containers").json().get("items", [])
    return next(
        (
            item
            for item in items
            if item.get("container_name") == name
            and item.get("execution_state") == expected_state
        ),
        None,
    )


def api_container_absent(client, name: str) -> bool:
    items = client.get("/api/v1/docker/containers").json().get("items", [])
    return all(item.get("container_name") != name for item in items)


def main() -> None:
    suffix = secrets.token_hex(5)
    name = f"homepilot-ci-target-{suffix}"
    project = f"homepilot-ci-{suffix}"
    token = secrets.token_urlsafe(32)
    gateway_token = secrets.token_urlsafe(32)
    password = secrets.token_urlsafe(24)
    target_names = [name]
    port = 19000 + int(suffix[:3], 16) % 1000
    gateway_port = 21000 + int(suffix[3:6], 16) % 1000
    process = None
    gateway = None
    app = None
    evidence = {
        "schema": 1,
        "observed_at": datetime.now(UTC).isoformat(),
        "result": "failed",
        "checks": {},
    }
    try:
        docker_collector.GATEWAY_HOST = "127.0.0.1"
        docker_collector.GATEWAY_PORT = gateway_port
        docker_collector.GATEWAY_TOKEN = gateway_token
        gateway = gateway_process(gateway_token, gateway_port)
        gateway_started_at = time.perf_counter()
        wait_for(lambda: gateway.poll() is None and gateway_ready(gateway_port))
        evidence["checks"]["docker_gateway_ready_ms"] = round(
            (time.perf_counter() - gateway_started_at) * 1000, 3
        )
        docker(
            "run",
            "--detach",
            "--name",
            name,
            "--label",
            f"com.docker.compose.project={project}",
            "--label",
            "com.docker.compose.service=target",
            "--label",
            "com.homepilot.test-secret=must-not-appear",
            "--env",
            "HP_TEST_SECRET=must-not-appear",
            "--health-cmd",
            "test -f /tmp/healthy",
            "--health-interval",
            "1s",
            "--health-timeout",
            "1s",
            "--health-retries",
            "10",
            "alpine:3.21@sha256:bc21487101ae47172509130ee1092cc273a831968d64b617776d1f69c81e42ab",
            "sh",
            "-c",
            "touch /tmp/healthy; while :; do sleep 1; done",
        )
        projection = wait_for(
            lambda: next(
                (
                    item
                    for item in get_projection()
                    if item.get("container_name") == name
                    and item.get("health_state") == "HEALTHY"
                ),
                None,
            )
        )
        evidence["checks"]["running_health_projection"] = {
            "execution_state": projection["execution_state"],
            "health_state": projection["health_state"],
            "metric_fields": sorted(
                key
                for key in (
                    "cpu_percent",
                    "memory_usage_bytes",
                    "network_rx_bytes",
                    "network_tx_bytes",
                    "block_read_bytes",
                    "block_write_bytes",
                    "restart_count",
                )
                if key in projection
            ),
        }
        assert projection["execution_state"] == "RUNNING"
        assert projection["health_state"] == "HEALTHY"
        for key in (
            "cpu_percent",
            "memory_usage_bytes",
            "network_rx_bytes",
            "network_tx_bytes",
            "block_read_bytes",
            "block_write_bytes",
            "restart_count",
        ):
            assert key in projection, f"missing collector projection field: {key}"
        assert "must-not-appear" not in json.dumps(projection, default=str)
        logical_id = projection["logical_service_id"]
        first_id = projection["container_id"]

        with tempfile.TemporaryDirectory(prefix="homepilot-ci-") as temp_dir:
            settings = Settings(
                _env_file=None,
                environment="test",
                database_url=f"sqlite:///{Path(temp_dir) / 'ci.db'}",
                host_id=f"ci-{suffix}",
                collection_mode="MOCK",
                docker_collector_url=f"http://127.0.0.1:{port}",
                docker_collector_token=token,
                session_cookie_secure=False,
            )
            app = create_app(settings, initialize_schema=True)
            ready_started = time.perf_counter()
            process = collector_process(token, gateway_token, gateway_port, port)
            wait_for(lambda: process.poll() is None and collector_ready(port))
            evidence["checks"]["collector_ready_ms"] = round(
                (time.perf_counter() - ready_started) * 1000, 3
            )
            assert collector_payload(port, None)[0] == 401
            with TestClient(app) as client:
                with app.state.session_factory.begin() as session:
                    session.add(Admin(username="ci-admin", password_hash=hash_password(password)))
                login = client.post(
                    "/api/v1/auth/login",
                    json={"username": "ci-admin", "password": password},
                    headers={"Origin": "http://testserver"},
                )
                assert login.status_code == 200
                collector_status, collector_body = collector_payload(port, token)
                assert collector_status == 200
                collector_observed = next(
                    item for item in collector_body["items"] if item["container_name"] == name
                )
                first_payload, first_api_ms = measured_api_snapshot(client, project, evidence)
                evidence["checks"]["first_api_request_ms"] = round(first_api_ms, 3)
                assert first_payload.get("source") == "DOCKER_COLLECTOR"
                assert first_payload.get("quality") == "OBSERVED"
                response = client.get("/api/v1/docker/containers")
                assert response.status_code == 200
                body = response.json()
                observed = next(item for item in body["items"] if item["container_name"] == name)
                assert observed["logical_service_id"] == logical_id
                metric_fields = {
                    "cpu_percent",
                    "memory_usage_bytes",
                    "network_rx_bytes",
                    "network_tx_bytes",
                    "block_read_bytes",
                    "block_write_bytes",
                    "restart_count",
                }
                approved_projection_fields = {
                    "container_name",
                    "image",
                    "execution_state",
                    "health_state",
                    "health_check_defined",
                    "created_at",
                    "started_at",
                    "finished_at",
                    "restart_count",
                    "memory_limit_bytes",
                    "source",
                    "quality",
                    "metrics_state",
                    "cpu_percent",
                    "memory_usage_bytes",
                    "network_rx_bytes",
                    "network_tx_bytes",
                    "block_read_bytes",
                    "block_write_bytes",
                    "compose_project",
                    "compose_service",
                    "logical_service_id",
                    "container_id",
                }
                assert set(observed) == set(collector_observed) & approved_projection_fields
                stable_fields = set(collector_observed) - metric_fields
                mismatched_stable_fields = sorted(
                    key for key in stable_fields if observed[key] != collector_observed[key]
                )
                assert not mismatched_stable_fields, (
                    "collector/API stable projection fields differ: "
                    + ",".join(mismatched_stable_fields)
                )
                for key in metric_fields:
                    value = observed[key]
                    assert value is None or (
                        isinstance(value, (int, float))
                        and not isinstance(value, bool)
                        and value >= 0
                    ), f"invalid projected metric type/range: {key}"
                evidence["checks"]["collector_api_projection_match"] = {
                    "stable_fields_match": True,
                    "metric_fields_validated": sorted(metric_fields),
                    "dynamic_metric_values_compared": False,
                }
                assert body["registered_services"] == []
                assert "must-not-appear" not in response.text
                evidence["checks"]["homepilot_api_projection_match"] = True

                first_started_at = projection["started_at"]
                docker("restart", name)
                restarted = wait_for(
                    lambda: next(
                        (
                            item
                            for item in get_projection()
                            if item.get("container_name") == name
                            and item.get("execution_state") == "RUNNING"
                            and item.get("started_at") != first_started_at
                        ),
                        None,
                    )
                )
                daemon_restart_count = int(
                    docker("inspect", "--format={{.RestartCount}}", name)
                )
                assert restarted["restart_count"] == daemon_restart_count >= 0
                evidence["checks"]["restart_count_matches_daemon"] = daemon_restart_count

                docker("stop", name)
                stopped = wait_for(
                    lambda: next(
                        (
                            item
                            for item in get_projection()
                            if item.get("container_name") == name
                            and item.get("execution_state") == "STOPPED"
                        ),
                        None,
                    )
                )
                assert stopped["metrics_state"] == "NOT_RUNNING"
                assert stopped["cpu_percent"] is None
                stopped_observed = wait_for(
                    lambda: api_container_state(client, name, "STOPPED")
                )
                assert stopped_observed["execution_state"] == "STOPPED"
                assert stopped_observed["metrics_state"] == "NOT_RUNNING"
                evidence["checks"]["stopped_state_projection"] = True
                docker("start", name)
                recovered = wait_for(
                    lambda: next(
                        (
                            item
                            for item in get_projection()
                            if item.get("container_name") == name
                            and item.get("execution_state") == "RUNNING"
                            and item.get("health_state") == "HEALTHY"
                        ),
                        None,
                    )
                )
                assert recovered["metrics_state"] == "OBSERVED"
                evidence["checks"]["container_failure_recovery"] = True

                latency_stages = []
                for target_count in (5, 10, 30):
                    while len(target_names) < target_count:
                        index = len(target_names)
                        target_name = f"{name}-{index:02d}"
                        create_test_container(target_name, project, f"worker-{index:02d}")
                        target_names.append(target_name)

                    stage_samples = []
                    latest_items = []
                    deadline = time.monotonic() + 45
                    while time.monotonic() < deadline:
                        payload, elapsed_ms = measured_api_snapshot(client, project, evidence)
                        stage_samples.append(elapsed_ms)
                        latest_items = [
                            item
                            for item in payload.get("items", [])
                            if item.get("compose_project") == project
                        ]
                        if (
                            evidence["last_api_response"]["status_code"] == 200
                            and payload.get("source") == "DOCKER_COLLECTOR"
                            and payload.get("quality") == "OBSERVED"
                            and len(latest_items) == target_count
                        ):
                            break
                        time.sleep(0.25)
                    else:
                        raise AssertionError(f"collector stage {target_count} did not become ready")

                    logical_ids = [item["logical_service_id"] for item in latest_items]
                    assert len(set(logical_ids)) == target_count
                    for _ in range(4):
                        payload, elapsed_ms = measured_api_snapshot(client, project, evidence)
                        assert payload.get("source") == "DOCKER_COLLECTOR"
                        assert payload.get("quality") == "OBSERVED"
                        items = [
                            item
                            for item in payload.get("items", [])
                            if item.get("compose_project") == project
                        ]
                        assert len(items) == target_count
                        assert len({item["logical_service_id"] for item in items}) == target_count
                        stage_samples.append(elapsed_ms)
                    latency_stages.append(
                        {
                            "containers": target_count,
                            "cache_observed_at": payload.get("observed_at"),
                            "response_latency": latency_summary(stage_samples),
                            "missing_candidates": 0,
                            "duplicate_logical_ids": 0,
                        }
                    )
                evidence["checks"]["short_scale_latency"] = latency_stages

                freshness_started = time.monotonic()
                freshness_samples = []
                freshness_evidence = {
                    "observed_seconds": 0.0,
                    "sample_count": 0,
                    "stale_count": 0,
                    "candidate_miss_count": 0,
                    "max_observation_age_seconds": None,
                    "samples": freshness_samples,
                }
                evidence["checks"]["30_container_freshness_window"] = freshness_evidence
                while time.monotonic() - freshness_started < 120:
                    payload, elapsed_ms = measured_api_snapshot(client, project, evidence)
                    items = [
                        item
                        for item in payload.get("items", [])
                        if item.get("compose_project") == project
                    ]
                    observed_at = payload.get("observed_at")
                    observation_age_seconds = None
                    if isinstance(observed_at, str):
                        observation_time = datetime.fromisoformat(observed_at)
                        observation_age_seconds = max(
                            0.0, (datetime.now(UTC) - observation_time).total_seconds()
                        )
                    sample = {
                        "at": datetime.now(UTC).isoformat(),
                        "quality": payload.get("quality"),
                        "candidate_count": len(items),
                        "observation_age_seconds": observation_age_seconds,
                        "collector_refresh_duration_ms": payload.get("refresh_duration_ms"),
                        "collector_refresh_in_progress": payload.get("refresh_in_progress"),
                        "collector_refresh_attempt_duration_ms": payload.get(
                            "refresh_attempt_duration_ms"
                        ),
                        # Keep only bounded collector counters and the fixed error
                        # category. Never persist raw daemon or exception details.
                        "collector_refresh_failures_total": payload.get(
                            "refresh_failures_total"
                        ),
                        "collector_consecutive_refresh_failures": payload.get(
                            "consecutive_refresh_failures"
                        ),
                        "collector_last_refresh_error": payload.get("last_refresh_error"),
                        "collector_container_count": payload.get("container_count"),
                        "api_ms": round(elapsed_ms, 3),
                    }
                    freshness_samples.append(sample)
                    freshness_evidence["observed_seconds"] = round(
                        time.monotonic() - freshness_started, 3
                    )
                    freshness_evidence["sample_count"] = len(freshness_samples)
                    freshness_evidence["stale_count"] = sum(
                        row["quality"] != "OBSERVED" for row in freshness_samples
                    )
                    freshness_evidence["candidate_miss_count"] = sum(
                        row["candidate_count"] != 30 for row in freshness_samples
                    )
                    ages = [
                        row["observation_age_seconds"]
                        for row in freshness_samples
                        if row["observation_age_seconds"] is not None
                    ]
                    freshness_evidence["max_observation_age_seconds"] = (
                        max(ages) if ages else None
                    )
                    assert evidence["last_api_response"]["status_code"] == 200, (
                        "30-container freshness API returned non-200"
                    )
                    assert payload.get("source") == "DOCKER_COLLECTOR", (
                        "30-container freshness source changed"
                    )
                    assert payload.get("quality") == "OBSERVED", (
                        "30-container collector observation became stale or unavailable"
                    )
                    assert len(items) == 30, "30-container candidate count changed"
                    assert payload.get("container_count") == 30, (
                        "30-container collector count changed"
                    )
                    assert isinstance(payload.get("refresh_duration_ms"), (int, float))
                    assert payload["refresh_duration_ms"] >= 0
                    assert isinstance(payload.get("refresh_in_progress"), bool)
                    attempt_duration = payload.get("refresh_attempt_duration_ms")
                    assert attempt_duration is None or (
                        isinstance(attempt_duration, (int, float)) and attempt_duration >= 0
                    )
                    assert observation_age_seconds is not None
                    assert observation_age_seconds <= docker_collector.STALE_AFTER_SECONDS
                    time.sleep(5)
                freshness_evidence["observed_seconds"] = round(
                    time.monotonic() - freshness_started, 3
                )

                process.terminate()
                process.wait(timeout=5)
                unavailable = client.get("/api/v1/docker/containers").json()
                assert unavailable["source"] == "UNAVAILABLE"
                process = collector_process(token, gateway_token, gateway_port, port)
                try:
                    wait_for(
                        lambda: (
                            process.poll() is None
                            and collector_ready(port)
                            and client.get("/api/v1/docker/containers").json().get("source")
                            == "DOCKER_COLLECTOR"
                        )
                    )
                except TimeoutError:
                    collector_status = None
                    api_status = None
                    try:
                        collector_status_code, collector_payload_value = collector_payload(
                            port, token
                        )
                        collector_status = {
                            "status_code": collector_status_code,
                            "source": collector_payload_value.get("source"),
                            "quality": collector_payload_value.get("quality"),
                            "container_count": collector_payload_value.get("container_count"),
                        }
                    except (
                        URLError,
                        TimeoutError,
                        OSError,
                        ValueError,
                        json.JSONDecodeError,
                    ) as error:
                        collector_status = {"error_type": type(error).__name__}
                    try:
                        api_payload, api_duration_ms = measured_api_snapshot(
                            client, project, evidence
                        )
                        api_status = {
                            "status_code": evidence["last_api_response"]["status_code"],
                            "duration_ms": round(api_duration_ms, 3),
                            "source": api_payload.get("source"),
                            "quality": api_payload.get("quality"),
                            "candidate_count": evidence["last_api_response"]["candidate_count"],
                        }
                    except Exception as error:
                        api_status = {"error_type": type(error).__name__}
                    evidence["checks"]["collector_failure_recovery_diagnostic"] = {
                        "process_alive": process.poll() is None,
                        "process_exit_code": process.poll(),
                        "collector_ready": collector_ready(port),
                        "collector_status": collector_status,
                        "api_status": api_status,
                    }
                    raise
                evidence["checks"]["collector_failure_recovery"] = True

                gateway.terminate()
                gateway.wait(timeout=5)
                gateway = None
                wait_for(
                    lambda: client.get("/api/v1/docker/containers").json().get("quality")
                    == "STALE",
                    timeout=30,
                )
                interrupted_payload = client.get("/api/v1/docker/containers").json()
                assert interrupted_payload.get("source") == "DOCKER_COLLECTOR"
                assert interrupted_payload.get("refresh_failures_total", 0) > 0
                assert interrupted_payload.get("consecutive_refresh_failures", 0) > 0
                assert interrupted_payload.get("last_refresh_error") == "TRANSPORT_ERROR"
                evidence["checks"]["collector_failure_diagnostics"] = {
                    "total_failures": interrupted_payload["refresh_failures_total"],
                    "consecutive_failures": interrupted_payload["consecutive_refresh_failures"],
                    "category": interrupted_payload["last_refresh_error"],
                }
                evidence["checks"]["gateway_interruption_stale"] = True
                gateway = gateway_process(gateway_token, gateway_port)
                wait_for(lambda: gateway.poll() is None and gateway_ready(gateway_port))
                recovered_payload = wait_for(
                    lambda: (
                        payload
                        if (payload := client.get("/api/v1/docker/containers").json()).get(
                            "quality"
                        )
                        == "OBSERVED"
                        else None
                    ),
                    timeout=30,
                )
                assert recovered_payload.get("refresh_failures_total", 0) >= interrupted_payload[
                    "refresh_failures_total"
                ]
                assert recovered_payload.get("consecutive_refresh_failures") == 0
                assert recovered_payload.get("last_refresh_error") is None
                evidence["checks"]["collector_failure_diagnostics_reset"] = True
                evidence["checks"]["gateway_recovery"] = True

                docker("rm", "--force", name)
                wait_for(lambda: projection_by_name(name) is None)
                wait_for(lambda: api_container_absent(client, name))
                evidence["checks"]["removed_container_absent"] = True
                docker(
                    "run",
                    "--detach",
                    "--name",
                    name,
                    "--label",
                    f"com.docker.compose.project={project}",
                    "--label",
                    "com.docker.compose.service=target",
                    "alpine:3.21@sha256:bc21487101ae47172509130ee1092cc273a831968d64b617776d1f69c81e42ab",
                    "sh",
                    "-c",
                    "while :; do sleep 1; done",
                )
                try:
                    # Observe the collector's asynchronous cache through the
                    # real HomePilot API. Re-running a complete daemon
                    # projection (inspect + stats for every running container)
                    # on every poll can take most of this timeout at 30 items.
                    recreated = wait_for(lambda: api_container_state(client, name, "RUNNING"))
                except TimeoutError:
                    # Keep the failure actionable without recording names, inspect
                    # payloads, labels, environment, or other daemon response data.
                    try:
                        daemon_status = docker(
                            "inspect", "--format", "{{.State.Status}}", name
                        )
                    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError):
                        daemon_status = "NOT_FOUND"
                    try:
                        current_projection = get_projection()
                        target_projected = any(
                            item.get("container_name") == name for item in current_projection
                        )
                        projection_error = None
                        projection_count = len(current_projection)
                    except (RuntimeError, OSError, TimeoutError) as error:
                        target_projected = False
                        projection_count = None
                        projection_error = (
                            str(error)
                            if str(error)
                            in {"docker_projection_incomplete", "docker_response_limit"}
                            else type(error).__name__
                        )
                    evidence["checks"]["recreate_failure_diagnostic"] = {
                        "daemon_status": daemon_status,
                        "target_in_projection": target_projected,
                        "projection_count": projection_count,
                        "projection_error": projection_error,
                    }
                    raise
                daemon_container_id = docker("inspect", "--format", "{{.Id}}", name)
                assert recreated["container_id"] == daemon_container_id[:12]
                assert recreated["logical_service_id"] == logical_id
                assert recreated["container_id"] != first_id
                evidence["checks"]["recreate_identity"] = {
                    "api_container_id_matches_daemon": True,
                    "logical_service_id_preserved": True,
                    "container_id_changed": True,
                }
        evidence["checks"]["result"] = "passed"
        evidence["result"] = "passed"
    except Exception as error:
        evidence["failure_type"] = type(error).__name__
        raise
    finally:
        if process is not None and process.poll() is None:
            process.terminate()
            process.wait(timeout=5)
        if gateway is not None and gateway.poll() is None:
            gateway.terminate()
            gateway.wait(timeout=5)
        if app is not None:
            app.state.engine.dispose()
        for target_name in target_names:
            subprocess.run(
                ["docker", "rm", "--force", target_name], capture_output=True, timeout=15
            )
        output_path = Path(
            os.environ.get("HOMEPILOT_EVIDENCE_PATH", "artifacts/docker-integration.json")
        )
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(evidence, indent=2), encoding="utf-8")
        print(json.dumps(evidence, indent=2))


if __name__ == "__main__":
    main()
