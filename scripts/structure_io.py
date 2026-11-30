#!/usr/bin/env python3
"""Typed little-endian NBT and Bedrock .mcstructure inspection (stdlib only).

All 12 NBT payload types are preserved. This is a file codec, not a Minecraft
command parser or proof that a particular palette/version works in a game.
"""
from __future__ import annotations

import argparse
import json
import math
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Any

END, BYTE, SHORT, INT, LONG, FLOAT, DOUBLE, BYTE_ARRAY, STRING, LIST, COMPOUND, INT_ARRAY, LONG_ARRAY = range(13)
NAMES = ["end", "byte", "short", "int", "long", "float", "double", "byte_array", "string", "list", "compound", "int_array", "long_array"]
SCALARS = {BYTE: "b", SHORT: "h", INT: "i", LONG: "q", FLOAT: "f", DOUBLE: "d"}
COMMAND_BLOCKS = {"minecraft:command_block", "minecraft:repeating_command_block", "minecraft:chain_command_block"}


class NBTError(ValueError):
    """Invalid, truncated, excessive, or unsupported NBT input."""


@dataclass(eq=True)
class Tag:
    type: int
    value: Any


def compound(value: dict[str, Tag]) -> Tag:
    return Tag(COMPOUND, value)


def list_tag(element_type: int, values: list[Any]) -> Tag:
    """List values are raw payloads; compound payloads are dict[str, Tag]."""
    return Tag(LIST, (element_type, values))


def plain(tag: Tag) -> Any:
    if tag.type == COMPOUND:
        return {k: plain(v) for k, v in tag.value.items()}
    if tag.type == LIST:
        et, values = tag.value
        return [plain(Tag(et, v)) for v in values]
    if tag.type == BYTE_ARRAY:
        return list(tag.value)
    return tag.value


class _Reader:
    def __init__(self, data: bytes, max_collection: int, max_depth: int):
        self.data, self.offset = data, 0
        self.max_collection, self.max_depth = max_collection, max_depth
        self.nodes = 0

    def take(self, count: int) -> bytes:
        if count < 0 or self.offset + count > len(self.data):
            raise NBTError(f"truncated payload at byte {self.offset}, requested {count}")
        result = self.data[self.offset:self.offset + count]
        self.offset += count
        return result

    def number(self, fmt: str) -> Any:
        return struct.unpack("<" + fmt, self.take(struct.calcsize("<" + fmt)))[0]

    def string(self) -> str:
        size = self.number("H")
        try:
            return self.take(size).decode("utf-8")
        except UnicodeDecodeError as exc:
            raise NBTError("invalid UTF-8 NBT string") from exc

    def count(self) -> int:
        count = self.number("i")
        if not 0 <= count <= self.max_collection:
            raise NBTError(f"collection length {count} is outside 0..{self.max_collection}")
        return count

    def payload(self, kind: int, depth: int = 0) -> Any:
        self.nodes += 1
        if depth > self.max_depth or self.nodes > self.max_collection * 4:
            raise NBTError("NBT nesting/node budget exceeded")
        if kind in SCALARS:
            return self.number(SCALARS[kind])
        if kind == STRING:
            return self.string()
        if kind == BYTE_ARRAY:
            return self.take(self.count())
        if kind in (INT_ARRAY, LONG_ARRAY):
            count = self.count()
            width, fmt = (4, "i") if kind == INT_ARRAY else (8, "q")
            raw = self.take(count * width)
            return list(struct.unpack("<" + fmt * count, raw))
        if kind == LIST:
            et, count = self.number("B"), self.count()
            if not 0 <= et <= LONG_ARRAY or (et == END and count):
                raise NBTError(f"invalid list element type {et} or nonempty END list")
            return et, [self.payload(et, depth + 1) for _ in range(count)]
        if kind == COMPOUND:
            result = {}
            while True:
                child_type = self.number("B")
                if child_type == END:
                    return result
                if not 1 <= child_type <= LONG_ARRAY:
                    raise NBTError(f"invalid tag type {child_type}")
                name = self.string()
                if name in result:
                    raise NBTError(f"duplicate compound key {name!r}")
                result[name] = Tag(child_type, self.payload(child_type, depth + 1))
        raise NBTError(f"invalid payload type {kind}")


def loads_nbt(data: bytes, *, max_bytes: int = 64 * 1024 * 1024,
              max_collection: int = 4_000_000, max_depth: int = 64) -> tuple[str, Tag]:
    if not isinstance(data, bytes) or len(data) > max_bytes:
        raise NBTError("NBT byte budget exceeded or input is not bytes")
    reader = _Reader(data, max_collection, max_depth)
    kind = reader.number("B")
    if kind != COMPOUND:
        raise NBTError("expected an uncompressed little-endian named compound root")
    name = reader.string()
    result = Tag(kind, reader.payload(kind))
    if reader.offset != len(data):
        raise NBTError(f"trailing bytes after NBT root: {len(data) - reader.offset}")
    return name, result


