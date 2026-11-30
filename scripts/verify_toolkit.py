#!/usr/bin/env python3
"""Run a selected OFFLINE toolkit suite; install nothing and never run GAME."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "mct.verify-toolkit-report.v1"
TAIL_BYTES = 8192
STEP_TIMEOUT = 300


def build_plan(mode: str, root: Path | None = None, node: str | None = None) -> list[dict[str, Any]]:
    """Use installed-package paths, not the caller's cwd; return argument arrays."""
    if mode not in ("quick", "full"):
        raise ValueError("mode must be quick or full")
    root = (PACKAGE_ROOT if root is None else Path(root)).resolve()
    scripts, sim = root / "scripts", root / "tools" / "mc-command-sim"
    python = [sys.executable, "-X", "utf8"]
    plan = [
        {"id": "skill-selfcheck", "runtime": "python", "cwd": str(root),
         "argv": [*python, str(scripts / "skill_selfcheck.py"), str(root)]},
        {"id": "python-unittest", "runtime": "python", "cwd": str(root),
         "argv": [*python, "-m", "unittest", "discover", "-s", str(scripts), "-p", "test_*.py", "-v"]},
    ]
    folders = [sim / "tests"] if mode == "quick" else [sim / "vendor" / "tests", sim / "tests"]
    grouped_files = [(folder, sorted({str(path.resolve()) for path in folder.rglob("*.test.ts")}))
                     for folder in folders]
    files = sorted({path for _, paths in grouped_files for path in paths})
    plan.append({"id": "node-local-tests" if mode == "quick" else "node-all-tests", "runtime": "node",
                 "cwd": str(sim), "argv": [node or "node", "--test", *files], "test_files": files,
                 "required_test_dirs": [{"path": str(folder), "count": len(paths)} for folder, paths in grouped_files]})
    if mode == "full":
        for name in ("fmbe_geometry", "nxs_geometry", "ui_audio"):
            plan.append({"id": name.replace("_", "-") + "-self-test", "runtime": "python", "cwd": str(root),
                         "argv": [*python, str(scripts / (name + ".py")), "self-test"]})
    return plan


def _tail(stream: Any) -> tuple[str, bool]:
    stream.flush()
    size = stream.seek(0, os.SEEK_END)
    stream.seek(max(0, size - TAIL_BYTES))
    return stream.read(TAIL_BYTES).decode("utf-8", errors="replace"), size > TAIL_BYTES


def _unittest_counts(text: str) -> dict[str, Any]:
    """Read the terminal summary only; skipped tests are not executed tests."""
    runs = re.findall(r"^Ran (\d+) tests? in [^\r\n]*", text, re.MULTILINE)
    endings = re.findall(r"^(?:OK|FAILED)(?: \(([^)\r\n]*)\))?\s*$", text, re.MULTILINE)
    if not runs or not endings:
        return {"summary_parsed": False, "tests_run": None, "skipped_tests": None, "executed_tests": None}
    skipped_match = re.search(r"\bskipped=(\d+)\b", endings[-1])
    skipped = int(skipped_match[1]) if skipped_match else 0
    total = int(runs[-1])
    return {"summary_parsed": True, "tests_run": total, "skipped_tests": skipped,
            "executed_tests": max(0, total - skipped),
            "scope": "unittest summary only; tests_run includes skips; no per-test pass count inferred"}


def run_step(step: dict[str, Any], logs: Path | None = None) -> dict[str, Any]:
    """Capture output in files and retain bounded output tails in the report."""
    result = {key: value for key, value in step.items() if key != "test_files"}
    start = time.monotonic()
    empty_dirs = [entry["path"] for entry in step.get("required_test_dirs", []) if entry["count"] == 0]
    if empty_dirs:
        return {**result, "status": "fail", "duration_seconds": 0.0, "exitcode": None,
                "stdout_tail": "", "stderr_tail": "", "error": "Required Node test directory missing or empty: " + ", ".join(empty_dirs)}
    if "test_files" in step and not step["test_files"]:
        return {**result, "status": "fail", "duration_seconds": 0.0, "exitcode": None,
                "stdout_tail": "", "stderr_tail": "", "error": "No Node test files were found"}
    paths = [logs / (step["id"] + suffix) for suffix in (".stdout.log", ".stderr.log")] if logs else []
    stdout = paths[0].open("x+b") if paths else tempfile.TemporaryFile()
    try:
        stderr = paths[1].open("x+b") if paths else tempfile.TemporaryFile()
        try:
            try:
                process = subprocess.run(step["argv"], cwd=step["cwd"], shell=False,
                                         stdout=stdout, stderr=stderr, timeout=STEP_TIMEOUT,
                                         env={**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8",
                                              "PYTHONDONTWRITEBYTECODE": "1"})
                result.update(status="pass" if process.returncode == 0 else "fail", exitcode=process.returncode)
            except subprocess.TimeoutExpired:
                result.update(status="fail", exitcode=None, error=f"Step exceeded {STEP_TIMEOUT} seconds")
            except FileNotFoundError as exc:
                result.update(status="missing_runtime" if not Path(step["argv"][0]).exists() else "fail",
                              exitcode=None, error=str(exc))
            except OSError as exc:
                result.update(status="fail", exitcode=None, error=str(exc))
            result["stdout_tail"], result["stdout_truncated"] = _tail(stdout)
            result["stderr_tail"], result["stderr_truncated"] = _tail(stderr)
            if step["id"] == "python-unittest":
                result["unittest_counts"] = _unittest_counts(result["stdout_tail"] + "\n" + result["stderr_tail"])
        finally:
            stderr.close()
    finally:
        stdout.close()
    if paths:
        result["logs"] = {"stdout": str(paths[0]), "stderr": str(paths[1])}
    result["duration_seconds"] = round(time.monotonic() - start, 6)
    return result


