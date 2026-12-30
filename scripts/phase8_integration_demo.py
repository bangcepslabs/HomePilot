"""Run an isolated, real FastAPI/SQLite/browser recovery demonstration."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from phase6e_browser_recovery import main

ROOT = Path(__file__).resolve().parents[1]
SCENARIOS = {"manual", "automatic", "circuit", "office"}


def run() -> int:
    if len(sys.argv) != 2 or sys.argv[1] not in SCENARIOS:
        raise SystemExit("usage: phase8_integration_demo.py manual|automatic|circuit|office")
    os.environ["HOMEPILOT_PHASE6_SCENARIO"] = sys.argv[1]
    os.environ.setdefault(
        "HOMEPILOT_PHASE6_EVIDENCE_DIR",
        str(ROOT / "artifacts" / "verification" / "phase8" / "integration"),
    )
    return main()


if __name__ == "__main__":
    raise SystemExit(run())
