#!/usr/bin/env python3
"""Extract EX FMBE's five published prelude commands from a local HTML page.

No networking or Minecraft execution is performed. Expressions are copied from
the supplied page; only line breaks, the exact target selector, and explicitly
requested numeric initial assignments may change.
"""

from __future__ import annotations

import argparse
from decimal import Decimal, InvalidOperation
import hashlib
from html import unescape
from html.parser import HTMLParser
import json
import math
from pathlib import Path
import re
import struct
import sys


SOURCE_URL = "https://ex-fmbe-simulator.ora-san.org/"
SOURCE_SELECTOR = "@e[tag=expro,tag=!2D]"
EXPECTED_ANIMATIONS = (
    "animation.player.sleeping",
    "animation.creeper.swelling",
    "animation.ender_dragon.neck_head_movement",
    "animation.warden.move",
    "animation.player.attack.rotations",
)
NUMBER = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?\Z", re.ASCII)
INITIALIZER = re.compile(
    r"v\.([A-Za-z_][A-Za-z0-9_]*)\s*=\s*v\.\1\s*\?\?\s*"
    r"([+-]?(?:\d+(?:\.\d*)?|\.\d+))\s*;"
)


class CommandPreviewParser(HTMLParser):
    """Read only text belonging to <pre class='cmd-preview'> elements."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.commands: list[str] = []
        self.parts: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        classes = (dict(attrs).get("class") or "").split()
        if tag == "pre" and "cmd-preview" in classes:
            if self.parts is not None:
                raise ValueError("Nested cmd-preview elements are not supported.")
            self.parts = []

    def handle_data(self, data: str) -> None:
        if self.parts is not None:
            self.parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "pre" and self.parts is not None:
            # Commands copied into command blocks must each occupy one line.
            text = unescape("".join(self.parts)).strip()
            text = re.sub(r"[\r\n]+", " ", text)
            self.commands.append(text.removeprefix("/"))
            self.parts = None


def extract_commands(html: str) -> tuple[list[str], dict[str, float]]:
    parser = CommandPreviewParser()
    parser.feed(html)
    parser.close()
    if parser.parts is not None:
        raise ValueError("The source HTML contains an unfinished command preview.")
    commands = parser.commands
    if len(commands) != len(EXPECTED_ANIMATIONS):
        raise ValueError(
            f"Expected exactly five cmd-preview commands; found {len(commands)}. "
            "The upstream layout may have changed; inspect it before adapting the extractor."
        )
    for command, animation in zip(commands, EXPECTED_ANIMATIONS):
        prefix = f"playanimation {SOURCE_SELECTOR} {animation} _ 0 \""
        if not command.startswith(prefix) or command.count(SOURCE_SELECTOR) != 1:
            raise ValueError(f"Unexpected command or selector for {animation}.")
        if command.count('"') != 2:
            raise ValueError(f"Unexpected expression quoting for {animation}.")
    first_expression = commands[0].split('"', 2)[1]
    required = ("v.extend_scale", "v.extend_xrot", "v.extend_yrot")
    if not all(token in first_expression for token in required):
        raise ValueError("The source does not contain the expected EX directional-stretch variables.")
    defaults = {key: float(value) for key, value in INITIALIZER.findall(first_expression)}
    if not all(key in defaults for key in ("scale", "extend_scale", "extend_xrot", "extend_yrot")):
        raise ValueError("The source does not declare the required public-variable defaults.")
    return commands, defaults


def split_selector_clauses(inner: str) -> list[str]:
    clauses, start, depth = [], 0, 0
    for index, char in enumerate(inner):
        if char == "{":
            depth += 1
            if depth > 1:
                raise ValueError("Nested selector braces are not supported.")
        elif char == "}":
            depth -= 1
            if depth < 0:
                raise ValueError("Selector braces are unbalanced.")
        elif char == "," and depth == 0:
            clauses.append(inner[start:index])
            start = index + 1
    if depth:
        raise ValueError("Selector braces are unbalanced.")
    clauses.append(inner[start:])
    if any(not clause or "=" not in clause for clause in clauses):
        raise ValueError("Every selector argument must have a key and value.")
    return clauses


def validate_scores(value: str) -> None:
    if not value.startswith("{") or not value.endswith("}") or not value[1:-1]:
        raise ValueError("scores must contain at least one objective filter in braces.")
    objectives: set[str] = set()
    for clause in value[1:-1].split(","):
        if clause.count("=") != 1:
            raise ValueError("Each scores filter needs one objective and an integer or range.")
        objective, score = clause.split("=", 1)
        if not re.fullmatch(r"[\w.\-]+", objective) or objective in objectives:
            raise ValueError("scores objective names must be nonempty and unique.")
        objectives.add(objective)
        match = re.fullmatch(r"!?(?:([+\-]?\d+)|([+\-]?\d+)?\.\.([+\-]?\d+)?)", score, re.ASCII)
        if not match or not any(part is not None for part in match.groups()):
            raise ValueError("A scores value must be an integer or a range with at least one integer endpoint.")
        single, low, high = match.groups()
        bounds = [int(part) for part in (single, low, high) if part is not None]
        if any(not -(2**31) <= number <= 2**31 - 1 for number in bounds):
            raise ValueError("scores endpoints must fit signed 32-bit integers.")
        if low is not None and high is not None and int(low) > int(high):
            raise ValueError("scores range minimum must not exceed its maximum.")


def validate_selector(selector: str) -> str:
    if any(char in selector for char in ('\r', '\n', '"', "'")):
        raise ValueError("Selector quotes and line breaks are not accepted.")
    selector = selector.strip()
    if selector == "@s":
        return selector
    if not selector.startswith("@e[") or not selector.endswith("]"):
        raise ValueError("Use @s, or an @e selector limited to type=fox and an explicit name, tag, or scores scope.")
    # A deliberately narrow grammar avoids inserting shell/chat/command text.
    if not re.fullmatch(r"@e\[[\w:@=,.!{}+\-]+\]", selector):
        raise ValueError("Selector quotes, whitespace, nested brackets, and command characters are not accepted.")
    clauses = split_selector_clauses(selector[3:-1])
    arguments = [clause.split("=", 1) for clause in clauses]
    if any(not re.fullmatch(r"[a-z_]+", key) or not value for key, value in arguments):
        raise ValueError("The selector contains an empty or invalid argument.")
    types = [value for key, value in arguments if key == "type"]
    if types not in (["fox"], ["minecraft:fox"]):
        raise ValueError("The @e selector must declare exactly one type=fox (or type=minecraft:fox).")
    scoped = False
    for key, value in arguments:
        if key in ("name", "tag") and value and not value.startswith("!"):
            scoped = True
        elif key == "scores":
            validate_scores(value)
            scoped = True
    if not scoped:
        raise ValueError("The @e selector needs a positive name/tag or nonempty scores filter; exclusion-only filters are too broad.")
    return selector


def parse_overrides(items: list[str], defaults: dict[str, float]) -> tuple[dict[str, float], str]:
    overrides: dict[str, float] = {}
    assignments: list[str] = []
    for item in items:
        if "=" not in item:
            raise ValueError("Each --set must have the form key=value, for example scale=1.5.")
        key, value = item.split("=", 1)
        key, value = key.removeprefix("v."), value.strip()
        if key not in defaults:
            raise ValueError(f"Unknown public variable {key!r}; allowed: {', '.join(defaults)}.")
        if key in overrides:
            raise ValueError(f"Duplicate override for {key!r}; supply each variable once.")
        if not NUMBER.fullmatch(value):
            raise ValueError(f"Override {key!r} must be a finite numeric literal, not an expression.")
        try:
            decimal_value = Decimal(value)
            numeric_value = float(decimal_value)
        except (InvalidOperation, OverflowError, ValueError) as error:
            raise ValueError(f"Invalid number for {key!r}.") from error
        if not decimal_value.is_finite() or not math.isfinite(numeric_value):
            raise ValueError(f"Override {key!r} must be finite and fit a Python float.")
        if decimal_value and not numeric_value:
            raise ValueError(f"Override {key!r} is too small to represent reliably.")
        try:
            game_value = struct.unpack('<f', struct.pack('<f', numeric_value))[0]
        except (OverflowError, struct.error) as error:
            raise ValueError(f"Override {key!r} exceeds the Molang 32-bit float range.") from error
        if not math.isfinite(game_value) or (decimal_value and game_value == 0):
            raise ValueError(f"Override {key!r} overflows or underflows a Molang 32-bit float.")
        if key in ("scale", "extend_scale") and decimal_value <= 0:
            raise ValueError(
                f"{key} must be greater than zero in this ordinary-modeling helper: "
                "the prelude uses square roots/division, and zero causes a singularity. "
                "Mirroring or negative scaling requires a separate reviewed workflow."
            )
        normalized = "0" if decimal_value == 0 else format(decimal_value.normalize(), "f")
        if "." in normalized:
            normalized = normalized.rstrip("0").rstrip(".")
        assignments.append(f"v.{key}={normalized};")
        overrides[key] = numeric_value
    return overrides, "".join(assignments)


def build(html_bytes: bytes, selector: str, items: list[str], *, reset: bool = False) -> tuple[str, dict[str, object]]:
    html = html_bytes.decode("utf-8-sig")
    commands, defaults = extract_commands(html)
    selector = validate_selector(selector)
    overrides, assignments = parse_overrides(items, defaults)
    if reset:
        # ?? initializers preserve existing values. A reset must instead write
        # every public default, including variables this caller did not change.
        baseline = "".join(
            f"v.{key}={format(Decimal(str(value)).normalize(), 'f')};"
            for key, value in defaults.items() if key not in overrides
        )
        assignments = baseline + assignments
    updated = [command.replace(SOURCE_SELECTOR, selector, 1) for command in commands]
    if assignments:
        expression_start = updated[0].index('"') + 1
        updated[0] = updated[0][:expression_start] + assignments + updated[0][expression_start:]
    if any(len(command) > 32500 for command in updated):
        raise ValueError("An output command exceeds 32,500 characters.")
    # Fail before writing anything if the exact copied expression was disturbed.
    restored = [command.replace(selector, SOURCE_SELECTOR, 1) for command in updated]
    if assignments:
        expression_start = restored[0].index('"') + 1
        restored[0] = restored[0][:expression_start] + restored[0][expression_start + len(assignments):]
    if restored != commands:
        raise ValueError("Internal preservation check failed; no output was written.")
    version = re.search(r"\bv\.[ \t]*(\d+[a-z]\d+)\b", html)
    metadata: dict[str, object] = {
        "source_url": SOURCE_URL,
        "source_html_sha256": hashlib.sha256(html_bytes).hexdigest(),
        "source_page_version": f"v.{version.group(1)}" if version else None,
        "command_count": len(updated),
        "animations": list(EXPECTED_ANIMATIONS),
        "controllers": [command.rsplit('"', 1)[1].strip() for command in commands],
        "source_selector": SOURCE_SELECTOR,
        "selector": selector,
        "defaults": defaults,
        "overrides": overrides,
        "reset_public_defaults": reset,
        "output_sha256": hashlib.sha256(("\n".join(updated) + "\n").encode("utf-8")).hexdigest(),
        "normalization": "Removed an optional leading slash and replaced line breaks with spaces; expression tokens and command order preserved.",
        "parameter_writer": "Injected constants are evaluated by the first prelude animation. Stop conflicting parameter writers before using this output.",
        "validation_scope": "Offline extraction and preservation only; not a Minecraft execution or version compatibility test.",
    }
    return "\n".join(updated) + "\n", metadata


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--html", type=Path, required=True, help="Saved original EX FMBE simulator HTML (UTF-8).")
    parser.add_argument("--selector", required=True, help="Explicit @s, or @e[type=fox,tag=your_scope,...].")
    parser.add_argument("--out", type=Path, required=True, help="Output UTF-8 text containing five commands, one per line.")
    parser.add_argument("--metadata", type=Path, help="Optional JSON provenance and extracted defaults.")
    parser.add_argument("--set", action="append", default=[], metavar="KEY=VALUE", help="Repeat for declared public numeric variables; v. prefix optional.")
    parser.add_argument("--reset", action="store_true", help="Explicitly write all public defaults before optional --set values; does not stop external animation writers.")
    args = parser.parse_args()
    try:
        html_path = args.html.resolve()
        destinations = [args.out.resolve()] + ([args.metadata.resolve()] if args.metadata else [])
        if html_path in destinations or len(set(destinations)) != len(destinations):
            raise ValueError("Source HTML, command output, and metadata must use distinct paths.")
        text, metadata = build(args.html.read_bytes(), args.selector, args.set, reset=args.reset)
        metadata_text = json.dumps(metadata, ensure_ascii=False, indent=2) + "\n"
        # All content and path-identity validation precedes filesystem mutations.
        args.out.parent.mkdir(parents=True, exist_ok=True)
        if args.metadata:
            args.metadata.parent.mkdir(parents=True, exist_ok=True)
        # Write exactly the LF-normalized bytes hashed in build(), including on
        # Windows where text-mode writing would otherwise introduce CRLF.
        args.out.write_bytes(text.encode("utf-8"))
        if args.metadata:
            args.metadata.write_bytes(metadata_text.encode("utf-8"))
    except (OSError, UnicodeError, ValueError) as error:
        parser.exit(2, f"error: {error}\n")
    print(f"Extracted {metadata['command_count']} commands ({metadata['source_page_version'] or 'version unknown'}).")
    print("Offline checks passed; verify the complete setup in your target Minecraft version.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
