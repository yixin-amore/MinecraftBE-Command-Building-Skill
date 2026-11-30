#!/usr/bin/env python3
"""Regression tests for opt-in layered command-chain placement."""
from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("build_structure", HERE / "build_structure.py")
builder = importlib.util.module_from_spec(spec)
assert spec and spec.loader
spec.loader.exec_module(builder)


class LayeredSnakeTests(unittest.TestCase):
    def test_path_is_contiguous_across_rows_and_layers(self):
        points = builder.snake_layers(4 * 3 * 4 + 5, 4, 3, [0, 0, 0])
        for a, b in zip(points, points[1:]):
            self.assertEqual(sum(abs(a[i] - b[i]) for i in range(3)), 1, (a, b))
        self.assertEqual(points[12], (3, 1, 2))

    def test_layered_structure_accepts_conditional_layer_seam(self):
        commands = [
            {"command": "say head", "conditional": False},
            {"command": "say 1"}, {"command": "say 2"}, {"command": "say 3"},
            {"command": "say layer", "conditional": True},
        ]
        value = {
            "target": {"edition": "bedrock", "version": "test", "palette_version": 1, "command_version": 0},
            "layout": {"max_size": [4, 4, 4]},
            "chains": [{"id": "seam", "head": {"kind": "impulse", "redstone": "needs_redstone"},
                        "start": [0, 0, 0], "row_width": 2, "layer_depth": 2,
                        "commands": commands}],
        }
        _, manifest = builder.build(value)
        self.assertEqual(manifest["blocks"][-1]["pos"], [0, 1, 1])

    def test_large_chain_spans_layers_without_exceeding_xz_plane(self):
        points = builder.snake_layers(4100, 64, 64, [0, 2, 0])
        self.assertEqual(max(p[0] for p in points), 63)
        self.assertEqual(min(p[0] for p in points), 0)
        self.assertEqual(max(p[2] for p in points), 63)
        self.assertEqual(max(p[1] for p in points), 3)
        self.assertEqual(points[4095], (0, 2, 63))
        self.assertEqual(points[4096], (0, 3, 63))

    def test_button_can_be_attached_to_side_of_layered_impulse_head(self):
        value = {
            "target": {"edition": "bedrock", "version": "test", "palette_version": 1, "command_version": 0},
            "layout": {"max_size": [4, 3, 4]},
            "chains": [{"id": "side_button", "head": {"kind": "impulse", "redstone": "needs_redstone"},
                        "button": True, "button_offset": [-1, 0, 0], "button_facing_direction": 4,
                        "start": [1, 0, 0], "row_width": 2, "layer_depth": 2,
                        "commands": ["say head", "say 1", "say 2", "say 3", "say 4", "say 5", "say 6", "say 7"]}],
        }
        root, manifest = builder.build(value)
        record = manifest["chains"][0]
        self.assertEqual(record["head"], [1, 0, 0])
        self.assertEqual(record["button_pos"], [0, 0, 0])
        self.assertEqual(record["button_facing_direction"], 4)

    def test_button_collision_with_command_block_is_rejected(self):
        value = {
            "target": {"edition": "bedrock", "version": "test", "palette_version": 1, "command_version": 0},
            "layout": {"max_size": [4, 4, 4]},
            "chains": [{"id": "collision", "head": {"kind": "impulse", "redstone": "needs_redstone"},
                        "button": True, "button_offset": [0, 1, 0],
                        "start": [0, 0, 0], "row_width": 2, "layer_depth": 2,
                        "commands": ["say head", "say 1", "say 2", "say 3", "say 4", "say 5", "say 6", "say 7"]}],
        }
        with self.assertRaises(builder.SpecError):
            builder.build(value)


if __name__ == "__main__":
    unittest.main(verbosity=2)
