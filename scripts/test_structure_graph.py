#!/usr/bin/env python3
"""Geometry/codec/CLI regressions (STATIC tests, never game tests)."""
from __future__ import annotations

import contextlib
import hashlib
import io
import itertools
import json
import tempfile
import unittest
from pathlib import Path

try:
    from . import structure_graph as graph
    from .structure_io import BYTE, COMPOUND, INT, LIST, LONG, STRING, Tag, compound, dumps_nbt, list_tag
except ImportError:
    import structure_graph as graph
    from structure_io import BYTE, COMPOUND, INT, LIST, LONG, STRING, Tag, compound, dumps_nbt, list_tag


def node(identifier, pos, facing=5, mode="chain", conditional=False, command="say probe", **extra):
    return {"id": identifier, "pos": list(pos), "facing": facing, "mode": mode,
            "conditional": conditional, "command": command, **extra}


def analyze(nodes):
    return graph.analyze_graph(graph.normalize_graph({"nodes": nodes}))


def minimal_structure(command_blocks=True):
    names = ["minecraft:command_block", "minecraft:chain_command_block"] if command_blocks else ["minecraft:air"]
    palette = [{"name": Tag(STRING, name), "version": Tag(INT, 1),
                "states": compound({"facing_direction": Tag(INT, 5), "conditional_bit": Tag(BYTE, int(i == 1))})}
               for i, name in enumerate(names)]
    positions = {}
    if command_blocks:
        for index in range(2):
            positions[str(index)] = compound({"block_entity_data": compound({
                "Command": Tag(STRING, "say probe" if index == 0 else ""),
                "CustomProbe": Tag(LONG, 2**48), "conditionalMode": Tag(BYTE, 0),
            })})
    size = [2, 1, 1] if command_blocks else [1, 1, 1]
    layer = [0, 1] if command_blocks else [0]
    return compound({
        "format_version": Tag(INT, 1), "size": list_tag(INT, size),
        "structure_world_origin": list_tag(INT, [100, 64, -30]), "CustomRoot": Tag(STRING, "retained"),
        "structure": compound({
            "block_indices": list_tag(LIST, [(INT, layer), (INT, [-1] * len(layer))]),
            "entities": list_tag(COMPOUND, []),
            "palette": compound({"default": compound({
                "block_palette": list_tag(COMPOUND, palette), "block_position_data": compound(positions),
            })}),
        }),
    })


