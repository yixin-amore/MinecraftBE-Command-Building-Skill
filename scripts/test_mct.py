"""Contract tests for the portable MCT launcher (standard library only)."""
from __future__ import annotations

import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import mct


def tool(identifier="probe", path="scripts/probe.py", **changes):
    entry = {"id": identifier, "title": identifier, "runtime": "python", "path": path,
             "summary": "Test capability", "scope": "Test contract only", "usage": "",
             "args": [], "files": [], "dependencies": [], "keywords": [], "evidence": ["STATIC"]}
    entry.update(changes)
    return entry


class LauncherTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="mct launcher ")
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name)
        self.root = self.base / "portable package"
        (self.root / "scripts").mkdir(parents=True)
        (self.root / "assets").mkdir()
        self.foreign = self.base / "foreign working directory"
        self.foreign.mkdir()
        self.launcher = self.root / "scripts/mct.py"
        shutil.copyfile(Path(mct.__file__), self.launcher)
        self.probe = self.root / "scripts/probe.py"
        self.probe.write_text(
            "import json, os, sys\nfrom pathlib import Path\n"
            "Path(sys.argv[1]).write_text(json.dumps({'argv':sys.argv[2:],"
            "'cwd':os.getcwd(),'python':sys.executable}), encoding='utf-8')\n"
            "raise SystemExit(23)\n", encoding="utf-8")
        self.write_catalog([tool()])

    def write_catalog(self, tools):
        catalog = {"schema": mct.SCHEMA, "tools": tools}
        (self.root / "assets/tool-catalog.json").write_text(json.dumps(catalog), encoding="utf-8")
        return catalog

    def cli(self, *arguments, **options):
        return subprocess.run([sys.executable, str(self.launcher), *arguments],
                              cwd=self.foreign, capture_output=True, text=True,
                              encoding="utf-8", timeout=20, shell=False, **options)

    def directory_link(self, target, source):
        try:
            target.symlink_to(source, target_is_directory=True)
        except (OSError, NotImplementedError):
            if sys.platform != "win32":
                raise
            import _winapi
            _winapi.CreateJunction(str(source), str(target))

    def test_catalog_and_tool_paths_derive_from_script_in_foreign_cwd(self):
        result = self.cli("list", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["items"][0]["id"], "probe")
        result = self.cli("run", "probe", "--", "relative output.json", "hello")
        self.assertEqual(result.returncode, 23, result.stderr)
        report = json.loads((self.foreign / "relative output.json").read_text(encoding="utf-8"))
        self.assertEqual(Path(report["cwd"]).resolve(), self.foreign.resolve())
        self.assertEqual(Path(report["python"]).resolve(), Path(sys.executable).resolve())

    def test_arguments_remain_literal_and_child_exit_code_is_preserved(self):
        arguments = ["has spaces", "", '"quoted words"', "semi;colon & pipe|", "$(literal)", "--child-flag", "中文 参数"]
        result = self.cli("run", "probe", "--", "arg report.json", *arguments)
        self.assertEqual(result.returncode, 23, result.stderr)
        report = json.loads((self.foreign / "arg report.json").read_text(encoding="utf-8"))
        self.assertEqual(report["argv"], arguments)

    def test_catalog_rejects_script_and_auxiliary_path_escapes(self):
        escapes = ["../outside.py", "scripts/../../outside.py", "/tmp/outside.py",
                   "C:/outside.py", "C:outside.py", "..\\outside.py", "\\\\server\\outside.py",
                   "scripts/probe.py:stream", "scripts/evil\0.py"]
        for field in ("path", "files"):
            for escaping in escapes:
                with self.subTest(field=field, path=escaping):
                    changed = {field: escaping if field == "path" else [escaping]}
                    self.write_catalog([tool(**changed)])
                    with self.assertRaises(mct.CatalogError):
                        mct.load_catalog(self.root)

    def test_catalog_rejects_symlink_escape(self):
        outside = self.base / "outside"
        outside.mkdir()
        (outside / "probe.py").write_text("raise SystemExit(99)\n", encoding="utf-8")
        self.directory_link(self.root / "scripts/linked", outside)
        self.write_catalog([tool(path="scripts/linked/probe.py")])
        with self.assertRaises(mct.CatalogError):
            mct.load_catalog(self.root)

    def test_catalog_file_itself_cannot_be_external_symlink(self):
        catalog_file = self.root / "assets/tool-catalog.json"
        outside = self.base / "external-catalog.json"
        outside.mkdir()
        (outside / "tool-catalog.json").write_bytes(catalog_file.read_bytes())
        catalog_file.unlink()
        catalog_file.parent.rmdir()
        self.directory_link(catalog_file.parent, outside)
        with self.assertRaises(mct.CatalogError):
            mct.load_catalog(self.root)

    def test_bad_catalog_is_reported_without_traceback(self):
        self.write_catalog([tool(path="../outside.py")])
        result = self.cli("list")
        self.assertEqual(result.returncode, 2)
        self.assertIn("inside the package", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_unknown_id_is_clear_and_does_not_launch(self):
        result = self.cli("run", "unknown-tool", "--", "ignored.json")
        self.assertEqual(result.returncode, 2)
        self.assertIn("Unknown tool ID", result.stderr)
        self.assertIn("list", result.stderr)
        self.assertFalse((self.foreign / "ignored.json").exists())

    def test_list_search_is_case_insensitive_and_paginated(self):
        self.write_catalog([tool("one", keywords=["Molang", "公式"]),
                            tool("two", keywords=["Molang", "公式"]),
                            tool("three", keywords=["unrelated"])])
        result = self.cli("list", "公式", "-q", "MOLANG", "--offset", "1", "--limit", "1", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["total"], 2)
        self.assertEqual([entry["id"] for entry in report["items"]], ["two"])
        self.assertEqual(self.cli("list", "--offset", "-1").returncode, 2)
        self.assertEqual(self.cli("list", "--limit", "0").returncode, 2)

    def test_doctor_scopes_optional_dependencies_and_does_not_modify_package(self):
        (self.root / "scripts/node-probe.ts").write_text("", encoding="utf-8")
        self.write_catalog([tool(dependencies=["mct_dependency_not_installed"]),
                            tool("node-probe", path="scripts/node-probe.ts", runtime="node")])
        before = {str(path.relative_to(self.root)): path.read_bytes() for path in self.root.rglob("*") if path.is_file()}
        result = self.cli("--node", "mct_node_not_installed", "doctor", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertFalse(report["runtimes"]["node"]["available"])
        self.assertEqual(report["tools"][0]["status"], "missing_optional_dependency")
        self.assertEqual(report["tools"][1]["status"], "missing_runtime")
        self.assertIn("other tools remain usable", " ".join(report["notes"]))
        after = {str(path.relative_to(self.root)): path.read_bytes() for path in self.root.rglob("*") if path.is_file()}
        self.assertEqual(before, after)

    def test_doctor_differentiates_required_and_optional_missing_files(self):
        self.write_catalog([tool(files=["assets/missing.json"])])
        result = self.cli("--node", "mct_node_not_installed", "doctor", "--json")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.write_catalog([tool(path="scripts/missing.py", optional=True)])
        result = self.cli("--node", "mct_node_not_installed", "doctor", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["tools"][0]["missing_files"], ["scripts/missing.py"])

    def test_doctor_reports_node_requirement_of_a_python_suite(self):
        self.write_catalog([tool("verify-toolkit", requires_runtimes=["node"]), tool("python-only")])
        result = self.cli("--node", "mct_node_not_installed", "doctor", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["tools"][0]["status"], "missing_runtime")
        self.assertEqual(report["tools"][0]["missing_runtimes"], ["node"])
        self.assertEqual(report["tools"][1]["status"], "ready")

    def test_node_version_and_explicit_executable_are_checked_without_shell(self):
        with patch.object(mct.shutil, "which", return_value="/node with spaces/node"), \
                patch.object(mct.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "v24.11.0\n", "")) as launch:
            info = mct.find_node("/node with spaces/node")
            self.assertTrue(info["available"])
            self.assertEqual(launch.call_args.args[0], ["/node with spaces/node", "--version"])
            self.assertFalse(launch.call_args.kwargs["shell"])
        with patch.object(mct.shutil, "which", return_value="node"), \
                patch.object(mct.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "v22.0.0\n", "")):
            self.assertFalse(mct.find_node()["available"])

    def test_node_prefix_arguments_and_exit_code_are_forwarded(self):
        node_script = self.root / "scripts/node-probe.ts"
        node_script.write_text("", encoding="utf-8")
        catalog = self.write_catalog([tool("node-probe", path="scripts/node-probe.ts", runtime="node", args=["syntax"])])
        with patch.object(mct, "find_node", return_value={"available": True, "path": "node with spaces"}), \
                patch.object(mct.subprocess, "run", return_value=subprocess.CompletedProcess([], 7)) as launch:
            self.assertEqual(mct.run_tool(catalog, "node-probe", ["say has spaces"], root=self.root), 7)
            self.assertEqual(launch.call_args.args[0], ["node with spaces", str(node_script.resolve()), "syntax", "say has spaces"])
            self.assertFalse(launch.call_args.kwargs["shell"])

    def test_missing_node_returns_clear_error_without_affecting_python(self):
        (self.root / "scripts/node-probe.ts").write_text("", encoding="utf-8")
        catalog = self.write_catalog([tool("node-probe", path="scripts/node-probe.ts", runtime="node")])
        with patch.object(mct, "find_node", return_value={"available": False, "error": "Node missing"}), \
                contextlib.redirect_stderr(io.StringIO()) as error:
            self.assertEqual(mct.run_tool(catalog, "node-probe", [], root=self.root), 127)
        self.assertIn("Python tools remain usable", error.getvalue())

    def test_verify_toolkit_quick_and_full_options_reach_the_python_child(self):
        for mode in ("quick", "full"):
            with self.subTest(mode=mode), \
                    patch.object(mct.subprocess, "run", return_value=subprocess.CompletedProcess([], 9)) as launch:
                arguments = ["--mode", mode, "--out", "reports with spaces/result.json",
                             "--logs", "logs with spaces", "--node", "node with spaces"]
                self.assertEqual(mct.main(["run", "verify-toolkit", "--", *arguments]), 9)
                self.assertEqual(launch.call_args.args[0], [sys.executable,
                                 str((mct.PACKAGE_ROOT / "scripts/verify_toolkit.py").resolve()),
                                 *arguments])
                self.assertFalse(launch.call_args.kwargs["shell"])

    def test_real_verify_toolkit_help_works_from_foreign_cwd(self):
        result = subprocess.run([sys.executable, "-X", "utf8", str(Path(mct.__file__).resolve()),
                                 "run", "verify-toolkit", "--", "--help"],
                                cwd=self.foreign, capture_output=True, text=True,
                                encoding="utf-8", timeout=20, shell=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--mode {quick,full}", result.stdout)
        self.assertIn("--out", result.stdout)
        self.assertIn("--logs", result.stdout)
        self.assertIn("--node", result.stdout)

    def test_shipped_catalog_declares_actual_node_commands_and_scopes(self):
        catalog = mct.load_catalog()
        entries = {entry["id"]: entry for entry in catalog["tools"]}
        for entry in catalog["tools"]:
            if not entry.get("optional", False):
                for relative in [entry["path"], *entry.get("files", [])]:
                    self.assertTrue(mct.package_path(mct.PACKAGE_ROOT, relative).is_file(), relative)
        for command in ("syntax", "simulate", "nxs", "molang", "fmbe-command"):
            self.assertEqual(entries[command]["args"], [command])
            self.assertEqual(entries[command]["runtime"], "node")
        self.assertEqual(entries["bdx-io"]["dependencies"], ["brotli"])
        self.assertEqual(entries["build-molang-catalog"]["dependencies"], ["openpyxl"])
        self.assertEqual(entries["molang-query"]["dependencies"], [])
        self.assertEqual(entries["verify-toolkit"]["path"], "scripts/verify_toolkit.py")
        self.assertEqual(entries["verify-toolkit"]["evidence"], ["OFFLINE"])
        self.assertEqual(entries["verify-toolkit"]["requires_runtimes"], ["node"])


if __name__ == "__main__":
    unittest.main()
