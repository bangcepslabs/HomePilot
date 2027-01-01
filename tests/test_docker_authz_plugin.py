import json
import os
import socket
import socketserver
import threading

import pytest
from homepilot.services import docker_authz_plugin
from homepilot.services.docker_authz_plugin import authorize_request

CONTAINER_ID = "abcdef0123456789"


def request(
    *,
    user: str = "homepilot-collector",
    auth_method: str = "TLS",
    method: str = "GET",
    uri: str = "/v1.41/containers/json?all=1&limit=200",
    body: str = "",
    headers: dict | None = None,
) -> dict:
    return {
        "User": user,
        "UserAuthNMethod": auth_method,
        "RequestMethod": method,
        "RequestUri": uri,
        "RequestBody": body,
        "RequestHeaders": headers or {},
    }


def test_collector_can_read_only_exact_container_projection_inputs():
    routes = (
        "/v1.41/containers/json?all=1&limit=200",
        "/v1.41/containers/json?limit=200&all=1",
        f"/v1.41/containers/{CONTAINER_ID}/json",
        f"/v1.41/containers/{CONTAINER_ID}/stats?stream=false",
    )
    for uri in routes:
        allowed, reason = authorize_request(request(uri=uri))
        assert allowed, (uri, reason)


def test_collector_denies_writes_control_exec_and_unknown_routes():
    requests = (
        request(method="POST", uri="/v1.41/containers/create"),
        request(method="POST", uri=f"/v1.41/containers/{CONTAINER_ID}/start"),
        request(method="DELETE", uri=f"/v1.41/containers/{CONTAINER_ID}"),
        request(method="POST", uri="/v1.41/containers/create?name=probe"),
        request(method="POST", uri="/v1.41/containers/abcdef012345/exec"),
        request(uri=f"/v1.41/containers/{CONTAINER_ID}/stats?stream=true"),
        request(uri="/v1.41/images/json"),
        request(uri="/grpc"),
        request(uri="/v1.41/containers/json?all=1&limit=200&filters=%7B%7D"),
    )
    assert all(not authorize_request(item)[0] for item in requests)


def test_collector_denies_noncanonical_paths_and_upgrade_requests():
    requests = (
        request(uri=f"/v1.41//containers/{CONTAINER_ID}/json"),
        request(uri=f"/v1.41/containers/%2e%2e/{CONTAINER_ID}/json"),
        request(uri=f"/v1.41/containers/{CONTAINER_ID}/../json"),
        request(uri=f"/v1.41/containers/{CONTAINER_ID}/json?size=1"),
        request(uri="/v1.41/containers/json?\tall=1&limit=200"),
        request(uri="/v1.41/containers/json?all=1&limit=200\n"),
        request(uri="\r/v1.41/containers/json?all=1&limit=200"),
        request(uri="http://daemon/v1.41/containers/json?all=1&limit=200"),
        request(
            uri=f"/v1.41/containers/{CONTAINER_ID}/json",
            headers={"Upgrade": ["tcp"], "Connection": ["Upgrade"]},
        ),
        request(body="eyJIb3N0Q29uZmlnIjp7fX0="),
    )
    assert all(not authorize_request(item)[0] for item in requests)


def test_collector_and_executor_deny_control_characters_in_raw_uri():
    collector_uri = "/v1.41/containers/json?all=1&limit=200"
    executor_uri = f"/v1.41/containers/{CONTAINER_ID}/restart?t=10"
    for codepoint in (*range(0x20), 0x7F):
        marker = chr(codepoint)
        assert not authorize_request(request(uri=collector_uri + marker))[0]
        assert not authorize_request(
            request(
                user=docker_authz_plugin.EXECUTOR_SUBJECT,
                method="POST",
                uri=executor_uri + marker,
            ),
            executor_target_ids={CONTAINER_ID},
        )[0]


def test_unix_unknown_and_unconfigured_admin_identity_are_denied():
    assert not authorize_request(request(auth_method=""))[0]
    assert not authorize_request(request(user="", auth_method=""))[0]
    assert not authorize_request(request(user="another-client"))[0]
    admin_request = request(user="homepilot-admin", method="POST", uri="/v1.41/containers/create")
    assert not authorize_request(admin_request)[0]
    assert authorize_request(admin_request, admin_subject="homepilot-admin")[0]
    assert not authorize_request(request(user="homepilot-admin", auth_method="", method="POST"))[0]


def test_malformed_plugin_request_is_denied():
    assert authorize_request({}) == (False, "authorization_request_missing:User")
    malformed = request()
    malformed["RequestUri"] = []
    assert authorize_request(malformed) == (
        False,
        "authorization_request_invalid_type:RequestUri",
    )
    assert authorize_request(None) == (False, "authorization_request_invalid_type:object")


