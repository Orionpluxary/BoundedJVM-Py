"""Offline verification tests for BoundedJVM-Py scripts and Java host policy."""

from __future__ import annotations

import ast
import re
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class TestBoundedJVMOffline(unittest.TestCase):
    def test_all_python_scripts_parse_cleanly(self) -> None:
        py_files = list((PROJECT_ROOT / "src").glob("*.py"))
        py_files += list((PROJECT_ROOT / "examples").glob("*.py"))
        py_files += [p for p in (PROJECT_ROOT / "tests").glob("*.py") if p.name != Path(__file__).name]
        self.assertGreaterEqual(len(py_files), 8)
        for path in py_files:
            source = path.read_text(encoding="utf-8")
            ast.parse(source, filename=str(path))

    def test_host_policy_guard_contains_hardened_patterns(self) -> None:
        guard_src = (
            PROJECT_ROOT / "src" / "com" / "boundedjvm" / "HostPolicyGuard.java"
        ).read_text(encoding="utf-8")
        for expected_fragment in (
            "__import__",
            "importlib",
            "(eval|exec|compile)",
            r"java\\.lang\\.System",
            r"java\\.net\\.",
        ):
            self.assertIn(expected_fragment, guard_src)

    def test_run_tests_script_asserts_exit_codes(self) -> None:
        runner_src = (PROJECT_ROOT / "tests" / "run_tests.sh").read_text(encoding="utf-8")
        self.assertRegex(runner_src, re.compile(r'assert_rc\s+"TEST 3".*124'))
        self.assertRegex(runner_src, re.compile(r'assert_rc\s+"TEST 4".*2'))
        self.assertIn("FAILED", runner_src)


if __name__ == "__main__":
    unittest.main()
