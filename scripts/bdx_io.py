#!/usr/bin/env python3
"""Write/read a documented BDX subset; Brotli is optional until .bdx IO is used.

Supported opcodes: strings (1), block states (5), legacy blocks (7), signed
int32 X/Y/Z moves (21/23/25), command blocks (27), terminator (88). Other
variants/signatures/opcodes are rejected. This is not a general BDX importer.
"""
from __future__ import annotations

import argparse
import json
import struct
from pathlib import Path
from typing import Any

FACING = {"down": 0, "up": 1, "north": 2, "south": 3, "west": 4, "east": 5}
FACING_NAME = {v: k for k, v in FACING.items()}
MODE = {"impulse": 0, "repeat": 1, "chain": 2}
MODE_NAME = {v: k for k, v in MODE.items()}
COMMAND_NAME = {"impulse": "command_block", "repeat": "repeating_command_block", "chain": "chain_command_block"}


class BDXError(ValueError):
    pass


def _brotli() -> Any:
    try:
        import brotli
        return brotli
    except ImportError as exc:
        raise BDXError("BDX compression requires optional package 'brotli' (python -m pip install brotli); .mcstructure tools need no third-party package") from exc


def _int(value: Any, label: str, low: int, high: int) -> int:
    if type(value) is not int or not low <= value <= high:
        raise BDXError(f"{label} must be integer in {low}..{high}")
    return value


def _flag(value: Any, label: str) -> bool:
    if type(value) is not bool:
        raise BDXError(f"{label} must be boolean")
    return value


def _cstr(value: Any) -> bytes:
    if not isinstance(value, str) or "\0" in value:
        raise BDXError("BDX strings must be str without embedded NUL")
    raw = value.encode("utf-8")
    if len(raw) > 65535:
        raise BDXError("BDX string exceeds this tool's 65535-byte string budget")
    return raw + b"\0"


