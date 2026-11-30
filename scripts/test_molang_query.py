"""Behavioral tests for the standard-library Molang reference reader."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("molang_query", HERE / "molang_query.py")
query = importlib.util.module_from_spec(spec)
assert spec and spec.loader
spec.loader.exec_module(query)


def fixture() -> dict:
    long_formula = "[" + "+".join("math.cos(query.life_time * 360)" for _ in range(30)) + ",0,0]"
    context = {"animation_id": {"value": "animation.test.idle", "source_cell": "C2", "merged_range": "C2:C4", "inherited": True},
               "bone": {"value": "head", "source_cell": "D2", "merged_range": "D2:D4", "inherited": True},
               "position": {"value": long_formula, "source_cell": "E2", "merged_range": "E2:E4", "inherited": True}}
    records = [{"source_row": row, "kind": "query", "name": "query.life_time",
                "animation_id": "animation.test.idle" if row == 2 else None,
                "bone": "head" if row == 2 else None,
                "expressions": {"position": long_formula if row == 2 else None, "rotation": None},
                "resolved_context": context,
                "formula_ids": ["f_position_test"], "formula_instance_ids": ["i_E2"]}
               for row in (2, 3, 4)]
    return {"schema": "mctskill.molang-expression-catalog.v3", "source": {"file": "fixture.xlsx"},
            "summary": {"rows": 3, "expression_cells": 1}, "records": records,
            "symbol_index": [{"name": "query.life_time", "kind": "query", "source_rows": [2, 3, 4],
                              "semantic": "Elapsed lifetime", "parser_accepts": True,
                              "runtime_behavior": "offline tick model"}],
            "canonical_formulas": [{"id": "f_position_test", "channel": "position", "formula": long_formula,
                                    "source_rows": [2], "instance_ids": ["i_E2"], "analysis": {"axis": "x"}}],
            "formula_instances": [{"id": "i_E2", "source_row": 2, "source_cell": "E2", "channel": "position",
                                   "canonical_id": "f_position_test", "formula": long_formula}]}


class MolangQueryTests(unittest.TestCase):
    def setUp(self):
        self.data = fixture()

    def test_inherited_animation_is_found_without_recounting_formula(self):
        page = query.find_animation(self.data, "animation.test.idle", limit=2)
        self.assertEqual(page["total"], 3)
        self.assertEqual(page["next_offset"], 2)
        self.assertEqual(page["items"][1]["animation_id"], "animation.test.idle")
        self.assertEqual(page["items"][1]["formula_ids"], ["f_position_test"])
        tail = query.find_animation(self.data, "test.idle", offset=2, limit=2)
        self.assertEqual([item["source_row"] for item in tail["items"]], [4])

    def test_formula_preserves_complete_long_original_for_both_ids(self):
        original = self.data["canonical_formulas"][0]["formula"]
        self.assertGreater(len(original), 360)
        for identifier in ("f_position_test", "i_E2"):
            result = query.get_formula(self.data, identifier)
            self.assertEqual(result["formula"], original)
            self.assertTrue(query._text(result, "formula", False).endswith(original))

    def test_exact_symbol_alias_and_missing_ids(self):
        self.assertEqual(query.get_symbol(self.data, "q.life_time")["name"], "query.life_time")
        for function, value in ((query.get_row, 1), (query.get_symbol, "query.unknown"),
                                (query.get_formula, "missing"), (query.find_animation, "missing")):
            with self.assertRaises(ValueError):
                function(self.data, value)

    def test_search_pagination_and_boundaries(self):
        page = query.search(self.data, "life_time", limit=1)
        self.assertEqual(page["total"], 2)
        self.assertEqual(page["next_offset"], 1)
        self.assertEqual(query.search(self.data, "life_time", offset=1)["items"][0]["type"], "formula")
        self.assertEqual(query.search(self.data, "unmatched")["items"], [])
        for kwargs in ({"offset": -1}, {"offset": 2}, {"limit": 0}, {"limit": 101}):
            with self.assertRaises(ValueError):
                query.search(self.data, "life_time", **kwargs)

    def test_symbol_default_is_bounded_and_full_is_explicit(self):
        symbol = query.get_symbol(self.data, "query.life_time")
        symbol["source_rows"] = list(range(2, 1002))
        symbol["animations"] = [f"animation.test.{number}" for number in range(500)]
        result = query.symbol_view(symbol, limit=3)
        self.assertNotIn("source_rows", result)
        self.assertEqual(result["source_rows_page"]["items"], [2, 3, 4])
        self.assertEqual(result["animations_count"], 500)
        self.assertEqual(len(result["animations_preview"]), 3)
        self.assertIs(query.symbol_view(symbol, full=True), symbol)

    def test_cli_works_from_renamed_package_and_reports_errors(self):
        with tempfile.TemporaryDirectory() as temporary:
            package = Path(temporary) / "renamed-skill"
            (package / "scripts").mkdir(parents=True)
            (package / "assets").mkdir()
            tool = package / "scripts" / "molang_query.py"
            shutil.copyfile(HERE / "molang_query.py", tool)
            (package / "assets" / "molang-expression-catalog.json").write_text(
                json.dumps(self.data), encoding="utf-8")
            for arguments in (("--json", "summary"), ("summary", "--json")):
                result = subprocess.run([sys.executable, "-X", "utf8", str(tool), *arguments],
                                        capture_output=True, text=True, encoding="utf-8", cwd=temporary)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(json.loads(result.stdout)["catalog_sizes"]["formula_instances"], 1)
            result = subprocess.run([sys.executable, "-X", "utf8", str(tool), "formula", "missing", "--json"],
                                    capture_output=True, text=True, encoding="utf-8", cwd=temporary)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("formula ID", result.stderr)

    def test_dictionary_collections_are_supported(self):
        self.data["canonical_formulas"] = {"f_position_test": self.data["canonical_formulas"][0]}
        self.assertEqual(query.get_formula(self.data, "f_position_test")["channel"], "position")

    def test_old_catalog_cannot_silently_omit_merged_context(self):
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / "old.json"
            old = {**self.data, "schema": "mctskill.molang-expression-catalog.v2"}
            target.write_text(json.dumps(old), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "v3 catalog"):
                query.load_catalog(target)


if __name__ == "__main__":
    unittest.main(verbosity=2)
