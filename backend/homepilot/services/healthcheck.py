import asyncio
import http.client
import ipaddress
import socket
import ssl
import time
from urllib.parse import urlsplit

from homepilot.services.adapters import AdapterObservation

MAX_RESPONSE_BYTES = 4096
_METADATA_HOSTS = {"metadata.google.internal", "metadata", "metadata.azure.internal"}
_METADATA_IPS = tuple(
    ipaddress.ip_network(value)
    for value in (
        "169.254.169.254/32",
        "169.254.170.2/32",
        "100.100.100.200/32",
        "fd00:ec2::254/128",
    )
)


class HealthTargetError(ValueError):
    pass


def validate_health_target(url: str | None, allowed_targets: list[str]) -> tuple[str, int]:
    if not url:
        raise HealthTargetError("target_required")
    parsed = urlsplit(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise HealthTargetError("invalid_scheme_or_host")
    if parsed.username is not None or parsed.password is not None or parsed.fragment:
        raise HealthTargetError("credentials_or_fragment_forbidden")
    if parsed.query:
        raise HealthTargetError("query_parameters_forbidden")
    try:
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
    except ValueError as exc:
        raise HealthTargetError("invalid_port") from exc
    host = parsed.hostname.rstrip(".").encode("idna").decode("ascii").casefold()
    if not 1 <= port <= 65535:
        raise HealthTargetError("invalid_port")
    if host in _METADATA_HOSTS:
        raise HealthTargetError("metadata_target_forbidden")
    try:
        address = ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        address = None
    if address and any(address in network for network in _METADATA_IPS):
        raise HealthTargetError("metadata_target_forbidden")
    allowed = set()
    for item in allowed_targets:
        candidate = urlsplit("//" + item)
        try:
            allowed_port = candidate.port
        except ValueError:
            continue
        if candidate.hostname and allowed_port:
            normalized = candidate.hostname.rstrip(".").encode("idna").decode("ascii").casefold()
            allowed.add((normalized, allowed_port))
    if (host, port) not in allowed:
        raise HealthTargetError("target_not_allowlisted")
    return host, port


async def check_http(service, allowed_targets: list[str]) -> AdapterObservation:
    try:
        host, port = validate_health_target(service.target_url, allowed_targets)
    except HealthTargetError as exc:
        return AdapterObservation(source="HTTP", error_type=str(exc), success=False)
    try:
        return await asyncio.wait_for(
            asyncio.to_thread(_request, service.target_url, host, port, service.timeout_seconds),
            timeout=service.timeout_seconds + 0.25,
        )
    except TimeoutError:
        return AdapterObservation(source="HTTP", error_type="timeout", success=False)


def _request(url: str, host: str, port: int, timeout: int) -> AdapterObservation:
    parsed = urlsplit(url)
    started = time.perf_counter()
    try:
        records = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror:
        return AdapterObservation(source="HTTP", error_type="dns_error", success=False)
    ips = []
    for record in records:
        ip = record[4][0]
        if ip not in ips:
            ips.append(ip)
    if not ips:
        return AdapterObservation(source="HTTP", error_type="dns_error", success=False)
    for value in ips:
        try:
            address = ipaddress.ip_address(value)
            address = (
                address.ipv4_mapped
                if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped
                else address
            )
            if any(address in network for network in _METADATA_IPS):
                return AdapterObservation(
                    source="HTTP", error_type="metadata_target_forbidden", success=False
                )
        except ValueError:
            return AdapterObservation(source="HTTP", error_type="dns_error", success=False)
    connection_cls = _PinnedHTTPSConnection if parsed.scheme == "https" else _PinnedHTTPConnection
    last_error = "connection_error"
    deadline = time.monotonic() + timeout
    for ip in ips[:4]:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            last_error = "timeout"
            break
        connection = connection_cls(host, port, ip, timeout)
        connection.timeout = remaining
        try:
            path = parsed.path or "/"
            if parsed.query:
                path += "?" + parsed.query
            connection.request(
                "GET",
                path,
                headers={
                    "Host": parsed.netloc,
                    "Connection": "close",
                    "User-Agent": "HomePilot-Health/1",
                },
            )
            response = connection.getresponse()
            # Consume only a small bounded amount. Body contents are intentionally discarded.
            response.read(MAX_RESPONSE_BYTES + 1)
            status = response.status
            elapsed = round((time.perf_counter() - started) * 1000, 3)
            if 300 <= status < 400:
                return AdapterObservation(
                    source="HTTP",
                    error_type="redirect_disabled",
                    success=False,
                    http_status=status,
                    response_ms=elapsed,
                )
            success = 200 <= status < 300
            return AdapterObservation(
                source="HTTP",
                health_state="HEALTHY" if success else "UNHEALTHY",
                error_type=None if success else "http_error",
                success=success,
                http_status=status,
                response_ms=elapsed,
            )
        except TimeoutError:
            last_error = "timeout"
        except ssl.SSLCertVerificationError:
            last_error = "tls_error"
        except ssl.SSLError:
            last_error = "tls_error"
        except OSError:
            last_error = "connection_error"
        except http.client.HTTPException:
            last_error = "response_error"
        finally:
            connection.close()
    return AdapterObservation(
        source="HTTP",
        error_type=last_error,
        success=False,
        response_ms=round((time.perf_counter() - started) * 1000, 3),
    )


class _PinnedHTTPConnection(http.client.HTTPConnection):
    def __init__(self, host, port, ip, timeout):
        super().__init__(host, port, timeout=timeout)
        self._pinned_ip = ip

    def connect(self):
        self.sock = socket.create_connection((self._pinned_ip, self.port), self.timeout)


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, host, port, ip, timeout):
        super().__init__(host, port, timeout=timeout, context=ssl.create_default_context())
        self._pinned_ip = ip

    def connect(self):
        sock = socket.create_connection((self._pinned_ip, self.port), self.timeout)
        try:
            self.sock = self._context.wrap_socket(sock, server_hostname=self.host)
        except BaseException:
            sock.close()
            raise
