"""
Stage 6 Control Bands Anomaly Detector.
Evaluates time-series metrics against rolling statistical baselines (sigma deviations)
to close the SDLC loop between production observations and Stage 1 Intents.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, List, Optional, Sequence


class Tier(Enum):
    INSUFFICIENT_DATA = "insufficient_data"
    LOG = "log"
    DIAGNOSE = "diagnose"
    ACT = "act"


@dataclass
class BandResult:
    metric_name: str
    current_value: float
    mean: float
    stddev: float
    z_score: float
    tier: Tier
    action: str
    action_required: bool
    message: str


_BASE_SIGMA: Dict[str, float] = {"log": 1.0, "diagnose": 2.0, "act": 3.0}
_DIRECTION_ALIASES: Dict[str, str] = {
    "upper": "upper",
    "lower": "lower",
    "both": "both",
    "increase": "upper",
    "decrease": "lower",
}


def _validate_positive_finite(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be a positive finite number, got {value!r}")
    fval = float(value)
    if not math.isfinite(fval) or fval <= 0.0:
        raise ValueError(f"{label} must be a positive finite number, got {value!r}")
    return fval


def _validate_finite_number(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be a finite number, got {value!r}")
    fval = float(value)
    if not math.isfinite(fval):
        raise ValueError(f"{label} must be a finite number, got {value!r}")
    return fval


def _validate_min_points(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 2:
        raise ValueError(f"min_baseline_points must be an integer >= 2, got {value!r}")
    return value


def _resolve_sigma(layers: Sequence[Any]) -> Dict[str, float]:
    sigma = dict(_BASE_SIGMA)
    for layer in layers:
        if layer is None:
            continue
        if not isinstance(layer, dict):
            raise ValueError(f"sigma configuration must be a mapping, got {type(layer).__name__}")
        for key in ("log", "diagnose", "act"):
            if key in layer and layer[key] is not None:
                sigma[key] = _validate_positive_finite(layer[key], f"sigma.{key}")
    if not (sigma["log"] < sigma["diagnose"] < sigma["act"]):
        raise ValueError(
            "sigma thresholds must satisfy 0 < log < diagnose < act, "
            f"got log={sigma['log']}, diagnose={sigma['diagnose']}, act={sigma['act']}"
        )
    return sigma


def _normalize_direction(raw_direction: Any) -> str:
    if raw_direction is None:
        return "both"
    if not isinstance(raw_direction, str):
        raise ValueError(f"direction must be a string, got {raw_direction!r}")
    key = raw_direction.strip().lower()
    if key not in _DIRECTION_ALIASES:
        raise ValueError(
            f"Invalid direction {raw_direction!r}; expected upper, lower, both, increase, or decrease"
        )
    return _DIRECTION_ALIASES[key]


def _resolve_abs_threshold(metric_config: Dict[str, Any], mean: float) -> float:
    defaults = metric_config.get("defaults")
    raw: Any = None
    if "min_absolute_change" in metric_config and metric_config["min_absolute_change"] is not None:
        raw = metric_config["min_absolute_change"]
    elif isinstance(defaults, dict) and defaults.get("min_absolute_change") is not None:
        raw = defaults["min_absolute_change"]

    if raw is None:
        return 0.0
    if isinstance(raw, dict):
        enabled = raw.get("enabled", True)
        if not isinstance(enabled, bool):
            raise ValueError(f"min_absolute_change.enabled must be boolean, got {enabled!r}")
        if not enabled:
            return 0.0
        pct_raw = raw.get("percent", 0.0)
        if isinstance(pct_raw, bool) or not isinstance(pct_raw, (int, float)):
            raise ValueError(
                f"min_absolute_change.percent must be a non-negative finite number, got {pct_raw!r}"
            )
        pct = float(pct_raw)
        if not math.isfinite(pct) or pct < 0.0:
            raise ValueError(
                f"min_absolute_change.percent must be a non-negative finite number, got {pct_raw!r}"
            )
        return abs(mean) * (pct / 100.0)

    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        raise ValueError(f"min_absolute_change must be non-negative number or mapping, got {raw!r}")
    fval = float(raw)
    if not math.isfinite(fval) or fval < 0.0:
        raise ValueError(f"min_absolute_change must be >= 0, got {raw!r}")
    return fval


class BandDetector:
    """Statistical detector comparing metrics against rolling baselines."""

    def __init__(
        self,
        default_sigma: Optional[Dict[str, float]] = None,
        min_baseline_points: int = 7,
    ) -> None:
        self.min_baseline_points = _validate_min_points(min_baseline_points)
        self.default_sigma: Optional[Dict[str, float]] = (
            _resolve_sigma((default_sigma,)) if default_sigma is not None else None
        )

    def evaluate(
        self,
        current_value: float,
        baseline_points: List[float],
        metric_config: Dict[str, Any],
    ) -> BandResult:
        if not isinstance(metric_config, dict):
            raise ValueError("metric_config must be a mapping")

        name = str(metric_config.get("name") or "unnamed_metric")
        defaults = metric_config.get("defaults")
        if defaults is not None and not isinstance(defaults, dict):
            raise ValueError("metric_config.defaults must be a mapping")

        raw_min = metric_config.get("min_baseline_points")
        if raw_min is None and isinstance(defaults, dict):
            raw_min = defaults.get("min_baseline_points")
        min_points = (
            _validate_min_points(raw_min) if raw_min is not None else self.min_baseline_points
        )

        defaults_sigma = defaults.get("sigma") if isinstance(defaults, dict) else None
        metric_sigma = metric_config.get("sigma")
        sigma = _resolve_sigma((self.default_sigma, defaults_sigma, metric_sigma))
        direction = _normalize_direction(metric_config.get("direction"))

        current_f = _validate_finite_number(current_value, "current_value")
        clean_baseline = [
            _validate_finite_number(point, f"baseline_points[{idx}]")
            for idx, point in enumerate(baseline_points)
        ]

        # Validate min_absolute_change config syntax before early return.
        _resolve_abs_threshold(metric_config, 0.0)

        if len(clean_baseline) < min_points:
            return BandResult(
                metric_name=name,
                current_value=current_f,
                mean=0.0,
                stddev=0.0,
                z_score=0.0,
                tier=Tier.INSUFFICIENT_DATA,
                action="none",
                action_required=False,
                message=(
                    f"Insufficient baseline points: have {len(clean_baseline)}, require {min_points}."
                ),
            )

        n = len(clean_baseline)
        mean = sum(clean_baseline) / n
        variance = sum((x - mean) ** 2 for x in clean_baseline) / max(1, n - 1)
        stddev = math.sqrt(variance)

        abs_threshold = _resolve_abs_threshold(metric_config, mean)
        abs_diff = abs(current_f - mean)
        act_action = str(
            metric_config.get("action_on_act")
            or metric_config.get("tier_3_action")
            or "open_intent_pr"
        )

        if stddev <= 1e-12:
            diverged = (
                (direction == "upper" and current_f > mean)
                or (direction == "lower" and current_f < mean)
                or (direction == "both" and current_f != mean)
            )
            if not diverged:
                return BandResult(
                    metric_name=name,
                    current_value=current_f,
                    mean=mean,
                    stddev=stddev,
                    z_score=0.0,
                    tier=Tier.LOG,
                    action="log",
                    action_required=False,
                    message=f"Within baseline < {sigma['log']:.2f}σ (flat baseline, non-breach).",
                )
            if abs_threshold > 0.0 and abs_diff < abs_threshold:
                return BandResult(
                    metric_name=name,
                    current_value=current_f,
                    mean=mean,
                    stddev=stddev,
                    z_score=0.0,
                    tier=Tier.LOG,
                    action="log",
                    action_required=False,
                    message=f"Metric {name} variation ({abs_diff:.2f}) within noise floor (< {abs_threshold:.2f}).",
                )
            flat_z = max(10.0, sigma["act"] + 1.0)
            z_score = -flat_z if current_f < mean else flat_z
            return BandResult(
                metric_name=name,
                current_value=current_f,
                mean=mean,
                stddev=stddev,
                z_score=z_score,
                tier=Tier.ACT,
                action=act_action,
                action_required=True,
                message=(
                    f"CRITICAL BREACH: {name} value {current_f:.2f} diverged from flat baseline mean {mean:.2f}."
                ),
            )

        z_score = (current_f - mean) / stddev
        if direction == "upper":
            relevant_z = z_score
        elif direction == "lower":
            relevant_z = -z_score
        else:
            relevant_z = abs(z_score)

        if abs_threshold > 0.0 and abs_diff < abs_threshold:
            return BandResult(
                metric_name=name,
                current_value=current_f,
                mean=mean,
                stddev=stddev,
                z_score=z_score,
                tier=Tier.LOG,
                action="log",
                action_required=False,
                message=f"Metric {name} variation ({abs_diff:.2f}) within noise floor (< {abs_threshold:.2f}).",
            )

        if relevant_z >= sigma["act"]:
            return BandResult(
                metric_name=name,
                current_value=current_f,
                mean=mean,
                stddev=stddev,
                z_score=z_score,
                tier=Tier.ACT,
                action=act_action,
                action_required=True,
                message=(
                    f"CRITICAL BREACH: {name} value {current_f:.2f} is {relevant_z:.2f}σ "
                    f"from baseline mean {mean:.2f} (>= {sigma['act']:.2f}σ)."
                ),
            )
        if relevant_z >= sigma["diagnose"]:
            return BandResult(
                metric_name=name,
                current_value=current_f,
                mean=mean,
                stddev=stddev,
                z_score=z_score,
                tier=Tier.DIAGNOSE,
                action="diagnose",
                action_required=True,
                message=(
                    f"ELEVATED: {name} value {current_f:.2f} is {relevant_z:.2f}σ "
                    f"from baseline mean {mean:.2f} (>= {sigma['diagnose']:.2f}σ)."
                ),
            )
        if relevant_z >= sigma["log"]:
            return BandResult(
                metric_name=name,
                current_value=current_f,
                mean=mean,
                stddev=stddev,
                z_score=z_score,
                tier=Tier.LOG,
                action="log",
                action_required=False,
                message=(
                    f"NORMAL: {name} value {current_f:.2f} in LOG band >= {sigma['log']:.2f}σ "
                    f"({relevant_z:.2f}σ)."
                ),
            )
        return BandResult(
            metric_name=name,
            current_value=current_f,
            mean=mean,
            stddev=stddev,
            z_score=z_score,
            tier=Tier.LOG,
            action="log",
            action_required=False,
            message=(
                f"NORMAL: {name} value {current_f:.2f} Within baseline < {sigma['log']:.2f}σ "
                f"({relevant_z:.2f}σ)."
            ),
        )
