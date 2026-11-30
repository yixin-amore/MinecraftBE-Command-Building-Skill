#!/usr/bin/env python3
"""Small stdlib-only integrity checker for this packaged skill.

This checks a deliberately small frontmatter subset, manifest paths and
source-file hashes, JSON records, and local Markdown links. It is not a general
YAML parser or a skill quality reviewer.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any


LINK = re.compile(r"(?<!!)\[[^\]]*\]\(([^)]+)\)")
VERSION = re.compile(r"^\s+version:\s*[\"']([^\"']+)[\"']\s*$", re.MULTILINE)
NAME = re.compile(r"^name:\s*[\"']?([^\"'\n]+?)[\"']?\s*$", re.MULTILINE)
DESCRIPTION = re.compile(r"^description:\s*[\"'](.+)[\"']\s*$", re.MULTILINE)


def inside(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def check(root: Path) -> dict[str, Any]:
    root = root.resolve()
    issues: list[dict[str, str]] = []
    checks = 0

    def issue(code: str, detail: str) -> None:
        issues.append({"code": code, "detail": detail})

    skill_file = root / "SKILL.md"
    manifest_file = root / "manifest.json"
    skill_version: str | None = None
    if not skill_file.is_file():
        issue("missing_skill", "SKILL.md is missing")
    if not manifest_file.is_file():
        issue("missing_manifest", "manifest.json is missing")
    if issues:
        return {"ok": False, "checks": checks, "issues": issues, "scope": "minimal package integrity only"}

    text = skill_file.read_text(encoding="utf-8-sig")
    if not text.startswith("---\n"):
        issue("frontmatter", "SKILL.md must start with a YAML frontmatter delimiter")
    else:
        end = text.find("\n---", 4)
        if end < 0:
            issue("frontmatter", "SKILL.md frontmatter has no closing delimiter")
        else:
            front = text[4:end]
            name = NAME.search(front)
            desc = DESCRIPTION.search(front)
            version = VERSION.search(front)
            checks += 3
            if not name:
                issue("frontmatter_name", "quoted name field is missing")
            elif name.group(1) != root.name:
                issue("frontmatter_name", f"name {name.group(1)!r} must match folder {root.name!r}")
            if not desc or not desc.group(1).strip():
                issue("frontmatter_description", "quoted non-empty description field is missing")
            if not version:
                issue("frontmatter_version", "quoted metadata.version field is missing")
            else:
                skill_version = version.group(1)

    try:
        manifest = json.loads(manifest_file.read_text(encoding="utf-8-sig"))
        checks += 1
    except (OSError, json.JSONDecodeError) as exc:
        issue("manifest_json", str(exc))
        manifest = {}

    if not isinstance(manifest, dict):
        issue("manifest_type", "manifest top level must be a JSON object")
        manifest = {}
    elif not manifest:
        issue("manifest_empty", "manifest object must not be empty")

    if manifest:
        if manifest.get("name") != root.name:
            issue("manifest_name", "manifest name does not match the Skill folder")
        checks += 1
        if skill_version and manifest.get("version") != skill_version:
            issue("version_mismatch", "SKILL.md metadata.version and manifest version differ")

        vendored_sources = manifest.get("vendored_sources", [])
        if not isinstance(vendored_sources, list):
            issue("vendored_sources", "manifest vendored_sources must be an array")
        else:
            for source in vendored_sources:
                if not isinstance(source, dict):
                    issue("vendored_source_entry", "vendored source entries must be objects")
                    continue
                for key in ("name", "revision", "license", "path", "notice", "upstream_notes"):
                    checks += 1
                    if not isinstance(source.get(key), str) or not source[key].strip():
                        issue("vendored_source_field", f"vendored source missing {key}")
                for key, must_be_file in (("path", False), ("notice", True), ("upstream_notes", True)):
                    rel = source.get(key)
                    if not isinstance(rel, str):
                        continue
                    target = (root / rel).resolve()
                    checks += 1
                    valid = target.is_file() if must_be_file else target.exists()
                    if not inside(target, root) or not valid:
                        issue("vendored_source_path", f"missing or external vendored source {key}: {rel}")

        source_records = manifest.get("source_records", [])
        if not isinstance(source_records, list):
            issue("source_records", "manifest source_records must be an array")
        else:
            seen_source_ids: set[str] = set()
            for record in source_records:
                if not isinstance(record, dict):
                    issue("source_record_entry", "source records must be objects")
                    continue
                source_id = record.get("id")
                checks += 1
                if not isinstance(source_id, str) or not source_id.strip():
                    issue("source_record_id", "source record has no id")
                elif source_id in seen_source_ids:
                    issue("source_record_duplicate", f"duplicate source record id: {source_id}")
                else:
                    seen_source_ids.add(source_id)
                for key in ("kind", "license_status", "redistribution"):
                    checks += 1
                    if not isinstance(record.get(key), str) or not record[key].strip():
                        issue("source_record_field", f"{source_id or '<unknown>'}: missing {key}")

                paths = record.get("payload_files", [])
                if not isinstance(paths, list):
                    issue("source_payload_files", f"{source_id or '<unknown>'}: payload_files must be an array")
                    paths = []
                elif any(not isinstance(rel, str) or not rel for rel in paths):
                    issue("source_payload_path", f"{source_id or '<unknown>'}: payload paths must be non-empty strings")
                    paths = [rel for rel in paths if isinstance(rel, str) and rel]
                optional_paths = record.get("optional_payload_files", [])
                if not isinstance(optional_paths, list):
                    issue("source_optional_files", f"{source_id or '<unknown>'}: optional_payload_files must be an array")
                    optional_paths = []
                elif any(not isinstance(rel, str) or not rel for rel in optional_paths):
                    issue("source_optional_files", f"{source_id or '<unknown>'}: optional paths must be non-empty strings")
                    optional_paths = [rel for rel in optional_paths if isinstance(rel, str) and rel]
                overlap = set(paths) & set(optional_paths)
                for rel in sorted(overlap):
                    checks += 1
                    issue("source_optional_overlap", f"{source_id or '<unknown>'}: path listed as both payload and optional: {rel}")
                optional_paths = [rel for rel in optional_paths if rel not in overlap]
                payload_paths = list(paths)
                required_paths = list(paths)
                provenance = record.get("provenance_file")
                if provenance:
                    required_paths = [*required_paths, provenance]
                for rel in required_paths:
                    if not isinstance(rel, str):
                        issue("source_payload_path", f"{source_id or '<unknown>'}: paths must be strings")
                        continue
                    target = (root / rel).resolve()
                    checks += 1
                    if not inside(target, root) or not target.is_file():
                        issue("source_payload_path", f"{source_id or '<unknown>'}: missing or external file {rel}")
                        continue
                    if rel == provenance or target.suffix.lower() == ".json":
                        try:
                            json.loads(target.read_text(encoding="utf-8-sig"))
                        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
                            issue("source_provenance_json", f"{rel}: {exc}")

                hashes = record.get("sha256_files", {})
                if not isinstance(hashes, dict):
                    issue("source_hashes", f"{source_id or '<unknown>'}: sha256_files must be an object")
                    continue
                present_optional = [
                    rel for rel in optional_paths
                    if inside((root / rel).resolve(), root) and (root / rel).resolve().is_file()
                ]
                payload_set = set(payload_paths) | set(optional_paths)
                missing_hashes = set(payload_paths) - set(hashes)
                for rel in sorted(missing_hashes):
                    checks += 1
                    issue("source_hash_missing", f"{source_id or '<unknown>'}: payload has no registered SHA-256: {rel}")
                missing_optional_hashes = set(present_optional) - set(hashes)
                for rel in sorted(missing_optional_hashes):
                    checks += 1
                    issue("source_hash_missing", f"{source_id or '<unknown>'}: present optional payload has no registered SHA-256: {rel}")
                for rel, expected in hashes.items():
                    checks += 1
                    if not isinstance(rel, str) or rel not in payload_set:
                        issue("source_hash_path", f"{source_id or '<unknown>'}: hash path is not a payload file: {rel}")
                        continue
                    if not isinstance(expected, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", expected):
                        issue("source_hash_format", f"{source_id or '<unknown>'}: invalid SHA-256 value for {rel}")
                        continue
                    target = (root / rel).resolve()
                    if not inside(target, root) or not target.is_file():
                        if rel in optional_paths:
                            continue
                        issue("source_hash_path", f"{source_id or '<unknown>'}: missing or external hash file {rel}")
                        continue
                    actual = hashlib.sha256(target.read_bytes()).hexdigest()
                    if not isinstance(expected, str) or actual.lower() != expected.lower():
                        issue("source_hash_mismatch", f"{source_id or '<unknown>'}: SHA-256 mismatch for {rel}")

        if not isinstance(manifest.get("references"), list):
            issue("manifest_references", "manifest references must be an array")
        else:
            for rel in manifest["references"]:
                if not isinstance(rel, str) or not rel.strip():
                    issue("manifest_reference", "manifest reference paths must be non-empty strings")
                    continue
                target = (root / rel).resolve()
                checks += 1
                if not inside(target, root) or not target.is_file():
                    issue("manifest_reference", f"missing or external manifest reference: {rel}")

        evidence_assets = manifest.get("evidence_assets", [])
        if not isinstance(evidence_assets, list):
            issue("manifest_evidence_assets", "manifest evidence_assets must be an array when present")
        else:
            for rel in evidence_assets:
                if not isinstance(rel, str) or not rel.strip():
                    issue("manifest_evidence_asset", "evidence asset paths must be non-empty strings")
                    continue
                target = (root / rel).resolve()
                checks += 1
                if not inside(target, root) or not target.is_file():
                    issue("manifest_evidence_asset", f"missing or external evidence asset: {rel}")
                elif target.suffix.lower() == ".json":
                    try:
                        json.loads(target.read_text(encoding="utf-8-sig"))
                    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
                        issue("evidence_asset_json", f"{rel}: {exc}")

    md_files = list(root.rglob("*.md"))
    for md in md_files:
        source = md.read_text(encoding="utf-8-sig")
        for raw in LINK.findall(source):
            target_text = raw.strip().split()[0].strip("<>")
            if not target_text or target_text.startswith(("http://", "https://", "mailto:", "#")):
                continue
            path_text, _, fragment = target_text.partition("#")
            target = (md.parent / path_text).resolve() if path_text else md
            checks += 1
            if not inside(target, root) or not target.exists():
                issue("markdown_link", f"{md.relative_to(root)} -> {target_text}")
            elif fragment and target.is_file() and target.suffix.lower() == ".md":
                heading = fragment.replace("-", " ").lower()
                headings = [re.sub(r"[^\w\u4e00-\u9fff -]", "", line.lstrip("#").strip()).lower() for line in target.read_text(encoding="utf-8-sig").splitlines() if line.startswith("#")]
                if heading not in headings:
                    issue("markdown_fragment", f"{md.relative_to(root)} -> {target_text}")

    return {
        "ok": not issues,
        "checks": checks,
        "markdown_files": len(md_files),
        "issues": issues,
        "scope": "required frontmatter subset, manifest references, provenance records and payload hashes, local Markdown links; not a general YAML parser or content-quality review",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", type=Path, default=Path(__file__).resolve().parent.parent)
    args = parser.parse_args()
    try:
        result = check(args.root)
    except (OSError, UnicodeError) as exc:
        result = {"ok": False, "checks": 0, "issues": [{"code": "io", "detail": str(exc)}]}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    raise SystemExit(main())