class GeometryTests(unittest.TestCase):
    def test_turn_reads_own_back_not_incoming(self):
        report = analyze([node("head", (0, 0, 0), mode="impulse"),
                          node("turn", (1, 0, 0), facing=3, conditional=True),
                          node("back", (1, 0, -1), facing=4), node("tail", (1, 0, 1))])
        dependency = report["condition_dependencies"][0]
        self.assertEqual(dependency["source"], "back")
        self.assertEqual(dependency["incoming_sources"], ["head"])
        self.assertFalse(dependency["matches_incoming_path"])
        self.assertTrue(any(item["code"] == "physical-back-side-read" for item in report["review_points"]))
        self.assertTrue(all(item["severity"] == "review" for item in report["review_points"]))

    def test_conditional_repeat_is_independent_side_entry(self):
        report = analyze([node("source", (0, 0, 0), facing=3, mode="repeat"),
                          node("side", (1, 0, 0), facing=5, mode="repeat", conditional=True),
                          node("tail", (2, 0, 0))])
        self.assertEqual([entry["node"] for entry in report["independent_entries"]], ["source", "side"])
        self.assertEqual(report["condition_dependencies"][0]["source"], "source")
        self.assertEqual(report["propagation_edges"], [{"from": "side", "to": "tail"}])

    def test_only_chain_receives_propagation(self):
        report = analyze([node("a", (0, 0, 0), mode="impulse"), node("b", (1, 0, 0), mode="repeat")])
        self.assertEqual(report["propagation_edges"], [])
        self.assertEqual(report["propagation_stops"][0]["reason"], "target_is_not_chain")

    def test_merge_cycle_and_orphan(self):
        report = analyze([node("head", (-1, 0, 0), mode="impulse"),
                          node("a", (0, 0, 0), 5), node("b", (1, 0, 0), 3),
                          node("c", (1, 0, 1), 4), node("d", (0, 0, 1), 2),
                          node("orphan", (9, 0, 0), 5, conditional=True)])
        self.assertEqual(report["cycles"], [["a", "b", "c", "d"]])
        self.assertEqual(report["merges"], [{"node": "a", "incoming": ["head", "d"]}])
        self.assertEqual(report["unreachable_nodes"], ["orphan"])
        self.assertEqual(report["missing_success_sources"][0]["node"], "orphan")
        self.assertEqual(report["static_budget"]["per_entry_distinct_potential_visits"], [{"node": "head", "blocks": 5}])

    def test_geometry_equivalence_all_cube_rotations_and_translation(self):
        axes = list(graph.VECTORS.values())
        base = [node("h", (0, 0, 0), 5, "impulse"), node("a", (1, 0, 0), 3, conditional=True),
                node("s", (1, 0, -1), 1), node("b", (1, 0, 1), 1), node("c", (1, 1, 1), 4)]
        original = analyze(base)
        rotations = 0
        for xaxis, yaxis in itertools.product(axes, repeat=2):
            if sum(a * b for a, b in zip(xaxis, yaxis)):
                continue
            zaxis = (xaxis[1]*yaxis[2]-xaxis[2]*yaxis[1], xaxis[2]*yaxis[0]-xaxis[0]*yaxis[2], xaxis[0]*yaxis[1]-xaxis[1]*yaxis[0])

            def transform(value):
                return tuple(value[0]*xaxis[i] + value[1]*yaxis[i] + value[2]*zaxis[i] for i in range(3))

            transformed = []
            for value in base:
                rotated = transform(value["pos"])
                direction = transform(graph.VECTORS[value["facing"]])
                facing = next(key for key, vector in graph.VECTORS.items() if vector == direction)
                transformed.append({**value, "pos": [rotated[i] + (23, -11, 7)[i] for i in range(3)], "facing": facing})
            changed = analyze(transformed)
            for key in ("propagation_edges", "unreachable_nodes", "merges", "cycles", "static_budget"):
                self.assertEqual(changed[key], original[key])
            self.assertEqual([(d["node"], d["source"]) for d in changed["condition_dependencies"]],
                             [(d["node"], d["source"]) for d in original["condition_dependencies"]])
            rotations += 1
        self.assertEqual(rotations, 24)

    def test_empty_graph(self):
        report = analyze([])
        for key in ("nodes", "propagation_edges", "condition_dependencies", "cycles", "strongly_connected_components", "independent_entries"):
            self.assertEqual(report[key], [])
        self.assertEqual(report["static_budget"]["command_blocks"], 0)

    def test_empty_connector_success_is_unknown_not_business_command(self):
        report = analyze([node("empty", (0, 0, 0), mode="repeat", command=""),
                          node("consumer", (1, 0, 0), conditional=True)])
        self.assertEqual(report["static_budget"]["nonempty_commands"], 1)
        self.assertEqual(report["static_budget"]["empty_connectors"], 1)
        self.assertEqual(report["condition_dependencies"][0]["source_command_status"], "empty_connector_success_unknown")

    def test_large_graph_does_not_recurse(self):
        count = 6000
        report = analyze([node(str(i), (i, 0, 0), mode="repeat" if i == 0 else "chain") for i in range(count)])
        self.assertEqual(len(report["propagation_edges"]), count - 1)
        self.assertEqual(report["unreachable_nodes"], [])
        self.assertEqual(report["static_budget"]["per_entry_distinct_potential_visits"][0]["blocks"], count)

    def test_multiple_entries_share_tail_without_double_counting_distinct_nodes(self):
        report = analyze([node("h1", (-1, 0, 0), 5, "impulse"),
                          node("h2", (0, 0, -1), 3, "repeat", conditional=True),
                          node("joint", (0, 0, 0), 5), node("tail", (1, 0, 0), 5)])
        self.assertEqual(report["unreachable_nodes"], [])
        self.assertEqual(report["static_budget"]["reachable_distinct_blocks"], 4)
        self.assertEqual(report["static_budget"]["per_entry_distinct_potential_visits"],
                         [{"node": "h1", "blocks": 3}, {"node": "h2", "blocks": 3}])
        self.assertEqual(report["merges"], [{"node": "joint", "incoming": ["h1", "h2"]}])

    def test_unreachable_chain_cycle_has_no_implicit_entry(self):
        report = analyze([node("a", (0, 0, 0), 5), node("b", (1, 0, 0), 4)])
        self.assertEqual(report["independent_entries"], [])
        self.assertEqual(report["unreachable_nodes"], ["a", "b"])
        self.assertEqual(report["cycles"], [["a", "b"]])


