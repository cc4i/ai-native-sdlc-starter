import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path


class TestProjectPackaging(unittest.TestCase):
    def setUp(self):
        self.root_dir = Path(__file__).resolve().parent.parent.parent
        self.pyproject_path = self.root_dir / "pyproject.toml"

    def test_pyproject_toml_exists(self):
        """pyproject.toml must exist at repository root."""
        self.assertTrue(self.pyproject_path.exists(), "pyproject.toml not found at repo root")

    def test_pyproject_conforms_to_pep621_and_python314(self):
        """pyproject.toml must contain valid PEP 621 metadata requiring Python >=3.14."""
        content = self.pyproject_path.read_text(encoding="utf-8")
        data = tomllib.loads(content)

        # Check project table
        self.assertIn("project", data)
        proj = data["project"]
        self.assertEqual(proj.get("name"), "ai-native-sdlc")
        self.assertIn("version", proj)
        self.assertIn("description", proj)

        # Must require Python >=3.14
        requires_python = proj.get("requires-python", "")
        self.assertTrue(
            ">=3.14" in requires_python or ">= 3.14" in requires_python,
            f"Expected requires-python >=3.14, got: {requires_python}",
        )

        # Check CLI console script
        scripts = proj.get("scripts", {})
        self.assertIn("ai-sdlc", scripts)
        self.assertEqual(scripts["ai-sdlc"], "ai_sdlc.cli:main")

        # Check ruff configuration
        self.assertIn("tool", data)
        self.assertIn("ruff", data["tool"])
        ruff_conf = data["tool"]["ruff"]
        self.assertEqual(ruff_conf.get("target-version"), "py314")

    def test_pyproject_declares_mit_license_and_mypy_configuration(self):
        """pyproject.toml must declare MIT license, mypy>=1.14.0 dev dep, and py3.14 mypy config."""
        data = tomllib.loads(self.pyproject_path.read_text(encoding="utf-8"))
        self.assertEqual(data.get("project", {}).get("license"), "MIT")
        dev_deps = data.get("dependency-groups", {}).get("dev", [])
        self.assertTrue(
            any(isinstance(dep, str) and dep.startswith("mypy>=1.14.0") for dep in dev_deps),
            f"Expected mypy>=1.14.0 in dev dependencies, got: {dev_deps}",
        )
        mypy_conf = data.get("tool", {}).get("mypy", {})
        self.assertEqual(mypy_conf.get("python_version"), "3.14")
        excludes = mypy_conf.get("exclude", [])
        self.assertTrue(
            any("scripts/bootstrap/templates/" in str(pat) for pat in excludes),
            f"Expected scripts/bootstrap/templates/ in mypy exclude, got: {excludes}",
        )

    def test_hatchling_build_system_mypy_path_and_version_ssot(self):
        """pyproject.toml must configure hatchling wheel packaging, src/mypy_path, and match ai_sdlc.__version__."""
        data = tomllib.loads(self.pyproject_path.read_text(encoding="utf-8"))
        build_sys = data.get("build-system", {})
        self.assertEqual(build_sys.get("build-backend"), "hatchling.build")
        self.assertTrue(
            any(isinstance(req, str) and req.startswith("hatchling") for req in build_sys.get("requires", [])),
            f"Expected hatchling in build-system.requires, got: {build_sys.get('requires')}",
        )
        wheel_pkgs = (
            data.get("tool", {})
            .get("hatch", {})
            .get("build", {})
            .get("targets", {})
            .get("wheel", {})
            .get("packages")
        )
        self.assertEqual(wheel_pkgs, ["src/ai_sdlc"])
        mypy_conf = data.get("tool", {}).get("mypy", {})
        self.assertEqual(mypy_conf.get("mypy_path"), ["src", "."])

        src_dir = str(self.root_dir / "src")
        if src_dir not in sys.path:
            sys.path.insert(0, src_dir)
        import ai_sdlc

        self.assertEqual(ai_sdlc.__version__, data["project"]["version"])

    def test_wheel_build_and_isolated_cli_execution(self):
        """Building a wheel offline into a temp dir and installing --no-deps exposes working ai-sdlc CLI."""
        with tempfile.TemporaryDirectory(prefix="pkg_wheel_") as tmpdir:
            tmp_path = Path(tmpdir)
            dist_dir = tmp_path / "dist"
            venv_dir = tmp_path / "venv"

            build_res = subprocess.run(
                ["uv", "build", "--wheel", "--offline", "--out-dir", str(dist_dir)],
                cwd=str(self.root_dir),
                capture_output=True,
                text=True,
            )
            self.assertEqual(build_res.returncode, 0, build_res.stdout + build_res.stderr)
            wheels = list(dist_dir.glob("*.whl"))
            self.assertEqual(len(wheels), 1, f"Expected 1 wheel in {dist_dir}, found {wheels}")

            subprocess.run(
                ["uv", "venv", str(venv_dir), "--python", sys.executable, "--offline"],
                check=True,
                capture_output=True,
                text=True,
            )
            venv_python = venv_dir / "bin" / "python"
            subprocess.run(
                [
                    "uv",
                    "pip",
                    "install",
                    "--offline",
                    "--no-index",
                    "--no-deps",
                    "--python",
                    str(venv_python),
                    str(wheels[0]),
                ],
                check=True,
                capture_output=True,
                text=True,
            )
            cli_bin = venv_dir / "bin" / "ai-sdlc"
            ver_res = subprocess.run([str(cli_bin), "--version"], capture_output=True, text=True)
            self.assertEqual(ver_res.returncode, 0, ver_res.stderr)
            self.assertEqual(ver_res.stdout.strip(), "ai-sdlc 1.1.0")

            help_res = subprocess.run(
                [str(cli_bin), "review-pr", "--help"], capture_output=True, text=True
            )
            self.assertEqual(help_res.returncode, 0, help_res.stderr)
            self.assertIn("--fail-on-semantic-error", help_res.stdout)


if __name__ == "__main__":
    unittest.main()
