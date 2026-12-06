#!/usr/bin/env python3
"""Stage 6 Control Bands CLI evaluator.

Reads unified v2 (or legacy dict) bands.yaml using pure Python 3.9+ stdlib,
ingests optional JSON/CSV telemetry via --input, evaluates rolling baseline
deviations via BandDetector (or standalone stdlib fallback), and drafts
non-clobbering Stage 1 incident intents on Tier.ACT breaches.

Exit codes:
    0  Nominal / no actionable Tier.ACT breaches
    1  One or more actionable Tier.ACT breaches detected
    2  Configuration, CLI usage, or telemetry input error
"""

from __future__ import annotations

import argparse
import csv
import importlib.util
import itertools
import json
import math
import os
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple


def _resolve_repo_root(script_file: str | Path) -> Path:
    script_dir = Path(script_file).resolve().parent
    if script_dir.name == "scripts" and script_dir.parent.name == ".sdlc":
        return script_dir.parent.parent
    return script_dir.parent


# ---------------------------------------------------------------------------
# Standalone fallback BandEvaluator (used when band_detector.py is absent)
# ---------------------------------------------------------------------------


class _FallbackTier(Enum):
    INSUFFICIENT_DATA = "insufficient_data"
    LOG = "log"
    DIAGNOSE = "diagnose"
    ACT = "act"


@dataclass
class _FallbackBandResult:
    metric_name: str
    current_value: float
    mean: float
    stddev: float
    z_score: float
    tier: _FallbackTier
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
        raise ValueError(f"Invalid direction {raw_direction!r}")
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