class InputAndBudgetTests(unittest.TestCase):
    def test_dynamic_commands_and_unknown_expansion(self):
        report = analyze([node("set", (0, 0, 0), mode="repeat", command="execute as @e at @s run setblock ~ ~ ~ air"),
                          node("clone", (1, 0, 0), command="clone 0 0 0 1 1 1 5 5 5"),
                          node("text", (2, 0, 0), command='tellraw @a {"rawtext":[{"text":"run clone @e"}]}')])
        self.assertEqual([item["operation"] for item in report["dynamic_points"]], ["setblock", "clone"])
        self.assertEqual(report["static_budget"]["selector_occurrences"], 3)
        self.assertEqual(report["static_budget"]["selector_expansion"], "unknown")
        self.assertIsNone(report["static_budget"]["runtime_ms"])
        self.assertIsNone(report["static_budget"]["per_tick_command_executions"])
        self.assertEqual(report["in_game"], "not_run")

    def test_legacy_dynamic_candidate_is_retained_for_review(self):
        report = analyze([node("legacy", (0, 0, 0), command="execute @e ~ ~ ~ setblock ~ ~ ~ air")])
        self.assertEqual(report["dynamic_points"], [])
        self.assertIn("setblock", report["static_budget"]["unparsed_or_ambiguous_commands"][0]["reason"])

    def test_required_fields_types_duplicates_and_input_edges_rejected(self):
        good = node("x", (0, 0, 0))
        invalid_nodes = [None, {}, {**good, "pos": [True, 0, 0]}, {**good, "facing": True},
                         {**good, "facing": 6}, {**good, "mode": []}, {**good, "conditional": 1},
                         {**good, "command": None}, {**good, "auto": 1}, {**good, "delay": -1},
                         {**good, "id": ""}, {**good, "metadata": []}]
        for value in invalid_nodes:
            with self.subTest(value=value), self.assertRaises(graph.GraphError):
                graph.normalize_graph({"nodes": [value]})
        for value in (None, [], {"nodes": None}, {"nodes": [], "schema": "wrong"},
                      {"nodes": [], "edges": []}, {"nodes": [good, good]},
                      {"nodes": [good, {**good, "id": "other"}]}):
            with self.subTest(value=value), self.assertRaises(graph.GraphError):
                graph.normalize_graph(value)

    def test_unknown_metadata_retained_missing_metadata_reported(self):
        normalized = graph.normalize_graph({"nodes": [node("x", (0, 0, 0), facing="east", arbitrary="keep")],
                                            "metadata": {"target": "unspecified"}, "other": [7]})
        self.assertEqual(normalized["nodes"][0]["facing"], 5)
        self.assertEqual(normalized["nodes"][0]["metadata"]["input_extra"]["arbitrary"], "keep")
        self.assertEqual(normalized["metadata"]["input_extra"], {"other": [7]})
        self.assertIn("auto", normalized["missing_metadata"][0]["fields"])
        self.assertIsNone(normalized["nodes"][0]["auto"])

    def test_delays_and_redstone_do_not_invent_reachability_or_timing(self):
        report = analyze([node("h", (0, 0, 0), mode="repeat", auto=False, powered=False, delay=90),
                          node("c", (1, 0, 0), auto=False, conditional=True, delay=3)])
        self.assertEqual(report["unreachable_nodes"], [])
        self.assertEqual(report["independent_entries"][0]["delay"], 90)
        self.assertIsNone(report["static_budget"]["per_tick_command_executions"])


class CodecAndCliTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)

    def invoke(self, args):
        out, error = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(error):
            status = graph.main(args)
        return status, out.getvalue(), error.getvalue()

    def test_real_minimal_mcstructure_readback_hash_and_metadata(self):
        path = self.folder / "minimal.mcstructure"
        raw = dumps_nbt(minimal_structure(), "ProbeRoot")
        path.write_bytes(raw)
        report = graph.analyze_graph(graph.load_graph(path))
        self.assertEqual(report["source"]["sha256"], hashlib.sha256(raw).hexdigest())
        self.assertEqual(path.read_bytes(), raw)
        self.assertEqual(report["source_metadata"]["root_name"], "ProbeRoot")
        self.assertEqual(report["source_metadata"]["origin"], [100, 64, -30])
        self.assertEqual(report["source_metadata"]["root_fields"]["CustomRoot"], "retained")
        self.assertEqual(report["nodes"][0]["metadata"]["block_entity"]["CustomProbe"], 2**48)
        self.assertEqual(report["propagation_edges"], [{"from": "0,0,0", "to": "1,0,0"}])
        self.assertEqual(report["condition_dependencies"][0]["source"], "0,0,0")
        self.assertTrue(any("TickDelay" in item["fields"] for item in report["missing_metadata"]))
        self.assertTrue(any(item["code"] == "conditional-metadata-disagreement" for item in report["review_points"]))
        self.assertIsNone(report["nodes"][0]["delay"])

    def test_real_mcstructure_without_command_blocks(self):
        path = self.folder / "empty.mcstructure"
        path.write_bytes(dumps_nbt(minimal_structure(False)))
        report = graph.analyze_graph(graph.load_graph(path))
        self.assertEqual(report["nodes"], [])
        self.assertEqual(report["static_budget"]["command_blocks"], 0)

    def test_nbt_entities_are_separate_from_block_entities(self):
        root = minimal_structure(False)
        root.value["structure"].value["entities"] = list_tag(COMPOUND, [
            {"Command": Tag(STRING, "setblock 0 0 0 air"), "id": Tag(STRING, "ProbeEntity")}
        ])
        path = self.folder / "entities.mcstructure"
        path.write_bytes(dumps_nbt(root))
        report = graph.analyze_graph(graph.load_graph(path))
        self.assertEqual(report["nodes"], [])
        self.assertEqual(report["dynamic_points"], [])
        self.assertEqual(report["source_metadata"]["entity_count"], 1)
        self.assertEqual(report["source_metadata"]["structure_fields"]["entities"][0]["Command"], "setblock 0 0 0 air")

    def test_json_stdout_out_alias_file_and_hash(self):
        path = self.folder / "graph.json"
        raw = json.dumps({"schema": graph.SCHEMA, "nodes": [node("h", (0, 0, 0), mode="impulse")]}).encode()
        path.write_bytes(raw)
        for args in ([str(path)], [str(path), "--json", "-"]):
            status, output, error = self.invoke(args)
            self.assertEqual((status, error), (0, ""))
            self.assertEqual(json.loads(output)["source"]["sha256"], hashlib.sha256(raw).hexdigest())
        for flag in ("--json", "--out"):
            destination = self.folder / "reports" / (flag[2:] + ".json")
            status, output, error = self.invoke([str(path), flag, str(destination)])
            self.assertEqual((status, error), (0, ""))
            self.assertEqual(json.loads(output)["report"], str(destination))
            self.assertEqual(json.loads(destination.read_text())["evidence_layer"], "STATIC")

    def test_schema_cli(self):
        status, output, error = self.invoke(["--schema"])
        self.assertEqual((status, error), (0, ""))
        self.assertEqual(json.loads(output)["schema"], graph.SCHEMA)

    def test_bad_json_nonfinite_duplicate_keys_and_truncated_nbt(self):
        for filename, raw in (("a.json", b'{"nodes":'), ("b.json", b'{"nodes":[],"x":NaN}'),
                              ("c.json", b'{"nodes":[],"nodes":[]}'), ("bad.mcstructure", b'\x0a\x00')):
            with self.subTest(filename=filename):
                path = self.folder / filename
                path.write_bytes(raw)
                status, output, error = self.invoke([str(path)])
                self.assertEqual((status, output), (1, ""))
                self.assertTrue(error.startswith("error:"))

    def test_bad_structure_missing_essential_metadata_fails_without_repair(self):
        root = minimal_structure()
        del root.value["structure"].value["palette"].value["default"].value["block_position_data"].value["0"].value["block_entity_data"].value["Command"]
        path = self.folder / "missing.mcstructure"
        raw = dumps_nbt(root)
        path.write_bytes(raw)
        status, _, error = self.invoke([str(path)])
        self.assertEqual(status, 1)
        self.assertIn("Command", error)
        self.assertEqual(path.read_bytes(), raw)

    def test_never_overwrites_source_and_missing_input_errors(self):
        path = self.folder / "graph.json"
        raw = b'{"nodes":[]}'
        path.write_bytes(raw)
        status, _, error = self.invoke([str(path), "--json", str(path)])
        self.assertEqual(status, 1)
        self.assertIn("overwrite", error)
        self.assertEqual(path.read_bytes(), raw)
        status, _, _ = self.invoke([str(self.folder / "absent.json")])
        self.assertEqual(status, 1)
        wrong = self.folder / "wrong.txt"
        wrong.write_text("{}")
        status, _, error = self.invoke([str(wrong)])
        self.assertEqual(status, 1)
        self.assertIn(".json", error)


if __name__ == "__main__":
    unittest.main(verbosity=2)
