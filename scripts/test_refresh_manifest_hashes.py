#!/usr/bin/env python3
"""Tests for the manifest hash maintenance helper."""
from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import refresh_manifest_hashes as refresh


class RefreshManifestHashesTests(unittest.TestCase):
    def fixture(self, root: Path, payload: str, digest: str) -> None:
        (root / "payload.bin").write_text(payload, encoding="utf-8")
        manifest = {
            "source_records": [
                {
                    "id": "fixture",
                    "sha256_files": {"payload.bin": digest, "assets/absent.bin": "0" * 64},
                    "optional_payload_files": ["assets/absent.bin"],
                }
            ]
        }
        (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    def test_check_reports_only_real_mismatches(self) -> None:
        body = "payload"
        with tempfile.TemporaryDirectory(prefix="refresh-hashes-") as temp:
            root = Path(temp)
            self.fixture(root, body, "0" * 64)
            mismatches, missing = refresh.survey(root)
        self.assertEqual([entry["path"] for entry in mismatches], ["payload.bin"])
        self.assertEqual(mismatches[0]["actual"], hashlib.sha256(body.encode()).hexdigest())
        self.assertEqual([entry["path"] for entry in missing], ["assets/absent.bin"])
        self.assertEqual(missing[0]["kind"], "optional")

    def test_update_rewrites_only_changed_hashes(self) -> None:
        body = "payload"
        with tempfile.TemporaryDirectory(prefix="refresh-hashes-") as temp:
            root = Path(temp)
            self.fixture(root, body, "0" * 64)
            count, missing = refresh.update(root)
            manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(count, 1)
        self.assertEqual([entry["path"] for entry in missing], ["assets/absent.bin"])
        record = manifest["source_records"][0]
        self.assertEqual(record["sha256_files"]["payload.bin"],
                         hashlib.sha256(body.encode()).hexdigest())
        self.assertEqual(record["sha256_files"]["assets/absent.bin"], "0" * 64)

    def test_current_package_manifest_is_in_sync(self) -> None:
        mismatches, _ = refresh.survey(Path(__file__).resolve().parent.parent)
        self.assertEqual(mismatches, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