def _string(value: str) -> bytes:
    if not isinstance(value, str):
        raise NBTError("NBT string value must be str")
    data = value.encode("utf-8")
    if len(data) > 65535:
        raise NBTError("NBT UTF-8 string exceeds 65535 bytes")
    return struct.pack("<H", len(data)) + data


def _payload(kind: int, value: Any, depth: int = 0) -> bytes:
    if depth > 64:
        raise NBTError("NBT nesting budget exceeded")
    try:
        if kind in SCALARS:
            if kind in (BYTE, SHORT, INT, LONG) and (isinstance(value, bool) or not isinstance(value, int)):
                raise NBTError("integer NBT payload must be int, not bool")
            if kind in (FLOAT, DOUBLE) and (not isinstance(value, (int, float)) or not math.isfinite(value)):
                raise NBTError("floating NBT payload must be finite")
            return struct.pack("<" + SCALARS[kind], value)
        if kind == STRING:
            return _string(value)
        if kind == BYTE_ARRAY:
            raw = bytes(value)
            return struct.pack("<i", len(raw)) + raw
        if kind in (INT_ARRAY, LONG_ARRAY):
            if any(isinstance(v, bool) or not isinstance(v, int) for v in value):
                raise NBTError("integer array must contain integers")
            fmt = "i" if kind == INT_ARRAY else "q"
            return struct.pack("<i", len(value)) + struct.pack("<" + fmt * len(value), *value)
        if kind == LIST:
            et, values = value
            if not isinstance(et, int) or not 0 <= et <= LONG_ARRAY or (et == END and values):
                raise NBTError("invalid list element type or nonempty END list")
            return bytes([et]) + struct.pack("<i", len(values)) + b"".join(_payload(et, v, depth + 1) for v in values)
        if kind == COMPOUND:
            result = bytearray()
            if not isinstance(value, dict):
                raise NBTError("compound payload must be dict[str, Tag]")
            for name, child in value.items():
                if not isinstance(child, Tag) or not 1 <= child.type <= LONG_ARRAY:
                    raise NBTError(f"invalid named tag {name!r}")
                result += bytes([child.type]) + _string(name) + _payload(child.type, child.value, depth + 1)
            return bytes(result) + b"\0"
    except (struct.error, OverflowError, TypeError) as exc:
        raise NBTError(f"invalid {NAMES[kind] if 0 <= kind <= 12 else kind} payload: {exc}") from exc
    raise NBTError(f"invalid payload type {kind}")


def dumps_nbt(root: Tag, name: str = "") -> bytes:
    if not isinstance(root, Tag) or root.type != COMPOUND:
        raise NBTError("root must be a compound Tag")
    return bytes([COMPOUND]) + _string(name) + _payload(COMPOUND, root.value)


def load_nbt(path: str | Path, **limits: Any) -> tuple[str, Tag]:
    path = Path(path)
    if path.stat().st_size > limits.get("max_bytes", 64 * 1024 * 1024):
        raise NBTError("NBT file byte budget exceeded")
    return loads_nbt(path.read_bytes(), **limits)


def write_nbt(path: str | Path, root: Tag, name: str = "") -> None:
    Path(path).write_bytes(dumps_nbt(root, name))


def _require_tag(parent: dict[str, Tag], key: str, kind: int) -> Tag:
    result = parent.get(key)
    if not isinstance(result, Tag) or result.type != kind:
        raise NBTError(f"expected {key!r} to be {NAMES[kind]}")
    return result