def normalize(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(records, list) or not records:
        raise BDXError("blocks must be a nonempty list")
    result, positions = [], set()
    for item in records:
        if not isinstance(item, dict):
            raise BDXError("block must be an object")
        pos = item.get("pos")
        if not isinstance(pos, (list, tuple)) or len(pos) != 3:
            raise BDXError("block.pos must be [x,y,z]")
        pos = tuple(_int(v, "pos", -(2**31), 2**31 - 1) for v in pos)
        if pos in positions:
            raise BDXError(f"overlapping BDX placements at {pos}")
        positions.add(pos)
        block: dict[str, Any] = {"pos": list(pos)}
        if "command" in item:
            kind = item.get("kind")
            if kind not in MODE:
                raise BDXError("command block.kind must be impulse/repeat/chain")
            facing = item.get("facing", "east")
            if facing not in FACING:
                raise BDXError("invalid command block facing")
            command = item["command"]
            _cstr(command)
            if not command.strip():
                raise BDXError("command must be nonempty")
            redstone = item.get("redstone", "always_active")
            if redstone not in ("always_active", "needs_redstone"):
                raise BDXError("redstone must be always_active/needs_redstone")
            block.update(name=COMMAND_NAME[kind], kind=kind, command=command, facing=facing,
                         conditional=_flag(item.get("conditional", False), "conditional"),
                         delay=_int(item.get("delay", 0), "delay", 0, 2**31 - 1),
                         redstone=redstone,
                         execute_on_first_tick=_flag(item.get("execute_on_first_tick", True), "execute_on_first_tick"),
                         track_output=_flag(item.get("track_output", True), "track_output"),
                         custom_name=item.get("custom_name", ""), last_output=item.get("last_output", ""))
            _cstr(block["custom_name"])
            _cstr(block["last_output"])
        else:
            name = item.get("name")
            _cstr(name)
            if not name:
                raise BDXError("normal block.name must be nonempty")
            block["name"] = name
            if "states" in item:
                _cstr(item["states"])
                block["states"] = item["states"]
            else:
                block["data"] = _int(item.get("data", 0), "legacy data", 0, 65535)
        result.append(block)
    return result


def encode_stream(records: list[dict[str, Any]], *, author: str = "") -> bytes:
    """Return uncompressed BDX payload; placements retain caller order."""
    records = normalize(records)
    strings: dict[str, int] = {}
    for block in records:
        for value in [block["name"]] + ([block["states"]] if "states" in block else []):
            if value not in strings:
                if len(strings) >= 65536:
                    raise BDXError("constant string table exceeds uint16")
                strings[value] = len(strings)
    out = bytearray(b"BDX\0" + _cstr(author))
    for value in strings:
        out += b"\x01" + _cstr(value)
    cursor = (0, 0, 0)
    for block in records:
        pos = block["pos"]
        for axis, opcode in enumerate((21, 23, 25)):
            delta = pos[axis] - cursor[axis]
            if delta:
                _int(delta, "relative cursor move", -(2**31), 2**31 - 1)
                out += bytes([opcode]) + struct.pack(">i", delta)
        cursor = pos
        if "command" in block:
            data = FACING[block["facing"]] + (8 if block["conditional"] else 0)
            out += b"\x1b" + struct.pack(">HHI", strings[block["name"]], data, MODE[block["kind"]])
            out += _cstr(block["command"]) + _cstr(block["custom_name"]) + _cstr(block["last_output"])
            out += struct.pack(">I", block["delay"])
            out += bytes([block["execute_on_first_tick"], block["track_output"], block["conditional"], block["redstone"] == "needs_redstone"])
        elif "states" in block:
            out += b"\x05" + struct.pack(">HH", strings[block["name"]], strings[block["states"]])
        else:
            out += b"\x07" + struct.pack(">HH", strings[block["name"]], block["data"])
    return bytes(out) + b"\x58"


class _Reader:
    def __init__(self, data: bytes):
        self.data, self.offset = data, 0

    def take(self, size: int) -> bytes:
        if size < 0 or self.offset + size > len(self.data):
            raise BDXError(f"truncated BDX payload at {self.offset}")
        value = self.data[self.offset:self.offset + size]
        self.offset += size
        return value

    def number(self, fmt: str) -> int:
        return struct.unpack(">" + fmt, self.take(struct.calcsize(">" + fmt)))[0]

    def cstr(self) -> str:
        end = self.data.find(b"\0", self.offset, self.offset + 65536)
        if end < 0:
            raise BDXError("unterminated or excessive BDX string")
        try:
            value = self.take(end - self.offset).decode("utf-8")
        except UnicodeDecodeError as exc:
            raise BDXError("invalid BDX UTF-8 string") from exc
        self.take(1)
        return value


def decode_stream(payload: bytes, *, max_bytes: int = 64 * 1024 * 1024,
                  max_blocks: int = 100_000) -> dict[str, Any]:
    if len(payload) > max_bytes:
        raise BDXError("BDX uncompressed byte budget exceeded")
    reader = _Reader(payload)
    if reader.take(4) != b"BDX\0":
        raise BDXError("invalid BDX stream magic")
    author = reader.cstr()
    strings: list[str] = []
    cursor, records = [0, 0, 0], []

    def sid() -> str:
        index = reader.number("H")
        if index >= len(strings):
            raise BDXError(f"unknown constant string {index}")
        return strings[index]

    while reader.offset < len(payload):
        opcode = reader.number("B")
        if opcode == 88:
            if reader.offset != len(payload):
                raise BDXError("trailing data/signature after terminator is unsupported")
            return {"author": author, "blocks": records}
        if opcode == 1:
            if len(strings) >= 65536:
                raise BDXError("constant string table exceeds uint16")
            strings.append(reader.cstr())
            continue
        if opcode in (21, 23, 25):
            axis = {21: 0, 23: 1, 25: 2}[opcode]
            cursor[axis] = _int(cursor[axis] + reader.number("i"), "cursor", -(2**31), 2**31 - 1)
            continue
        if len(records) >= max_blocks:
            raise BDXError("BDX block budget exceeded")
        if opcode not in (5, 7, 27):
            raise BDXError(f"unsupported BDX opcode {opcode} at {reader.offset - 1}")
        block = {"pos": list(cursor), "name": sid()}
        if opcode == 5:
            block["states"] = sid()
        elif opcode == 7:
            block["data"] = reader.number("H")
        else:
            data, mode = reader.number("H"), reader.number("I")
            if mode not in MODE_NAME or data & ~15 or data & 7 not in FACING_NAME:
                raise BDXError("invalid command block mode/facing data")
            block.update(kind=MODE_NAME[mode], facing=FACING_NAME[data & 7], command=reader.cstr(),
                         custom_name=reader.cstr(), last_output=reader.cstr(), delay=reader.number("I"))
            flags = reader.take(4)
            if any(v not in (0, 1) for v in flags) or bool(data & 8) != bool(flags[2]):
                raise BDXError("invalid/inconsistent command block boolean flags")
            if block["name"].removeprefix("minecraft:") != COMMAND_NAME[block["kind"]]:
                raise BDXError("command block name and mode disagree")
            block.update(execute_on_first_tick=bool(flags[0]), track_output=bool(flags[1]),
                         conditional=bool(flags[2]), redstone="needs_redstone" if flags[3] else "always_active")
        records.append(block)
    raise BDXError("missing BDX terminator")


def encode_bdx(records: list[dict[str, Any]], *, author: str = "") -> bytes:
    return b"BD@" + _brotli().compress(encode_stream(records, author=author), quality=9)


def decode_bdx(data: bytes, *, max_bytes: int = 64 * 1024 * 1024) -> dict[str, Any]:
    if len(data) > max_bytes or not data.startswith(b"BD@"):
        raise BDXError("invalid BDX magic or compressed byte budget exceeded")
    codec = _brotli()
    decoder = codec.Decompressor()
    chunks, total = [], 0
    try:
        for offset in range(3, len(data), 4096):
            chunk = decoder.process(data[offset:offset + 4096])
            total += len(chunk)
            if total > max_bytes:
                raise BDXError("BDX decompressed byte budget exceeded")
            chunks.append(chunk)
        if not decoder.is_finished():
            raise BDXError("truncated Brotli stream")
    except codec.error as exc:
        raise BDXError(f"invalid Brotli stream: {exc}") from exc
    return decode_stream(b"".join(chunks), max_bytes=max_bytes)


def records_from_spec(spec: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    from build_structure import build
    from structure_io import validate_structure
    root, manifest = build(spec)
    records = list(manifest["blocks"])
    command_positions = {tuple(b["pos"]) for b in records}
    for block in validate_structure(root)["blocks"]:
        if tuple(block["pos"]) in command_positions:
            continue
        def state_value(value: Any) -> str:
            return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        states = "[" + ",".join(json.dumps(k) + "=" + state_value(bool(v) if k.endswith("_bit") else v) for k, v in sorted(block["states"].items())) + "]"
        records.append({"pos": block["pos"], "name": block["name"], "states": states})
    return records, manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    build_parser = sub.add_parser("build", help="build .bdx from the same JSON spec as build_structure.py")
    build_parser.add_argument("spec", type=Path)
    build_parser.add_argument("--out", required=True, type=Path)
    build_parser.add_argument("--author", default="", help="default empty; nonempty metadata may affect importer compatibility")
    build_parser.add_argument("--manifest", type=Path)
    inspect_parser = sub.add_parser("inspect", help="read this tool's BDX opcode subset")
    inspect_parser.add_argument("input", type=Path)
    inspect_parser.add_argument("--json", type=Path)
    args = parser.parse_args()
    try:
        if args.action == "build":
            spec = json.loads(args.spec.read_text(encoding="utf-8-sig"))
            records, manifest = records_from_spec(spec)
            blob = encode_bdx(records, author=args.author)
            readback = decode_bdx(blob)
            if readback["author"] != args.author or readback["blocks"] != normalize(records):
                raise BDXError("BDX readback mismatch")
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_bytes(blob)
            manifest["verification"]["binary_readback"] = True
            manifest["format"] = "bdx-subset"
            mp = args.manifest or args.out.with_suffix(args.out.suffix + ".manifest.json")
            mp.parent.mkdir(parents=True, exist_ok=True)
            mp.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
            print(json.dumps({"out": str(args.out), "placements": len(records), "binary_readback": True, "in_game": "not_run"}))
        else:
            result = decode_bdx(args.input.read_bytes())
            if args.json:
                args.json.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
            print(json.dumps({"author": result["author"], "placements": len(result["blocks"])}))
        return 0
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"error: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
