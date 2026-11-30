#!/usr/bin/env python3
"""Regression tests for package-manifest failure cases."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from skill_selfcheck import check


class SkillSelfcheckTests(unittest.TestCase):
    def run_fixture(self, manifest_text: str) -> dict:
        with tempfile.TemporaryDirectory(prefix="mctskill-check-") as temp:
            root = Path(temp) / "mctskill"
            root.mkdir()
            (root / "SKILL.md").write_text(
                '---\nname: "mctskill"\ndescription: "fixture"\nmetadata:\n  version: "1.0"\n---\n',
                encoding="utf-8",
            )
            (root / "manifest.json").write_text(manifest_text, encoding="utf-8")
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
