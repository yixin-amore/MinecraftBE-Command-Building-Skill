#!/usr/bin/env python3
"""Inspect command text and chain geometry; never claims game validity.

Input: plain commands, build_structure JSON specs, or .mcstructure.
Warnings describe review points, not universal project policies.
"""
from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path


def mask_strings(text: str) -> str:
    out, quote, escaped = [], None, False
    for char in text:
        if quote:
            out.append(" ")
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
        elif char in "\"'":
            quote = char
            out.append(" ")
        else:
            out.append(char)
    return "".join(out)


def bracket_error(text: str) -> str | None:
    stack, quote, escaped = [], None, False
    pairs = {"]": "[", "}": "{", ")": "("}
    for i, char in enumerate(text):
        if quote:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
            continue
        if char in "\"'":
            quote = char
        elif char in "[{(":
            stack.append(char)
        elif char in "]})":
            if not stack or stack.pop() != pairs[char]:
                return f"mismatched delimiter at character {i}"
    return "unterminated quoted string" if quote else "unclosed delimiter" if stack else None


def audit_command(command: str, forbid_tag: bool = False) -> list[dict]:
    issues = []

    def add(level: str, code: str, detail: str) -> None:
        issues.append({"level": level, "code": code, "detail": detail})

    if not command.strip():
        add("warning", "empty", "empty command block; may be intentional")
    if any(c in command for c in ("\x00", "\n", "\r")):
        add("error", "control", "NUL/newline in a single command")
    problem = bracket_error(command)
    if problem:
        add("error", "delimiters", problem)
    if command.lstrip().startswith("/"):
        add("warning", "slash", "command-block command usually omits leading slash")
    masked = mask_strings(command)
    if re.search(r"(?:^|\brun\s+)(?:data|team|bossbar|attribute)\b", masked):
        add("warning", "java-command", "Java-style command; check actual target capability")
    if re.search(r"[\[,](?:distance|nbt|predicate|advancements)=", masked):
        add("warning", "java-selector", "Java selector parameter in a Bedrock project")
    if re.search(r"\bexecute\b.*\bstore\b", masked):
        add("warning", "execute-store", "Java execute store syntax; check target grammar")
    if re.search(r"scoreboard players operation @a(?:\[[^\]]*\])? \S+ \S+ @a\b", masked):
        add("warning", "cross-player-operation", "multi-target operation is not pairwise player copying; execute as each player and use @s")
    if re.search(r"\bas\s+@(?:a|e)(?:\[[^\]]*\])?\s+run\s+(?:particle|playsound|tp|summon)\b", masked):
        add("warning", "position-context", "as changes executor, not position; review whether at @s is required")
    if re.search(r"@e\[type=(?:minecraft:)?fox\]", masked):
        add("warning", "all-foxes", "selector includes every loaded fox; review system and owner scope")
    if forbid_tag and re.search(r"(?:^|\brun\s+)tag\s|[\[,]tag=", masked):
        add("error", "profile-no-tag", "project explicitly selected no-tag policy")
    # Parse only a final text component, not arbitrary braces in selectors.
    found = re.search(r"(?:^|\brun\s+)(?:tellraw\s+\S+|titleraw\s+\S+\s+(?:actionbar|title|subtitle))\s+(\{.*)$", command)
    if found:
        try:
            node = json.loads(found.group(1))
            if not isinstance(node, dict) or not isinstance(node.get("rawtext"), list):
                add("warning", "rawtext-shape", "expected top-level rawtext array")
        except json.JSONDecodeError as exc:
            add("error", "text-json", str(exc))
    if '"translate":"%2"' in command or '"translate":"%9"' in command:
        add("warning", "percent", "possible lost percent sign; dynamic translate examples use literal %%N")
    return issues


VECTORS = {0: (0,-1,0), 1: (0,1,0), 2: (0,0,-1), 3: (0,0,1), 4: (-1,0,0), 5: (1,0,0)}

FMBE_PUBLIC = frozenset((
    "xpos", "ypos", "zpos", "xrot", "yrot", "zrot", "scale",
    "xzscale", "yscale", "extend_scale", "extend_xrot", "extend_yrot",
    "xbasepos", "ybasepos", "zbasepos", "rotatex", "rotatey", "rotatez",
))


