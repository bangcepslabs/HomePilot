"""Fail-closed Docker Engine HTTP authorization plugin.

The plugin is an authorization boundary, not a response projection layer. The
Docker Gateway must continue to remove sensitive inspect fields. Docker's
authorization API does not cover native gRPC calls or upgraded stream traffic;
this plugin must not be treated as a complete daemon isolation boundary.
"""

from __future__ import annotations

import json
import os
import re
import socketserver
import stat
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

API_VERSION = "v1.41"
MAX_PLUGIN_REQUEST_BYTES = 128 * 1024
COLLECTOR_SUBJECT = "homepilot-collector"
EXECUTOR_SUBJECT = "homepilot-executor"
CONTAINER_ID_PATTERN = re.compile(r"[a-f0-9]{12,64}\Z")


def _strict_json(raw: bytes) -> dict:
    def pairs(items: list[tuple[str, object]]) -> dict:
        result: dict = {}
        for key, value in items:
            if key in result:
                raise ValueError("duplicate_json_key")
            result[key] = value
        return result

    value = json.loads(raw, object_pairs_hook=pairs)
    if not isinstance(value, dict):
        raise ValueError("json_object_required")
    return value


def _request_body_is_empty(value: object) -> bool:
    # Docker serializes a Go []byte field as base64 JSON text. Empty requests
    # normally arrive as an empty string or an omitted field.
    return value in (None, "", b"")


def _upgrade_requested(headers: object) -> bool:
    if not isinstance(headers, dict):
        return True
    for key, value in headers.items():
        if not isinstance(key, str):
            return True
        if key.casefold() not in {"upgrade", "connection"}:
            continue
        values = value if isinstance(value, list) else [value]
        if any(not isinstance(item, str) for item in values):
            return True
        if key.casefold() == "upgrade" and any(item.strip() for item in values):
            return True
        if key.casefold() == "connection" and any(
            "upgrade" in {part.strip().casefold() for part in item.split(",")} for item in values
        ):
            return True
    return False


def _collector_route_allowed(method: str, request_uri: str, headers: object) -> bool:
    if method != "GET" or _upgrade_requested(headers):
        return False
    if _request_uri_is_noncanonical(request_uri):
        return False
    try:
        parsed = urlsplit(request_uri)
    except ValueError:
        return False
    if parsed.scheme or parsed.netloc or parsed.fragment:
        return False
    path = parsed.path
    if not path.startswith(f"/{API_VERSION}/") or "//" in path:
        return False
    parts = path.split("/")
    if any(part in {".", ".."} for part in parts):
        return False

    if path == f"/{API_VERSION}/containers/json":
        try:
            query = parse_qsl(parsed.query, keep_blank_values=True, strict_parsing=True)
        except ValueError:
            return False
        return len(query) == 2 and set(query) == {("all", "1"), ("limit", "200")}
    if parsed.query:
        match = re.fullmatch(rf"/{API_VERSION}/containers/([a-f0-9]{{12,64}})/(json|stats)", path)
        if not match:
            return False
        endpoint = match.group(2)
        if endpoint != "stats":
            return False
        try:
            query = parse_qsl(parsed.query, keep_blank_values=True, strict_parsing=True)
        except ValueError:
            return False
        return query == [("stream", "false")]
    match = re.fullmatch(rf"/{API_VERSION}/containers/([a-f0-9]{{12,64}})/(json|stats)", path)
    return bool(match and match.group(2) == "json")


def _executor_route_allowed(
    method: str, request_uri: str, headers: object, allowed_container_ids: set[str]
) -> bool:
    if method not in {"GET", "POST"} or _upgrade_requested(headers):
        return False
    if _request_uri_is_noncanonical(request_uri):
        return False
    try:
        parsed = urlsplit(request_uri)
    except ValueError:
        return False
    if parsed.scheme or parsed.netloc or parsed.fragment:
        return False
    if not parsed.path.startswith(f"/{API_VERSION}/") or "//" in parsed.path:
        return False
    match = re.fullmatch(
        rf"/{API_VERSION}/containers/([a-f0-9]{{12,64}})/(json|start|stop|restart)",
        parsed.path,
    )
    if match is None or match.group(1) not in allowed_container_ids:
        return False
    operation = match.group(2)
    if method == "GET":
        return operation == "json" and not parsed.query
    if operation == "start":
        return not parsed.query
    if operation in {"stop", "restart"}:
        try:
            return parse_qsl(parsed.query, keep_blank_values=True, strict_parsing=True) == [
                ("t", "10")
            ]
        except ValueError:
            return False
    return False