def validate_structure(root: Tag, *, max_volume: int = 4_000_000) -> dict[str, Any]:
    """Validate file shape/index bounds and return an inspection summary.

    Does not reject legal tags/conditional chains or infer game syntax support.
    Coordinates in returned block records are local x,y,z.
    """
    if root.type != COMPOUND:
        raise NBTError("structure root must be compound")
    d = root.value
    _require_tag(d, "format_version", INT)
    size_tag = _require_tag(d, "size", LIST)
    if size_tag.value[0] != INT:
        raise NBTError("size must be list<int>")
    size = size_tag.value[1]
    if len(size) != 3 or any(type(v) is not int or v <= 0 for v in size):
        raise NBTError("size must contain three positive integers")
    sx, sy, sz = size
    volume = sx * sy * sz
    if volume > max_volume:
        raise NBTError(f"structure volume {volume} exceeds limit {max_volume}")
    origin_tag = _require_tag(d, "structure_world_origin", LIST)
    if origin_tag.value[0] != INT or len(origin_tag.value[1]) != 3:
        raise NBTError("structure_world_origin must be list<int> of length 3")
    st = _require_tag(d, "structure", COMPOUND).value
    layers_tag = _require_tag(st, "block_indices", LIST)
    if layers_tag.value[0] != LIST or len(layers_tag.value[1]) != 2:
        raise NBTError("block_indices must have exactly two list<int> layers")
    layers = []
    for et, layer in layers_tag.value[1]:
        if et != INT or len(layer) != volume:
            raise NBTError("block_indices layer type/length mismatch")
        layers.append(layer)
    entities_tag = _require_tag(st, "entities", LIST)
    if entities_tag.value[0] not in (END, COMPOUND):
        raise NBTError("entities must be list<compound>")
    palettes = _require_tag(st, "palette", COMPOUND).value
    default = _require_tag(palettes, "default", COMPOUND).value
    palette_tag = _require_tag(default, "block_palette", LIST)
    if palette_tag.value[0] != COMPOUND:
        raise NBTError("block_palette must be list<compound>")
    palette = palette_tag.value[1]
    for entry in palette:
        _require_tag(entry, "name", STRING)
        _require_tag(entry, "states", COMPOUND)
        _require_tag(entry, "version", INT)
    for layer in layers:
        if any(type(i) is not int or not -1 <= i < len(palette) for i in layer):
            raise NBTError("palette index outside -1..palette_length-1")
    pos_tag = default.get("block_position_data", compound({}))
    if pos_tag.type != COMPOUND:
        raise NBTError("block_position_data must be compound")
    position_data = pos_tag.value
    for key, value in position_data.items():
        if not key.isdecimal() or not 0 <= int(key) < volume or value.type != COMPOUND:
            raise NBTError(f"invalid block_position_data index {key!r}")
        be = value.value.get("block_entity_data")
        if be is not None and be.type != COMPOUND:
            raise NBTError("block_entity_data must be compound")
    blocks, commands = [], []
    for index, pi in enumerate(layers[0]):
        if pi == -1:
            continue
        pos = [index // (sy * sz), (index // sz) % sy, index % sz]
        entry = palette[pi]
        name = entry["name"].value
        record = {"pos": pos, "name": name, "states": plain(entry["states"]),
                  "palette_version": entry["version"].value}
        pdata = position_data.get(str(index))
        be = pdata.value.get("block_entity_data") if pdata else None
        if be is not None:
            record["block_entity"] = plain(be)
        blocks.append(record)
        if name in COMMAND_BLOCKS:
            if be is None:
                raise NBTError(f"command block {pos} lacks block_entity_data")
            _require_tag(be.value, "Command", STRING)
            states = entry["states"].value
            fd = _require_tag(states, "facing_direction", INT).value
            conditional = _require_tag(states, "conditional_bit", BYTE).value
            if fd not in range(6) or conditional not in (0, 1):
                raise NBTError("invalid command block facing/conditional state")
            for field in ("auto", "conditionalMode", "ExecuteOnFirstTick", "TrackOutput"):
                if field in be.value and _require_tag(be.value, field, BYTE).value not in (0, 1):
                    raise NBTError(f"invalid command block boolean {field}")
            if "TickDelay" in be.value and _require_tag(be.value, "TickDelay", INT).value < 0:
                raise NBTError("TickDelay must be nonnegative")
            commands.append(record)
    return {"size": list(size), "origin": list(origin_tag.value[1]), "volume": volume,
            "palette_entries": len(palette), "entity_count": len(entities_tag.value[1]),
            "blocks": blocks, "command_blocks": commands}


def read_structure(path: str | Path, **limits: Any) -> dict[str, Any]:
    _, root = load_nbt(path, **limits)
    return validate_structure(root)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="uncompressed Bedrock .mcstructure")
    parser.add_argument("--json", type=Path, help="write full block/command inspection JSON")
    parser.add_argument("--max-bytes", type=int, default=64 * 1024 * 1024)
    args = parser.parse_args()
    try:
        result = read_structure(args.input, max_bytes=args.max_bytes)
        if args.json:
            args.json.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        summary = {k: v for k, v in result.items() if k not in ("blocks", "command_blocks")}
        summary.update(blocks=len(result["blocks"]), command_blocks=len(result["command_blocks"]))
        print(json.dumps(summary, ensure_ascii=False))
        return 0
    except (NBTError, OSError, ValueError) as exc:
        parser.exit(1, f"error: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
