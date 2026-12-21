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
from urllib.error import URLError
from urllib.request import Request, urlopen

from fastapi.testclient import TestClient
from homepilot.core.auth import hash_password
from homepilot.core.config import Settings
from homepilot.db.models import Admin
from homepilot.main import create_app
from homepilot.services.docker_collector import get_projection


def docker(*args: str) -> str:
    return subprocess.run(
        ["docker", *args], check=True, capture_output=True, text=True, timeout=30
    ).stdout.strip()


def projection_by_name(name: str) -> dict | None:
    return next((item for item in get_projection() if item.get("container_name") == name), None)


def wait_for(predicate, timeout: float = 30):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(0.5)
    raise TimeoutError("Docker integration condition timed out")


def collector_process(token: str, port: int) -> subprocess.Popen:
    env = os.environ.copy()
    env.update(
        DOCKER_COLLECTOR_TOKEN=token,
        DOCKER_COLLECTOR_BIND_HOST="127.0.0.1",
        DOCKER_COLLECTOR_BIND_PORT=str(port),
        DOCKER_SOCKET_PATH="/var/run/docker.sock",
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


def collector_ready(port: int, token: str) -> bool:
    try:
        return collector_payload(port, token)[0] == 200
    except (URLError, TimeoutError, OSError):
        return False


def main() -> None:
    suffix = secrets.token_hex(5)
    name = f"homepilot-ci-target-{suffix}"
    project = f"homepilot-ci-{suffix}"
    token = secrets.token_urlsafe(32)
    password = secrets.token_urlsafe(24)
    port = 19000 + int(suffix[:3], 16) % 1000
    process = None
    app = None
    evidence = {
        "schema": 1,
        "observed_at": datetime.now(UTC).isoformat(),
        "result": "failed",
        "checks": {},
    }
    try:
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
            process = collector_process(token, port)
            wait_for(lambda: process.poll() is None and collector_ready(port, token))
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
                assert set(observed) == set(collector_observed)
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
                stopped_api = client.get("/api/v1/docker/containers").json()
                stopped_observed = next(
                    item
                    for item in stopped_api["items"]
                    if item["container_name"] == name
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

                process.terminate()
                process.wait(timeout=5)
                unavailable = client.get("/api/v1/docker/containers").json()
                assert unavailable["source"] == "UNAVAILABLE"
                process = collector_process(token, port)
                wait_for(
                    lambda: (
                        process.poll() is None
                        and client.get("/api/v1/docker/containers").json().get("source")
                        == "DOCKER_COLLECTOR"
                    )
                )
                evidence["checks"]["collector_failure_recovery"] = True

                docker("rm", "--force", name)
                wait_for(lambda: projection_by_name(name) is None)
                removed = client.get("/api/v1/docker/containers").json()
                assert all(item["container_name"] != name for item in removed["items"])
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
                recreated = wait_for(lambda: projection_by_name(name))
                assert recreated["logical_service_id"] == logical_id
                assert recreated["container_id"] != first_id
                evidence["checks"]["recreate_identity"] = True
        evidence["checks"]["result"] = "passed"
        evidence["result"] = "passed"
    finally:
        if process is not None and process.poll() is None:
            process.terminate()
            process.wait(timeout=5)
        if app is not None:
            app.state.engine.dispose()
        subprocess.run(["docker", "rm", "--force", name], capture_output=True, timeout=15)
        output_path = Path(
            os.environ.get("HOMEPILOT_EVIDENCE_PATH", "artifacts/docker-integration.json")
        )
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(evidence, indent=2), encoding="utf-8")
        print(json.dumps(evidence, indent=2))


if __name__ == "__main__":
    main()
