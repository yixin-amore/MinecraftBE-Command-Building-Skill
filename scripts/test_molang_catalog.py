"""Regression tests for raw anchors, merge resolution, provenance and portability."""
from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

try:
    from openpyxl import Workbook
except ImportError:
    Workbook = None

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_molang_catalog as builder


@unittest.skipIf(Workbook is None, "openpyxl is only required for XLSX ingestion tests")
class MolangCatalogTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)

    def source(self, text="[0, cos(q*360)+cos(q*180), 0]\nq = query.life_time"):
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "molang"
        sheet.append(["kind", "name", "animation", "bone", "position", "rotation"])
        sheet.append(["query", "query.life_time", "animation.test", "body", text, "无"])
        sheet.append(["variable", "variable.test", None, None, None, None])
        sheet.append(["variable", "variable.other", None, None, None, None])
        for column in ("C", "D", "E", "F"):
            sheet.merge_cells(f"{column}2:{column}4")
        source = self.base / "input.xlsx"
        workbook.save(source)
        workbook.close()
        return source

    def build(self, source):
        return builder.build(source, self.base / "out" / "catalog.json", self.base / "other" / "provenance.json")

    def test_merged_continuation_links_one_original_formula(self):
        catalog = self.build(self.source())
        self.assertEqual(catalog["summary"]["rows"], 3)
        self.assertEqual(catalog["summary"]["expression_cells"], 1)
        self.assertEqual(len(catalog["formula_instances"]), 1)
        continuation = catalog["records"][1]
        self.assertIsNone(continuation["raw_cells"]["animation_id"])
        self.assertIsNone(continuation["expressions"]["position"])
        context = continuation["resolved_context"]
        self.assertEqual(context["animation_id"]["source_cell"], "C2")
        self.assertEqual(context["position"]["merged_range"], "E2:E4")
        self.assertTrue(context["position"]["inherited"])
        self.assertEqual(context["animation_id"]["value"], "animation.test")
        self.assertEqual(continuation["formula_instance_ids"], ["mi-E2"])
        self.assertEqual(catalog["formula_instances"][0]["linked_rows"], [2, 3, 4])
        self.assertEqual(catalog["summary"]["linked_formula_contexts"], 3)

    def test_complete_formula_no_truncation_and_stable_content_id(self):
        formula = "[0," + "+".join(["cos(query.life_time*360)"] * 40) + ",0]"
        catalog = self.build(self.source(formula))
        item = catalog["canonical_formulas"][0]
        self.assertGreater(len(formula), 360)
        self.assertEqual(item["formula"], formula)
        self.assertEqual(item["id"], builder.canonical_id("position", formula))
        loaded = json.loads((self.base / "out" / "catalog.json").read_text(encoding="utf-8"))
        self.assertEqual(loaded["canonical_formulas"][0]["formula"], formula)

    def test_exact_raw_groups_and_actual_call_counts(self):
        source = self.source()
        from openpyxl import load_workbook
        workbook = load_workbook(source)
        sheet = workbook.active
        formula = sheet["E2"].value
        sheet.append(["query", "query.life_time", "animation.second", "head", formula, formula])
        workbook.save(source)
        workbook.close()
        catalog = self.build(source)
        self.assertEqual(catalog["summary"]["expression_cells"], 3)
        self.assertEqual(catalog["summary"]["unique_expression_texts"], 1)
        self.assertEqual(catalog["summary"]["canonical_formula_groups"], 2)
        cosine = next(item for item in catalog["function_index"] if item["name"] == "math.cos")
        self.assertEqual(cosine["call_count"], 6)
        self.assertEqual(cosine["formula_instance_count"], 3)
        self.assertEqual(cosine["canonical_formula_count"], 2)

    def test_call_classification_avoids_substring_false_positive(self):
        self.assertNotIn("periodic", builder.features("[v.modified_bob_sin,0,v.modified_bob_cos]"))
        self.assertNotIn("periodic", builder.features("[v.is_using_bow ? 1 : 2,0,0]"))
        self.assertNotIn("periodic", builder.features("query.get_equipped_item_name('cos(foo)')"))
        result = builder.calls("cos(0)+math.sin(0)+query.camera_rotation(0)+q1(1)+returnlerp(1,2,3)")
        self.assertEqual([item["category"] for item in result], ["math", "math", "query", "local-alias", "suspect-or-unclassified"])

    def test_input_hash_tracks_changed_source_and_creates_output_parents(self):
        source = self.source()
        catalog = self.build(source)
        expected = hashlib.sha256(source.read_bytes()).hexdigest()
        provenance = json.loads((self.base / "other" / "provenance.json").read_text(encoding="utf-8"))
        self.assertEqual(catalog["source"]["sha256"], expected)
        self.assertEqual(provenance["sha256"], expected)
        self.assertEqual(provenance["source"]["filename"], source.name)
        self.assertIsNone(provenance["source"]["bundled_path"])

    def test_rebuild_portable_when_package_directory_is_renamed(self):
        source = self.source()
        package = self.base / "arbitrary-name"
        scripts = package / "scripts"
        scripts.mkdir(parents=True)
        for filename in ("build_molang_catalog.py", "molang_semantics.py"):
            shutil.copy2(HERE / filename, scripts / filename)
        output = self.base / "portable" / "catalog.json"
        provenance = self.base / "portable" / "provenance.json"
        result = subprocess.run([sys.executable, "-X", "utf8", str(scripts / "build_molang_catalog.py"), str(source), "--json", str(output), "--provenance", str(provenance)], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(output.read_text(encoding="utf-8"))["summary"]["rows"], 3)

    def test_bundled_workbook_preserves_known_source_and_resolves_continuations(self):
        catalog = self.build(builder.DEFAULT_SOURCE)
        summary = catalog["summary"]
        self.assertEqual((summary["rows"], summary["merged_ranges"], summary["expression_cells"]), (1160, 1049, 745))
        self.assertEqual((summary["unique_expression_texts"], summary["canonical_formula_groups"]), (565, 566))
        self.assertEqual(summary["expression_cells_by_channel"], {"position": 190, "rotation": 555})
        self.assertEqual(summary["missing_resolved_context_by_field"], {"animation_id": 0, "bone": 0})
        records = {item["source_row"]: item for item in catalog["records"]}
        row = records[5]
        self.assertEqual(row["resolved_context"]["animation_id"]["merged_range"], "C4:C22")
        self.assertEqual(row["resolved_context"]["bone"]["merged_range"], "D4:D6")
        self.assertEqual(row["formula_instance_ids"], ["mi-E4"])
        for row_number in (902, 910, 1093, 1095):
            self.assertNotIn("periodic", records[row_number]["features"])
        self.assertTrue(all(item.get("semantic") for item in catalog["symbol_index"]))


if __name__ == "__main__":
    unittest.main()