def _request_uri_is_noncanonical(request_uri: str) -> bool:
    # urllib.parse.urlsplit() strips tabs, CR, and LF before parsing. Reject the
    # original bytes first so a malformed request cannot normalize into a route.
    return (
        "%" in request_uri
        or "\\" in request_uri
        or "#" in request_uri
        or any(ord(character) < 0x20 or ord(character) == 0x7F for character in request_uri)
    )


def _load_executor_target_ids(path: str | None) -> set[str]:
    """Read a small, private, fail-closed container ID allowlist."""
    if not path:
        return set()
    try:
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(path, flags)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_size > 16_384
                or (os.name != "nt" and info.st_mode & (stat.S_IWGRP | stat.S_IWOTH))
            ):
                return set()
            payload = json.loads(stream.read(16_385))
        if not isinstance(payload, list) or len(payload) > 100:
            return set()
        target_ids: set[str] = set()
        target_keys: set[tuple[str, str]] = set()
        for item in payload:
            if not isinstance(item, dict) or set(item) != {
                "compose_project",
                "service_id",
                "container_id",
                "target_fingerprint",
            }:
                return set()
            project = item["compose_project"]
            service = item["service_id"]
            container_id = item["container_id"]
            fingerprint = item["target_fingerprint"]
            if (
                not isinstance(project, str)
                or not re.fullmatch(r"[A-Za-z0-9_.-]{1,63}", project)
                or not isinstance(service, str)
                or not re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", service)
                or any(
                    marker in value.casefold()
                    for marker in (
                        "homepilot",
                        "host-agent",
                        "collector",
                        "executor",
                        "database",
                        "-db",
                    )
                    for value in (project, service)
                )
                or not isinstance(container_id, str)
                or not CONTAINER_ID_PATTERN.fullmatch(container_id)
                or not isinstance(fingerprint, str)
                or not re.fullmatch(r"[a-f0-9]{64}", fingerprint)
            ):
                return set()
            key = (project, service)
            if key in target_keys or container_id in target_ids:
                return set()
            target_keys.add(key)
            target_ids.add(container_id)
        return target_ids
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        return set()


def authorize_request(
    request: dict,
    *,
    collector_subject: str = COLLECTOR_SUBJECT,
    executor_subject: str = EXECUTOR_SUBJECT,
    admin_subject: str | None = None,
    executor_target_ids: set[str] | None = None,
) -> tuple[bool, str]:
    """Authorize one Docker daemon HTTP request; unknown shapes deny by default."""
    if not isinstance(request, dict):
        return False, "authorization_request_invalid_type:object"
    required = ("User", "UserAuthNMethod", "RequestMethod", "RequestUri")
    for field in required:
        if field not in request:
            return False, f"authorization_request_missing:{field}"
        if not isinstance(request[field], str):
            return False, f"authorization_request_invalid_type:{field}"
    user = request["User"]
    auth_method = request["UserAuthNMethod"]
    method = request["RequestMethod"]
    uri = request["RequestUri"]
    body = request.get("RequestBody")
    headers = request.get("RequestHeaders", request.get("RequestHeader"))
    if not isinstance(headers, dict):
        return False, "authorization_request_invalid_type:RequestHeaders"
    # Docker's Unix-socket callers have no authenticated subject. Never treat
    # them as the Collector or administrator.
    if auth_method != "TLS":
        return False, "authenticated_tls_identity_required"
    if admin_subject and user == admin_subject:
        return True, ""
    if user == executor_subject:
        if _request_body_is_empty(body) and _executor_route_allowed(
            method, uri, headers, executor_target_ids or set()
        ):
            return True, ""
        return False, "docker_request_not_allowed"
    if user != collector_subject or not _request_body_is_empty(body):
        return False, "docker_request_not_allowed"
    if not _collector_route_allowed(method, uri, headers):
        return False, "docker_request_not_allowed"
    return True, ""


