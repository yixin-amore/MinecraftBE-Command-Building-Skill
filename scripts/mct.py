#!/usr/bin/env python3
"""Discover and run bundled MCT tools without changing the caller's directory.

Only Python's standard library is used. Node may be selected with --node or
MCT_NODE (one executable path/name, not a shell command). Nothing is installed
or downloaded by this launcher or its read-only doctor command.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import shutil
import subprocess
import sys
from typing import Any

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
CATALOG_RELATIVE = "assets/tool-catalog.json"
SCHEMA = "mctskill.tool-catalog.v1"
BOUNDARY = "Offline evidence only; no entry certifies target-game behavior."


class CatalogError(ValueError):
    """The catalog contains an invalid or external path/entry."""


def package_path(root: Path, relative: str) -> Path:
    """Resolve a catalog-owned path, rejecting drive, UNC and symlink escapes."""
    if (not isinstance(relative, str) or not relative or "\0" in relative
            or "\\" in relative or ":" in relative
            or PurePosixPath(relative).is_absolute()
            or PureWindowsPath(relative).drive
            or ".." in PurePosixPath(relative).parts):
        raise CatalogError(f"Catalog path must stay inside the package: {relative!r}")
    base = root.resolve()
    target = (base / relative).resolve()
    if not target.is_relative_to(base):
        raise CatalogError(f"Catalog path escapes the package: {relative!r}")
    return target


def load_catalog(root: Path | None = None) -> dict[str, Any]:
    root = PACKAGE_ROOT if root is None else Path(root)
    path = package_path(root, CATALOG_RELATIVE)
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise CatalogError(f"Cannot read tool catalog {path}: {exc}") from exc
    if not isinstance(data, dict) or data.get("schema") != SCHEMA:
        raise CatalogError(f"Expected catalog schema {SCHEMA}")
    tools = data.get("tools")
    if not isinstance(tools, list) or not tools:
        raise CatalogError("Catalog tools must be a nonempty array")
    ids: set[str] = set()
    for tool in tools:
        if not isinstance(tool, dict):
            raise CatalogError("Each catalog tool must be an object")
        identifier = tool.get("id")
        if (not isinstance(identifier, str)
                or not re.fullmatch(r"[a-z][a-z0-9-]*", identifier)
                or identifier in ids):
            raise CatalogError(f"Invalid or duplicate tool ID: {identifier!r}")
        ids.add(identifier)
        if tool.get("runtime") not in ("python", "node"):
            raise CatalogError(f"{identifier}: runtime must be python or node")
        extra_runtimes = tool.get("requires_runtimes", [])
        if (not isinstance(extra_runtimes, list)
                or any(runtime not in ("python", "node") for runtime in extra_runtimes)):
            raise CatalogError(f"{identifier}: requires_runtimes must list python/node runtimes")
        for key in ("title", "summary", "scope"):
            if not isinstance(tool.get(key), str) or not tool[key].strip():
                raise CatalogError(f"{identifier}: {key} must be nonempty text")
        if not isinstance(tool.get("usage"), str):
            raise CatalogError(f"{identifier}: usage must be text (empty for no arguments)")
        for key in ("args", "files", "optional_files", "dependencies", "keywords", "evidence"):
            values = tool.get(key, [])
            if not isinstance(values, list) or any(not isinstance(v, str) or "\0" in v for v in values):
                raise CatalogError(f"{identifier}: {key} must be strings without NUL")
        if not tool.get("evidence"):
            raise CatalogError(f"{identifier}: evidence levels are required")
        if not isinstance(tool.get("optional", False), bool):
            raise CatalogError(f"{identifier}: optional must be boolean")
        package_path(root, tool.get("path"))
        for relative in tool.get("files", []):
            package_path(root, relative)
        for relative in tool.get("optional_files", []):
            package_path(root, relative)
        for module in tool.get("dependencies", []):
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", module):
                raise CatalogError(f"{identifier}: dependency must be a top-level Python module")
    return data


def find_node(configured: str | None = None) -> dict[str, Any]:
    requested = configured if configured is not None else os.environ.get("MCT_NODE", "node")
    if not requested or "\0" in requested:
        return {"available": False, "requested": requested, "error": "Node executable is empty or invalid"}
    executable = shutil.which(requested)
    if not executable:
        return {"available": False, "requested": requested, "error": "Node executable not found; use --node EXE or MCT_NODE"}
    # Windows batch wrappers invoke a command processor even with shell=False.
    if Path(executable).suffix.lower() in (".bat", ".cmd"):
        return {"available": False, "requested": requested, "error": "Use Node directly, not a .bat/.cmd wrapper"}
    try:
        result = subprocess.run([executable, "--version"], capture_output=True,
                                text=True, encoding="utf-8", errors="replace",
                                timeout=5, shell=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"available": False, "requested": requested, "path": executable, "error": str(exc)}
    version = result.stdout.strip()
    match = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)(?:[-+].*)?", version)
    available = result.returncode == 0 and bool(match) and int(match[1]) >= 24
    info: dict[str, Any] = {"available": available, "requested": requested,
                            "path": executable, "version": version, "minimum": "24.0.0"}
    if not available:
        info["error"] = "Node.js 24+ is required for the bundled TypeScript tools"
    return info


def module_available(name: str) -> bool:
    # Inspect metadata only: do not import optional dependencies.
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError, OSError):
        return False


def doctor(catalog: dict[str, Any], root: Path | None = None,
           node: str | None = None) -> dict[str, Any]:
    root = PACKAGE_ROOT if root is None else Path(root)
    node_info = find_node(node)
    python_ok = sys.version_info >= (3, 10)
    dependencies = sorted({module for tool in catalog["tools"] for module in tool.get("dependencies", [])})
    dependency_info = {module: module_available(module) for module in dependencies}
    tools = []
    damaged_required_files = False
    for tool in catalog["tools"]:
        files = [tool["path"], *tool.get("files", [])]
        optional_files = list(dict.fromkeys(tool.get("optional_files", [])))
        missing = [path for path in dict.fromkeys(files) if not package_path(root, path).is_file()]
        missing_optional = [path for path in optional_files if not package_path(root, path).is_file()]
        missing_dependencies = [module for module in tool.get("dependencies", []) if not dependency_info[module]]
        runtime_availability = {"python": python_ok, "node": node_info["available"]}
        required_runtimes = {tool["runtime"], *tool.get("requires_runtimes", [])}
        missing_runtimes = sorted(runtime for runtime in required_runtimes if not runtime_availability[runtime])
        runtime_ok = not missing_runtimes
        if missing and not tool.get("optional", False):
            damaged_required_files = True
        status = ("missing_files" if missing else "missing_runtime" if not runtime_ok
                  else "missing_optional_dependency" if missing_dependencies
                  else "missing_optional_data" if missing_optional else "ready")
        tools.append({"id": tool["id"], "status": status, "optional_tool": tool.get("optional", False),
                      "missing_files": missing, "missing_optional_files": missing_optional,
                      "missing_dependencies": missing_dependencies,
                      "missing_runtimes": missing_runtimes, "runtime_available": runtime_ok,
                      "evidence": tool["evidence"]})
    return {
        "schema": "mctskill.doctor.v1", "ok": python_ok and not damaged_required_files,
        "package_root": str(root.resolve()),
        "runtimes": {"python": {"available": python_ok, "path": sys.executable,
                                  "version": sys.version.split()[0], "minimum": "3.10"}, "node": node_info},
        "optional_dependencies": [{"module": module, "available": dependency_info[module],
                                   "required_by": [tool["id"] for tool in catalog["tools"] if module in tool.get("dependencies", [])]}
                                  for module in dependencies],
        "tools": tools,
        "notes": ["Read-only inspection; nothing is installed, downloaded or changed.",
                  "Missing Node or optional Python dependencies affect only their listed tools; other tools remain usable.",
                  "Optional local data (catalog optional_files) is not redistributed; its absence degrades only the listed tool and is not package damage.",
                  "ok describes Python and required package files; inspect each tool's status for readiness.",
                  BOUNDARY],
    }


def matching_tools(catalog: dict[str, Any], query: str) -> list[dict[str, Any]]:
    terms = query.casefold().split()
    return [tool for tool in catalog["tools"]
            if all(term in json.dumps(tool, ensure_ascii=False).casefold() for term in terms)]


def run_tool(catalog: dict[str, Any], identifier: str, arguments: list[str],
             root: Path | None = None, node: str | None = None) -> int:
    root = PACKAGE_ROOT if root is None else Path(root)
    tool = next((item for item in catalog["tools"] if item["id"] == identifier), None)
    if tool is None:
        print(f"Unknown tool ID {identifier!r}. Use 'mct.py list -q KEYWORD' to find a tool.", file=sys.stderr)
        return 2
    target = package_path(root, tool["path"])
    if not target.is_file():
        print(f"Tool {identifier!r} is unavailable: missing package file {tool['path']}", file=sys.stderr)
        return 2
    if tool["runtime"] == "python":
        runtime = sys.executable
    else:
        info = find_node(node)
        if not info["available"]:
            print(f"Tool {identifier!r}: {info['error']}. Python tools remain usable.", file=sys.stderr)
            return 127
        runtime = info["path"]
    command = [runtime, str(target), *tool.get("args", []), *arguments]
    try:
        # Preserve cwd: the user's relative input/output paths remain meaningful.
        return subprocess.run(command, shell=False).returncode
    except FileNotFoundError as exc:
        print(f"Cannot launch {identifier!r}: {exc}", file=sys.stderr)
        return 127
    except OSError as exc:
        print(f"Cannot launch {identifier!r}: {exc}", file=sys.stderr)
        return 2


def nonnegative(value: str) -> int:
    number = int(value)
    if number < 0:
        raise argparse.ArgumentTypeError("must be nonnegative")
    return number


def positive(value: str) -> int:
    number = nonnegative(value)
    if number == 0:
        raise argparse.ArgumentTypeError("must be positive")
    return number


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__, epilog=BOUNDARY)
    result.add_argument("--node", metavar="EXE", help="Node executable; defaults to MCT_NODE or PATH node")
    commands = result.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("list", help="list/search tools with pagination")
    listing.add_argument("keywords", nargs="*", help="all keywords must match")
    listing.add_argument("--query", "-q", default="", help="additional search keywords")
    listing.add_argument("--offset", type=nonnegative, default=0)
    listing.add_argument("--limit", type=positive, default=10)
    listing.add_argument("--json", action="store_true")
    diagnosis = commands.add_parser("doctor", help="read-only runtime, dependency and package-file checks")
    diagnosis.add_argument("--json", action="store_true")
    run = commands.add_parser("run", help="run TOOL_ID -- ARGS; forward arguments and child exit code")
    run.add_argument("tool_id")
    run.add_argument("arguments", nargs=argparse.REMAINDER)
    return result


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        catalog = load_catalog()
        if args.command == "run":
            arguments = args.arguments[1:] if args.arguments[:1] == ["--"] else args.arguments
            return run_tool(catalog, args.tool_id, arguments, node=args.node)
        if args.command == "doctor":
            report = doctor(catalog, node=args.node)
            if args.json:
                print(json.dumps(report, ensure_ascii=False, indent=2))
            else:
                print(f"Package: {report['package_root']}")
                for runtime, info in report["runtimes"].items():
                    print(f"{runtime}: {'ready' if info['available'] else 'unavailable'} ({info.get('version', info.get('error', ''))})")
                for dependency in report["optional_dependencies"]:
                    print(f"Optional {dependency['module']}: {'present' if dependency['available'] else 'missing'}; used by {', '.join(dependency['required_by'])}")
                for tool in report["tools"]:
                    details = tool["missing_files"] + tool["missing_dependencies"] + tool["missing_runtimes"]
                    if tool["missing_optional_files"]:
                        details = details + [f"optional local data: {', '.join(tool['missing_optional_files'])}"]
                    print(f"{tool['id']}: {tool['status']}" + (f" ({', '.join(details)})" if details else ""))
                print("\n".join(report["notes"]))
            return 0 if report["ok"] else 1
        query = " ".join([args.query, *args.keywords]).strip()
        matches = matching_tools(catalog, query)
        items = matches[args.offset:args.offset + args.limit]
        if args.json:
            print(json.dumps({"schema": "mctskill.tool-list.v1", "query": query,
                              "total": len(matches), "offset": args.offset, "limit": args.limit,
                              "items": items, "policy": catalog.get("policy", {}),
                              "scope": BOUNDARY}, ensure_ascii=False, indent=2))
        else:
            print(f"Tools: {len(items)} shown; {len(matches)} matched; offset {args.offset}, limit {args.limit}")
            for tool in items:
                print(f"{tool['id']} [{tool['runtime']}; {', '.join(tool['evidence'])}] {tool['title']}")
                print(f"  {tool['summary']}\n  run {tool['id']} -- {tool['usage']}")
            print(BOUNDARY)
        return 0
    except (CatalogError, OSError, UnicodeError) as exc:
        print(f"MCT error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    raise SystemExit(main())