class _FallbackBandDetector:
    """Pure-stdlib evaluator matching BandDetector semantics."""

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
    ) -> _FallbackBandResult:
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
        sigma = _resolve_sigma((self.default_sigma, defaults_sigma, metric_config.get("sigma")))
        direction = _normalize_direction(metric_config.get("direction"))

        current_f = _validate_finite_number(current_value, "current_value")
        clean_baseline = [
            _validate_finite_number(pt, f"baseline_points[{idx}]")
            for idx, pt in enumerate(baseline_points)
        ]
        _resolve_abs_threshold(metric_config, 0.0)

        if len(clean_baseline) < min_points:
            return _FallbackBandResult(
                metric_name=name,
                current_value=current_f,
                mean=0.0,
                stddev=0.0,
                z_score=0.0,
                tier=_FallbackTier.INSUFFICIENT_DATA,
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
                return _FallbackBandResult(
                    metric_name=name,
                    current_value=current_f,
                    mean=mean,
                    stddev=stddev,
                    z_score=0.0,
                    tier=_FallbackTier.LOG,
                    action="log",
                    action_required=False,
                    message=f"Within baseline < {sigma['log']:.2f}σ (flat baseline, non-breach).",
                )
            if abs_threshold > 0.0 and abs_diff < abs_threshold:
                return _FallbackBandResult(
                    metric_name=name,
                    current_value=current_f,
                    mean=mean,
                    stddev=stddev,
                    z_score=0.0,
                    tier=_FallbackTier.LOG,
                    action="log",
                    action_required=False,
                    message=f"Metric {name} variation ({abs_diff:.2f}) within noise floor (< {abs_threshold:.2f}).",
                )
            flat_z = max(10.0, sigma["act"] + 1.0)
            z_score = -flat_z if current_f < mean else flat_z
            return _FallbackBandResult(
                metric_name=name,
                current_value=current_f,
                mean=mean,
                stddev=stddev,
                z_score=z_score,
                tier=_FallbackTier.ACT,
                action=act_action,
                action_required=True,
                message=(
                    f"CRITICAL BREACH: {name} value {current_f:.2f} diverged from flat baseline mean {mean:.2f}."
                ),
            )

        z_score = (current_f - mean) / stddev
        relevant_z = z_score if direction == "upper" else (-z_score if direction == "lower" else abs(z_score))

        if abs_threshold > 0.0 and abs_diff < abs_threshold:
            return _FallbackBandResult(
                metric_name=name,
                current_value=current_f,
                mean=mean,
                stddev=stddev,
                z_score=z_score,
                tier=_FallbackTier.LOG,
                action="log",
                action_required=False,
                message=f"Metric {name} variation ({abs_diff:.2f}) within noise floor (< {abs_threshold:.2f}).",
            )
        if relevant_z >= sigma["act"]:
            return _FallbackBandResult(
                metric_name=name,
                current_value=current_f,
                mean=mean,
                stddev=stddev,
                z_score=z_score,
                tier=_FallbackTier.ACT,
                action=act_action,
                action_required=True,
                message=(
                    f"CRITICAL BREACH: {name} value {current_f:.2f} is {relevant_z:.2f}σ "
                    f"from baseline mean {mean:.2f} (>= {sigma['act']:.2f}σ)."
                ),
            )
        if relevant_z >= sigma["diagnose"]:
            return _FallbackBandResult(
                metric_name=name,
                current_value=current_f,
                mean=mean,
                stddev=stddev,
                z_score=z_score,
                tier=_FallbackTier.DIAGNOSE,
                action="diagnose",
                action_required=True,
                message=(
                    f"ELEVATED: {name} value {current_f:.2f} is {relevant_z:.2f}σ "
                    f"from baseline mean {mean:.2f} (>= {sigma['diagnose']:.2f}σ)."
                ),
            )
        if relevant_z >= sigma["log"]:
            return _FallbackBandResult(
                metric_name=name,
                current_value=current_f,
                mean=mean,
                stddev=stddev,
                z_score=z_score,
                tier=_FallbackTier.LOG,
                action="log",
                action_required=False,
                message=(
                    f"NORMAL: {name} value {current_f:.2f} in LOG band >= {sigma['log']:.2f}σ "
                    f"({relevant_z:.2f}σ)."
                ),
            )
        return _FallbackBandResult(
            metric_name=name,
            current_value=current_f,
            mean=mean,
            stddev=stddev,
            z_score=z_score,
            tier=_FallbackTier.LOG,
            action="log",
            action_required=False,
            message=(
                f"NORMAL: {name} value {current_f:.2f} Within baseline < {sigma['log']:.2f}σ "
                f"({relevant_z:.2f}σ)."
            ),
        )


def _load_band_detector_symbols(repo_root: Path) -> Tuple[Any, Any]:
    """Load BandDetector and Tier via spec_from_file_location, bypassing tools/__init__.py."""
    candidates = (
        repo_root / "src" / "ai_sdlc" / "tools" / "band_detector.py",
        repo_root / "src" / "tools" / "band_detector.py",
    )
    for candidate in candidates:
        if candidate.is_file():
            mod_name = "_ai_sdlc_band_detector_direct"
            spec = importlib.util.spec_from_file_location(mod_name, str(candidate))
            if spec is not None and spec.loader is not None:
                mod = importlib.util.module_from_spec(spec)
                sys.modules[mod_name] = mod
                spec.loader.exec_module(mod)
                return mod.BandDetector, mod.Tier
    return _FallbackBandDetector, _FallbackTier


# ---------------------------------------------------------------------------
# Pure Python 3.9+ stdlib YAML parser for bands.yaml
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _YamlLine:
    lineno: int
    indent: int
    content: str


_INT_RE = re.compile(r"^[+-]?\d+$")
_FLOAT_RE = re.compile(r"^[+-]?(?:\d+\.\d*|\.\d+|\d+(?:\.\d+)?[eE][+-]?\d+)$")


def _strip_yaml_comment_and_check_tabs(raw_line: str, lineno: int) -> str:
    """Reject tabs outside quoted strings and strip unquoted # comments."""
    in_quote: Optional[str] = None
    out: List[str] = []
    i = 0
    while i < len(raw_line):
        ch = raw_line[i]
        if in_quote == '"':
            out.append(ch)
            if ch == "\\" and i + 1 < len(raw_line):
                out.append(raw_line[i + 1])
                i += 2
                continue
            if ch == '"':
                in_quote = None
            i += 1
            continue
        if in_quote == "'":
            out.append(ch)
            if ch == "'" and i + 1 < len(raw_line) and raw_line[i + 1] == "'":
                out.append("'")
                i += 2
                continue
            if ch == "'":
                in_quote = None
            i += 1
            continue
        if ch == "\t":
            raise ValueError(f"YAML line {lineno}: tabs are not permitted")
        if ch in ('"', "'"):
            in_quote = ch
            out.append(ch)
            i += 1
            continue
        if ch == "#" and (i == 0 or raw_line[i - 1] == " "):
            break
        out.append(ch)
        i += 1
    if in_quote is not None:
        raise ValueError(f"YAML line {lineno}: unterminated {in_quote} quote")
    return "".join(out).rstrip()


def _tokenize_yaml(text: str) -> List[_YamlLine]:
    norm = text.replace("\r\n", "\n").replace("\r", "\n")
    if norm.startswith("\ufeff"):
        norm = norm[1:]
    tokens: List[_YamlLine] = []
    for lineno, raw in enumerate(norm.splitlines(), start=1):
        cleaned = _strip_yaml_comment_and_check_tabs(raw, lineno)
        if not cleaned.strip():
            continue
        indent = len(cleaned) - len(cleaned.lstrip(" "))
        content = cleaned[indent:]
        if content in ("---", "..."):
            continue
        tokens.append(_YamlLine(lineno=lineno, indent=indent, content=content))
    return tokens


def _unquote_yaml_string(raw: str, lineno: int) -> str:
    quote = raw[0]
    if quote == "'":
        if len(raw) < 2 or not raw.endswith("'"):
            raise ValueError(f"YAML line {lineno}: malformed single-quoted string")
        return raw[1:-1].replace("''", "'")
    if len(raw) < 2 or not raw.endswith('"'):
        raise ValueError(f"YAML line {lineno}: malformed double-quoted string")
    inner = raw[1:-1]
    out: List[str] = []
    i = 0
    escapes = {"n": "\n", "r": "\r", "t": "\t", "\\": "\\", '"': '"', "/": "/"}
    while i < len(inner):
        ch = inner[i]
        if ch == "\\" and i + 1 < len(inner):
            nxt = inner[i + 1]
            out.append(escapes.get(nxt, nxt))
            i += 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _split_flow_items(inner: str, lineno: int) -> List[str]:
    items: List[str] = []
    buf: List[str] = []
    depth = 0
    in_quote: Optional[str] = None
    i = 0
    while i < len(inner):
        ch = inner[i]
        if in_quote is not None:
            buf.append(ch)
            if in_quote == '"' and ch == "\\" and i + 1 < len(inner):
                buf.append(inner[i + 1])
                i += 2
                continue
            if in_quote == "'" and ch == "'" and i + 1 < len(inner) and inner[i + 1] == "'":
                buf.append("'")
                i += 2
                continue
            if ch == in_quote:
                in_quote = None
            i += 1
            continue
        if ch in ('"', "'"):
            in_quote = ch
            buf.append(ch)
        elif ch in ("{", "["):
            depth += 1
            buf.append(ch)
        elif ch in ("}", "]"):
            depth -= 1
            if depth < 0:
                raise ValueError(f"YAML line {lineno}: unmatched closing bracket")
            buf.append(ch)
        elif ch == "," and depth == 0:
            item = "".join(buf).strip()
            if not item:
                raise ValueError(f"YAML line {lineno}: empty flow item")
            items.append(item)
            buf = []
        else:
            buf.append(ch)
        i += 1
    if depth != 0 or in_quote is not None:
        raise ValueError(f"YAML line {lineno}: unclosed flow expression")
    tail = "".join(buf).strip()
    if tail:
        items.append(tail)
    return items


def _parse_scalar_or_flow(raw: str, lineno: int) -> Any:
    val = raw.strip()
    if not val:
        return None
    if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
        return _unquote_yaml_string(val, lineno)
    if val.startswith("{") and val.endswith("}"):
        inner = val[1:-1].strip()
        if not inner:
            return {}
        mapping: Dict[str, Any] = {}
        for part in _split_flow_items(inner, lineno):
            key, rest = _split_key_value(part, lineno)
            if key in mapping:
                raise ValueError(f"YAML line {lineno}: duplicate key {key!r}")
            mapping[key] = _parse_scalar_or_flow(rest, lineno) if rest else None
        return mapping
    if val.startswith("[") and val.endswith("]"):
        inner = val[1:-1].strip()
        if not inner:
            return []
        return [_parse_scalar_or_flow(part, lineno) for part in _split_flow_items(inner, lineno)]
    low = val.lower()
    if low == "true":
        return True
    if low == "false":
        return False
    if low in ("null", "~"):
        return None
    if _INT_RE.match(val):
        return int(val)
    if _FLOAT_RE.match(val):
        return float(val)
    return val


def _split_key_value(content: str, lineno: int) -> Tuple[str, str]:
    in_quote: Optional[str] = None
    i = 0
    split_pos = -1
    while i < len(content):
        ch = content[i]
        if in_quote is not None:
            if in_quote == '"' and ch == "\\" and i + 1 < len(content):
                i += 2
                continue
            if in_quote == "'" and ch == "'" and i + 1 < len(content) and content[i + 1] == "'":
                i += 2
                continue
            if ch == in_quote:
                in_quote = None
            i += 1
            continue
        if ch in ('"', "'"):
            in_quote = ch
        elif ch == ":" and (i + 1 == len(content) or content[i + 1] == " "):
            split_pos = i
            break
        i += 1
    if split_pos < 0:
        raise ValueError(f"YAML line {lineno}: expected 'key: value', got {content!r}")
    raw_key = content[:split_pos].strip()
    if not raw_key:
        raise ValueError(f"YAML line {lineno}: empty mapping key")
    if (raw_key.startswith('"') and raw_key.endswith('"')) or (
        raw_key.startswith("'") and raw_key.endswith("'")
    ):
        key = _unquote_yaml_string(raw_key, lineno)
    else:
        key = raw_key
    rest = content[split_pos + 1 :].strip()
    return key, rest


def _is_list_item(content: str) -> bool:
    return content == "-" or content.startswith("- ")


def _has_mapping_colon(text: str) -> bool:
    in_quote: Optional[str] = None
    i = 0
    while i < len(text):
        ch = text[i]
        if in_quote is not None:
            if in_quote == '"' and ch == "\\" and i + 1 < len(text):
                i += 2
                continue
            if in_quote == "'" and ch == "'" and i + 1 < len(text) and text[i + 1] == "'":
                i += 2
                continue
            if ch == in_quote:
                in_quote = None
            i += 1
            continue
        if ch in ('"', "'"):
            in_quote = ch
        elif ch == ":" and (i + 1 == len(text) or text[i + 1] == " "):
            return True
        i += 1
    return False


def _parse_nested_value(
    tokens: List[_YamlLine], idx: int, parent_indent: int
) -> Tuple[Any, int]:
    if idx >= len(tokens):
        return {}, idx
    nxt = tokens[idx]
    if nxt.indent > parent_indent:
        return _parse_block(tokens, idx, nxt.indent)
    if nxt.indent == parent_indent and _is_list_item(nxt.content):
        return _parse_list(tokens, idx, parent_indent)
    return {}, idx


def _parse_list(
    tokens: List[_YamlLine], idx: int, list_indent: int
) -> Tuple[List[Any], int]:
    items: List[Any] = []
    while idx < len(tokens):
        tok = tokens[idx]
        if tok.indent < list_indent:
            break
        if tok.indent > list_indent:
            raise ValueError(
                f"YAML line {tok.lineno}: unexpected indentation ({tok.indent} > {list_indent})"
            )
        if not _is_list_item(tok.content):
            break

        raw_after_dash = tok.content[1:]
        leading_spaces = len(raw_after_dash) - len(raw_after_dash.lstrip(" "))
        rest = raw_after_dash.strip()
        idx += 1

        if not rest:
            if idx < len(tokens) and tokens[idx].indent > list_indent:
                val, idx = _parse_block(tokens, idx, tokens[idx].indent)
            else:
                val = None
            items.append(val)
            continue

        if _has_mapping_colon(rest):
            item_indent = list_indent + 1 + leading_spaces
            key, val_str = _split_key_value(rest, tok.lineno)
            entry: Dict[str, Any] = {}
            if val_str:
                entry[key] = _parse_scalar_or_flow(val_str, tok.lineno)
            else:
                entry[key], idx = _parse_nested_value(tokens, idx, item_indent)
            if idx < len(tokens) and tokens[idx].indent == item_indent and not _is_list_item(tokens[idx].content):
                more, idx = _parse_mapping(tokens, idx, item_indent)
                for mkey, mval in more.items():
                    if mkey in entry:
                        raise ValueError(f"YAML line {tok.lineno}: duplicate key {mkey!r}")
                    entry[mkey] = mval
            items.append(entry)
            continue

        items.append(_parse_scalar_or_flow(rest, tok.lineno))
    return items, idx


def _parse_mapping(
    tokens: List[_YamlLine], idx: int, map_indent: int
) -> Tuple[Dict[str, Any], int]:
    mapping: Dict[str, Any] = {}
    while idx < len(tokens):
        tok = tokens[idx]
        if tok.indent < map_indent:
            break
        if tok.indent > map_indent:
            raise ValueError(
                f"YAML line {tok.lineno}: unexpected indentation ({tok.indent} > {map_indent})"
            )
        if _is_list_item(tok.content):
            break
        key, rest = _split_key_value(tok.content, tok.lineno)
        if key in mapping:
            raise ValueError(f"YAML line {tok.lineno}: duplicate key {key!r}")
        idx += 1
        if rest:
            mapping[key] = _parse_scalar_or_flow(rest, tok.lineno)
        else:
            mapping[key], idx = _parse_nested_value(tokens, idx, map_indent)
    return mapping, idx


def _parse_block(
    tokens: List[_YamlLine], idx: int, indent: int
) -> Tuple[Any, int]:
    if _is_list_item(tokens[idx].content):
        return _parse_list(tokens, idx, indent)
    return _parse_mapping(tokens, idx, indent)


def _parse_bands_yaml(text: str) -> Dict[str, Any]:
    """Parse bands.yaml into a Python dict using pure stdlib."""
    tokens = _tokenize_yaml(text)
    if not tokens:
        raise ValueError("bands.yaml is empty")
    if tokens[0].indent != 0:
        raise ValueError(f"YAML line {tokens[0].lineno}: top-level entry must start at column 0")
    root, next_idx = _parse_block(tokens, 0, 0)
    if next_idx < len(tokens):
        tok = tokens[next_idx]
        raise ValueError(f"YAML line {tok.lineno}: unexpected indentation ({tok.indent})")
    if not isinstance(root, dict):
        raise ValueError("bands.yaml top-level must be a mapping")
    return root


# ---------------------------------------------------------------------------
# Config normalization & validation
# ---------------------------------------------------------------------------


def _normalize_config(raw: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError("bands.yaml must parse to a mapping")
    raw_defaults = raw.get("defaults")
    if raw_defaults is None:
        defaults: Dict[str, Any] = {}
    elif isinstance(raw_defaults, dict):
        defaults = dict(raw_defaults)
    else:
        raise ValueError("bands.yaml 'defaults' must be a mapping")

    if "metrics" not in raw:
        raise ValueError("bands.yaml must define 'metrics'")
    raw_metrics = raw["metrics"]
    normalized_metrics: List[Dict[str, Any]] = []

    if isinstance(raw_metrics, dict):
        for name, body in raw_metrics.items():
            if not isinstance(name, str) or not name.strip():
                raise ValueError(f"Metric name must be a non-empty string, got {name!r}")
            if not isinstance(body, dict):
                raise ValueError(f"Metric {name!r} configuration must be a mapping")
            entry = dict(body)
            entry["name"] = name.strip()
            if not entry.get("direction"):
                if "lower_threshold_3sigma" in entry and "upper_threshold_3sigma" not in entry:
                    entry["direction"] = "lower"
                else:
                    entry["direction"] = "upper"
            normalized_metrics.append(entry)
    elif isinstance(raw_metrics, list):
        for idx, item in enumerate(raw_metrics):
            if not isinstance(item, dict):
                raise ValueError(f"metrics[{idx}] must be a mapping")
            name = item.get("name")
            if not isinstance(name, str) or not name.strip():
                raise ValueError(f"metrics[{idx}] is missing a non-empty 'name'")
            normalized_metrics.append(dict(item))
    else:
        raise ValueError("bands.yaml 'metrics' must be a list or mapping")

    return {
        "version": str(raw.get("version") or "1.0.0"),
        "defaults": defaults,
        "metrics": normalized_metrics,
    }


def _build_detector_and_validate(
    cfg: Dict[str, Any], detector_cls: Any
) -> Any:
    defaults = cfg["defaults"]
    default_sigma = defaults.get("sigma")
    min_pts = defaults.get("min_baseline_points", 7)
    detector = detector_cls(default_sigma=default_sigma, min_baseline_points=min_pts)
    for metric_cfg in cfg["metrics"]:
        merged = dict(metric_cfg)
        merged["defaults"] = defaults
        detector.evaluate(0.0, [], merged)
    return detector


# ---------------------------------------------------------------------------
# JSON / CSV telemetry ingestion
# ---------------------------------------------------------------------------


def _parse_iso_timestamp(raw_ts: str, label: str) -> datetime:
    cleaned = raw_ts.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(cleaned)
    except ValueError as exc:
        raise ValueError(f"{label}: invalid ISO-8601 timestamp {raw_ts!r}") from exc
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _split_records_by_metric(
    records_by_metric: Dict[str, List[Tuple[Optional[str], float, int]]],
    source_label: str,
) -> Dict[str, Tuple[List[float], float]]:
    series: Dict[str, Tuple[List[float], float]] = {}
    for metric_name, entries in records_by_metric.items():
        if all(ts is not None and ts != "" for ts, _, _ in entries):
            entries = sorted(
                entries,
                key=lambda item: (_parse_iso_timestamp(str(item[0]), source_label), item[2]),
            )
        values = [item[1] for item in entries]
        series[metric_name] = (values[:-1], values[-1])
    return series


def _parse_json_series(text: str, source_label: str) -> Dict[str, Tuple[List[float], float]]:
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"{source_label}: invalid JSON ({exc.msg})") from exc

    if isinstance(payload, dict):
        series: Dict[str, Tuple[List[float], float]] = {}
        for metric_name, entry in payload.items():
            if not isinstance(metric_name, str) or not metric_name.strip():
                raise ValueError(f"{source_label}: metric key must be a non-empty string")
            if isinstance(entry, dict):
                if "current" not in entry or "baseline" not in entry:
                    raise ValueError(
                        f"{source_label}: metric {metric_name!r} must include 'current' and 'baseline'"
                    )
                cur = _validate_finite_number(entry["current"], f"{metric_name}.current")
                raw_base = entry["baseline"]
                if not isinstance(raw_base, list):
                    raise ValueError(f"{source_label}: {metric_name}.baseline must be a list")
                base = [
                    _validate_finite_number(val, f"{metric_name}.baseline[{i}]")
                    for i, val in enumerate(raw_base)
                ]
                series[metric_name.strip()] = (base, cur)
            elif isinstance(entry, list):
                if not entry:
                    raise ValueError(f"{source_label}: series for {metric_name!r} cannot be empty")
                pts = [
                    _validate_finite_number(val, f"{metric_name}[{i}]")
                    for i, val in enumerate(entry)
                ]
                series[metric_name.strip()] = (pts[:-1], pts[-1])
            else:
                raise ValueError(
                    f"{source_label}: metric {metric_name!r} entry must be an object or array"
                )
        return series

    if isinstance(payload, list):
        if not payload:
            raise ValueError(f"{source_label}: JSON record array is empty")
        grouped: Dict[str, List[Tuple[Optional[str], float, int]]] = {}
        for idx, rec in enumerate(payload):
            if not isinstance(rec, dict):
                raise ValueError(f"{source_label}: record[{idx}] must be a JSON object")
            mname = rec.get("metric")
            if not isinstance(mname, str) or not mname.strip():
                raise ValueError(f"{source_label}: record[{idx}] is missing non-empty 'metric'")
            if "value" not in rec:
                raise ValueError(f"{source_label}: record[{idx}] is missing 'value'")
            val = _validate_finite_number(rec["value"], f"record[{idx}].value")
            ts_raw = rec.get("timestamp")
            ts: Optional[str] = None
            if ts_raw is not None:
                if not isinstance(ts_raw, str):
                    raise ValueError(f"{source_label}: record[{idx}].timestamp must be a string")
                ts = ts_raw.strip() or None
            grouped.setdefault(mname.strip(), []).append((ts, val, idx))
        return _split_records_by_metric(grouped, source_label)

    raise ValueError(f"{source_label}: top-level JSON must be an object or array")


def _parse_csv_series(text: str, source_label: str) -> Dict[str, Tuple[List[float], float]]:
    lines = text.splitlines()
    if not lines:
        raise ValueError(f"{source_label}: CSV file is empty")
    reader = csv.reader(lines)
    try:
        header = next(reader)
    except StopIteration as exc:
        raise ValueError(f"{source_label}: CSV file is empty") from exc

    if "metric" not in header or "value" not in header:
        raise ValueError(
            f"{source_label}: CSV header must contain lowercase 'metric' and 'value' columns"
        )
    if len(set(header)) != len(header):
        raise ValueError(f"{source_label}: CSV header contains duplicate columns")

    metric_idx = header.index("metric")
    value_idx = header.index("value")
    ts_idx = header.index("timestamp") if "timestamp" in header else None

    grouped: Dict[str, List[Tuple[Optional[str], float, int]]] = {}
    row_count = 0
    for row_num, row in enumerate(reader, start=2):
        if not row or all(not cell.strip() for cell in row):
            continue
        if len(row) != len(header):
            raise ValueError(
                f"{source_label}:{row_num}: expected {len(header)} CSV columns, got {len(row)}"
            )
        row_count += 1
        mname = row[metric_idx].strip()
        if not mname:
            raise ValueError(f"{source_label}:{row_num}: empty 'metric' value")
        val_raw = row[value_idx].strip()
        try:
            fval = float(val_raw)
        except ValueError as exc:
            raise ValueError(
                f"{source_label}:{row_num}: non-numeric 'value' {val_raw!r}"
            ) from exc
        if not math.isfinite(fval):
            raise ValueError(f"{source_label}:{row_num}: non-finite 'value' {val_raw!r}")
        ts: Optional[str] = None
        if ts_idx is not None:
            ts_cell = row[ts_idx].strip()
            ts = ts_cell or None
        grouped.setdefault(mname, []).append((ts, fval, row_count))

    if row_count == 0:
        raise ValueError(f"{source_label}: CSV contains no data rows")
    return _split_records_by_metric(grouped, source_label)


def _detect_format(path: Path, fmt: str, text: str) -> str:
    if fmt in ("json", "csv"):
        return fmt
    suffix = path.suffix.lower()
    if suffix == ".json":
        return "json"
    if suffix == ".csv":
        return "csv"
    stripped = text.lstrip()
    if stripped.startswith("{") or stripped.startswith("["):
        return "json"
    return "csv"


def _load_series(path: Path, fmt: str) -> Dict[str, Tuple[List[float], float]]:
    if not path.is_file():
        raise ValueError(f"Telemetry input file not found: {path}")
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ValueError(f"Failed to read {path}: {exc}") from exc
    resolved_fmt = _detect_format(path, fmt, text)
    if resolved_fmt == "json":
        return _parse_json_series(text, str(path))
    return _parse_csv_series(text, str(path))


def _load_source_for_metric(path: Path, metric_name: str) -> Tuple[List[float], float]:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ValueError(f"Failed to read {path}: {exc}") from exc
    resolved_fmt = _detect_format(path, "auto", text)
    if resolved_fmt == "json":
        try:
            payload = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{path}: invalid JSON ({exc.msg})") from exc
        if isinstance(payload, dict) and "current" in payload and "baseline" in payload:
            return _parse_json_series(json.dumps({metric_name: payload}), str(path))[metric_name]
        if isinstance(payload, list) and payload and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in payload):
            return _parse_json_series(json.dumps({metric_name: payload}), str(path))[metric_name]
        parsed = _parse_json_series(text, str(path))
    else:
        parsed = _parse_csv_series(text, str(path))
    if metric_name not in parsed:
        raise ValueError(f"{path}: metric {metric_name!r} not found in source file")
    return parsed[metric_name]