def _response(value: dict) -> bytes:
    return json.dumps(value, separators=(",", ":")).encode("utf-8")


class AuthorizationPluginHandler(BaseHTTPRequestHandler):
    server_version = "HomePilotDockerAuthZ/1"
    protocol_version = "HTTP/1.1"

    def do_POST(self) -> None:
        if self.path == "/Plugin.Activate":
            self._send(200, {"Implements": ["authz"]})
            return
        if self.path not in {"/AuthZPlugin.AuthZReq", "/AuthZPlugin.AuthZRes"}:
            self._send(404, {"Allow": False, "Msg": "plugin route denied", "Err": ""})
            return
        try:
            length = int(self.headers.get("Content-Length", "-1"))
        except ValueError:
            length = -1
        if length < 0 or length > MAX_PLUGIN_REQUEST_BYTES:
            self._send(200, {"Allow": False, "Msg": "plugin request denied", "Err": ""})
            return
        try:
            request = _strict_json(self.rfile.read(length))
        except (UnicodeDecodeError, ValueError, json.JSONDecodeError):
            self._send(200, {"Allow": False, "Msg": "plugin request denied", "Err": ""})
            return
        # Response authorization intentionally repeats the same request policy.
        # It does not modify the Docker response body; the Gateway projection
        # remains responsible for removing inspect secrets.
        allowed, reason = authorize_request(
            request,
            collector_subject=os.getenv(
                "HOMEPILOT_DOCKER_AUTHZ_COLLECTOR_SUBJECT", COLLECTOR_SUBJECT
            ),
            executor_subject=os.getenv("HOMEPILOT_DOCKER_AUTHZ_EXECUTOR_SUBJECT", EXECUTOR_SUBJECT),
            admin_subject=os.getenv("HOMEPILOT_DOCKER_AUTHZ_ADMIN_SUBJECT", "").strip() or None,
            executor_target_ids=_load_executor_target_ids(
                os.getenv("HOMEPILOT_DOCKER_AUTHZ_EXECUTOR_TARGETS_FILE")
            ),
        )
        self._send(200, {"Allow": allowed, "Msg": reason, "Err": ""})

    def _send(self, status: int, value: dict) -> None:
        body = _response(value)
        self.send_response(status)
        self.send_header("Content-Type", "application/vnd.docker.plugins.v1+json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, _format: str, *_args: object) -> None:
        return


UnixStreamServer = getattr(socketserver, "UnixStreamServer", socketserver.TCPServer)


class ThreadingUnixHTTPServer(socketserver.ThreadingMixIn, UnixStreamServer):
    daemon_threads = True
    request_queue_size = 32


def serve(socket_path: str) -> None:
    path = Path(socket_path)
    if not path.is_absolute():
        raise ValueError("Docker AuthZ socket path must be absolute")
    if not path.parent.is_dir():
        raise ValueError("Docker AuthZ runtime directory is unavailable")
    if path.exists():
        if not stat.S_ISSOCK(path.lstat().st_mode):
            raise ValueError("Docker AuthZ socket path is not a socket")
        path.unlink()
    server = ThreadingUnixHTTPServer(str(path), AuthorizationPluginHandler)
    path.chmod(0o600)
    try:
        server.serve_forever(poll_interval=0.25)
    finally:
        server.server_close()
        try:
            path.unlink()
        except FileNotFoundError:
            pass


def main() -> int:
    if sys.platform != "linux":
        raise SystemExit("Docker authorization plugin requires Linux")
    socket_path = os.getenv(
        "HOMEPILOT_DOCKER_AUTHZ_SOCKET", "/run/homepilot-docker-authz/authz.sock"
    )
    serve(socket_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
