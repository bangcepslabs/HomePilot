import json
import os
import shutil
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
    sandbox = LinuxBubblewrapSandbox(str(bubblewrap))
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


def test_linux_sandbox_blocks_host_files_and_network(tmp_path):
    if sys.platform != "linux" or not shutil.which("bwrap"):
        if os.getenv("HOMEPILOT_REQUIRE_BWRAP_TEST") == "1":
            pytest.fail("required bubblewrap executable is unavailable")
        pytest.skip("bubblewrap is available only in the isolated Linux verification job")

    sandbox = LinuxBubblewrapSandbox.discover()
    workdir = tmp_path / "work"
    workdir.mkdir()
    marker = tmp_path / "host-only-marker.txt"
    marker.write_text("homepilot-host-file-marker", encoding="utf-8")
    result_path = workdir / "result.json"
    probe = workdir / "probe.py"
    probe.write_text(
        "import json, socket, sys\n"
        f"marker = {str(marker)!r}\n"
        "try:\n"
        "    open(marker, encoding='utf-8').read()\n"
        "    host_file_blocked = False\n"
        "except OSError:\n"
        "    host_file_blocked = True\n"
        "sock = socket.socket()\n"
        "sock.settimeout(1)\n"
        "network_blocked = sock.connect_ex(('198.51.100.1', 443)) != 0\n"
        "sock.close()\n"
        "json.dump({'host_file_blocked': host_file_blocked, "
        "'network_blocked': network_blocked},\n"
        "  open(sys.argv[1], 'w'))\n",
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
    command = sandbox.wrap(
        [str(python.resolve()), "/work/probe.py", str(result_path)], str(workdir)
    )
    assert command[-1] == "/work/result.json"
    completed = subprocess.run(command, capture_output=True, timeout=15, check=False)
    assert completed.returncode == 0, completed.stderr.decode("utf-8", errors="replace")[:1000]
    result = json.loads(result_path.read_text(encoding="utf-8"))
    assert result == {"host_file_blocked": True, "network_blocked": True}
    assert "homepilot-host-file-marker" not in completed.stdout.decode("utf-8", errors="replace")