# ---------------------------------------------------------------------------
# Stage 1 incident intent drafting
# ---------------------------------------------------------------------------


def _draft_incident_intent(
    *,
    output_dir: Path,
    metric_cfg: Dict[str, Any],
    result: Any,
    defaults: Dict[str, Any],
    input_ref: str,
) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    now_utc = datetime.now(timezone.utc)
    date_str = now_utc.strftime("%Y-%m-%d")
    detected_at = now_utc.strftime("%Y-%m-%d %H:%M:%S UTC")

    metric_slug = re.sub(r"[^a-z0-9]+", "-", result.metric_name.lower()).strip("-") or "metric"
    base_slug = f"incident-{metric_slug}"

    sigma_cfg = _resolve_sigma(
        (
            defaults.get("sigma") if isinstance(defaults, dict) else None,
            metric_cfg.get("sigma"),
        )
    )
    direction = _normalize_direction(metric_cfg.get("direction"))
    relevant_z = (
        result.z_score
        if direction == "upper"
        else (-result.z_score if direction == "lower" else abs(result.z_score))
    )
    severity_raw = str(metric_cfg.get("severity") or "high").lower()
    sev_map = {"critical": "SEV-1", "high": "SEV-2", "medium": "SEV-3", "low": "SEV-3"}
    sev_label = sev_map.get(severity_raw, "SEV-2")
    unit = str(metric_cfg.get("unit") or "units")
    source_label = str(metric_cfg.get("source") or "telemetry")

    for suffix_idx in itertools.count(1):
        slug = base_slug if suffix_idx == 1 else f"{base_slug}-{suffix_idx}"
        candidate = output_dir / f"{date_str}-{slug}-intent.md"
        content = (
            "---\n"
            f"slug: {slug}\n"
            "kind: intent\n"
            "status: proposed\n"
            "---\n\n"
            f"# Intent: Incident Anomaly Remediation ({result.metric_name})\n\n"
            "**Trigger Source**: Automated Control Band Breach (`check-control-bands.py`)  \n"
            f"**Severity**: {sev_label}  \n"
            f"**Detected At**: {detected_at}  \n"
            "**Drafted By**: `check-control-bands.py`  \n\n"
            "---\n\n"
            "## 1. Anomaly & Breached Metric\n\n"
            f"- **Metric**: `{result.metric_name}`\n"
            f"- **Current Value**: `{result.current_value:.4g}` ({unit})\n"
            f"- **Baseline Mean**: `{result.mean:.4g}`\n"
            f"- **Baseline Stddev**: `{result.stddev:.4g}`\n"
            f"- **Observed Z-Score**: `{result.z_score:.2f}` (relevant `{relevant_z:.2f}` >= `sigma.act` `{sigma_cfg['act']:.2f}`)\n"
            f"- **Control Threshold**: `sigma.act = {sigma_cfg['act']:.2f}` (direction: `{direction}`)\n"
            f"- **Time Window**: `{date_str}` evaluation snapshot\n\n"
            "---\n\n"
            "## 2. Automated Root-Cause Diagnosis\n\n"
            f"- **Affected Endpoints / Subsystems**: `{source_label}`\n"
            f"- **Observed Error Signatures**: Control-band `Tier.ACT` breach (`{result.message}`)\n"
            "- **Suspected Cause**: Pending operator triage for "
            f"`{result.metric_name}` deviation from baseline mean `{result.mean:.4g}` to `{result.current_value:.4g}`.\n"
            f"- **Diagnostic Evidence / Trace Links**: `{input_ref}`\n\n"
            "---\n\n"
            "## 3. Proposed Remediation Outcome\n\n"
            f"- **Immediate Fix**: Triage `{result.metric_name}` breach and restore values within `sigma.log` (`{sigma_cfg['log']:.2f}`).\n"
            "- **Long-term Guardrail**: Add automated regression coverage and verify `bands.yaml` calibration.\n\n"
            "---\n\n"
            "## 4. Constraints & Safety Checks\n\n"
            "- [ ] Verify telemetry integrity and rule out benign collection artifacts.\n"
            "- [ ] Preserve backward compatibility and rollback paths during remediation.\n"
            "- [ ] Add permanent regression test or monitoring guardrail before closure.\n\n"
            "---\n\n"
            "## 5. Triage & Lifecycle Handover\n\n"
            "- **On-Call Engineer Action**: [ ] Fix Now (Escalate to Stage 2a `docs/specs/`) | [ ] Schedule | [ ] Dismiss False Positive\n"
            "- **Assigned To**: maintainer\n"
            f"- **Next Artifact**: `docs/specs/[YYYY-MM-DD]-{slug}-design.md`\n\n"
            "---\n\n"
            "## 6. Out of Scope\n\n"
            "- Automated production code patching or unreviewed threshold suppression without human triage.\n"
            "- Altering unrelated metrics or historical baseline records.\n"
        )
        try:
            fd = os.open(str(candidate), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
        except FileExistsError:
            continue
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(content)
        except Exception:
            candidate.unlink(missing_ok=True)
            raise
        return candidate
    raise RuntimeError("unreachable")


# ---------------------------------------------------------------------------
# CLI Entrypoint
# ---------------------------------------------------------------------------


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Evaluate operational metrics against Stage 6 control bands."
    )
    parser.add_argument("--repo-root", default=None, help="Repository root path")
    parser.add_argument("--config", default=None, help="Path to bands.yaml")
    parser.add_argument("--input", default=None, help="Telemetry series input file (JSON or CSV)")
    parser.add_argument(
        "--format",
        choices=("auto", "json", "csv"),
        default="auto",
        help="Input file format (default: auto)",
    )
    parser.add_argument(
        "--draft-incident",
        action="store_true",
        help="Draft non-clobbering Stage 1 incident intent(s) on Tier.ACT breaches",
    )
    parser.add_argument(
        "--output-dir",
        default=None,
        help="Directory for drafted incident intents (default: <repo-root>/docs/intent)",
    )
    parser.add_argument("--json", action="store_true", help="Emit structured JSON summary")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    repo_root = (
        Path(args.repo_root).resolve() if args.repo_root else _resolve_repo_root(__file__)
    )
    if not repo_root.is_dir():
        print(f"check-control-bands: ERROR: repo root does not exist: {repo_root}", file=sys.stderr)
        return 2

    if args.config:
        bands_file = Path(args.config)
    else:
        bands_file = repo_root / ".sdlc" / "bands.yaml"
        if not bands_file.exists():
            bands_file = repo_root / "bands.yaml"
    if not bands_file.is_file():
        print(f"check-control-bands: ERROR: config not found: {bands_file}", file=sys.stderr)
        return 2

    try:
        raw_cfg = _parse_bands_yaml(bands_file.read_text(encoding="utf-8"))
        cfg = _normalize_config(raw_cfg)
        detector_cls, tier_enum = _load_band_detector_symbols(repo_root)
        detector = _build_detector_and_validate(cfg, detector_cls)
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        print(f"check-control-bands: ERROR: invalid bands config ({bands_file}): {exc}", file=sys.stderr)
        return 2

    defaults = cfg["defaults"]
    metrics_list: List[Dict[str, Any]] = cfg["metrics"]
    evaluations: List[Tuple[Dict[str, Any], Any, str]] = []

    if args.input:
        try:
            series_map = _load_series(Path(args.input), args.format)
        except ValueError as exc:
            print(f"check-control-bands: ERROR: {exc}", file=sys.stderr)
            return 2

        matched = [m for m in metrics_list if m["name"] in series_map]
        if not matched:
            print(
                f"check-control-bands: ERROR: input {args.input} contains zero metrics matching {bands_file}",
                file=sys.stderr,
            )
            return 2
        for metric_cfg in matched:
            baseline_pts, current_val = series_map[metric_cfg["name"]]
            merged_cfg = dict(metric_cfg)
            merged_cfg["defaults"] = defaults
            try:
                res = detector.evaluate(current_val, baseline_pts, merged_cfg)
            except ValueError as exc:
                print(f"check-control-bands: ERROR: {exc}", file=sys.stderr)
                return 2
            evaluations.append((metric_cfg, res, str(args.input)))
    else:
        existing_sources: List[Tuple[Dict[str, Any], Path]] = []
        for metric_cfg in metrics_list:
            raw_src = metric_cfg.get("source")
            if isinstance(raw_src, str) and raw_src.strip():
                src_path = Path(raw_src.strip())
                resolved_src = src_path if src_path.is_absolute() else (repo_root / src_path)
                if resolved_src.is_file():
                    existing_sources.append((metric_cfg, resolved_src))

        if existing_sources:
            for metric_cfg, src_path in existing_sources:
                try:
                    baseline_pts, current_val = _load_source_for_metric(src_path, metric_cfg["name"])
                    merged_cfg = dict(metric_cfg)
                    merged_cfg["defaults"] = defaults
                    res = detector.evaluate(current_val, baseline_pts, merged_cfg)
                except ValueError as exc:
                    print(f"check-control-bands: ERROR: {exc}", file=sys.stderr)
                    return 2
                evaluations.append((metric_cfg, res, str(src_path)))
        else:
            self_check_metrics = metrics_list if metrics_list else [{"name": "control_band_self_check"}]
            for metric_cfg in self_check_metrics:
                merged_cfg = dict(metric_cfg)
                merged_cfg["defaults"] = defaults
                min_pts = merged_cfg.get("min_baseline_points") or defaults.get("min_baseline_points", 7)
                n_pts = max(7, int(min_pts))
                synthetic_baseline = [10.0 + ((i % 3) - 1) * 0.5 for i in range(n_pts)]
                baseline_mean = sum(synthetic_baseline) / len(synthetic_baseline)
                res = detector.evaluate(baseline_mean, synthetic_baseline, merged_cfg)
                evaluations.append((metric_cfg, res, "self-check"))

    actionable_breaches: List[Tuple[Dict[str, Any], Any, str]] = []
    for metric_cfg, res, ref in evaluations:
        action_on_act = str(metric_cfg.get("action_on_act") or "")
        if res.tier == tier_enum.ACT and action_on_act != "log_only":
            actionable_breaches.append((metric_cfg, res, ref))

    drafted_intents: List[str] = []
    if args.draft_incident and actionable_breaches:
        out_dir = Path(args.output_dir) if args.output_dir is not None else (repo_root / "docs" / "intent")
        for metric_cfg, res, ref in actionable_breaches:
            draft_path = _draft_incident_intent(
                output_dir=out_dir,
                metric_cfg=metric_cfg,
                result=res,
                defaults=defaults,
                input_ref=ref,
            )
            try:
                drafted_intents.append(draft_path.resolve().relative_to(repo_root).as_posix())
            except ValueError:
                drafted_intents.append(str(draft_path))

    passed = len(actionable_breaches) == 0
    if args.json:
        payload = {
            "schema_version": "1.0.0",
            "config_path": str(bands_file),
            "version": cfg["version"],
            "defaults": defaults,
            "results": [
                {
                    "metric_name": res.metric_name,
                    "current_value": res.current_value,
                    "mean": res.mean,
                    "stddev": res.stddev,
                    "z_score": res.z_score,
                    "tier": res.tier.value,
                    "action": res.action,
                    "action_required": res.action_required,
                    "message": res.message,
                }
                for _, res, _ in evaluations
            ],
            "breaches": [res.metric_name for _, res, _ in actionable_breaches],
            "drafted_intents": drafted_intents,
            "passed": passed,
        }
        print(json.dumps(payload, indent=2))
    else:
        print(f"Stage 6 Control Bands ({bands_file.name}, v{cfg['version']}):")
        for _, res, _ in evaluations:
            print(
                f"  - {res.metric_name}: current={res.current_value:.4g} "
                f"mean={res.mean:.4g} stddev={res.stddev:.4g} z={res.z_score:.2f} "
                f"tier={res.tier.value.upper()} ({res.message})"
            )
        for draft in drafted_intents:
            print(f"  Drafted incident intent: {draft}")
        if passed:
            print("  All evaluated control bands nominal.")
        else:
            print(f"  Actionable Tier.ACT breach(es): {len(actionable_breaches)}")

    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
