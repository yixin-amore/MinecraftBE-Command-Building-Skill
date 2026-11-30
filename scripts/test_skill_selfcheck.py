#!/usr/bin/env python3
"""Regression tests for package-manifest failure cases."""
from __future__ import annotations

import json
import hashlib
import tempfile
import unittest
from pathlib import Path

from skill_selfcheck import check


class SkillSelfcheckTests(unittest.TestCase):
    def run_fixture(self, manifest_text: str, files: dict[str, str] | None = None) -> dict:
        with tempfile.TemporaryDirectory(prefix="mctskill-check-") as temp:
            root = Path(temp) / "mctskill"
            root.mkdir()
            (root / "SKILL.md").write_text(
                '---\nname: "mctskill"\ndescription: "fixture"\nmetadata:\n  version: "1.0"\n---\n',
                encoding="utf-8",
            )
            (root / "manifest.json").write_text(manifest_text, encoding="utf-8")
            for relative, body in (files or {}).items():
                target = root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(body, encoding="utf-8")
            return check(root)

    @staticmethod
    def base_manifest() -> dict:
        return {"name": "mctskill", "version": "1.0", "references": [], "evidence_assets": []}

    def test_current_package_passes(self) -> None:
        root = Path(__file__).resolve().parent.parent
        result = check(root)
        self.assertTrue(result["ok"], result["issues"])

    def test_empty_and_non_object_manifests_fail_cleanly(self) -> None:
        for raw, expected_code in (("{}", "manifest_empty"), ("[]", "manifest_type"), ('[{"name":"mctskill"}]', "manifest_type")):
            with self.subTest(raw=raw):
                result = self.run_fixture(raw)
                self.assertFalse(result["ok"])
                self.assertIn(expected_code, {issue["code"] for issue in result["issues"]})

    def test_null_reference_and_evidence_paths_fail_cleanly(self) -> None:
        for field in ("references", "evidence_assets"):
            with self.subTest(field=field):
                manifest = self.base_manifest()
                manifest[field] = [None]
                result = self.run_fixture(json.dumps(manifest))
                self.assertFalse(result["ok"])
                self.assertTrue(result["issues"])

    def test_every_payload_requires_a_valid_matching_hash(self) -> None:
        cases = ((None, "source_hash_missing"), ("0" * 64, "source_hash_mismatch"), ("bad", "source_hash_format"))
        for digest, expected_code in cases:
            with self.subTest(expected_code=expected_code):
                manifest = self.base_manifest()
                record = {
                    "id": "fixture",
                    "kind": "test payload",
                    "provenance_file": "provenance.json",
                    "payload_files": ["payload.txt"],
                    "sha256_files": {} if digest is None else {"payload.txt": digest},
                    "license_status": "test fixture",
                    "redistribution": "test fixture",
                }
                manifest["source_records"] = [record]
                raw = json.dumps(manifest)
                with tempfile.TemporaryDirectory(prefix="mctskill-hash-") as temp:
                    root = Path(temp) / "mctskill"
                    root.mkdir()
                    (root / "SKILL.md").write_text(
                        '---\nname: "mctskill"\ndescription: "fixture"\nmetadata:\n  version: "1.0"\n---\n',
                        encoding="utf-8",
                    )
                    (root / "manifest.json").write_text(raw, encoding="utf-8")
                    (root / "payload.txt").write_text("payload", encoding="utf-8")
                    (root / "provenance.json").write_text("{}", encoding="utf-8")
                    result = check(root)
                self.assertFalse(result["ok"])
                self.assertIn(expected_code, {issue["code"] for issue in result["issues"]})

    def optional_manifest(self, digest: str | None, optional_files: object = None,
                          also_required: bool = False) -> dict:
        manifest = self.base_manifest()
        record = {
            "id": "fixture",
            "kind": "test optional payload",
            "provenance_file": "provenance.json",
            "payload_files": ["optional.bin"] if also_required else [],
            "optional_payload_files": ["optional.bin"] if optional_files is None else optional_files,
            "sha256_files": {} if digest is None else {"optional.bin": digest},
            "license_status": "test fixture",
            "redistribution": "test fixture",
        }
        manifest["source_records"] = [record]
        return manifest

    def test_absent_optional_payload_is_not_package_damage(self) -> None:
        result = self.run_fixture(json.dumps(self.optional_manifest(None)), {"provenance.json": "{}"})
        self.assertTrue(result["ok"], result["issues"])

    def test_present_optional_payload_requires_a_matching_hash(self) -> None:
        body = "optional payload"
        good = hashlib.sha256(body.encode()).hexdigest()
        files = {"optional.bin": body, "provenance.json": "{}"}
        with self.subTest(case="matching"):
            result = self.run_fixture(json.dumps(self.optional_manifest(good)), files)
            self.assertTrue(result["ok"], result["issues"])
        for digest, expected_code in (("0" * 64, "source_hash_mismatch"), (None, "source_hash_missing")):
            with self.subTest(case=expected_code):
                result = self.run_fixture(json.dumps(self.optional_manifest(digest)), files)
                self.assertFalse(result["ok"])
                self.assertIn(expected_code, {issue["code"] for issue in result["issues"]})

    def test_optional_payload_cannot_also_be_required(self) -> None:
        result = self.run_fixture(json.dumps(self.optional_manifest(None, also_required=True)),
                                  {"provenance.json": "{}"})
        self.assertFalse(result["ok"])
        self.assertIn("source_optional_overlap", {issue["code"] for issue in result["issues"]})

    def test_optional_payload_field_must_be_an_array_of_paths(self) -> None:
        for value in ("assets/optional.bin", [None], [""]):
            with self.subTest(value=value):
                result = self.run_fixture(json.dumps(self.optional_manifest(None, value)),
                                          {"provenance.json": "{}"})
                self.assertFalse(result["ok"])
                self.assertIn("source_optional_files", {issue["code"] for issue in result["issues"]})


if __name__ == "__main__":
    unittest.main(verbosity=2)
