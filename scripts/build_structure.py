#!/usr/bin/env python3
"""Build independent Bedrock command-block chains directly as .mcstructure.

JSON spec: target={edition:'bedrock',version,palette_version,command_version};
chains=[{id,head:{kind:'impulse'|'repeat',redstone:'needs_redstone'|
'always_active'},commands:[string|{command,conditional,delay,track_output,...}],
button:false}]. Commands include the head's first command. Version integers
must come from a compatible real structure or documented target; no mcworld or
behavior pack is synthesized. Run --example for the full shape, then fill target.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any

from structure_io import BYTE, INT, LONG, STRING, LIST, COMPOUND, Tag, NBTError, compound, list_tag, dumps_nbt, loads_nbt, validate_structure

DIRS = {0: (0, -1, 0), 1: (0, 1, 0), 2: (0, 0, -1), 3: (0, 0, 1), 4: (-1, 0, 0), 5: (1, 0, 0)}
FACING_NAMES = {0: "down", 1: "up", 2: "north", 3: "south", 4: "west", 5: "east"}
BLOCK_NAMES = {"impulse": "minecraft:command_block", "repeat": "minecraft:repeating_command_block", "chain": "minecraft:chain_command_block"}


class SpecError(ValueError):
    pass


def integer(value: Any, label: str, low: int = 0, high: int = 2**31 - 1) -> int:
    if type(value) is not int or not low <= value <= high:
        raise SpecError(f"{label} must be an integer in {low}..{high}")
    return value


def flag(value: Any, label: str) -> bool:
    if type(value) is not bool:
        raise SpecError(f"{label} must be true or false")
    return value


def text(value: Any, label: str, *, nonempty: bool = False) -> str:
    if not isinstance(value, str) or "\0" in value or (nonempty and not value.strip()):
        raise SpecError(f"{label} must be a {'nonempty ' if nonempty else ''}string without NUL")
    if len(value.encode("utf-8")) > 65535:
        raise SpecError(f"{label} exceeds the NBT UTF-8 string limit")
    return value


def vector(value: Any, label: str, *, positive: bool = False) -> list[int]:
    if not isinstance(value, list) or len(value) != 3:
        raise SpecError(f"{label} must be [x,y,z]")
    return [integer(v, label, 1 if positive else -(2**31), 2**31 - 1) for v in value]


def command_item(value: Any, label: str) -> dict[str, Any]:
    item = {"command": value} if isinstance(value, str) else value
    if not isinstance(item, dict):
        raise SpecError(f"{label} must be a command string or object")
    allowed = {"command", "conditional", "delay", "track_output", "custom_name", "execute_on_first_tick", "redstone"}
    unknown = set(item) - allowed
    if unknown:
        raise SpecError(f"{label}: unknown fields {sorted(unknown)}")
    cmd = text(item.get("command"), label + ".command", nonempty=True)
    if cmd != cmd.strip() or cmd.startswith("/") or "\n" in cmd or "\r" in cmd:
        raise SpecError(f"{label}.command must be one trimmed command without a leading slash")
    redstone = item.get("redstone", "always_active")
    if redstone not in ("always_active", "needs_redstone"):
        raise SpecError(f"{label}.redstone is invalid")
    return {"command": cmd, "conditional": flag(item.get("conditional", False), label + ".conditional"),
            "delay": integer(item.get("delay", 0), label + ".delay"),
            "track_output": flag(item.get("track_output", True), label + ".track_output"),
            "custom_name": text(item.get("custom_name", ""), label + ".custom_name"),
            "execute_on_first_tick": flag(item.get("execute_on_first_tick", True), label + ".execute_on_first_tick"),
            "redstone": redstone}


def snake(count: int, width: int, start: list[int]) -> list[tuple[int, int, int]]:
    ox, oy, oz = start
    return [(ox + (i % width if (i // width) % 2 == 0 else width - 1 - i % width), oy, oz + i // width)
            for i in range(count)]


def snake_layers(count: int, width: int, depth: int, start: list[int]) -> list[tuple[int, int, int]]:
    """Lay a continuous chain through full x/z planes, then rise one layer.

    Each plane is a 2-D serpentine. Alternate the next plane's traversal so
    its first cell is directly above the previous plane's final cell.
    """
    if count < 0 or width < 1 or depth < 1 or width * depth % 2:
        raise SpecError("layered snake requires positive width/depth and an even plane area")
    ox, oy, oz = start
    plane = [(ox + (x if z % 2 == 0 else width - 1 - x), oy, oz + z)
             for z in range(depth) for x in range(width)]
    points: list[tuple[int, int, int]] = []
    for i in range(count):
        layer, offset = divmod(i, len(plane))
        index = offset if layer % 2 == 0 else len(plane) - 1 - offset
        px, _, pz = plane[index]
        points.append((px, oy + layer, pz))
    return points


def _be(record: dict[str, Any], version: int) -> Tag:
    # Bedrock structure import relocates block entities; local coordinates match
    # their block_position_data index. The root origin records source metadata.
    x, y, z = record["pos"]
    return compound({
        "id": Tag(STRING, "CommandBlock"), "x": Tag(INT, x), "y": Tag(INT, y), "z": Tag(INT, z),
        "Command": Tag(STRING, record["command"]), "CustomName": Tag(STRING, record["custom_name"]),
        "auto": Tag(BYTE, int(record["redstone"] == "always_active")),
        "conditionalMode": Tag(BYTE, int(record["conditional"])), "conditionMet": Tag(BYTE, 0),
        "ExecuteOnFirstTick": Tag(BYTE, int(record["execute_on_first_tick"])),
        "TickDelay": Tag(INT, record["delay"]), "TrackOutput": Tag(BYTE, int(record["track_output"])),
        "LastOutput": Tag(STRING, ""), "LastOutputParams": list_tag(STRING, []),
        "LastExecution": Tag(LONG, 0), "SuccessCount": Tag(INT, 0), "powered": Tag(BYTE, 0),
        "Version": Tag(INT, version), "isMovable": Tag(BYTE, 1),
    })


def build(spec: dict[str, Any]) -> tuple[Tag, dict[str, Any]]:
    if not isinstance(spec, dict):
        raise SpecError("spec must be an object")
    target = spec.get("target")
    if not isinstance(target, dict) or target.get("edition") != "bedrock":
        raise SpecError("target.edition must explicitly be 'bedrock'")
    text(target.get("version"), "target.version", nonempty=True)
    pv = integer(target.get("palette_version"), "target.palette_version", 1)
    cv = integer(target.get("command_version"), "target.command_version", 0)
    layout = spec.get("layout", {})
    if not isinstance(layout, dict):
        raise SpecError("layout must be an object")
    width = integer(layout.get("row_width", 16), "layout.row_width", 1, 1024)
    gap = integer(layout.get("chain_gap", 2), "layout.chain_gap", 1, 1024)
    max_size = vector(layout.get("max_size", [64, 100, 64]), "layout.max_size", positive=True)
    world_origin = vector(layout.get("world_origin", [0, 0, 0]), "layout.world_origin")
    chains = spec.get("chains")
    if not isinstance(chains, list) or not chains:
        raise SpecError("chains must be a nonempty list")
    placed: dict[tuple[int, int, int], dict[str, Any]] = {}
    chain_records, records, ids = [], [], set()
    next_z = 0

    def place(pos: tuple[int, int, int], block: dict[str, Any]) -> None:
        if any(type(v) is not int or v < 0 for v in pos):
            raise SpecError(f"negative or invalid local position {pos}")
        if pos in placed:
            raise SpecError(f"overlapping block at {pos}")
        if any(pos[i] >= max_size[i] for i in range(3)):
            raise SpecError(f"block {pos} exceeds configured max_size {max_size}; increase budget or split")
        placed[pos] = block

    for ci, chain in enumerate(chains):
        if not isinstance(chain, dict):
            raise SpecError(f"chains[{ci}] must be an object")
        cid = text(chain.get("id"), f"chains[{ci}].id", nonempty=True)
        if not re.fullmatch(r"[a-z][a-z0-9_-]{0,63}", cid) or cid in ids:
            raise SpecError(f"invalid or duplicate chain id {cid!r}")
        ids.add(cid)
        head = chain.get("head")
        if not isinstance(head, dict) or head.get("kind") not in ("impulse", "repeat"):
            raise SpecError(f"{cid}.head.kind must explicitly be impulse or repeat")
        if set(head) - {"kind", "redstone", "delay", "execute_on_first_tick", "track_output"}:
            raise SpecError(f"{cid}.head has unknown fields")
        if head.get("redstone") not in ("always_active", "needs_redstone"):
            raise SpecError(f"{cid}.head.redstone must explicitly be always_active or needs_redstone")
        commands = chain.get("commands")
        if not isinstance(commands, list) or not commands:
            raise SpecError(f"{cid}.commands must be a nonempty list (includes head command)")
        cw = integer(chain.get("row_width", width), cid + ".row_width", 1, 1024)
        start = vector(chain.get("start", [0, 0, next_z]), cid + ".start")
        if "layer_depth" in chain:
            depth = integer(chain["layer_depth"], cid + ".layer_depth", 1, 1024)
            if cw * depth % 2:
                raise SpecError(f"{cid}: layered row_width * layer_depth must be even")
            positions = snake_layers(len(commands), cw, depth, start)
        else:
            positions = snake(len(commands), cw, start)
        facings = []
        for i, pos in enumerate(positions):
            if i + 1 == len(positions):
                final_item = commands[i]
                final_conditional = isinstance(final_item, dict) and final_item.get("conditional", False)
                if final_conditional and i:
                    delta = tuple(pos[j] - positions[i - 1][j] for j in range(3))
                    facings.append(next(fd for fd, direction in DIRS.items() if direction == delta))
                else:
                    facings.append(1)
            else:
                delta = tuple(positions[i + 1][j] - pos[j] for j in range(3))
                facings.append(next(fd for fd, direction in DIRS.items() if direction == delta))
        for i, (value, pos, fd) in enumerate(zip(commands, positions, facings)):
            item = command_item(value, f"{cid}.commands[{i}]")
            if i == 0:
                if item["conditional"]:
                    raise SpecError(f"{cid}: conditional head requires external context and is unsupported by this builder")
                item["redstone"] = head["redstone"]
                for key in ("delay", "execute_on_first_tick", "track_output"):
                    if key in head:
                        if key == "delay":
                            item[key] = integer(head[key], cid + ".head.delay")
                        else:
                            item[key] = flag(head[key], cid + ".head." + key)
            elif item["conditional"]:
                behind = tuple(pos[j] - DIRS[fd][j] for j in range(3))
                if behind != positions[i - 1]:
                    raise SpecError(f"{cid}[{i}]: conditional block at a turn/terminal would inspect a different predecessor; adjust row_width or make the condition explicit in execute")
            record = {**item, "id": f"{cid}.{i}", "chain": cid, "pos": list(pos),
                      "kind": head["kind"] if i == 0 else "chain", "facing": FACING_NAMES[fd], "facing_direction": fd}
            if not record["custom_name"]:
                record["custom_name"] = record["id"]
            place(pos, {"name": BLOCK_NAMES[record["kind"]],
                        "states": {"facing_direction": Tag(INT, fd), "conditional_bit": Tag(BYTE, int(item["conditional"]))},
                        "block_entity": _be(record, cv)})
            records.append(record)
        button = flag(chain.get("button", False), cid + ".button")
        button_pos: list[int] | None = None
        button_facing: int | None = None
        if button:
            if head["redstone"] != "needs_redstone":
                raise SpecError(f"{cid}: a button requires a needs_redstone head")
            offset = vector(chain.get("button_offset", [0, 1, 0]), cid + ".button_offset")
            if any(v < -1 or v > 1 for v in offset) or sum(abs(v) for v in offset) != 1:
                raise SpecError(f"{cid}.button_offset must be one block away from the command head")
            direction = {v: fd for fd, v in DIRS.items()}.get(tuple(offset))
            button_facing = integer(chain.get("button_facing_direction", direction),
                                    cid + ".button_facing_direction", 0, 5)
            if button_facing != direction:
                raise SpecError(f"{cid}.button_facing_direction must face away from its command-block support")
            bp = tuple(positions[0][j] + offset[j] for j in range(3))
            button_pos = list(bp)
            place(bp, {"name": "minecraft:wooden_button", "states": {
                "facing_direction": Tag(INT, button_facing), "button_pressed_bit": Tag(BYTE, 0)}})
        chain_records.append({"id": cid, "head": list(positions[0]), "tail": list(positions[-1]),
                              "commands": len(commands), "button": button,
                              "button_pos": button_pos, "button_facing_direction": button_facing})
        # Explicitly placed/3-D chains occupy their own reserved volume and do
        # not advance the automatic flat-chain allocator.
        if "start" not in chain:
            next_z = max(next_z, max(p[2] for p in positions) + 1 + gap)
    # No terminal may accidentally feed another chain after explicit placement.
    command_positions = {tuple(r["pos"]) for r in records}
    for chain in chain_records:
        tail = tuple(chain["tail"])
        tail_record = next(r for r in reversed(records) if r["chain"] == chain["id"])
        direction = DIRS[tail_record["facing_direction"]]
        if tuple(tail[j] + direction[j] for j in range(3)) in command_positions:
            raise SpecError(f"{chain['id']}: terminal would feed another command block")
    sx, sy, sz = [max(p[i] for p in placed) + 1 for i in range(3)]
    volume = sx * sy * sz
    if volume > 4_000_000:
        raise SpecError("structure volume exceeds tool memory budget 4000000")
    indices, position_data = [-1] * volume, {}
    palette, palette_keys = [], {}
    for pos, block in sorted(placed.items()):
        key = (block["name"], tuple((k, v.type, v.value) for k, v in sorted(block["states"].items())))
        if key not in palette_keys:
            palette_keys[key] = len(palette)
            palette.append({"name": Tag(STRING, block["name"]), "states": compound(block["states"]), "version": Tag(INT, pv)})
        index = pos[0] * sy * sz + pos[1] * sz + pos[2]
        indices[index] = palette_keys[key]
        if "block_entity" in block:
            position_data[str(index)] = compound({"block_entity_data": block["block_entity"]})
    root = compound({
        "format_version": Tag(INT, 1), "size": list_tag(INT, [sx, sy, sz]),
        "structure_world_origin": list_tag(INT, world_origin),
        "structure": compound({
            "block_indices": list_tag(LIST, [(INT, indices), (INT, [-1] * volume)]),
            "entities": list_tag(COMPOUND, []),
            "palette": compound({"default": compound({
                "block_palette": list_tag(COMPOUND, palette), "block_position_data": compound(position_data)})}),
        }),
    })
    validate_structure(root)
    manifest = {"name": spec.get("name", "command-system"), "target": target,
                "size": [sx, sy, sz], "world_origin": world_origin, "layout": {"row_width": width, "chain_gap": gap, "max_size": max_size},
                "chains": chain_records, "blocks": records,
                "verification": {"binary_readback": False, "in_game": "not_run"},
                "notes": ["palette_version and command_version are caller-supplied compatibility values", "Only file structure is verified; game command grammar and runtime effects require target-game tests."]}
    return root, manifest


EXAMPLE = {
    "name": "fill-target-before-building",
    "target": {"edition": "bedrock", "version": "REPLACE_WITH_TARGET", "palette_version": None, "command_version": None},
    "layout": {"row_width": 16, "chain_gap": 2, "max_size": [64, 100, 64], "world_origin": [0, 0, 0]},
    "chains": [{"id": "init", "head": {"kind": "impulse", "redstone": "needs_redstone", "execute_on_first_tick": True},
                "button": True, "commands": ["scoreboard objectives add demo dummy", "scoreboard players set @p demo 1"]},
               {"id": "clock", "head": {"kind": "repeat", "redstone": "always_active", "delay": 0},
                "commands": [{"command": "scoreboard players add @a demo 0", "track_output": True}]}],
}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", nargs="?", type=Path)
    parser.add_argument("--out", type=Path, help="output .mcstructure (required unless --example)")
    parser.add_argument("--manifest", type=Path, help="defaults to <out>.manifest.json")
    parser.add_argument("--example", action="store_true", help="print a template; target version integers must be supplied")
    args = parser.parse_args()
    if args.example:
        print(json.dumps(EXAMPLE, ensure_ascii=False, indent=2))
        return 0
    if args.spec is None or args.out is None:
        parser.error("provide spec and --out, or use --example")
    try:
        data = args.spec.read_bytes()
        spec = json.loads(data.decode("utf-8-sig"))
        root, manifest = build(spec)
        blob = dumps_nbt(root)
        _, readback = loads_nbt(blob)
        if readback != root:
            raise NBTError("typed NBT roundtrip mismatch")
        validate_structure(readback)
        manifest["verification"]["binary_readback"] = True
        manifest["source_sha256"] = hashlib.sha256(data).hexdigest()
        manifest["output_sha256"] = hashlib.sha256(blob).hexdigest()
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_bytes(blob)
        mp = args.manifest or args.out.with_suffix(args.out.suffix + ".manifest.json")
        mp.parent.mkdir(parents=True, exist_ok=True)
        mp.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({"out": str(args.out), "manifest": str(mp), "size": manifest["size"], "command_blocks": len(manifest["blocks"]), "binary_readback": True, "in_game": "not_run"}, ensure_ascii=False))
        return 0
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"error: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