def command_tokens(command: str) -> list[str]:
    """Split whitespace outside quotes/selectors; this is not a game parser."""
    tokens, start, quote, escaped, depth = [], None, None, False, 0
    for index, char in enumerate(command):
        if start is None and not char.isspace():
            start = index
        if quote:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
        elif char in "\"'":
            quote = char
        elif char in "[{":
            depth += 1
        elif char in "]}":
            depth -= 1
        elif char.isspace() and depth == 0 and start is not None:
            tokens.append(command[start:index])
            start = None
        if depth < 0:
            raise ValueError("unbalanced command delimiters")
    if quote or depth:
        raise ValueError("unclosed command quote/selector")
    if start is not None:
        tokens.append(command[start:])
    return tokens


def inspect_fmbe_animations(commands: list[tuple[str, str]]) -> dict:
    """Inventory literal targets and public writes, without simulating layers."""
    entries, unparsed, reviews, groups = [], [], [], {}
    for location, command in commands:
        if "playanimation" not in mask_strings(command):
            continue
        try:
            tokens = command_tokens(command.lstrip("/"))
        except ValueError as error:
            unparsed.append({"location": location, "reason": str(error)})
            continue
        starts = [i for i, token in enumerate(tokens)
                  if token == "playanimation" and (i == 0 or tokens[i - 1] == "run")]
        if len(starts) != 1:
            continue
        start = starts[0]
        args = tokens[start:]
        if not 3 <= len(args) <= 7:
            unparsed.append({"location": location, "reason": "unsupported playanimation positional form"})
            continue
        expression = args[5] if len(args) > 5 else ""
        if expression[:1] in ("\"", "'") and expression[-1:] == expression[:1]:
            expression = expression[1:-1]
        masked = mask_strings(expression)
        assignments = list(re.finditer(r"(?<![\w.])v\.([A-Za-z_]\w*)\s*(\+=|-=|\*=|/=|=(?!=))", masked))
        writes, defaults = set(), set()
        for match in assignments:
            variable = match.group(1)
            if variable not in FMBE_PUBLIC:
                continue
            remainder = masked[match.end():]
            if match.group(2) == "=" and re.match(rf"\s*v\.{re.escape(variable)}\s*\?\?", remainder):
                defaults.add(variable)
            else:
                writes.add(variable)
        return_count = len(re.findall(r"\breturn\b", masked))
        final_return = re.search(r"(?:^|;)\s*return\s+([01])(?:\.0+)?\s*;\s*$", masked)
        simple_return = final_return and return_count == 1 and not re.search(r"[{}?]", masked.replace("??", ""))
        stop = (("literal_one" if final_return.group(1) == "1" else "literal_zero")
                if simple_return else "not_proven_by_text")
        prefix = " ".join(tokens[:start])
        entry = {"location": location, "context": prefix, "target": args[1], "animation": args[2],
                 "controller": args[6] if len(args) > 6 else None,
                 "command_utf8_bytes": len(command.encode("utf-8")),
                 "expression_utf8_bytes": len(expression.encode("utf-8")),
                 "public_writes": sorted(writes), "default_initializers": sorted(defaults),
                 "stop_return_text": stop}
        entries.append(entry)
        groups.setdefault((prefix, args[1]), []).append(entry)
    for (prefix, target), group in groups.items():
        for variable in sorted(FMBE_PUBLIC):
            writers = [entry for entry in group if variable in entry["public_writes"]
                       and entry["stop_return_text"] != "literal_one"]
            if len(writers) > 1:
                reviews.append({"code": "possible-parameter-writer-overlap", "target": target, "context": prefix,
                                "variable": variable, "locations": [entry["location"] for entry in writers],
                                "detail": "If these commands coexist, review which animation owns the parameter; execution order, lifetime and mutual exclusion are not proven."})
    return {"entries": entries, "unparsed": unparsed, "review_points": reviews,
            "total_listed_command_utf8_bytes": sum(entry["command_utf8_bytes"] for entry in entries),
            "scope": "Literal selector/context groups and known public FMBE assignments only. Different selectors may overlap. This does not infer packets, per-tick cost, controller replacement or Molang execution."}


