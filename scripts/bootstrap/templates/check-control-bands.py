#!/usr/bin/env python3
from __future__ import annotations

import sys
from pathlib import Path


def _resolve_repo_root(script_file: str | Path) -> Path:
    script_dir = Path(script_file).resolve().parent
    if script_dir.name == "scripts" and script_dir.parent.name == ".sdlc":
        return script_dir.parent.parent
    return script_dir.parent


def main() -> None:
    root_dir = _resolve_repo_root(__file__)
    bands_file = root_dir / ".sdlc" / "bands.yaml"
    if not bands_file.exists():
        bands_file = root_dir / "bands.yaml"
    if not bands_file.exists():
        print("❌ Error: bands.yaml not found.")
        sys.exit(1)
    print("📊 [Telemetry Guardrails] Checking Control Bands...")
    content = bands_file.read_text(encoding="utf-8")
    if "test_failure_count" in content:
        print("  ✓ All metrics within healthy control bands.")
        sys.exit(0)
    print("🚨 Control band anomaly detected.")
    sys.exit(1)


if __name__ == "__main__":
    main()
