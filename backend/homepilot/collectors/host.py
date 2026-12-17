import os
import platform
import socket
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import psutil

from homepilot.collectors.base import CollectionQuality, MetricSnapshot
from homepilot.core.config import CollectionMode


class HostMetricsCollector:
    """Collects values with an explicit observation scope; never infers host data in a container."""

    def __init__(self, mode: CollectionMode, host_id: str = "local") -> None:
        self.mode = mode
        self.host_id = host_id
        self._started_monotonic = time.monotonic()
        self._previous_network: tuple[int, int] | None = None
        self._previous_cpu_time: tuple[int, float] | None = None
        self._cpu_primed = False

    def prime(self) -> None:
        if self.mode in {CollectionMode.LOCAL_PROCESS, CollectionMode.CONTAINER}:
            psutil.cpu_percent(interval=None)
            psutil.cpu_percent(interval=None, percpu=True)
            self._cpu_primed = True

    def collect_once(self) -> MetricSnapshot:
        now = datetime.now(UTC)
        if self.mode is CollectionMode.MOCK:
            return self._mock(now)
        if self.mode is CollectionMode.HOST_AGENT:
            return self._unavailable(now)
        if self.mode is CollectionMode.CONTAINER:
            return self._collect_container(now)
        return self._collect_local(now)

    def _mock(self, now: datetime) -> MetricSnapshot:
        return MetricSnapshot(
            measured_at=now,
            host_id=self.host_id,
            collection_mode=self.mode,
            host_scope="mock",
            quality=CollectionQuality.MOCK,
            quality_reason="deterministic mock sample; not an observation",
            host_name="mock-host",
            os_name="Mock OS",
            kernel_version="mock-kernel",
            cpu_model="Mock CPU",
            logical_cores=4,
            physical_cores=2,
            memory_total_bytes=8 * 1024**3,
            memory_available_bytes=4 * 1024**3,
            cpu_percent=12.5,
            cpu_per_core_percent=[10.0, 15.0, 5.0, 20.0],
            memory_used_bytes=4 * 1024**3,
            memory_percent=50.0,
            swap_total_bytes=2 * 1024**3,
            swap_used_bytes=0,
            swap_percent=0.0,
            disk_total_bytes=100 * 1024**3,
            disk_used_bytes=30 * 1024**3,
            disk_free_bytes=70 * 1024**3,
            disk_percent=30.0,
            network_bytes_sent=1024,
            network_bytes_received=2048,
            boot_time=None,
            uptime_seconds=3600,
            temperatures_celsius={},
            unsupported={"boot_time": "not observed in mock mode"},
        )

    def _unavailable(self, now: datetime) -> MetricSnapshot:
        return MetricSnapshot(
            measured_at=now,
            host_id=self.host_id,
            collection_mode=self.mode,
            host_scope="host-agent",
            quality=CollectionQuality.UNAVAILABLE,
            quality_reason="host agent is not configured",
            cpu_per_core_percent=[],
            temperatures_celsius={},
            unsupported={"all": "host agent is not configured"},
        )

    def _collect_local(self, now: datetime) -> MetricSnapshot:
        unsupported: dict[str, str] = {}
        memory = psutil.virtual_memory()
        swap = psutil.swap_memory()
        system_root = os.environ.get("SystemDrive", "/")
        disk = psutil.disk_usage(system_root)
        net = psutil.net_io_counters()
        if not self._cpu_primed:
            cpu = None
            per_core: list[float | None] = []
            unsupported["cpu_percent"] = "initial sample is warming up"
        else:
            cpu = psutil.cpu_percent(interval=0.1)
            per_core = psutil.cpu_percent(interval=0.1, percpu=True)
        try:
            temperatures = {
                name: reading.current
                for name, readings in psutil.sensors_temperatures(fahrenheit=False).items()
                for reading in readings
            }
            if not temperatures:
                unsupported["temperatures_celsius"] = "no temperature sensors reported"
        except (AttributeError, OSError, NotImplementedError):
            temperatures = {}
            unsupported["temperatures_celsius"] = "temperature sensors are unsupported"
        boot_epoch = psutil.boot_time()
        sent, received = self._network_counters(net.bytes_sent, net.bytes_recv, unsupported)
        return MetricSnapshot(
            measured_at=now,
            host_id=self.host_id,
            collection_mode=self.mode,
            host_scope="local-process-host",
            quality=CollectionQuality.PARTIAL if unsupported else CollectionQuality.GOOD,
            quality_reason="; ".join(unsupported.values()) or None,
            host_name=socket.gethostname(),
            os_name=f"{platform.system()} {platform.release()}",
            kernel_version=platform.version(),
            cpu_model=self._cpu_model_local(),
            logical_cores=psutil.cpu_count(logical=True),
            physical_cores=psutil.cpu_count(logical=False),
            memory_total_bytes=memory.total,
            memory_available_bytes=memory.available,
            cpu_percent=cpu,
            cpu_per_core_percent=per_core,
            memory_used_bytes=memory.used,
            memory_percent=memory.percent,
            swap_total_bytes=swap.total,
            swap_used_bytes=swap.used,
            swap_percent=swap.percent,
            disk_total_bytes=disk.total,
            disk_used_bytes=disk.used,
            disk_free_bytes=disk.free,
            disk_percent=disk.percent,
            network_bytes_sent=sent,
            network_bytes_received=received,
            boot_time=datetime.fromtimestamp(boot_epoch, UTC),
            uptime_seconds=max(0.0, time.time() - boot_epoch),
            temperatures_celsius=temperatures,
            unsupported=unsupported,
        )

    def _collect_container(self, now: datetime) -> MetricSnapshot:
        unsupported: dict[str, str] = {}
        unsupported.update(
            {
                "cpu_per_core_percent": (
                    "per-core CPU counters are not exposed by the container cgroup"
                ),
                "physical_cores": "physical host core count is not observable in a container",
                "boot_time": "Linux host boot time is not a container-scoped measurement",
                "temperatures_celsius": (
                    "host temperature sensors are not exposed to this container"
                ),
            }
        )
        cpu_percent = self._container_cpu_percent(unsupported)
        memory_used, memory_total = self._read_cgroup_memory(unsupported)
        swap_used, swap_total = self._read_cgroup_swap(unsupported)
        try:
            disk = psutil.disk_usage("/")
        except (OSError, PermissionError):
            disk = None
            unsupported["disk"] = "container root filesystem is unavailable"
        try:
            network = psutil.net_io_counters()
            sent, received = self._network_counters(
                network.bytes_sent, network.bytes_recv, unsupported
            )
        except (OSError, AttributeError):
            sent = received = None
            unsupported["network"] = "container network namespace counters are unavailable"
        uptime = max(0.0, time.monotonic() - self._started_monotonic)
        return MetricSnapshot(
            measured_at=now,
            host_id=self.host_id,
            collection_mode=self.mode,
            host_scope="container",
            quality=CollectionQuality.PARTIAL if unsupported else CollectionQuality.GOOD,
            quality_reason="; ".join(unsupported.values()) or None,
            host_name=None,
            host_name_reason="container hostname is not the host server identity",
            os_name=f"{platform.system()} container kernel",
            kernel_version=platform.release(),
            cpu_model=None,
            logical_cores=self._container_cpu_limit(unsupported),
            physical_cores=None,
            memory_total_bytes=memory_total,
            memory_available_bytes=(memory_total - memory_used)
            if memory_total is not None and memory_used is not None
            else None,
            cpu_percent=cpu_percent,
            cpu_per_core_percent=[],
            memory_used_bytes=memory_used,
            memory_percent=(memory_used * 100 / memory_total)
            if memory_used is not None and memory_total
            else None,
            swap_total_bytes=swap_total,
            swap_used_bytes=swap_used,
            swap_percent=(swap_used * 100 / swap_total)
            if swap_used is not None and swap_total
            else None,
            disk_total_bytes=disk.total if disk else None,
            disk_used_bytes=disk.used if disk else None,
            disk_free_bytes=disk.free if disk else None,
            disk_percent=disk.percent if disk else None,
            network_bytes_sent=sent,
            network_bytes_received=received,
            boot_time=None,
            uptime_seconds=uptime,
            temperatures_celsius={},
            unsupported=unsupported,
        )

    def _container_cpu_percent(self, unsupported: dict[str, str]) -> float | None:
        try:
            stats = self._read_cgroup_file("cpu.stat")
            limits = self._read_cgroup_file("cpu.max")
            usage_usec = int(
                next(
                    line.split()[1] for line in stats.splitlines() if line.startswith("usage_usec ")
                )
            )
            quota, period = limits.split()[:2]
            if quota == "max":
                unsupported["cpu_percent"] = (
                    "container CPU quota is unlimited; host utilization is not exposed"
                )
                return None
            now = time.monotonic()
            previous = self._previous_cpu_time
            self._previous_cpu_time = (usage_usec, now)
            if previous is None or usage_usec < previous[0]:
                unsupported["cpu_percent"] = "container CPU counter is warming up or reset"
                return None
            elapsed = now - previous[1]
            if elapsed <= 0:
                return None
            quota_cores = int(quota) / int(period)
            if quota_cores <= 0:
                return None
            return min(
                100.0,
                max(0.0, (usage_usec - previous[0]) / 1_000_000 / elapsed / quota_cores * 100),
            )
        except (StopIteration, ValueError, OSError, ZeroDivisionError):
            unsupported["cpu_percent"] = "cgroup CPU usage/quota is not available"
            return None

    def _container_cpu_limit(self, unsupported: dict[str, str]) -> int | None:
        try:
            quota, period = self._read_cgroup_file("cpu.max").split()[:2]
            if quota == "max":
                unsupported["logical_cores"] = (
                    "container has no CPU quota; host core count is not reported"
                )
                return None
            return max(1, int(int(quota) / int(period) + 0.999))
        except (ValueError, OSError, ZeroDivisionError):
            unsupported["logical_cores"] = "container CPU quota is not available"
            return None

    def _read_cgroup_memory(self, unsupported: dict[str, str]) -> tuple[int | None, int | None]:
        try:
            used = int(self._read_cgroup_file("memory.current"))
            limit_raw = self._read_cgroup_file("memory.max").strip()
            total = int(limit_raw) if limit_raw != "max" else None
            if total is None:
                unsupported["memory_total_bytes"] = "container memory limit is unlimited"
            return used, total
        except (ValueError, OSError):
            unsupported["memory"] = "cgroup memory usage/limit is not available"
            return None, None

    def _read_cgroup_swap(self, unsupported: dict[str, str]) -> tuple[int | None, int | None]:
        try:
            used = int(self._read_cgroup_file("memory.swap.current"))
            limit_raw = self._read_cgroup_file("memory.swap.max").strip()
            total = int(limit_raw) if limit_raw != "max" else None
            if total is None:
                unsupported["swap_total_bytes"] = "container swap limit is unlimited"
            return used, total
        except (ValueError, OSError):
            unsupported["swap"] = "cgroup swap usage/limit is not available"
            return None, None

    @staticmethod
    def _read_cgroup_file(name: str) -> str:
        return (Path("/sys/fs/cgroup") / name).read_text(encoding="ascii").strip()

    def _network_counters(
        self, sent: int, received: int, unsupported: dict[str, str]
    ) -> tuple[int | None, int | None]:
        current = (sent, received)
        previous = self._previous_network
        self._previous_network = current
        if previous is not None and (sent < previous[0] or received < previous[1]):
            unsupported["network_counters"] = (
                "counter reset or interface change detected; current cumulative counters retained"
            )
        return sent, received

    @staticmethod
    def _cpu_model_local() -> str | None:
        try:
            if sys.platform == "win32":
                return os.environ.get("PROCESSOR_IDENTIFIER")
            for line in (
                Path("/proc/cpuinfo").read_text(encoding="utf-8", errors="replace").splitlines()
            ):
                if line.lower().startswith(("model name", "hardware")):
                    return line.partition(":")[2].strip() or None
        except OSError:
            return None
        return platform.processor() or None
