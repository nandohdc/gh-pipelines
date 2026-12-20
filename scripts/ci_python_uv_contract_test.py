#!/usr/bin/env python3
"""Exercise the locked workflow's run steps against disposable projects."""

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "python-uv"
WORKFLOW = ROOT / ".github" / "workflows" / "ci-python-uv.yml"
STEPS = {
    step["name"]: step["run"]
    for step in yaml.safe_load(WORKFLOW.read_text())["jobs"]["locked-ci"]["steps"]
    if "run" in step
}


class LockedPythonWorkflowTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.project = self.root / "project"
        shutil.copytree(
            FIXTURE, self.project,
            ignore=shutil.ignore_patterns(".venv", "__pycache__", ".pytest_cache", ".ruff_cache"),
        )
        self.lock = self.project / "uv.lock"
        self.manifest = self.project / "pyproject.toml"
        self.environment = {
            **os.environ,
            "UV_PYTHON": sys.executable,
            "UV_CACHE_DIR": str(self.root / "cache"),
            "UV_PROJECT_ENVIRONMENT": str(self.root / "first-env"),
        }
        self.run_command("git", "init", "-q").check_returncode()
        self.run_command("git", "add", "pyproject.toml", "uv.lock").check_returncode()

    def run_command(self, *args):
        return subprocess.run(
            args, cwd=self.project, env=self.environment, capture_output=True, text=True,
        )

    def assert_step(self, name, *, succeeds=True):
        result = self.run_command("bash", "-c", STEPS[name])
        self.assertEqual(result.returncode == 0, succeeds, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def sync(self):
        self.assert_step("Require tracked project and lock")
        self.assert_step("Install locked dependencies")

    def test_cold_and_warm_installs_use_the_same_lock(self):
        lock_bytes = self.lock.read_bytes()
        self.assertFalse((self.root / "cache").exists())
        self.sync()
        self.assert_step("Lint")
        self.assert_step("Test")
        self.assertTrue((self.root / "cache").exists())
        self.environment["UV_PROJECT_ENVIRONMENT"] = str(self.root / "second-env")
        self.sync()
        self.assert_step("Lint")
        self.assert_step("Test")
        self.assertEqual(self.lock.read_bytes(), lock_bytes)

        self.manifest.write_text(self.manifest.read_text().replace("pytest==9.0.3", "pytest==9.0.2"))
        self.assert_step("Install locked dependencies", succeeds=False)
        self.assertEqual(self.lock.read_bytes(), lock_bytes)

    def test_missing_lock_fails_preflight(self):
        self.lock.unlink()
        self.assert_step("Require tracked project and lock", succeeds=False)

    def test_missing_locked_tool_fails_lint(self):
        self.manifest.write_text(self.manifest.read_text().replace(', "ruff==0.15.17"', ""))
        self.run_command("uv", "lock").check_returncode()
        self.sync()
        self.assertIn("No module named ruff", self.assert_step("Lint", succeeds=False))

    def test_ruff_diagnostic_fails_lint(self):
        self.sync()
        test = self.project / "tests" / "test_add.py"
        test.write_text("import sys\n" + test.read_text())
        self.assertIn("F401", self.assert_step("Lint", succeeds=False))

    def test_pytest_failure_fails_test_step(self):
        self.sync()
        test = self.project / "tests" / "test_add.py"
        test.write_text(test.read_text().replace("== 5", "== 6"))
        self.assertIn("1 failed", self.assert_step("Test", succeeds=False))


if __name__ == "__main__":
    unittest.main()
