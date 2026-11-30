#!/usr/bin/env python3
"""Mocked runner tests: discovery must never recursively launch verification."""
from __future__ import annotations

import contextlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

try:
    from . import verify_toolkit as verify
except ImportError:
    import verify_toolkit as verify


class VerificationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve() / "mctskill"
        scripts = self.root / "scripts"
        scripts.mkdir(parents=True)
        self.sim = self.root / "tools" / "mc-command-sim"
        for relative in ("tests/local.test.ts", "vendor/tests/upstream.test.ts", "vendor/tests/nested/extra.test.ts"):
            path = self.sim / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("// mock fixture\n")
        self.output = Path(self.temp.name).resolve() / "report.json"
        self.step = {"id": "fixture", "runtime": "python", "cwd": str(self.root), "argv": ["fake-python", "fixture.py"]}

    def test_quick_plan_uses_installed_paths_and_local_node_tests(self):
        with mock.patch.object(verify.subprocess, "run") as process:
            plan = verify.build_plan("quick", self.root, "fake-node")
        process.assert_not_called()
        self.assertEqual([step["id"] for step in plan], ["skill-selfcheck", "python-unittest", "node-local-tests"])
        self.assertEqual(plan[0]["argv"][-2:], [str(self.root / "scripts" / "skill_selfcheck.py"), str(self.root)])
        self.assertIn(str(self.root / "scripts"), plan[1]["argv"])
        self.assertIn("discover", plan[1]["argv"])
        self.assertEqual(plan[2]["argv"], ["fake-node", "--test", str(self.sim / "tests" / "local.test.ts")])
        self.assertFalse(any("verify_toolkit.py" in argument for step in plan for argument in step["argv"]))

    def test_full_plan_includes_all_node_tests_and_only_documented_selftests(self):
        plan = verify.build_plan("full", self.root, "fake-node")
        self.assertEqual(len(plan), 6)
        self.assertEqual(len(plan[2]["test_files"]), 3)
        self.assertEqual([entry["count"] for entry in plan[2]["required_test_dirs"]], [2, 1])
        self.assertIn(str(self.sim / "vendor" / "tests" / "nested" / "extra.test.ts"), plan[2]["argv"])
        self.assertEqual([step["argv"][-2:] for step in plan[3:]],
                         [[str(self.root / "scripts" / (name + ".py")), "self-test"]
                          for name in ("fmbe_geometry", "nxs_geometry", "ui_audio")])
        with self.assertRaises(ValueError):
            verify.build_plan("unknown", self.root)

    def test_full_cannot_pass_with_missing_vendor_tests_but_present_local_tests(self):
        original_glob = Path.rglob

        def omit_vendor(folder, pattern):
            return iter(()) if folder == self.sim / "vendor" / "tests" else original_glob(folder, pattern)

        with mock.patch.object(Path, "rglob", omit_vendor):
            plan = verify.build_plan("full", self.root, "fake-node")
        self.assertEqual([entry["count"] for entry in plan[2]["required_test_dirs"]], [0, 1])
        self.assertEqual(len(plan[2]["test_files"]), 1)
        with mock.patch.object(verify.subprocess, "run") as process:
            result = verify.run_step(plan[2])
        process.assert_not_called()
        self.assertEqual(result["status"], "fail")
        self.assertIn(str(self.sim / "vendor" / "tests"), result["error"])

    def test_unittest_skips_are_explicit_and_not_counted_as_executed_tests(self):
        for ending, skipped in (("OK (skipped=2)", 2), ("OK", 0), ("FAILED (failures=1, skipped=3)", 3)):
            def output(argv, **kwargs):
                kwargs["stderr"].write(("Ran 7 tests in 0.10s\n\n" + ending + "\n").encode())
                return subprocess.CompletedProcess(argv, 0 if ending.startswith("OK") else 1)

            with self.subTest(ending=ending), mock.patch.object(verify.subprocess, "run", side_effect=output):
                result = verify.run_step({**self.step, "id": "python-unittest"})
            counts = result["unittest_counts"]
            self.assertTrue(counts["summary_parsed"])
            self.assertEqual(counts["tests_run"], 7)
            self.assertEqual(counts["skipped_tests"], skipped)
            self.assertEqual(counts["executed_tests"], 7 - skipped)
            self.assertNotIn("passed", counts)
        self.assertFalse(verify._unittest_counts("unrecognized output")["summary_parsed"])

    @staticmethod
    def process_output(argv, **kwargs):
        kwargs["stdout"].write(b"a" * (verify.TAIL_BYTES + 100))
        kwargs["stderr"].write("完整日志\n".encode("utf-8"))
        return subprocess.CompletedProcess(argv, 0)

    def test_step_uses_argument_array_no_shell_bounded_tail_and_complete_logs(self):
        logs = Path(self.temp.name) / "run-logs"
        logs.mkdir()
        with mock.patch.object(verify.subprocess, "run", side_effect=self.process_output) as process:
            result = verify.run_step(self.step, logs)
        self.assertEqual(result["status"], "pass")
        self.assertEqual(result["exitcode"], 0)
        self.assertEqual(len(result["stdout_tail"]), verify.TAIL_BYTES)
        self.assertTrue(result["stdout_truncated"])
        self.assertEqual(Path(result["logs"]["stdout"]).stat().st_size, verify.TAIL_BYTES + 100)
        self.assertEqual(result["stderr_tail"], "完整日志\n")
        self.assertFalse(process.call_args.kwargs["shell"])
        self.assertEqual(process.call_args.kwargs["env"]["PYTHONDONTWRITEBYTECODE"], "1")
        self.assertEqual(process.call_args.args[0], self.step["argv"])
        self.assertEqual(process.call_args.kwargs["cwd"], str(self.root))
        self.assertGreaterEqual(result["duration_seconds"], 0)

    def test_step_failure_timeout_and_no_tests_do_not_pass(self):
        with mock.patch.object(verify.subprocess, "run", return_value=subprocess.CompletedProcess([], 7)):
            result = verify.run_step(self.step)
        self.assertEqual((result["status"], result["exitcode"]), ("fail", 7))
        with mock.patch.object(verify.subprocess, "run", side_effect=subprocess.TimeoutExpired(["fake"], 1)):
            result = verify.run_step(self.step)
        self.assertEqual(result["status"], "fail")
        self.assertIsNone(result["exitcode"])
        with mock.patch.object(verify.subprocess, "run") as process:
            result = verify.run_step({**self.step, "test_files": []})
        process.assert_not_called()
        self.assertEqual(result["status"], "fail")

    def test_node_missing_old_or_batch_is_missing_runtime(self):
        with mock.patch.object(verify.shutil, "which", return_value=None), mock.patch.object(verify.subprocess, "run") as process:
            result = verify.find_node("missing")
        process.assert_not_called()
        self.assertEqual(result["status"], "missing_runtime")
        with mock.patch.object(verify.shutil, "which", return_value="node.cmd"), mock.patch.object(verify.subprocess, "run") as process:
            result = verify.find_node("node.cmd")
        process.assert_not_called()
        self.assertEqual(result["status"], "missing_runtime")
        for version, expected in (("v22.0.0", "missing_runtime"), ("v24.1.0", "pass"), ("garbage", "missing_runtime")):
            with self.subTest(version=version), mock.patch.object(verify.shutil, "which", return_value="node.exe"), \
                    mock.patch.object(verify.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, version, "")) as process:
                result = verify.find_node("node.exe")
            self.assertEqual(result["status"], expected)
            self.assertFalse(process.call_args.kwargs["shell"])
            self.assertEqual(process.call_args.args[0], ["node.exe", "--version"])

    def test_full_missing_node_is_failed_and_other_checks_continue(self):
        with mock.patch.object(verify, "find_node", return_value={"status": "missing_runtime", "error": "missing"}), \
                mock.patch.object(verify, "run_step", return_value={"status": "pass", "exitcode": 0}) as step, \
                contextlib.redirect_stderr(io.StringIO()):
            report = verify.run_suite("full", root=self.root)
        self.assertEqual(report["status"], "failed")
        self.assertEqual(step.call_count, 5)
        self.assertEqual(report["steps"][2]["status"], "missing_runtime")
        self.assertEqual(report["evidence_layer"], "OFFLINE")
        self.assertEqual(report["in_game"], "not_run")

    def test_one_failure_does_not_stop_other_steps(self):
        with mock.patch.object(verify, "find_node", return_value={"status": "pass", "path": "fake-node"}), \
                mock.patch.object(verify, "run_step", side_effect=[{"status": "fail"}, {"status": "pass"}, {"status": "pass"}]) as step, \
                contextlib.redirect_stderr(io.StringIO()):
            report = verify.run_suite("quick", root=self.root)
        self.assertEqual(report["status"], "failed")
        self.assertEqual(step.call_count, 3)

    def test_safe_outputs_never_overwrite_sources_or_unrelated_json(self):
        for name, text in (("source.py", "# source"), ("manifest.json", '{"name":"fixture"}')):
            path = self.root / name
            path.write_text(text)
            with self.subTest(name=name), self.assertRaises(ValueError):
                verify.validate_output(path)
            self.assertEqual(path.read_text(), text)
        self.assertEqual(verify.validate_output(self.output), self.output)
        verify.write_report(self.output, {"schema": verify.SCHEMA, "status": "failed"})
        verify.write_report(self.output, {"schema": verify.SCHEMA, "status": "passed"})
        self.assertEqual(json.loads(self.output.read_text())["status"], "passed")
        self.assertEqual(list(self.output.parent.glob(".verify-report-*.tmp")), [])

    def test_unique_log_folders_and_log_source_collision(self):
        parent = Path(self.temp.name) / "logs"
        first = verify._log_directory(parent, self.output)
        second = verify._log_directory(parent, self.output)
        self.assertNotEqual(first, second)
        self.assertTrue(first.is_dir())
        source = self.root / "source.py"
        source.write_text("keep")
        for path in (source, self.output, self.output / "nested"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                verify._log_directory(path, self.output)
        self.assertEqual(source.read_text(), "keep")

    def test_cli_report_exitcodes_with_mocked_suite_only(self):
        for status, expected in (("passed", 0), ("failed", 1)):
            report = {"schema": verify.SCHEMA, "status": status}
            with mock.patch.object(verify, "run_suite", return_value=report) as suite, \
                    contextlib.redirect_stdout(io.StringIO()) as out:
                code = verify.main(["--mode", "full", "--out", str(self.output), "--node", "chosen-node"])
            self.assertEqual(code, expected)
            self.assertEqual(json.loads(out.getvalue())["status"], status)
            suite.assert_called_once_with("full", "chosen-node", None)
        source = self.root / "source.py"
        source.write_text("keep")
        with mock.patch.object(verify, "run_suite") as suite, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(verify.main(["--out", str(source)]), 1)
        suite.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
