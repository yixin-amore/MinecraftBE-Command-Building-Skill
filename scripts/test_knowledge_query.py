#!/usr/bin/env python3
"""Real file/CLI regression coverage for bounded local knowledge search."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).with_name("knowledge_query.py")
SPEC = importlib.util.spec_from_file_location("knowledge_query", SCRIPT)
assert SPEC and SPEC.loader
query = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(query)


class KnowledgeQueryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.root = self.base / "package"
        self.root.mkdir()

    def write(self, relative, content):
        file = self.root / relative
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(content, encoding="utf-8")
        return file

    def cli(self, *args):
        return subprocess.run([sys.executable, "-X", "utf8", str(SCRIPT), *args],
                              cwd=self.base, encoding="utf-8", capture_output=True)

    def directory_link(self, target, source):
        try:
            target.symlink_to(source, target_is_directory=True)
        except (OSError, NotImplementedError):
            if sys.platform != "win32":
                raise
            # The standard-library Windows API creates a real reparse-point
            # junction without requiring the symbolic-link privilege.
            import _winapi
            _winapi.CreateJunction(str(source), str(target))

    def test_literal_utf8_exact_lines_and_bounded_snippet(self):
        self.write("references/a.md", "heading\n中文 a.b 模型\naxb\n" + "x" * 500 + "a.b" + "y" * 500 + "\n")
        data = query.search("a.b", root=self.root)
        self.assertEqual(data["total_matches"], 2)
        self.assertEqual([r["line"] for r in data["results"]], [2, 4])
        self.assertEqual(data["results"][0]["column"], 4)
        self.assertEqual(data["results"][0]["path"], "references/a.md")
        self.assertIn("a.b", data["results"][1]["snippet"])
        self.assertLessEqual(len(data["results"][1]["snippet"]), query.SNIPPET_CHARACTERS)

    def test_pagination_is_stable_and_counts_matching_lines(self):
        self.write("references/z.md", "hit hit\nhit\n")
        self.write("references/a.md", "hit\nhit\n")
        pages = [query.search("hit", root=self.root, offset=i, limit=1) for i in range(5)]
        self.assertEqual([p["total_matches"] for p in pages], [4] * 5)
        self.assertEqual([(p["results"][0]["path"], p["results"][0]["line"]) for p in pages[:4]],
                         [("references/a.md", 1), ("references/a.md", 2), ("references/z.md", 1), ("references/z.md", 2)])
        self.assertTrue(pages[0]["has_more"])
        self.assertFalse(pages[3]["has_more"])
        self.assertEqual(pages[4]["results"], [])

    def test_scopes_filter_dependencies_media_and_other_vendor_trees(self):
        files = {"references/a.md": "needle", "scripts/a.py": "needle",
                 "tools/mc-command-sim/vendor/src/a.ts": "needle", "tools/own.ts": "needle",
                 "tools/mc-command-sim/vendor/tests/a.ts": "needle",
                 "tools/node_modules/dependency.ts": "needle", "tools/dist/output.js": "needle",
                 "references/cache/a.md": "needle", "references/secret.xlsx": "needle",
                 "references/media/a.md": "needle", "outside.md": "needle"}
        for name, text in files.items():
            self.write(name, text)
        self.assertEqual(query.search("needle", root=self.root, scope="reference")["total_matches"], 1)
        self.assertEqual(query.search("needle", root=self.root, scope="source")["total_matches"], 3)
        self.assertEqual(query.catalog(root=self.root)["files"], 4)

    def test_regex_errors_and_bounds(self):
        self.write("references/a.md", "abc\na.c\n")
        self.assertEqual(query.search(r"a.c", regex=True, root=self.root)["total_matches"], 2)
        with self.assertRaisesRegex(ValueError, "invalid regular expression"):
            query.search("[", regex=True, root=self.root)
        for options in ({"limit": 0}, {"limit": 101}, {"offset": -1}):
            with self.assertRaises(ValueError):
                query.search("a", root=self.root, **options)
        with self.assertRaises(ValueError):
            query.search("", root=self.root)

    def test_linked_files_and_directories_never_escape_package(self):
        external = self.base / "external"
        external.mkdir()
        (external / "private.md").write_text("secretneedle", encoding="utf-8")
        reference = self.root / "references"
        reference.mkdir()
        try:
            (reference / "linked-file.md").symlink_to(external / "private.md")
        except (OSError, NotImplementedError):
            pass  # The real linked directory below still tests this boundary.
        self.directory_link(reference / "linked-directory", external)
        self.assertEqual(query.search("secretneedle", root=self.root)["total_matches"], 0)
        self.assertEqual(query.catalog(root=self.root)["files"], 0)

    def test_vendor_ancestor_link_is_skipped(self):
        external = self.base / "vendor-outside"
        (external / "src").mkdir(parents=True)
        (external / "src/private.ts").write_text("secretneedle", encoding="utf-8")
        target = self.root / "tools/mc-command-sim/vendor"
        target.parent.mkdir(parents=True)
        self.directory_link(target, external)
        self.assertEqual(query.search("secretneedle", root=self.root)["total_matches"], 0)

    def test_cli_runs_from_foreign_cwd_and_outputs_utf8(self):
        result = self.cli("search", "命令", "--scope", "reference", "--limit", "1", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertGreater(data["total_matches"], 0)
        self.assertEqual(data["returned"], 1)
        item = data["results"][0]
        self.assertFalse(Path(item["path"]).is_absolute())
        actual = (query.PACKAGE_ROOT / item["path"]).read_text(encoding="utf-8-sig").splitlines()[item["line"] - 1]
        self.assertIn("命令", actual)
        self.assertIn("命令", item["snippet"])

    def test_cli_rejects_regex_bounds_and_external_path_option(self):
        for args, expected in [
            (("search", "[", "--regex"), "invalid regular expression"),
            (("search", "x", "--limit", "101"), "limit must be between"),
            (("search", "x", "--offset", "-1"), "offset must be at least"),
            (("search", "x", "--path", str(self.base)), "unrecognized arguments"),
        ]:
            result = self.cli(*args)
            self.assertEqual(result.returncode, 2)
            self.assertIn(expected, result.stderr)
        result = self.cli("catalog", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertGreater(json.loads(result.stdout)["files"], 0)


if __name__ == "__main__":
    unittest.main()
