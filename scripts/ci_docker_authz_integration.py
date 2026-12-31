"""Exercise HomePilot's AuthZ policy against a disposable nested Docker daemon.

This is intended for a GitHub-hosted Linux runner only. It starts one named
privileged Docker-in-Docker container, uses throwaway TLS certificates and
removes only that container. It never selects the developer's Docker context.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.parse
from http.client import HTTPSConnection
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

DOCKER_DIND_IMAGE = "docker:29.5.3-dind"
RUNTIME_IMAGE = "homepilot:authz-ci"
MAX_API_RESPONSE_BYTES = 256 * 1024


class IntegrationFailure(RuntimeError):
    pass


def safe_command_failure_detail(result: subprocess.CompletedProcess) -> str:
    lines = (result.stderr.strip() or result.stdout.strip()).splitlines()
    useful_lines = [
        line.strip()
        for line in lines
        if line.strip()
        and not re.fullmatch(
            r'Run ["`]?docker [^\n]* --help["`]? for more information',
            line.strip(),
            re.IGNORECASE,
        )
    ]
    detail = " | ".join(useful_lines[-3:] or lines[-1:]) or "no_diagnostic"
    detail = re.sub(
        r"(?i)\b(token|password|secret|private[_ -]?key)\b\s*[:=]\s*\S+",
        r"\1=[redacted]",
        detail,
    )
    return re.sub(r"[^A-Za-z0-9 _./:=()\[\]-]", "?", detail)[:240]


def run(
    command: list[str], *, timeout: int = 60, check: bool = True
) -> subprocess.CompletedProcess:
    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    if check and result.returncode != 0:
        detail = safe_command_failure_detail(result)
        raise IntegrationFailure(
            f"command_failed:{Path(command[0]).name}:{result.returncode}:{detail}"
        )
    return result


def docker_cli(endpoint: str, ca: Path, cert: Path, key: Path, *args: str) -> list[str]:
    parsed = urllib.parse.urlsplit(endpoint)
    if parsed.scheme != "https" or not parsed.netloc:
        raise IntegrationFailure("daemon_endpoint_invalid")
    docker_endpoint = f"tcp://{parsed.netloc}"
    return [
        "docker",
        "--host",
        docker_endpoint,
        "--tlsverify",
        "--tlscacert",
        str(ca),
        "--tlscert",
        str(cert),
        "--tlskey",
        str(key),
        *args,
    ]


def copy_from_container(name: str, source: str, destination: Path) -> None:
    result = run(["docker", "cp", f"{name}:{source}", str(destination)], check=False)
    if result.returncode != 0:
        raise IntegrationFailure("dind_test_certificate_unavailable")


def write_result(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def tls_context(ca: Path, cert: Path, key: Path) -> ssl.SSLContext:
    context = ssl.create_default_context(ssl.Purpose.SERVER_AUTH, cafile=str(ca))
    context.check_hostname = False
    context.load_cert_chain(certfile=str(cert), keyfile=str(key))
    return context


def api_request(
    endpoint: str,
    context: ssl.SSLContext,
    method: str,
    path: str,
    body: bytes | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, bytes]:
    parsed = urllib.parse.urlsplit(endpoint)
    if parsed.scheme != "https" or not parsed.hostname or parsed.port is None:
        raise IntegrationFailure("daemon_endpoint_invalid")
    connection = HTTPSConnection(parsed.hostname, parsed.port, context=context, timeout=15)
    try:
        connection.request(method, path, body=body, headers=headers or {})
        response = connection.getresponse()
        raw = response.read(MAX_API_RESPONSE_BYTES + 1)
        if len(raw) > MAX_API_RESPONSE_BYTES:
            raise IntegrationFailure("daemon_response_too_large")
        return response.status, raw
    finally:
        connection.close()


def wait_for_daemon(name: str, ca: Path, cert: Path, key: Path) -> tuple[str, ssl.SSLContext]:
    port_output = run(["docker", "port", name, "2376/tcp"], check=False).stdout.strip()
    if not port_output:
        raise IntegrationFailure("dind_port_not_published")
    port = int(port_output.rsplit(":", 1)[1])
    endpoint = f"https://127.0.0.1:{port}"
    deadline = time.monotonic() + 90
    last_error: Exception | None = None
    while time.monotonic() < deadline:
        try:
            context = tls_context(ca, cert, key)
            status, _ = api_request(endpoint, context, "GET", "/v1.41/version")
            if status == 200:
                return endpoint, context
            last_error = IntegrationFailure(f"dind_ready_status:{status}")
        except (OSError, ssl.SSLError, IntegrationFailure) as exc:
            last_error = exc
        time.sleep(1)
    state = run(
        ["docker", "inspect", "--format", "{{.State.Status}}/{{.State.ExitCode}}", name],
        check=False,
    ).stdout.strip()
    logs = run(["docker", "logs", "--tail", "40", name], check=False)
    error_lines = []
    for line in (logs.stdout + "\n" + logs.stderr).splitlines():
        lowered = line.casefold()
        if not any(
            marker in lowered
            for marker in ("level=error", "error=", "failed to", "fatal", "authorization plugin")
        ):
            continue
        safe_line = line.replace("/homepilot-authz", "[test-path]")
        safe_line = safe_line[:240]
        error_lines.append(safe_line)
    summary = " | ".join(error_lines[-8:]) or "no_error_line"
    raise IntegrationFailure(
        f"dind_readiness_timeout:{type(last_error).__name__};"
        f"state={state or 'unknown'};daemon={summary}"
    )


def create_client_certificate(
    root: Path, ca: Path, ca_key: Path, common_name: str
) -> tuple[Path, Path]:
    key_path = root / f"{common_name}.key"
    csr_path = root / f"{common_name}.csr"
    cert_path = root / f"{common_name}.pem"
    extension_path = root / f"{common_name}.ext"
    extension_path.write_text(
        "basicConstraints=CA:FALSE\nextendedKeyUsage=clientAuth\nkeyUsage=digitalSignature,keyEncipherment\n",
        encoding="ascii",
    )
    run(
        [
            "openssl",
            "req",
            "-new",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-keyout",
            str(key_path),
            "-out",
            str(csr_path),
            "-subj",
            f"/CN={common_name}",
        ]
    )
    run(
        [
            "openssl",
            "x509",
            "-req",
            "-in",
            str(csr_path),
            "-CA",
            str(ca),
            "-CAkey",
            str(ca_key),
            "-CAcreateserial",
            "-out",
            str(cert_path),
            "-days",
            "1",
            "-sha256",
            "-extfile",
            str(extension_path),
        ]
    )
    return cert_path, key_path


def free_loopback_port() -> int:
    import socket

    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def start_mtls_gateway(
    endpoint: str,
    ca: Path,
    cert: Path,
    key: Path,
    *,
    token: str,
) -> tuple[subprocess.Popen, int]:
    port = free_loopback_port()
    env = os.environ.copy()
    env.update(
        DOCKER_GATEWAY_TOKEN=token,
        DOCKER_GATEWAY_BIND_HOST="127.0.0.1",
        DOCKER_GATEWAY_BIND_PORT=str(port),
        DOCKER_GATEWAY_DAEMON_ENDPOINT=endpoint,
        DOCKER_GATEWAY_DAEMON_CA_FILE=str(ca),
        DOCKER_GATEWAY_DAEMON_CERT_FILE=str(cert),
        DOCKER_GATEWAY_DAEMON_KEY_FILE=str(key),
        # The mTLS path must work with no Unix socket mounted into the Gateway.
        DOCKER_SOCKET_PATH="/run/homepilot-test-no-daemon-socket.sock",
    )
    process = subprocess.Popen(
        [sys.executable, "-m", "homepilot.services.docker_gateway"],
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return process, port


def gateway_request(
    port: int, path: str, *, token: str, method: str = "GET"
) -> tuple[int, bytes]:
    request = Request(
        f"http://127.0.0.1:{port}{path}",
        headers={"Authorization": f"Bearer {token}"},
        method=method,
    )
    try:
        with urlopen(request, timeout=5) as response:
            return response.status, response.read(256 * 1024 + 1)
    except HTTPError as exc:
        return exc.code, exc.read(4096)


def wait_for_gateway(port: int, process: subprocess.Popen, *, token: str) -> None:
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise IntegrationFailure("mtls_gateway_exited_before_ready")
        try:
            status, body = gateway_request(port, "/ready", token=token)
            if status == 200 and json.loads(body).get("status") == "ready":
                return
        except (OSError, ValueError):
            pass
        time.sleep(0.1)
    raise IntegrationFailure("mtls_gateway_readiness_failed")


def run_integration() -> dict:
    if sys.platform != "linux" or os.getenv("GITHUB_ACTIONS") != "true":
        raise IntegrationFailure("github_hosted_linux_runner_required")
    if shutil.which("docker") is None or shutil.which("openssl") is None:
        raise IntegrationFailure("docker_and_openssl_required")
    image_archive = Path(os.environ.get("HOMEPILOT_AUTHZ_IMAGE_ARCHIVE", ""))
    if not image_archive.is_file():
        raise IntegrationFailure("runtime_image_archive_required")

    run_id = os.getenv("GITHUB_RUN_ID", "local")
    attempt = os.getenv("GITHUB_RUN_ATTEMPT", "1")
    container_name = f"homepilot-authz-dind-{run_id}-{attempt}"
    evidence: dict = {
        "schema_version": 1,
        "daemon_image": DOCKER_DIND_IMAGE,
        "runtime_image": RUNTIME_IMAGE,
        "checks": {},
    }
    plugin_process: subprocess.Popen | None = None
    gateway: subprocess.Popen | None = None
    with tempfile.TemporaryDirectory(prefix="homepilot-authz-") as temporary:
        root = Path(temporary)
        authz_socket = root / "authz.sock"
        authz_spec = root / "homepilot-authz.spec"
        executor_targets_path = root / "executor-targets.json"
        authz_spec.write_text("unix:///homepilot-authz/authz.sock\n", encoding="ascii")
        executor_targets_path.write_text("[]\n", encoding="ascii")
        executor_targets_path.chmod(0o600)
        (root / image_archive.name).write_bytes(image_archive.read_bytes())

        env = os.environ.copy()
        env["HOMEPILOT_DOCKER_AUTHZ_SOCKET"] = str(authz_socket)
        env["HOMEPILOT_DOCKER_AUTHZ_EXECUTOR_TARGETS_FILE"] = str(executor_targets_path)
        # Only this disposable Docker-in-Docker fixture needs an administrator
        # identity to load its test image and create marker containers.
        env["HOMEPILOT_DOCKER_AUTHZ_ADMIN_SUBJECT"] = "homepilot-ci-admin"
        plugin_process = subprocess.Popen(
            [sys.executable, "-m", "homepilot.services.docker_authz_plugin"],
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            deadline = time.monotonic() + 10
            while not authz_socket.exists() and time.monotonic() < deadline:
                if plugin_process.poll() is not None:
                    raise IntegrationFailure("authz_plugin_exited_before_ready")
                time.sleep(0.05)
            if not authz_socket.exists():
                raise IntegrationFailure("authz_plugin_socket_not_ready")

            run(
                [
                    "docker",
                    "run",
                    "--detach",
                    "--privileged",
                    "--name",
                    container_name,
                    "--publish",
                    "127.0.0.1::2376",
                    "--volume",
                    f"{root}:/homepilot-authz",
                    "--volume",
                    f"{authz_spec}:/etc/docker/plugins/homepilot-authz.spec:ro",
                    "--env",
                    "DOCKER_TLS_CERTDIR=/certs",
                    DOCKER_DIND_IMAGE,
                    "--authorization-plugin=homepilot-authz",
                ],
                timeout=120,
            )
            cert_dir = root / "certs"
            cert_dir.mkdir(exist_ok=True)
            # DIND generates one temporary client identity and its local test CA.
            for source, target in (
                ("/certs/ca/cert.pem", root / "ca.pem"),
                ("/certs/ca/key.pem", root / "ca-key.pem"),
            ):
                deadline = time.monotonic() + 45
                while time.monotonic() < deadline:
                    copied = run(
                        ["docker", "cp", f"{container_name}:{source}", str(target)],
                        check=False,
                    )
                    if copied.returncode == 0:
                        break
                    time.sleep(1)
                else:
                    raise IntegrationFailure("dind_tls_material_not_ready")

            admin_cert, admin_key = create_client_certificate(
                root, root / "ca.pem", root / "ca-key.pem", "homepilot-ci-admin"
            )
            endpoint, admin_context = wait_for_daemon(
                container_name, root / "ca.pem", admin_cert, admin_key
            )
            admin = (root / "ca.pem", admin_cert, admin_key)
            collector_cert, collector_key = create_client_certificate(
                root, root / "ca.pem", root / "ca-key.pem", "homepilot-collector"
            )
            unknown_cert, unknown_key = create_client_certificate(
                root, root / "ca.pem", root / "ca-key.pem", "unlisted-client"
            )
            executor_cert, executor_key = create_client_certificate(
                root, root / "ca.pem", root / "ca-key.pem", "homepilot-executor"
            )
            collector_context = tls_context(root / "ca.pem", collector_cert, collector_key)
            unknown_context = tls_context(root / "ca.pem", unknown_cert, unknown_key)
            executor_context = tls_context(root / "ca.pem", executor_cert, executor_key)

            gateway_token = "homepilot-ci-gateway-" + os.urandom(32).hex()
            gateway, gateway_port = start_mtls_gateway(
                endpoint,
                root / "ca.pem",
                collector_cert,
                collector_key,
                token=gateway_token,
            )
            wait_for_gateway(gateway_port, gateway, token=gateway_token)
            probe_status, probe_body = api_request(
                endpoint,
                admin_context,
                "GET",
                "/v1.41/containers/json?all=1&limit=200",
            )
            if probe_status != 200 or any(
                "/homepilot-authz-boundary-probe" in item.get("Names", [])
                for item in json.loads(probe_body)
            ):
                raise IntegrationFailure("gateway_authz_probe_changed_daemon_state")

            run(
                docker_cli(endpoint, *admin, "load", "--input", str(root / image_archive.name)),
                timeout=120,
            )
            run(
                docker_cli(
                    endpoint,
                    *admin,
                    "run",
                    "--detach",
                    "--name",
                    "homepilot-authz-probe",
                    "--label",
                    "com.docker.compose.project=fixture-lab",
                    "--label",
                    "com.docker.compose.service=web",
                    "--label",
                    "private.fixture=redaction-marker",
                    "--env",
                    "HP_TEST_SECRET=redaction-marker",
                    RUNTIME_IMAGE,
                    "python",
                    "-c",
                    "import time; time.sleep(300)",
                ),
                timeout=120,
            )

            list_status, list_body = api_request(
                endpoint, collector_context, "GET", "/v1.41/containers/json?all=1&limit=200"
            )
            if list_status != 200:
                raise IntegrationFailure(f"collector_list_denied:{list_status}")
            listed = json.loads(list_body)
            target = next(
                (item for item in listed if "/homepilot-authz-probe" in item.get("Names", [])),
                None,
            )
            if target is None:
                raise IntegrationFailure("collector_probe_container_missing")
            container_id = target["Id"]
            executor_targets_path.write_text(
                json.dumps(
                    [
                        {
                            "compose_project": "fixture-lab",
                            "service_id": "web",
                            "container_id": container_id,
                            "target_fingerprint": hashlib.sha256(
                                f"fixture-lab:web:{container_id}".encode()
                            ).hexdigest(),
                        }
                    ],
                    separators=(",", ":"),
                ),
                encoding="ascii",
            )
            executor_targets_path.chmod(0o600)
            inspect_status, _ = api_request(
                endpoint, collector_context, "GET", f"/v1.41/containers/{container_id}/json"
            )
            stats_status, stats_body = api_request(
                endpoint,
                collector_context,
                "GET",
                f"/v1.41/containers/{container_id}/stats?stream=false",
            )
            if inspect_status != 200 or stats_status != 200 or not stats_body:
                raise IntegrationFailure("collector_inspect_or_stats_denied")

            gateway_list_status, gateway_list_body = gateway_request(
                gateway_port,
                "/v1.41/containers/json?all=1&limit=200",
                token=gateway_token,
            )
            gateway_inspect_status, gateway_inspect_body = gateway_request(
                gateway_port,
                f"/v1.41/containers/{container_id}/json",
                token=gateway_token,
            )
            gateway_write_status, _ = gateway_request(
                gateway_port,
                f"/v1.41/containers/{container_id}/restart?t=10",
                token=gateway_token,
                method="POST",
            )
            gateway_bad_token_status, _ = gateway_request(
                gateway_port,
                "/v1.41/containers/json?all=1&limit=200",
                token="wrong-token",
            )
            projected_list = json.loads(gateway_list_body)
            projected_inspect = json.loads(gateway_inspect_body)
            inspect_serialized = json.dumps(projected_inspect)
            if (
                gateway_list_status != 200
                or not any(item.get("Id") == container_id for item in projected_list)
                or any("Names" in item or "Labels" in item for item in projected_list)
                or gateway_inspect_status != 200
                or projected_inspect.get("Id") != container_id
                or "Env" in projected_inspect.get("Config", {})
                or projected_inspect.get("Config", {}).get("Labels")
                != {
                    "com.docker.compose.project": "fixture-lab",
                    "com.docker.compose.service": "web",
                }
                or "Binds" in projected_inspect.get("HostConfig", {})
                or "redaction-marker" in inspect_serialized
                or gateway_write_status != 405
                or gateway_bad_token_status != 401
            ):
                raise IntegrationFailure("mtls_gateway_projection_or_denial_failed")

            executor_inspect_status, _ = api_request(
                endpoint, executor_context, "GET", f"/v1.41/containers/{container_id}/json"
            )
            executor_stop_status, _ = api_request(
                endpoint,
                executor_context,
                "POST",
                f"/v1.41/containers/{container_id}/stop?t=10",
            )
            executor_start_status, _ = api_request(
                endpoint,
                executor_context,
                "POST",
                f"/v1.41/containers/{container_id}/start",
            )
            executor_restart_status, _ = api_request(
                endpoint,
                executor_context,
                "POST",
                f"/v1.41/containers/{container_id}/restart?t=10",
            )
            if any(
                status != expected
                for status, expected in (
                    (executor_inspect_status, 200),
                    (executor_stop_status, 204),
                    (executor_start_status, 204),
                    (executor_restart_status, 204),
                )
            ):
                raise IntegrationFailure("executor_allowlisted_lifecycle_request_failed")
            other_id = container_id[:-1] + ("0" if container_id[-1] != "0" else "1")
            executor_other_target_status, executor_other_target_body = api_request(
                endpoint,
                executor_context,
                "POST",
                f"/v1.41/containers/{other_id}/restart?t=10",
            )
            if (
                executor_other_target_status < 400
                or b"authorization" not in executor_other_target_body.lower()
            ):
                raise IntegrationFailure("executor_unlisted_target_was_not_denied")
            executor_create_status, executor_create_body = api_request(
                endpoint,
                executor_context,
                "POST",
                "/v1.41/containers/create?name=homepilot-authz-executor-denied-probe",
                body=b"{}",
                headers={"Content-Type": "application/json"},
            )
            if executor_create_status < 400 or b"authorization" not in executor_create_body.lower():
                raise IntegrationFailure("executor_create_was_not_denied")

            denied_status, denied_body = api_request(
                endpoint,
                collector_context,
                "POST",
                "/v1.41/containers/create?name=homepilot-authz-denied-probe",
                body=b"{}",
                headers={"Content-Type": "application/json"},
            )
            if denied_status < 400 or b"authorization" not in denied_body.lower():
                raise IntegrationFailure("collector_create_was_not_denied_by_authz")
            unknown_status, unknown_body = api_request(
                endpoint,
                unknown_context,
                "GET",
                "/v1.41/containers/json?all=1&limit=200",
            )
            if unknown_status < 400 or b"authorization" not in unknown_body.lower():
                raise IntegrationFailure("unlisted_tls_identity_was_not_denied")
            encoded_status, encoded_body = api_request(
                endpoint,
                collector_context,
                "GET",
                "/v1.41/containers%2Fjson?all=1&limit=200",
            )
            if encoded_status < 400 or b"authorization" not in encoded_body.lower():
                raise IntegrationFailure("encoded_path_was_not_denied_by_authz")
            after_status, after_body = api_request(
                endpoint, collector_context, "GET", "/v1.41/containers/json?all=1&limit=200"
            )
            if (
                after_status != 200
                or b"homepilot-authz-denied-probe" in after_body
                or b"homepilot-authz-executor-denied-probe" in after_body
            ):
                raise IntegrationFailure("denied_create_changed_daemon_state")

            evidence["checks"] = {
                "tls_admin_identity_can_manage_disposable_daemon": True,
                "collector_container_list": list_status == 200,
                "collector_inspect": inspect_status == 200,
                "collector_stats": stats_status == 200,
                "gateway_mtls_daemon_list": gateway_list_status == 200,
                "gateway_mtls_inspect_projection": gateway_inspect_status == 200,
                "gateway_authz_readiness_probe_left_no_container": True,
                "gateway_write_method_denied": gateway_write_status == 405,
                "gateway_bad_token_denied": gateway_bad_token_status == 401,
                "executor_allowlisted_inspect": executor_inspect_status == 200,
                "executor_allowlisted_stop": executor_stop_status == 204,
                "executor_allowlisted_start": executor_start_status == 204,
                "executor_allowlisted_restart": executor_restart_status == 204,
                "executor_unlisted_target_denied": executor_other_target_status >= 400,
                "executor_create_denied": executor_create_status >= 400,
                "collector_create_denied_by_daemon_authz": denied_status >= 400,
                "unknown_tls_identity_denied": unknown_status >= 400,
                "encoded_path_denied": encoded_status >= 400,
                "denied_write_left_no_container": True,
            }
            evidence["evidence"] = {
                "probe_container_count": 1,
                "inspect_response_saved": False,
                "tls_private_keys_saved": False,
                "docker_socket_shared_with_homepilot_api": False,
                "gateway_daemon_socket_mounted": False,
            }
            return evidence
        finally:
            if gateway is not None and gateway.poll() is None:
                gateway.terminate()
                try:
                    gateway.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    gateway.kill()
                    gateway.wait(timeout=5)
            run(["docker", "rm", "--force", container_name], timeout=60, check=False)
            if plugin_process is not None and plugin_process.poll() is None:
                plugin_process.terminate()
                try:
                    plugin_process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    plugin_process.kill()
                    plugin_process.wait(timeout=5)


def main() -> int:
    output = Path(
        os.getenv("HOMEPILOT_AUTHZ_EVIDENCE_PATH", "artifacts/docker-authz-integration.json")
    )
    try:
        result = run_integration()
    except Exception as exc:
        write_result(
            output,
            {
                "schema_version": 1,
                "status": "failed",
                "failure_type": type(exc).__name__,
                "failure_code": str(exc),
            },
        )
        print(f"Docker AuthZ integration failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    result["status"] = "passed"
    write_result(output, result)
    print("Docker AuthZ integration passed (limited result evidence written).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