def find_node(requested: str | None = None) -> dict[str, Any]:
    """Require Node 24+ for bundled TypeScript; never install a runtime."""
    requested = requested if requested is not None else os.environ.get("MCT_NODE", "node")
    info: dict[str, Any] = {"requested": requested, "minimum_version": "24.0.0"}
    executable = shutil.which(requested) if requested and "\0" not in requested else None
    if not executable or Path(executable).suffix.lower() in (".bat", ".cmd"):
        return {**info, "status": "missing_runtime", "error": "Node executable unavailable; use --node EXE (not a batch wrapper)"}
    info["path"] = executable
    start = time.monotonic()
    try:
        process = subprocess.run([executable, "--version"], capture_output=True, text=True,
                                 encoding="utf-8", errors="replace", timeout=5, shell=False)
        version = process.stdout.strip()
        match = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)(?:[-+].*)?", version)
        valid = process.returncode == 0 and bool(match) and int(match[1]) >= 24
        info.update(status="pass" if valid else "missing_runtime", version=version[-512:],
                    exitcode=process.returncode, stdout_tail=process.stdout[-512:], stderr_tail=process.stderr[-512:])
        if not valid:
            info["error"] = "Node.js 24+ is required for bundled TypeScript tests"
    except (OSError, subprocess.TimeoutExpired) as exc:
        info.update(status="missing_runtime", exitcode=None, error=str(exc)[-1024:])
    info["duration_seconds"] = round(time.monotonic() - start, 6)
    return info


def validate_output(path: Path) -> Path:
    """Allow new JSON reports or this runner's prior reports, never source files."""
    path = path.resolve()
    if path.suffix.lower() != ".json":
        raise ValueError("--out must be a .json report path, not a source path")
    if any(parent.exists() and not parent.is_dir() for parent in path.parents):
        raise ValueError("Report parent paths must be directories, not source files")
    if path.exists():
        if not path.is_file():
            raise ValueError("--out must name a report file")
        try:
            prior = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, UnicodeError, ValueError) as exc:
            raise ValueError("Refusing to overwrite an existing non-report file") from exc
        if not isinstance(prior, dict) or prior.get("schema") != SCHEMA:
            raise ValueError("Refusing to overwrite an existing source or unrelated JSON file")
    return path


def _log_directory(path: Path | None, output: Path) -> Path | None:
    if path is None:
        return None
    path, output = path.resolve(), output.resolve()
    if path == output or (path.exists() and not path.is_dir()):
        raise ValueError("--logs must be a directory distinct from the report and source files")
    if output in path.parents:
        raise ValueError("--logs cannot be nested below the report file")
    path.mkdir(parents=True, exist_ok=True)
    run = path / ("verify-" + dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:10])
    run.mkdir(exist_ok=False)
    return run


def run_suite(mode: str, node: str | None = None, logs: Path | None = None,
              root: Path | None = None) -> dict[str, Any]:
    root = (PACKAGE_ROOT if root is None else Path(root)).resolve()
    start = time.monotonic()
    node_info = find_node(node)
    steps = []
    for step in build_plan(mode, root, node_info.get("path")):
        if step["runtime"] == "node" and node_info["status"] != "pass":
            result = {key: value for key, value in step.items() if key != "test_files"}
            result.update(status="missing_runtime", duration_seconds=0.0, exitcode=None,
                          stdout_tail="", stderr_tail="", error=node_info["error"])
        else:
            result = run_step(step, logs)
        steps.append(result)
        print(f"{step['id']}: {result['status']}", file=sys.stderr, flush=True)
    passed = all(step["status"] == "pass" for step in steps)
    return {"schema": SCHEMA, "mode": mode, "status": "passed" if passed else "failed",
            "evidence_layer": "OFFLINE", "in_game": "not_run",
            "scope": "Selected offline checks only; neither game compatibility nor performance certification. Not a mandatory per-task gate.",
            "package_root": str(root), "created_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
            "duration_seconds": round(time.monotonic() - start, 6),
            "runtimes": {"python": {"path": sys.executable, "version": sys.version.split()[0]}, "node": node_info},
            "steps": steps, "logs_directory": str(logs) if logs else None}


def write_report(path: Path, report: dict[str, Any]) -> None:
    path = validate_output(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2) + "\n"
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                         prefix=".verify-report-", suffix=".tmp", delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(text)
        validate_output(path)
        os.replace(temporary, path)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("quick", "full"), default="quick")
    parser.add_argument("--out", type=Path, required=True, help="new JSON report, or a previous verification report")
    parser.add_argument("--logs", type=Path, help="parent directory for a unique run folder with complete outputs")
    parser.add_argument("--node", help="Node.js 24+ executable path/name; no shell command")
    args = parser.parse_args(argv)
    try:
        output = validate_output(args.out)
        logs = _log_directory(args.logs, output)
        report = run_suite(args.mode, args.node, logs)
        write_report(output, report)
        print(json.dumps({"status": report["status"], "mode": args.mode, "report": str(output),
                          "evidence_layer": "OFFLINE", "in_game": "not_run"}, ensure_ascii=False))
        return 0 if report["status"] == "passed" else 1
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
