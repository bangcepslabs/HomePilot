import json
import os
import shutil
import socket
import subprocess
import sys
from pathlib import Path

import pytest
from homepilot.core.config import Settings
from homepilot.services import ai_analysis
from homepilot.services.ai_analysis import AIProviderError
from homepilot.services.ai_runner_sandbox import (
    LinuxBubblewrapSandbox,
    SandboxUnavailableError,
)


def test_sandbox_rejects_non_allowlisted_executable(tmp_path):
    executable = tmp_path / "fake-runner"
    executable.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    executable.chmod(0o700)
    bubblewrap = tmp_path / "fake-bwrap"
    bubblewrap.write_text("placeholder", encoding="utf-8")
    prlimit = tmp_path / "fake-prlimit"
    prlimit.write_text("placeholder", encoding="utf-8")
    sandbox = LinuxBubblewrapSandbox(str(bubblewrap), str(prlimit))
    with pytest.raises(SandboxUnavailableError, match="runtime allowlist"):
        sandbox.wrap([str(executable)], str(tmp_path))


def test_codex_provider_fails_closed_when_os_sandbox_is_missing(monkeypatch):
    monkeypatch.setattr(ai_analysis.shutil, "which", lambda name: "/usr/local/bin/codex")

    def unavailable():
        raise SandboxUnavailableError("unavailable")

    monkeypatch.setattr(LinuxBubblewrapSandbox, "discover", unavailable)
    settings = Settings(ai_codex_enabled=True)
    with pytest.raises(AIProviderError, match="ai_os_sandbox_unavailable"):
        ai_analysis._provider("CODEX_CLI", settings)


def test_linux_sandbox_blocks_host_files_and_network(tmp_path, monkeypatch):
    if sys.platform != "linux" or not shutil.which("bwrap"):
        if os.getenv("HOMEPILOT_REQUIRE_BWRAP_TEST") == "1":
            pytest.fail("required bubblewrap executable is unavailable")
        pytest.skip("bubblewrap is available only in the isolated Linux verification job")

    sandbox = LinuxBubblewrapSandbox.discover()
    monkeypatch.setenv("HOMEPILOT_SANDBOX_SECRET_PROBE", "must-not-cross-boundary")
    workdir = tmp_path / "work"
    workdir.mkdir()
    marker = tmp_path / "host-only-marker.txt"
    marker.write_text("homepilot-host-file-marker", encoding="utf-8")
    result_path = workdir / "result.json"
    probe = workdir / "probe.py"
    probe.write_text(
        "import ctypes, json, os, socket, sys\n"
        f"marker = {str(marker)!r}\n"
        "try:\n"
        "    open(marker, encoding='utf-8').read()\n"
        "    host_file_blocked = False\n"
        "except OSError:\n"
        "    host_file_blocked = True\n"
        "sock = socket.socket()\n"
        "sock.settimeout(1)\n"
        "network_blocked = sock.connect_ex(('127.0.0.1', int(sys.argv[2]))) != 0\n"
        "sock.close()\n"
        "try:\n"
        "    open(marker, 'w', encoding='utf-8').write('overwritten')\n"
        "    host_write_blocked = False\n"
        "except OSError:\n"
        "    host_write_blocked = True\n"
        "runtime_marker = f'/usr/local/homepilot-sandbox-probe-{sys.argv[2]}'\n"
        "try:\n"
        "    with open(runtime_marker, 'w', encoding='utf-8') as stream:\n"
        "        stream.write('unexpected')\n"
        "    runtime_readonly = False\n"
        "except OSError:\n"
        "    runtime_readonly = True\n"
        "tmp_path = f'/tmp/homepilot-{sys.argv[2]}-probe'\n"
        "with open(tmp_path, 'w', encoding='utf-8') as stream:\n"
        "    stream.write('private')\n"
        "private_tmpfs = True\n"
        "caps = next(\n"
        "    line.split(':', 1)[1].strip()\n"
        "    for line in open('/proc/self/status', encoding='ascii')\n"
        "    if line.startswith('CapEff:'))\n"
        "libc = ctypes.CDLL(None, use_errno=True)\n"
        "nested_userns_blocked = libc.unshare(0x10000000) != 0\n"
        "import resource\n"
        "limits = {name: resource.getrlimit(which)[0] for name, which in {"
        "'address_space': resource.RLIMIT_AS, 'cpu_seconds': resource.RLIMIT_CPU, "
        "'file_size': resource.RLIMIT_FSIZE, 'open_files': resource.RLIMIT_NOFILE, "
        "'processes': resource.RLIMIT_NPROC, 'core_size': resource.RLIMIT_CORE}.items()}\n"
        "host_env_blocked = 'HOMEPILOT_SANDBOX_SECRET_PROBE' not in os.environ\n"
        "with open(sys.argv[1], 'w', encoding='utf-8') as result_file:\n"
        "    json.dump({'host_file_blocked': host_file_blocked, "
        "'host_write_blocked': host_write_blocked, 'network_blocked': network_blocked, "
        "'runtime_readonly': runtime_readonly, 'private_tmpfs': private_tmpfs, "
        "'no_capabilities': int(caps, 16) == 0, 'nested_userns_blocked': nested_userns_blocked, "
        "'limits': limits, "
        "'host_env_blocked': host_env_blocked},\n"
        "      result_file)\n",
        encoding="utf-8",
    )
    # Actions/setup-python places its interpreter under /opt/hostedtoolcache,
    # which is deliberately outside the sandbox runtime allowlist. Use the
    # runner's system interpreter so the test exercises isolation, not path
    # rejection. The probe only uses Python's standard library.
    python = next(
        (
            path
            for path in (Path("/usr/bin/python3"), Path("/bin/python3"))
            if path.is_file()
        ),
        None,
    )
    assert python is not None, "system Python is required for the Linux sandbox probe"
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    port = listener.getsockname()[1]
    with socket.create_connection(("127.0.0.1", port), timeout=1):
        pass
    command = sandbox.wrap(
        [str(python.resolve()), "/work/probe.py", str(result_path), str(port)], str(workdir)
    )
    try:
        assert command[-2:] == ["/work/result.json", str(port)]
        completed = subprocess.run(command, capture_output=True, timeout=15, check=False)
        assert completed.returncode == 0, completed.stderr.decode("utf-8", errors="replace")[:1000]
        result = json.loads(result_path.read_text(encoding="utf-8"))
        assert result == {
            "host_file_blocked": True,
            "host_write_blocked": True,
            "network_blocked": True,
            "runtime_readonly": True,
            "private_tmpfs": True,
            "no_capabilities": True,
            "nested_userns_blocked": True,
            "host_env_blocked": True,
            "limits": {
                "address_space": 2_147_483_648,
                "cpu_seconds": 180,
                "file_size": 33_554_432,
                "open_files": 64,
                "processes": 32,
                "core_size": 0,
            },
        }
        assert marker.read_text(encoding="utf-8") == "homepilot-host-file-marker"
        assert not Path(f"/tmp/homepilot-{port}-probe").exists()
        assert not Path(f"/usr/local/homepilot-sandbox-probe-{port}").exists()
        assert "homepilot-host-file-marker" not in completed.stdout.decode(
            "utf-8", errors="replace"
        )
    finally:
        listener.close()
