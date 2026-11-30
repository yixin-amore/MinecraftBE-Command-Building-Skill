#!/usr/bin/env python3
"""Search bundled references and source without external paths or dependencies.

Results are evidence pointers into this package. They do not establish Minecraft
runtime behavior, and source matches may describe an intentionally partial model.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import stat
import sys
from typing import Iterator


PACKAGE_ROOT = Path(__file__).resolve().parents[1]
REFERENCE_EXTENSIONS = frozenset({".md", ".txt", ".rst", ".json", ".yaml", ".yml"})
SOURCE_EXTENSIONS = frozenset({".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".mts", ".cts", ".css", ".html", ".svg"})
SKIP_DIRECTORIES = frozenset({"node_modules", ".git", ".cache", "cache", "__pycache__", ".venv", "venv", "dist", "release", "media", "frames"})
SNIPPET_CHARACTERS = 240


def _linked(path: Path) -> bool:
    """Reject symlinks and Windows junction/reparse entries before traversing."""
    try:
        info = path.lstat()
        return stat.S_ISLNK(info.st_mode) or bool(
            getattr(info, "st_file_attributes", 0)
            & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
        )
    except OSError:
        return True


def _inside(path: Path, root: Path) -> bool:
    try:
        return path.resolve(strict=True).is_relative_to(root)
    except (OSError, RuntimeError):
        return False


def _tree(directory: Path, root: Path, extensions: frozenset[str], *, own_tools: bool = False) -> Iterator[Path]:
    if not directory.is_dir() or _linked(directory) or not _inside(directory, root):
        return
    for current, directories, filenames in os.walk(directory, topdown=True, followlinks=False):
        parent = Path(current)
        directories[:] = sorted(
            name for name in directories
            if name.casefold() not in SKIP_DIRECTORIES
            and not (own_tools and name.casefold() == "vendor")
            and not _linked(parent / name)
            and _inside(parent / name, root)
        )
        for name in sorted(filenames):
            candidate = parent / name
            if candidate.suffix.lower() not in extensions or _linked(candidate):
                continue
            if candidate.is_file() and _inside(candidate, root):
                yield candidate


def package_files(root: Path, scope: str = "all") -> list[tuple[str, Path]]:
    """Deterministic package-relative file inventory, with no linked entries."""
    if scope not in {"reference", "source", "all"}:
        raise ValueError("scope must be reference, source or all")
    root = root.resolve(strict=True)
    found: dict[str, tuple[str, Path]] = {}
    if scope in {"reference", "all"}:
        for file in _tree(root / "references", root, REFERENCE_EXTENSIONS):
            found[file.relative_to(root).as_posix()] = ("reference", file)
    if scope in {"source", "all"}:
        source_roots = (
            (root / "tools" / "mc-command-sim" / "vendor" / "src", False),
            (root / "tools", True),
            (root / "scripts", False),
        )
        for directory, own_tools in source_roots:
            # Check every existing ancestor too: vendor/src may be beneath a link.
            relative = directory.relative_to(root)
            ancestors = [root.joinpath(*relative.parts[:i]) for i in range(1, len(relative.parts) + 1)]
            if any(_linked(p) for p in ancestors):
                continue
            for file in _tree(directory, root, SOURCE_EXTENSIONS, own_tools=own_tools):
                found[file.relative_to(root).as_posix()] = ("source", file)
    return [found[key] for key in sorted(found)]


def _window(line: str, start: int, end: int) -> str:
    if len(line) <= SNIPPET_CHARACTERS:
        return line
    # Reserve both ellipses so even a mid-line hit stays within the stated cap.
    width = SNIPPET_CHARACTERS - 2
    left = max(0, min(start - width // 3, len(line) - width))
    right = left + width
    return ("…" if left else "") + line[left:right] + ("…" if right < len(line) else "")


def search(query: str, *, scope: str = "all", offset: int = 0, limit: int = 20,
           regex: bool = False, root: Path = PACKAGE_ROOT) -> dict:
    """Return at most ``limit`` matching physical lines and exact line numbers."""
    if not query:
        raise ValueError("query must not be empty")
    if not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")
    if offset < 0:
        raise ValueError("offset must be at least 0")
    pattern = None
    if regex:
        try:
            pattern = re.compile(query)
        except re.error as exc:
            raise ValueError(f"invalid regular expression: {exc}") from exc
    root = root.resolve(strict=True)
    matches = []
    total = 0
    scanned = 0
    for kind, file in package_files(root, scope):
        # Recheck before opening in case the directory changed since inventory.
        if _linked(file) or not _inside(file, root):
            continue
        try:
            with file.open("r", encoding="utf-8-sig", errors="replace") as stream:
                scanned += 1
                for number, raw in enumerate(stream, 1):
                    line = raw.rstrip("\r\n")
                    if "\0" in line:
                        continue
                    hit = pattern.search(line) if pattern else None
                    start = hit.start() if hit else (-1 if pattern else line.find(query))
                    if start < 0:
                        continue
                    end = hit.end() if hit else start + len(query)
                    if offset <= total < offset + limit:
                        matches.append({"path": file.relative_to(root).as_posix(), "line": number,
                                        "column": start + 1, "scope": kind,
                                        "snippet": _window(line, start, end)})
                    total += 1
        except (OSError, UnicodeError):
            continue
    return {"query": query, "mode": "regex" if regex else "literal", "scope": scope,
            "offset": offset, "limit": limit, "returned": len(matches),
            "total_matches": total, "has_more": offset + len(matches) < total,
            "files_scanned": scanned, "results": matches,
            "evidence_boundary": "Bundled text/source matches; no game runtime verification."}


def catalog(*, scope: str = "all", root: Path = PACKAGE_ROOT) -> dict:
    root = root.resolve(strict=True)
    totals = {"reference": {"files": 0, "bytes": 0}, "source": {"files": 0, "bytes": 0}}
    for kind, file in package_files(root, scope):
        try:
            totals[kind]["bytes"] += file.stat().st_size
            totals[kind]["files"] += 1
        except OSError:
            continue
    return {"scope": scope, "files": sum(v["files"] for v in totals.values()),
            "bytes": sum(v["bytes"] for v in totals.values()), "scopes": totals,
            "roots": ["references", "tools/mc-command-sim/vendor/src", "tools (excluding vendor)", "scripts"],
            "rules": "UTF-8 text/source allowlist; links, caches, installed dependencies and media skipped."}


def _limit(value: str) -> int:
    try:
        parsed = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("limit must be an integer between 1 and 100") from exc
    if not 1 <= parsed <= 100:
        raise argparse.ArgumentTypeError("limit must be between 1 and 100")
    return parsed


def _offset(value: str) -> int:
    try:
        parsed = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("offset must be a nonnegative integer") from exc
    if parsed < 0:
        raise argparse.ArgumentTypeError("offset must be at least 0")
    return parsed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    find = commands.add_parser("search", help="Search literal text (case-sensitive by default)")
    find.add_argument("query", metavar="QUERY")
    find.add_argument("--regex", action="store_true", help="Treat QUERY as a Python regular expression, per physical line")
    find.add_argument("--offset", type=_offset, default=0)
    find.add_argument("--limit", type=_limit, default=20)
    count = commands.add_parser("catalog", help="Count eligible bundled reference/source files")
    for command in (find, count):
        command.add_argument("--scope", choices=("reference", "source", "all"), default="all")
        command.add_argument("--json", action="store_true", help="Emit UTF-8 JSON")
    args = parser.parse_args(argv)
    try:
        result = search(args.query, scope=args.scope, offset=args.offset, limit=args.limit, regex=args.regex) if args.command == "search" else catalog(scope=args.scope)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif args.command == "catalog":
        print(f"{result['files']} files; {result['bytes']} bytes")
        for kind, values in result["scopes"].items():
            print(f"{kind}: {values['files']} files; {values['bytes']} bytes")
    else:
        print(f"{result['total_matches']} matching lines; offset {args.offset}; returned {result['returned']}; more: {str(result['has_more']).lower()}")
        for item in result["results"]:
            print(f"{item['path']}:{item['line']}:{item['column']}: {item['snippet']}")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")
    raise SystemExit(main())
