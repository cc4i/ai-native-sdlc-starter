"""TDD tests for pure-stdlib scripts/check-control-bands.py and bootstrap template parity."""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
ROOT_SCRIPT = REPO_ROOT / "scripts" / "check-control-bands.py"
TEMPLATE_SCRIPT = REPO_ROOT / "scripts" / "bootstrap" / "templates" / "check-control-bands.py"
ROOT_BANDS = REPO_ROOT / "bands.yaml"
TEMPLATE_BANDS = REPO_ROOT / "scripts" / "bootstrap" / "templates" / "bands.yaml"
DOCS_CHAIN_SCRIPT = REPO_ROOT / "scripts" / "check_docs_chain.py"


def _load_cli_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _run_cli(
    script: Path,
    args: list[str],
    cwd: Path,
    *,
    python_exe: str | None = None,
) -> subprocess.CompletedProcess[str]:
    exe = python_exe or sys.executable
    return subprocess.run(
        [exe, str(script), *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )


class TestCheckControlBandsYamlAndSchema(unittest.TestCase):
    def test_root_and_template_bands_yaml_share_unified_v2_schema(self) -> None:
        mod = _load_cli_module(ROOT_SCRIPT, "_test_ccb_yaml")
        root_cfg = mod._parse_bands_yaml(ROOT_BANDS.read_text(encoding="utf-8"))
        tpl_cfg = mod._parse_bands_yaml(TEMPLATE_BANDS.read_text(encoding="utf-8"))

        for cfg in (root_cfg, tpl_cfg):
            self.assertEqual(cfg.get("version"), "2.0.0")
            defaults = cfg.get("defaults")
            self.assertIsInstance(defaults, dict)
            self.assertEqual(defaults.get("min_baseline_points"), 7)
            self.assertEqual(defaults.get("sigma"), {"log": 1.0, "diagnose": 2.0, "act": 3.0})
            self.assertEqual(defaults.get("min_absolute_change"), {"enabled": True, "percent": 10})
            self.assertIsInstance(cfg.get("metrics"), list)
            self.assertTrue(cfg["metrics"])

        root_names = [m["name"] for m in root_cfg["metrics"]]
        self.assertIn("daily_llm_cost_usd", root_names)
        tpl_names = [m["name"] for m in tpl_cfg["metrics"]]
        self.assertEqual(tpl_names, ["test_failure_count", "coverage_percentage"])
        self.assertEqual(tpl_cfg["metrics"][0]["direction"], "upper")
        self.assertEqual(tpl_cfg["metrics"][1]["direction"], "lower")

    def test_parse_legacy_dict_bands_yaml_and_reject_tabs_or_bad_indent(self) -> None:
        mod = _load_cli_module(ROOT_SCRIPT, "_test_ccb_legacy")
        legacy_yaml = (
            "version: 1.0.0\n"
            "metrics:\n"
            "  test_failure_count:\n"
            "    target: 0\n"
            "    upper_threshold_3sigma: 0\n"
            "  coverage_pct:\n"
            "    lower_threshold_3sigma: 80\n"
        )
        parsed = mod._parse_bands_yaml(legacy_yaml)
        normalized = mod._normalize_config(parsed)
        by_name = {m["name"]: m for m in normalized["metrics"]}
        self.assertEqual(by_name["test_failure_count"]["direction"], "upper")
        self.assertEqual(by_name["coverage_pct"]["direction"], "lower")

        with self.assertRaises(ValueError):
            mod._parse_bands_yaml("version: 2.0.0\nmetrics:\n\t- name: bad_tab\n")
        with self.assertRaises(ValueError):
            mod._parse_bands_yaml("version: 2.0.0\ndefaults:\n  sigma:\n    log: 1.0\n   diagnose: 2.0\n")


class TestCheckControlBandsCli(unittest.TestCase):
    def _make_repo(self, tmpdir: str, bands_text: str | None = None, *, with_band_detector: bool = True) -> Path:
        repo = Path(tmpdir)
        (repo / "scripts").mkdir(parents=True, exist_ok=True)
        (repo / "docs" / "intent").mkdir(parents=True, exist_ok=True)
        (repo / "docs" / "specs").mkdir(parents=True, exist_ok=True)
        (repo / "docs" / "plans").mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT_SCRIPT, repo / "scripts" / "check-control-bands.py")
        if with_band_detector:
            (repo / "src" / "ai_sdlc" / "tools").mkdir(parents=True, exist_ok=True)
            (repo / "src" / "ai_sdlc" / "__init__.py").write_text("", encoding="utf-8")
            (repo / "src" / "ai_sdlc" / "tools" / "__init__.py").write_text(
                "raise RuntimeError('tools/__init__.py must never be imported')\n",
                encoding="utf-8",
            )
            shutil.copy2(
                REPO_ROOT / "src" / "ai_sdlc" / "tools" / "band_detector.py",
                repo / "src" / "ai_sdlc" / "tools" / "band_detector.py",
            )
        if bands_text is None:
            shutil.copy2(ROOT_BANDS, repo / "bands.yaml")
        else:
            (repo / "bands.yaml").write_text(bands_text, encoding="utf-8")
        return repo

    def test_no_input_smoke_runs_exit_zero_for_v2_and_legacy_dict(self) -> None:
        res_root = _run_cli(ROOT_SCRIPT, [], REPO_ROOT)
        self.assertEqual(res_root.returncode, 0, res_root.stdout + res_root.stderr)

        with tempfile.TemporaryDirectory() as tmpdir:
            repo = self._make_repo(
                tmpdir,
                "version: 1.0.0\nmetrics:\n  test_failure_count:\n    target: 0\n",
            )
            res = _run_cli(repo / "scripts" / "check-control-bands.py", [], repo)
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def test_json_input_shapes_and_csv_chronological_sort(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = self._make_repo(tmpdir)
            baseline = [9.0, 9.0, 9.0, 10.0, 11.0, 11.0, 11.0]

            # 1. Metric map {current, baseline} nominal -> exit 0
            map_nominal = repo / "nominal.json"
            map_nominal.write_text(
                json.dumps({"daily_llm_cost_usd": {"current": 10.5, "baseline": baseline}}),
                encoding="utf-8",
            )
            res0 = _run_cli(
                repo / "scripts" / "check-control-bands.py",
                ["--input", str(map_nominal), "--json"],
                repo,
            )
            self.assertEqual(res0.returncode, 0, res0.stdout + res0.stderr)
            payload0 = json.loads(res0.stdout)
            self.assertTrue(payload0["passed"])
            self.assertEqual(payload0["results"][0]["tier"], "log")

            # 2. Metric map array [..., current] breaching -> exit 1
            arr_breach = repo / "breach-array.json"
            arr_breach.write_text(
                json.dumps({"daily_llm_cost_usd": baseline + [16.0]}),
                encoding="utf-8",
            )
            res1 = _run_cli(
                repo / "scripts" / "check-control-bands.py",
                ["--input", str(arr_breach), "--json"],
                repo,
            )
            self.assertEqual(res1.returncode, 1, res1.stdout + res1.stderr)
            payload1 = json.loads(res1.stdout)
            self.assertFalse(payload1["passed"])
            self.assertEqual(payload1["results"][0]["tier"], "act")

            # 3. Record array with out-of-order timestamps -> sorted chronologically before split
            records = [
                {"metric": "daily_llm_cost_usd", "value": 16.0, "timestamp": "2026-12-08T00:00:00Z"},
            ] + [
                {"metric": "daily_llm_cost_usd", "value": val, "timestamp": f"2026-12-0{idx + 1}T00:00:00Z"}
                for idx, val in enumerate(baseline)
            ]
            rec_file = repo / "records.json"
            rec_file.write_text(json.dumps(records), encoding="utf-8")
            res2 = _run_cli(
                repo / "scripts" / "check-control-bands.py",
                ["--input", str(rec_file), "--json"],
                repo,
            )
            self.assertEqual(res2.returncode, 1, res2.stdout + res2.stderr)
            self.assertEqual(json.loads(res2.stdout)["results"][0]["current_value"], 16.0)

            # 4. CSV (order-independent header value,timestamp,metric)
            csv_lines = ["value,timestamp,metric", "16.0,2026-12-08T00:00:00Z,daily_llm_cost_usd"]
            for idx, val in enumerate(baseline):
                csv_lines.append(f"{val},2026-12-0{idx + 1}T00:00:00Z,daily_llm_cost_usd")
            csv_file = repo / "series.csv"
            csv_file.write_text("\n".join(csv_lines) + "\n", encoding="utf-8")
            res3 = _run_cli(
                repo / "scripts" / "check-control-bands.py",
                ["--input", str(csv_file), "--json"],
                repo,
            )
            self.assertEqual(res3.returncode, 1, res3.stdout + res3.stderr)
            self.assertEqual(json.loads(res3.stdout)["results"][0]["tier"], "act")

    def test_invalid_inputs_and_negative_sigma_exit_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = self._make_repo(tmpdir)
            for args in (
                ["--input", str(repo / "missing.json")],
            ):
                res = _run_cli(repo / "scripts" / "check-control-bands.py", args, repo)
                self.assertEqual(res.returncode, 2, res.stdout + res.stderr)

            bad_json = repo / "bad.json"
            bad_json.write_text("{not json", encoding="utf-8")
            self.assertEqual(
                _run_cli(repo / "scripts" / "check-control-bands.py", ["--input", str(bad_json)], repo).returncode,
                2,
            )

            bad_csv = repo / "bad.csv"
            bad_csv.write_text("metric,count\nfoo,10\n", encoding="utf-8")
            self.assertEqual(
                _run_cli(repo / "scripts" / "check-control-bands.py", ["--input", str(bad_csv)], repo).returncode,
                2,
            )

            unmatched_json = repo / "unmatched.json"
            unmatched_json.write_text(json.dumps({"unknown_metric": [1.0, 2.0, 3.0]}), encoding="utf-8")
            self.assertEqual(
                _run_cli(repo / "scripts" / "check-control-bands.py", ["--input", str(unmatched_json)], repo).returncode,
                2,
            )

            bad_bands = repo / "bad-bands.yaml"
            bad_bands.write_text(
                "version: \"2.0.0\"\ndefaults:\n  sigma:\n    log: -1.0\n    diagnose: 2.0\n    act: 3.0\n"
                "metrics:\n  - name: m\n",
                encoding="utf-8",
            )
            self.assertEqual(
                _run_cli(repo / "scripts" / "check-control-bands.py", ["--config", str(bad_bands)], repo).returncode,
                2,
            )

    def test_draft_incident_non_clobbering_and_passes_docs_chain(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = self._make_repo(tmpdir)
            shutil.copy2(DOCS_CHAIN_SCRIPT, repo / "scripts" / "check_docs_chain.py")

            baseline = [9.0, 9.0, 9.0, 10.0, 11.0, 11.0, 11.0]
            nominal_file = repo / "nominal.json"
            nominal_file.write_text(
                json.dumps({"daily_llm_cost_usd": {"current": 10.2, "baseline": baseline}}),
                encoding="utf-8",
            )
            res_nom = _run_cli(
                repo / "scripts" / "check-control-bands.py",
                ["--input", str(nominal_file), "--draft-incident"],
                repo,
            )
            self.assertEqual(res_nom.returncode, 0, res_nom.stdout + res_nom.stderr)
            self.assertEqual(list((repo / "docs" / "intent").glob("*.md")), [])

            breach_file = repo / "breach.json"
            breach_file.write_text(
                json.dumps({"daily_llm_cost_usd": {"current": 16.0, "baseline": baseline}}),
                encoding="utf-8",
            )
            res1 = _run_cli(
                repo / "scripts" / "check-control-bands.py",
                ["--input", str(breach_file), "--draft-incident", "--json"],
                repo,
            )
            self.assertEqual(res1.returncode, 1, res1.stdout + res1.stderr)
            drafts1 = sorted((repo / "docs" / "intent").glob("*-incident-daily-llm-cost-usd*-intent.md"))
            self.assertEqual(len(drafts1), 1)
            first_path = drafts1[0]
            first_content = first_path.read_text(encoding="utf-8")
            self.assertIn("kind: intent", first_content)
            self.assertIn("status: proposed", first_content)
            self.assertIn("slug: incident-daily-llm-cost-usd", first_content)
            self.assertIn("## 6. Out of Scope", first_content)

            # Second breach run must NOT clobber existing intent; writes -2-intent.md
            res2 = _run_cli(
                repo / "scripts" / "check-control-bands.py",
                ["--input", str(breach_file), "--draft-incident", "--json"],
                repo,
            )
            self.assertEqual(res2.returncode, 1, res2.stdout + res2.stderr)
            self.assertEqual(first_path.read_text(encoding="utf-8"), first_content)
            drafts2 = sorted((repo / "docs" / "intent").glob("*-incident-daily-llm-cost-usd*-intent.md"))
            self.assertEqual(len(drafts2), 2)
            second_path = [p for p in drafts2 if p != first_path][0]
            self.assertTrue(second_path.name.endswith("-incident-daily-llm-cost-usd-2-intent.md"))
            self.assertIn("slug: incident-daily-llm-cost-usd-2", second_path.read_text(encoding="utf-8"))

            chain_res = _run_cli(repo / "scripts" / "check_docs_chain.py", ["--repo", str(repo)], repo)
            self.assertEqual(chain_res.returncode, 0, chain_res.stdout + chain_res.stderr)

    def test_standalone_fallback_without_band_detector_and_py39_compat(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = self._make_repo(tmpdir, with_band_detector=False)
            breach = repo / "breach.json"
            breach.write_text(
                json.dumps({"daily_llm_cost_usd": [9.0, 9.0, 9.0, 10.0, 11.0, 11.0, 11.0, 16.0]}),
                encoding="utf-8",
            )
            tpl_copy = repo / "scripts" / "tpl-check-control-bands.py"
            shutil.copy2(TEMPLATE_SCRIPT, tpl_copy)

            py39 = "/usr/bin/python3"
            exe = py39 if os.path.exists(py39) else sys.executable
            res = _run_cli(tpl_copy, ["--input", str(breach), "--json"], repo, python_exe=exe)
            self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
            self.assertEqual(json.loads(res.stdout)["results"][0]["tier"], "act")

            res_root_py39 = _run_cli(ROOT_SCRIPT, [], REPO_ROOT, python_exe=exe)
            self.assertEqual(res_root_py39.returncode, 0, res_root_py39.stdout + res_root_py39.stderr)

    def test_existing_metric_source_evaluated_without_input_and_log_only_action(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            bands_text = (
                'version: "2.0.0"\n'
                "defaults:\n"
                "  min_baseline_points: 7\n"
                "  sigma:\n"
                "    log: 1.0\n"
                "    diagnose: 2.0\n"
                "    act: 3.0\n"
                "metrics:\n"
                "  - name: cost_usd\n"
                '    source: "evals/telemetry.json"\n'
                '    direction: "upper"\n'
                '    action_on_act: "log_only"\n'
            )
            repo = self._make_repo(tmpdir, bands_text)
            (repo / "evals").mkdir(parents=True, exist_ok=True)
            (repo / "evals" / "telemetry.json").write_text(
                json.dumps({"current": 20.0, "baseline": [9.0, 9.0, 9.0, 10.0, 11.0, 11.0, 11.0]}),
                encoding="utf-8",
            )
            custom_out = repo / "custom-intents"
            res = _run_cli(
                repo / "scripts" / "check-control-bands.py",
                ["--draft-incident", "--output-dir", str(custom_out), "--json"],
                repo,
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            payload = json.loads(res.stdout)
            self.assertTrue(payload["passed"])
            self.assertEqual(payload["results"][0]["tier"], "act")
            self.assertEqual(payload["breaches"], [])
            self.assertFalse(custom_out.exists())

    def test_csv_and_timestamp_edge_errors_and_third_collision_suffix(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            repo = self._make_repo(tmpdir)
            empty_csv = repo / "empty.csv"
            empty_csv.write_text("", encoding="utf-8")
            self.assertEqual(
                _run_cli(repo / "scripts" / "check-control-bands.py", ["--input", str(empty_csv)], repo).returncode,
                2,
            )

            nan_csv = repo / "nan.csv"
            nan_csv.write_text("metric,value\ndaily_llm_cost_usd,not_a_number\n", encoding="utf-8")
            self.assertEqual(
                _run_cli(repo / "scripts" / "check-control-bands.py", ["--input", str(nan_csv)], repo).returncode,
                2,
            )

            bad_ts = repo / "bad_ts.json"
            bad_ts.write_text(
                json.dumps([{"metric": "daily_llm_cost_usd", "value": 10.0, "timestamp": "bad-ts"}]),
                encoding="utf-8",
            )
            self.assertEqual(
                _run_cli(repo / "scripts" / "check-control-bands.py", ["--input", str(bad_ts)], repo).returncode,
                2,
            )

            breach = repo / "breach.json"
            breach.write_text(
                json.dumps({"daily_llm_cost_usd": [9.0, 9.0, 9.0, 10.0, 11.0, 11.0, 11.0, 18.0]}),
                encoding="utf-8",
            )
            custom_out = repo / "custom-intents"
            for expected_suffix in ("-intent.md", "-2-intent.md", "-3-intent.md"):
                res = _run_cli(
                    repo / "scripts" / "check-control-bands.py",
                    ["--input", str(breach), "--draft-incident", "--output-dir", str(custom_out)],
                    repo,
                )
                self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
                files = sorted(custom_out.glob("*.md"))
                self.assertTrue(any(f.name.endswith(expected_suffix) for f in files), files)


if __name__ == "__main__":
    unittest.main()