def inspect_structure(path: Path) -> tuple[list[tuple[str,str]], dict]:
    from structure_io import read_structure
    data = read_structure(path)
    blocks = data["command_blocks"]
    bypos = {tuple(b["pos"]): b for b in blocks}
    incoming = Counter()
    adjacency = {}
    issues = []
    for pos, block in bypos.items():
        direction = VECTORS[block["states"]["facing_direction"]]
        target = tuple(pos[i] + direction[i] for i in range(3))
        if target in bypos and bypos[target]["name"] == "minecraft:chain_command_block":
            adjacency[pos] = target
            incoming[target] += 1
            if bypos[target]["states"]["conditional_bit"]:
                td = VECTORS[bypos[target]["states"]["facing_direction"]]
                behind = tuple(target[i]-td[i] for i in range(3))
                if behind != pos:
                    issues.append({"code":"conditional-turn", "pos":list(target), "detail":"conditional block checks its own physical back; this differs from incoming path"})
    heads = [p for p,b in bypos.items() if b["name"] != "minecraft:chain_command_block"]
    reached = set()
    paths = []
    for head in heads:
        current, seen = head, set()
        while current not in seen:
            seen.add(current)
            if current not in adjacency:
                break
            current = adjacency[current]
        reached.update(seen)
        paths.append({"head":list(head), "length":len(seen), "cycle":current in adjacency and adjacency[current] in seen})
    for pos,b in bypos.items():
        if b["name"] == "minecraft:chain_command_block" and pos not in reached:
            issues.append({"code":"no-internal-head", "pos":list(pos), "detail":"not reachable from an impulse/repeat head in this file; external or dynamic activation may be intentional"})
    report = {"size":data["size"], "command_blocks":len(blocks), "paths":paths, "geometry_review":issues,
              "geometry_scope":"static arrows only; redstone, delays, external blocks and dynamic setblock are not simulated"}
    return [(str(b["pos"]), b["block_entity"]["Command"]) for b in blocks], report


def read_commands(path: Path) -> tuple[list[tuple[str,str]], dict]:
    if path.suffix == ".mcstructure":
        return inspect_structure(path)
    text = path.read_text(encoding="utf-8-sig")
    if path.suffix == ".json":
        data = json.loads(text)
        commands = []
        for chain in data["chains"]:
            for index,item in enumerate(chain["commands"]):
                commands.append((f"{chain['id']}:{index+1}", item if isinstance(item,str) else item["command"]))
        return commands, {}
    commands = []
    for i,line in enumerate(text.splitlines(),1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line.startswith("[按钮 "):
            # Human listing is ambiguous: exact extraction should use binary.
            continue
        commands.append((str(i), re.sub(r"^\d{3,}\s+", "", line.strip())))
    return commands, {"input_scope":"plain lines; human button summaries skipped, use binary for complete extraction"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--forbid-tag", action="store_true", help="optional explicit project policy")
    parser.add_argument("--fmbe", action="store_true", help="inventory playanimation channels, public writes and possible competing writers")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    try:
        commands, geometry = read_commands(args.input)
        found = []
        for location,command in commands:
            for issue in audit_command(command, args.forbid_tag):
                found.append({"location":location, **issue})
        result = {"input":str(args.input), "commands":len(commands), "validation":"conservative_static_review",
                  "in_game":"not_run", "issues":found, **geometry}
        if args.fmbe:
            result["fmbe_animation_review"] = inspect_fmbe_animations(commands)
        if args.out:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
        print(json.dumps({k:v for k,v in result.items() if k not in ("issues","paths","geometry_review","fmbe_animation_review")},ensure_ascii=False))
        print(json.dumps({"errors":sum(x["level"]=="error" for x in found), "warnings":sum(x["level"]=="warning" for x in found),
                          "geometry_review":len(geometry.get("geometry_review",[])), "report":str(args.out) if args.out else None}))
        if not args.out:
            print(json.dumps(found,ensure_ascii=False,indent=2))
            if args.fmbe:
                print(json.dumps(result["fmbe_animation_review"],ensure_ascii=False,indent=2))
        return int(any(x["level"]=="error" for x in found))
    except (OSError,ValueError,KeyError,TypeError) as exc:
        parser.exit(1,f"error: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
