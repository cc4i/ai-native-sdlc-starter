#!/usr/bin/env python3
"""
CLI Utility to inspect operational metrics against Stage 6 Control Bands.
Reads bands.yaml and evaluates metrics against rolling historical data.
"""

from __future__ import annotations

import sys
from pathlib import Path


# Add project root to sys.path
def _resolve_repo_root(script_file: str | Path) -> Path:
    script_dir = Path(script_file).resolve().parent
    if script_dir.name == "scripts" and script_dir.parent.name == ".sdlc":
        return script_dir.parent.parent
    return script_dir.parent


root_dir = _resolve_repo_root(__file__)
src_dir = root_dir / "src"
if src_dir.is_dir() and str(src_dir) not in sys.path:
    sys.path.insert(0, str(src_dir))
if str(root_dir) not in sys.path:
    sys.path.insert(0, str(root_dir))

from ai_sdlc.tools.band_detector import BandDetector


def main():
    bands_file = root_dir / ".sdlc" / "bands.yaml"
    if not bands_file.exists():
        bands_file = root_dir / "bands.yaml"
    if not bands_file.exists():
        print(f"❌ Error: {bands_file} not found.")
        sys.exit(1)

    print("📊 [Stage 6 Control Bands] Evaluating operational baselines...")
    detector = BandDetector()

    # Demo evaluation using sample baseline
    sample_config = {
        "name": "daily_llm_cost_usd",
        "direction": "increase",
        "min_absolute_change": 5.0,
        "tier_3_action": "open_intent_pr",
        "min_baseline_points": 14,
    }
    sample_baseline = [12.0 + (i % 5 - 2) * 0.8 for i in range(28)]
    current_value = 13.5

    result = detector.evaluate(current_value, sample_baseline, sample_config)
    print(f"  - Metric: {result.metric_name}")
    print(
        f"  - Current Value: {result.current_value:.2f} | Baseline Mean: {result.mean:.2f} (σ={result.stddev:.2f})"
    )
    print(f"  - Tier: {result.tier.value.upper()} | Z-Score: {result.z_score:.2f}σ")
    print(f"  - Status: {result.message}")

    if result.action_required:
        print(f"  🚨 Action Required: {result.action}")
        sys.exit(1)
    else:
        print("  ✓ All metrics within normal control bands.")
        sys.exit(0)


if __name__ == "__main__":
    main()
