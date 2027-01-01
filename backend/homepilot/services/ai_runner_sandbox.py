"""Linux process isolation for optional local AI CLI execution.

This sandbox intentionally has no network interface and receives no host CODEX_HOME.
It can validate local execution boundaries, but cannot contact an external AI service.
"""

from __future__ import annotations

import shutil
import stat
import sys
from pathlib import Path


class SandboxUnavailableError(RuntimeError):
    pass


class LinuxBubblewrapSandbox:
    """Build a fail-closed bubblewrap command with an OS resource budget."""

    # The AI process and its descendants inherit these kernel-enforced limits.
    # The wall-clock deadline in the caller remains a separate outer bound.
    LIMITS = (
        "--as=2147483648",
        "--cpu=180",
        "--fsize=33554432",
        "--nofile=64",
        "--nproc=32",
        "--core=0",
    )

    def __init__(self, executable: str, prlimit_executable: str | None = None) -> None:
        path = Path(executable)
        if not path.is_absolute() or not path.is_file():
            raise SandboxUnavailableError("OS sandbox executable is unavailable")
        self.executable = str(path)
        prlimit = Path(prlimit_executable) if prlimit_executable else None
        if prlimit is None or not prlimit.is_absolute() or not prlimit.is_file():
            raise SandboxUnavailableError("OS resource limit executable is unavailable")
        self.prlimit_executable = str(prlimit)

    @classmethod
    def discover(cls) -> LinuxBubblewrapSandbox:
        if sys.platform != "linux" or not Path("/proc").exists():
            raise SandboxUnavailableError("Linux OS sandbox is required")
        executable = shutil.which("bwrap")
        if executable is None:
            raise SandboxUnavailableError("bubblewrap is not installed")
        prlimit = shutil.which("prlimit")
        if prlimit is None:
            raise SandboxUnavailableError("prlimit is not installed")
        try:
            return cls(
                str(Path(executable).resolve(strict=True)),
                str(Path(prlimit).resolve(strict=True)),
            )
        except (OSError, RuntimeError) as exc:
            raise SandboxUnavailableError("bubblewrap is unavailable") from exc

    def wrap(self, command: list[str], workdir: str) -> list[str]:
        if not command or not Path(command[0]).is_absolute():
            raise SandboxUnavailableError("sandbox command must use an absolute executable")
        try:
            executable = Path(command[0]).resolve(strict=True)
            working = Path(workdir).resolve(strict=True)
        except (OSError, RuntimeError) as exc:
            raise SandboxUnavailableError("sandbox path is unavailable") from exc
        if not executable.is_file() or not stat.S_ISDIR(working.stat().st_mode):
            raise SandboxUnavailableError("sandbox command or working directory is invalid")
        roots = (Path("/usr"), Path("/bin"), Path("/lib"), Path("/lib64"))
        if not any(executable == root or root in executable.parents for root in roots):
            raise SandboxUnavailableError("sandbox command is outside the runtime allowlist")

        args = [
            self.executable,
            "--die-with-parent",
            "--new-session",
            "--unshare-all",
            "--unshare-user",
            "--disable-userns",
            "--assert-userns-disabled",
            "--cap-drop",
            "ALL",
            "--clearenv",
        ]
        for root in ("/usr", "/bin", "/lib", "/lib64"):
            if Path(root).exists():
                args.extend(("--ro-bind", root, root))
        args.extend(("--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp"))
        args.extend(("--dir", "/work", "--bind", str(working), "/work"))
        args.extend(("--dir", "/home", "--dir", "/home/codex"))
        args.extend(("--setenv", "PATH", "/usr/local/bin:/usr/bin:/bin"))
        args.extend(("--setenv", "HOME", "/home/codex"))
        args.extend(("--setenv", "CODEX_HOME", "/home/codex"))
        args.extend(("--setenv", "LANG", "C.UTF-8"))
        sandbox_command: list[str] = []
        for argument in command:
            try:
                candidate = Path(argument)
                if not candidate.is_absolute():
                    sandbox_command.append(argument)
                    continue
                relative = candidate.resolve(strict=False).relative_to(working)
            except (OSError, RuntimeError, ValueError):
                sandbox_command.append(argument)
                continue
            sandbox_command.append(
                "/work" if not relative.parts else f"/work/{relative.as_posix()}"
            )
        args.extend(
            (
                "--chdir",
                "/work",
                "--",
                self.prlimit_executable,
                *self.LIMITS,
                "--",
                *sandbox_command,
            )
        )
        return args
