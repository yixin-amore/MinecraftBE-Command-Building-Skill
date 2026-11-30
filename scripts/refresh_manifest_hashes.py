#!/usr/bin/env python3
"""Recompute manifest source-record hashes after intentional payload edits.

The packaged manifest records SHA-256 values for the files it ships. Editing a
hashed payload makes ``skill_selfcheck.py`` report a mismatch; run this tool
after the edit, review the diff, and commit both files together.

    python3 scripts/refresh_manifest_hashes.py --check   # exit 1 on mismatch
    python3 scripts/refresh_manifest_hashes.py --update  # rewrite manifest.json

Absent files are reported and left unchanged: required payloads must be fixed
by restoring the file, while optional local-only payloads may legitimately be
absent.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "manifest.json"


def survey(root: Path = ROOT) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    """Return ``(mismatches, missing)`` for every registered hash."""
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8-sig"))
    mismatches: list[dict[str, str]] = []
    missing: list[dict[str, str]] = []
    for record in manifest.get("source_records", []):
        optional = set(record.get("optional_payload_files", []))
        for relative, expected in record.get("sha256_files", {}).items():
            target = root / relative
            if not target.is_file():
                missing.append({"record": record.get("id", ""), "path": relative,
                                "kind": "optional" if relative in optional else "required"})
                continue
            actual = hashlib.sha256(target.read_bytes()).hexdigest()
            if actual.lower() != str(expected).lower():
                mismatches.append({"record": record.get("id", ""), "path": relative,
                                   "expected": str(expected), "actual": actual})
    return mismatches, missing


def update(root: Path = ROOT) -> tuple[int, list[dict[str, str]]]:
    """Rewrite changed hashes in place; return ``(updated_count, missing)``."""
    manifest_path = root / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    mismatches, missing = survey(root)
    changed = {entry["path"]: entry["actual"] for entry in mismatches}
    for record in manifest.get("source_records", []):
        hashes = record.get("sha256_files", {})
        for relative in list(hashes):
            if relative in changed:
                hashes[relative] = changed[relative]
    if changed:
        manifest_path.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return len(changed), missing


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT, help="package root; defaults to this package")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="report mismatches without writing")
    mode.add_argument("--update", action="store_true", help="rewrite manifest.json with current hashes")
    args = parser.parse_args(argv)

    root = args.root.resolve()
    if args.update:
        count, missing = update(root)
        print(f"updated {count} hash(es) in {root / 'manifest.json'}")
    else:
        mismatches, missing = survey(root)
        for entry in mismatches:
            print(f"mismatch {entry['path']} ({entry['record']})")
        print(f"{len(mismatches)} mismatch(es)")
    for entry in missing:
        print(f"absent {entry['kind']} file: {entry['path']} ({entry['record']})")
    return 0 if args.update or not mismatches else 1


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