@pytest.mark.skipif(
    not hasattr(socketserver, "UnixStreamServer"),
    reason="Docker AuthZ plugin uses a Unix socket on Linux",
)
def test_plugin_exposes_docker_handshake_and_authz_rpc_over_unix_socket(tmp_path):
    socket_path = tmp_path / "authz.sock"
    server = docker_authz_plugin.ThreadingUnixHTTPServer(
        str(socket_path), docker_authz_plugin.AuthorizationPluginHandler
    )
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()

    def post(path: str, value: dict) -> tuple[int, dict]:
        body = json.dumps(value, separators=(",", ":")).encode()
        client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        client.connect(str(socket_path))
        client.sendall(
            b"POST "
            + path.encode()
            + b" HTTP/1.1\r\nHost: docker\r\nContent-Type: application/json\r\nContent-Length: "
            + str(len(body)).encode()
            + b"\r\nConnection: close\r\n\r\n"
            + body
        )
        chunks = []
        while True:
            chunk = client.recv(4096)
            if not chunk:
                break
            chunks.append(chunk)
        client.close()
        response = b"".join(chunks)
        header, response_body = response.split(b"\r\n\r\n", 1)
        status = int(header.split(b" ", 2)[1])
        return status, json.loads(response_body)

    try:
        assert post("/Plugin.Activate", {}) == (200, {"Implements": ["authz"]})
        status, response = post(
            "/AuthZPlugin.AuthZReq",
            request(uri=f"/v1.41/containers/{CONTAINER_ID}/json"),
        )
        assert status == 200
        assert response == {"Allow": True, "Msg": "", "Err": ""}
        status, response = post(
            "/AuthZPlugin.AuthZReq",
            request(method="POST", uri=f"/v1.41/containers/{CONTAINER_ID}/start"),
        )
        assert status == 200
        assert response["Allow"] is False
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=2)


def test_executor_identity_is_bound_to_exact_target_and_lifecycle_routes():
    executor = request(
        user=docker_authz_plugin.EXECUTOR_SUBJECT,
        method="POST",
        uri=f"/v1.41/containers/{CONTAINER_ID}/restart?t=10",
    )
    assert authorize_request(executor, executor_target_ids={CONTAINER_ID}) == (True, "")
    for method, route in (
        ("POST", f"/v1.41/containers/{CONTAINER_ID}/start"),
        ("POST", f"/v1.41/containers/{CONTAINER_ID}/stop?t=10"),
        ("GET", f"/v1.41/containers/{CONTAINER_ID}/json"),
    ):
        assert authorize_request(
            request(user=docker_authz_plugin.EXECUTOR_SUBJECT, method=method, uri=route),
            executor_target_ids={CONTAINER_ID},
        ) == (True, "")

    denied = (
        request(
            user=docker_authz_plugin.EXECUTOR_SUBJECT,
            method="POST",
            uri=f"/v1.41/containers/{CONTAINER_ID}/exec",
        ),
        request(
            user=docker_authz_plugin.EXECUTOR_SUBJECT,
            method="POST",
            uri=f"/v1.41/containers/{CONTAINER_ID}/restart?t=10",
            body="eyJIb3N0Q29uZmlnIjp7fX0=",
        ),
        request(
            user=docker_authz_plugin.EXECUTOR_SUBJECT,
            method="POST",
            uri=f"/v1.41/containers/{CONTAINER_ID}/restart?t=10",
            headers={"Upgrade": ["tcp"], "Connection": ["Upgrade"]},
        ),
        request(
            user=docker_authz_plugin.EXECUTOR_SUBJECT,
            method="POST",
            uri=f"/v1.41/containers/{CONTAINER_ID}/restart?\tt=10",
        ),
        request(
            user=docker_authz_plugin.EXECUTOR_SUBJECT,
            method="POST",
            uri=f"/v1.41/containers/{CONTAINER_ID}/restart?t=10\n",
        ),
    )
    for value in denied:
        assert authorize_request(value, executor_target_ids={CONTAINER_ID}) == (
            False,
            "docker_request_not_allowed",
        )


def test_executor_route_is_denied_without_an_exact_allowlisted_id():
    value = request(
        user=docker_authz_plugin.EXECUTOR_SUBJECT,
        method="POST",
        uri=f"/v1.41/containers/{CONTAINER_ID}/restart?t=10",
    )
    assert authorize_request(value) == (False, "docker_request_not_allowed")
    assert authorize_request(value, executor_target_ids={"abcdef012345ffff"}) == (
        False,
        "docker_request_not_allowed",
    )


def test_executor_target_file_is_strict_and_fails_closed(tmp_path):
    allowlist = tmp_path / "executor-targets.json"
    entry = {
        "compose_project": "fixture-lab",
        "service_id": "web",
        "container_id": CONTAINER_ID,
        "target_fingerprint": "a" * 64,
    }
    allowlist.write_text(json.dumps([entry]), encoding="utf-8")
    allowlist.chmod(0o600)
    assert docker_authz_plugin._load_executor_target_ids(str(allowlist)) == {CONTAINER_ID}

    allowlist.write_text(json.dumps([{**entry, "container_id": "../other"}]), encoding="utf-8")
    assert docker_authz_plugin._load_executor_target_ids(str(allowlist)) == set()
    assert docker_authz_plugin._load_executor_target_ids(str(tmp_path / "missing.json")) == set()

    if os.name != "nt":
        allowlist.write_text(json.dumps([entry]), encoding="utf-8")
        allowlist.chmod(0o666)
        assert docker_authz_plugin._load_executor_target_ids(str(allowlist)) == set()
