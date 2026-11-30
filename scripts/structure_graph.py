#!/usr/bin/env python3
"""Inspect a physical Bedrock command-block graph (STATIC; never runs Minecraft)."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter, deque
from pathlib import Path
from typing import Any

try:
    from .command_audit import VECTORS, command_tokens, mask_strings
    from .structure_io import loads_nbt, plain, validate_structure
except ImportError:
    from command_audit import VECTORS, command_tokens, mask_strings
    from structure_io import loads_nbt, plain, validate_structure

SCHEMA = "mct.structure-graph.v1"
REPORT_SCHEMA = "mct.structure-graph-report.v1"
FACING = {"down": 0, "up": 1, "north": 2, "south": 3, "west": 4, "east": 5}
MODES = {"minecraft:command_block": "impulse", "minecraft:repeating_command_block": "repeat",
         "minecraft:chain_command_block": "chain"}
OPTIONAL_NBT = {"auto": "auto", "delay": "TickDelay", "powered": "powered",
                "execute_on_first_tick": "ExecuteOnFirstTick", "track_output": "TrackOutput",
                "conditional_mode": "conditionalMode", "command_version": "Version",
                "saved_success_count": "SuccessCount", "saved_condition_met": "conditionMet"}


class GraphError(ValueError):
    """Invalid explicit graph or unsupported graph input."""


def schema_description() -> dict[str, Any]:
    """Machine-readable input contract; intentionally not a gameplay example."""
    return {
        "schema": SCHEMA,
        "required": {"nodes": "array; an empty array is valid"},
        "node_required": {"pos": "three integer local coordinates; no bools",
                          "facing": "0..5 or down/up/north/south/west/east",
                          "mode": "impulse | repeat | chain", "conditional": "boolean",
                          "command": "string; empty commands are allowed"},
        "node_optional": {"id": "unique nonempty string; defaults to x,y,z",
                          "auto": "boolean or null", "powered": "boolean or null",
                          "delay": "nonnegative integer or null",
                          "execute_on_first_tick": "boolean or null", "track_output": "boolean or null",
                          "metadata": "JSON object; arbitrary extra fields are retained"},
        "top_level_optional": {"schema": SCHEMA, "metadata": "JSON object"},
        "unknown_fields": "retained under metadata.input_extra; never used as edges",
        "edge_contract": "Edges derive from pos/facing; supplied edges are rejected.",
        "coordinates": "JSON coordinates are verbatim; mcstructure coordinates are local, with source origin retained.",
        "vectors": {str(key): list(value) for key, value in VECTORS.items()},
        "evidence": "STATIC only; no scheduling, runtime success or game compatibility proof",
    }


def _position(value: Any, label: str) -> list[int]:
    if not isinstance(value, (list, tuple)) or len(value) != 3 or any(type(v) is not int for v in value):
        raise GraphError(f"{label} must contain three integers")
    return list(value)


def _object(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise GraphError(f"{label} must be an object")
    return value


def normalize_graph(value: Any) -> dict[str, Any]:
    """Validate explicit geometry; never infer missing geometry or success."""
    data = _object(value, "graph")
    if data.get("schema", SCHEMA) != SCHEMA:
        raise GraphError(f"unsupported graph schema; expected {SCHEMA}")
    if any(key in data for key in ("edges", "propagation_edges", "condition_dependencies")):
        raise GraphError("input edges are unsupported; derive edges from nodes")
    if not isinstance(data.get("nodes"), list):
        raise GraphError("graph.nodes must be an array")
    metadata = dict(_object(data.get("metadata", {}), "graph.metadata"))
    extra = {k: v for k, v in data.items() if k not in ("schema", "nodes", "metadata")}
    if extra:
        metadata["input_extra"] = extra
    nodes, positions, identifiers, missing = [], set(), set(), []
    required = ("pos", "facing", "mode", "conditional", "command")
    optional = ("auto", "powered", "delay", "execute_on_first_tick", "track_output")
    for index, value in enumerate(data["nodes"]):
        label = f"nodes[{index}]"
        node = _object(value, label)
        absent = [key for key in required if key not in node]
        if absent:
            raise GraphError(f"{label} is missing {', '.join(absent)}")
        pos = _position(node["pos"], label + ".pos")
        facing = FACING.get(node["facing"]) if isinstance(node["facing"], str) else node["facing"]
        if type(facing) is not int or facing not in VECTORS:
            raise GraphError(f"{label}.facing must be 0..5 or a named direction")
        if node["mode"] not in ("impulse", "repeat", "chain"):
            raise GraphError(f"{label}.mode must be impulse, repeat or chain")
        if type(node["conditional"]) is not bool or not isinstance(node["command"], str):
            raise GraphError(f"{label}.conditional must be boolean and .command must be string")
        identifier = node.get("id", ",".join(map(str, pos)))
        if not isinstance(identifier, str) or not identifier.strip():
            raise GraphError(f"{label}.id must be a nonempty string")
        if identifier in identifiers or tuple(pos) in positions:
            raise GraphError(f"{label} duplicates an id or physical position")
        identifiers.add(identifier)
        positions.add(tuple(pos))
        normalized = {"id": identifier, "pos": pos, "facing": facing,
                      "mode": node["mode"], "conditional": node["conditional"], "command": node["command"]}
        for key in optional:
            item = node.get(key)
            if item is not None and ((key == "delay" and (type(item) is not int or item < 0))
                                     or (key != "delay" and type(item) is not bool)):
                raise GraphError(f"{label}.{key} must be {'a nonnegative integer' if key == 'delay' else 'boolean'} or null")
            normalized[key] = item
        node_metadata = dict(_object(node.get("metadata", {}), label + ".metadata"))
        extra = {k: v for k, v in node.items() if k not in (*required, *optional, "id", "metadata")}
        if extra:
            node_metadata["input_extra"] = extra
        normalized["metadata"] = node_metadata
        nodes.append(normalized)
        absent = [key for key in optional if node.get(key) is None]
        if absent:
            missing.append({"node": identifier, "fields": absent,
                            "effect": "unknown; activation and delays are not inferred"})
    return {"schema": SCHEMA, "nodes": nodes, "metadata": metadata, "missing_metadata": missing}


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise GraphError(f"duplicate JSON key {key!r}")
        value[key] = item
    return value


def _nonfinite(value: str) -> Any:
    raise GraphError(f"non-finite JSON number {value}")


def _structure_graph(raw: bytes) -> dict[str, Any]:
    root_name, root = loads_nbt(raw)
    inspected = validate_structure(root)
    nodes, missing = [], []
    for block in inspected["command_blocks"]:
        be = block["block_entity"]
        node = {"pos": block["pos"], "facing": block["states"]["facing_direction"],
                "conditional": bool(block["states"]["conditional_bit"]),
                "mode": MODES[block["name"]], "command": be["Command"],
                "metadata": {"block_name": block["name"], "states": block["states"],
                             "palette_version": block["palette_version"], "block_entity": be}}
        for field, key in OPTIONAL_NBT.items():
            if key in be:
                item = be[key]
                if field in ("auto", "powered", "execute_on_first_tick", "track_output"):
                    item = bool(item) if type(item) is int and item in (0, 1) else None
                node[field] = item
        node_id = ",".join(map(str, block["pos"]))
        absent = [key for key in OPTIONAL_NBT.values() if key not in be]
        if absent:
            missing.append({"node": node_id, "fields": absent, "effect": "NBT field absent; no default supplied"})
        nodes.append(node)
    d = root.value
    structure = d["structure"].value
    palette = structure["palette"].value
    default = palette["default"].value
    metadata = {
        "root_name": root_name, "size": inspected["size"], "origin": inspected["origin"],
        "coordinate_space": "structure_local", "volume": inspected["volume"],
        "entity_count": inspected["entity_count"], "palette_entries": inspected["palette_entries"],
        "root_fields": {k: plain(v) for k, v in d.items() if k != "structure"},
        "structure_fields": {k: plain(v) for k, v in structure.items() if k not in ("palette", "block_indices")},
        "palette_fields": {k: plain(v) for k, v in palette.items() if k != "default"},
        "default_palette_fields": {k: plain(v) for k, v in default.items()
                                   if k not in ("block_palette", "block_position_data")},
        "retention_scope": "Command-block states, palette version and all block-entity values retained. NBT scalar widths, raw index arrays and non-command blocks are not reproduced; source is never rewritten.",
    }
    graph = normalize_graph({"nodes": nodes, "metadata": metadata})
    graph["missing_metadata"].extend(missing)
    graph["occupied_positions"] = {tuple(block["pos"]): block["name"] for block in inspected["blocks"]}
    graph["structure_bounds"] = inspected["size"]
    graph["metadata_review"] = [
        {"node": node["id"], "severity": "review", "code": "conditional-metadata-disagreement",
         "detail": "Palette conditional_bit differs from saved conditionalMode; no NBT repair performed."}
        for node in graph["nodes"]
        if "conditionalMode" in node["metadata"]["block_entity"]
        and node["metadata"]["block_entity"]["conditionalMode"] != int(node["conditional"])
    ]
    return graph


def load_graph(path: str | Path) -> dict[str, Any]:
    """Read a source with existing codecs and attach its byte-level SHA-256."""
    path = Path(path)
    if path.stat().st_size > 64 * 1024 * 1024:
        raise GraphError("input exceeds 64 MiB inspection budget")
    raw = path.read_bytes()
    if path.suffix.lower() == ".mcstructure":
        graph, kind = _structure_graph(raw), "mcstructure"
    elif path.suffix.lower() == ".json":
        value = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique_object,
                           parse_constant=_nonfinite)
        graph, kind = normalize_graph(value), "explicit_json_graph"
    else:
        raise GraphError("input must be .json explicit graph or .mcstructure")
    graph["source"] = {"path": str(path.resolve()), "kind": kind,
                       "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}
    return graph


def _components(ids: list[str], adjacency: dict[str, list[str]], reverse: dict[str, list[str]]) -> list[list[str]]:
    """Iterative Kosaraju: large chains never consume Python recursion depth."""
    seen, order = set(), []
    for start in ids:
        if start in seen:
            continue
        seen.add(start)
        stack = [(start, False)]
        while stack:
            node, exiting = stack.pop()
            if exiting:
                order.append(node)
                continue
            stack.append((node, True))
            for target in adjacency[node]:
                if target not in seen:
                    seen.add(target)
                    stack.append((target, False))
    seen.clear()
    result = []
    for start in reversed(order):
        if start in seen:
            continue
        seen.add(start)
        group, stack = [], [start]
        while stack:
            node = stack.pop()
            group.append(node)
            for target in reverse[node]:
                if target not in seen:
                    seen.add(target)
                    stack.append(target)
        result.append(sorted(group))
    return result


def _reach_counts(components: list[list[str]], adjacency: dict[str, list[str]]) -> dict[str, int]:
    """Distinct potential visits per entry in O(V+E), using outdegree <= 1."""
    membership = {node: index for index, group in enumerate(components) for node in group}
    after, before = {}, [[] for _ in components]
    for node, targets in adjacency.items():
        for target in targets:
            source, destination = membership[node], membership[target]
            if source != destination:
                after[source] = destination
    for source, destination in after.items():
        before[destination].append(source)
    counts = [len(group) for group in components]
    queue = deque(index for index in range(len(components)) if index not in after)
    while queue:
        target = queue.popleft()
        for source in before[target]:
            counts[source] += counts[target]
            queue.append(source)
    return {node: counts[index] for node, index in membership.items()}


def _command_inventory(nodes: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    dynamic, selectors, commands_with_selectors, execute_commands = [], 0, 0, 0
    unparsed = []
    for node in nodes:
        command = node["command"]
        masked = mask_strings(command)
        count = len(re.findall(r"(?<![\w@])@(?:initiator|[aeprs])(?=\[|\s|$)", masked))
        selectors += count
        commands_with_selectors += int(count > 0)
        try:
            tokens = command_tokens(command.lstrip().lstrip("/"))
        except ValueError as exc:
            unparsed.append({"node": node["id"], "reason": str(exc)})
            continue
        starts = [index for index in range(len(tokens)) if index == 0 or tokens[index - 1] == "run"]
        execute_commands += int(any(tokens[index] == "execute" for index in starts))
        found = set()
        for index in starts:
            if tokens[index] in ("setblock", "clone"):
                found.add(tokens[index])
                dynamic.append({"node": node["id"], "operation": tokens[index],
                                "token_index": index, "arguments": tokens[index + 1:],
                                "command": command, "target_resolution": "not_evaluated",
                                "effect": "possible world/topology mutation; later geometry unknown"})
        # Old execute syntax, aliases and indirect function calls need a grammar/
        # world context. Keep uncertain lexical candidates visible as review.
        for operation in ("setblock", "clone"):
            if operation not in found and re.search(rf"\b{operation}\b", masked):
                unparsed.append({"node": node["id"], "reason": f"{operation} token outside direct/run command position; review manually"})
    return dynamic, {
        "selector_occurrences": selectors, "commands_with_selectors": commands_with_selectors,
        "commands_containing_execute": execute_commands, "selector_expansion": "unknown",
        "execute_context_expansion": "unknown", "unparsed_or_ambiguous_commands": unparsed,
        "scan_scope": "Lexical selectors outside quotes; dynamic operations at direct/run positions only. Not a command grammar or indirect function inventory.",
    }


def analyze_graph(graph: dict[str, Any]) -> dict[str, Any]:
    """Analyze a graph returned by load_graph/normalize_graph, without mutation.

    Call normalize_graph first for an untrusted in-memory input. JSON input is
    never interpreted as a schedule; a chain target is necessary for propagation.
    """
    nodes = graph["nodes"]
    by_id = {node["id"]: node for node in nodes}
    by_pos = {tuple(node["pos"]): node for node in nodes}
    ids = list(by_id)
    adjacency, reverse = {key: [] for key in ids}, {key: [] for key in ids}
    edges, stops, dependencies = [], [], []
    reviews = list(graph.get("metadata_review", []))
    occupied = graph.get("occupied_positions", {})

    def occupancy(pos: tuple[int, int, int]) -> str:
        if pos in occupied:
            return occupied[pos]
        bounds = graph.get("structure_bounds")
        if bounds and any(pos[index] < 0 or pos[index] >= bounds[index] for index in range(3)):
            return "outside_structure"
        return "not_a_listed_command_block"

    for node in nodes:
        pos, vector = node["pos"], VECTORS[node["facing"]]
        target_pos = tuple(pos[index] + vector[index] for index in range(3))
        target = by_pos.get(target_pos)
        if target is not None and target["mode"] == "chain":
            edges.append({"from": node["id"], "to": target["id"]})
            adjacency[node["id"]].append(target["id"])
            reverse[target["id"]].append(node["id"])
        else:
            stops.append({"node": node["id"], "target_pos": list(target_pos),
                          "target": target["id"] if target else None,
                          "reason": "target_is_not_chain" if target else "no_listed_chain_target",
                          "occupancy": target["mode"] if target else occupancy(target_pos)})
    for node in nodes:
        if not node["conditional"]:
            continue
        vector = VECTORS[node["facing"]]
        behind = tuple(node["pos"][index] - vector[index] for index in range(3))
        source = by_pos.get(behind)
        item = {"node": node["id"], "source": source["id"] if source else None,
                "source_pos": list(behind), "incoming_sources": reverse[node["id"]],
                "source_status": "listed_command_block" if source else "no_internal_success_source",
                "matches_incoming_path": source["id"] in reverse[node["id"]] if source else False,
                "runtime_success": "unknown",
                "source_command_status": ("nonempty_runtime_result_unknown" if source["command"].strip()
                                          else "empty_connector_success_unknown") if source else "not_available"}
        dependencies.append(item)
        if source is None:
            reviews.append({"node": node["id"], "severity": "review", "code": "missing-success-source",
                            "source_pos": list(behind), "occupancy": occupancy(behind),
                            "detail": "No command-block success source is present at the physical back in this input; external/dynamic sources remain possible."})
        elif not item["matches_incoming_path"]:
            reviews.append({"node": node["id"], "severity": "review", "code": "physical-back-side-read",
                            "detail": "Physical-back success source differs from propagation predecessors; an intentional conditional side read is allowed."})
        if source is not None and not source["command"].strip():
            reviews.append({"node": node["id"], "severity": "review", "code": "empty-success-source",
                            "detail": "Physical-back source has empty command text. Connector success is unknown and is not counted as business command work."})
    entries = [{"node": node["id"], "mode": node["mode"], "conditional": node["conditional"],
                "auto": node["auto"], "powered": node["powered"], "delay": node["delay"],
                "activation": "independent_entry_candidate; schedule and power not simulated"}
               for node in nodes if node["mode"] != "chain"]
    reached = {entry["node"] for entry in entries}
    queue = deque(reached)
    while queue:
        current = queue.popleft()
        for target in adjacency[current]:
            if target not in reached:
                reached.add(target)
                queue.append(target)
    unreachable = [key for key in ids if key not in reached]
    for key in unreachable:
        reviews.append({"node": key, "severity": "review", "code": "unreachable-from-internal-entry",
                        "detail": "Not statically reachable from a listed impulse/repeat entry; external/dynamic activation is not excluded."})
    components = _components(ids, adjacency, reverse)
    cycles = [group for group in components if len(group) > 1 or (group and group[0] in adjacency[group[0]])]
    reach_counts = _reach_counts(components, adjacency)
    merges = [{"node": key, "incoming": sources} for key, sources in reverse.items() if len(sources) > 1]
    dynamic, lexical_budget = _command_inventory(nodes)
    nonempty = [node for node in nodes if node["command"].strip()]
    by_mode = Counter(node["mode"] for node in nodes)
    budget = {
        "scope": "Static inventory and distinct geometric reachability, not executed commands or milliseconds.",
        "independent_entries": len(entries),
        "entries_by_mode": {mode: by_mode[mode] for mode in ("impulse", "repeat")},
        "command_blocks": len(nodes), "nonempty_commands": len(nonempty),
        "empty_connectors": len(nodes) - len(nonempty),
        "command_utf8_bytes": sum(len(node["command"].encode("utf-8")) for node in nodes),
        "reachable_distinct_blocks": len(reached),
        "reachable_nonempty_commands": sum(node["id"] in reached for node in nonempty),
        "per_entry_distinct_potential_visits": [{"node": entry["node"], "blocks": reach_counts[entry["node"]]}
                                                for entry in entries],
        "dynamic_write_commands": len(dynamic), "cycle_components": len(cycles),
        "per_tick_command_executions": None, "runtime_ms": None,
        "unknowns": ["entry power/scheduling", "condition success and refresh", "delays and same-tick revisit",
                     "external blocks", "dynamic world writes", "selector/context expansion", "function bodies"],
        **lexical_budget,
    }
    return {
        "schema": REPORT_SCHEMA, "input_schema": SCHEMA, "evidence_layer": "STATIC",
        "validation": "conservative_static_review", "in_game": "not_run", "simulation": "not_run",
        "source": graph.get("source", {"kind": "in_memory", "sha256": None}),
        "source_metadata": graph.get("metadata", {}), "missing_metadata": graph.get("missing_metadata", []),
        "nodes": nodes, "propagation_edges": edges, "propagation_stops": stops,
        "condition_dependencies": dependencies, "independent_entries": entries,
        "external_chain_entry_candidates": [key for key in ids if by_id[key]["mode"] == "chain" and not reverse[key]],
        "unreachable_nodes": unreachable,
        "missing_success_sources": [item for item in dependencies if item["source"] is None],
        "merges": merges, "strongly_connected_components": components, "cycles": cycles,
        "dynamic_points": dynamic, "static_budget": budget, "review_points": reviews,
        "geometry_contract": {"propagation": "b + facing -> adjacent chain block only",
                              "condition": "conditional block b reads physical b - facing, independently of propagation",
                              "empty_command": "non-business connector; runtime success unknown",
                              "reachability": "over-approximation from every impulse/repeat entry, ignoring conditions/power/delay",
                              "cycles": "static SCC only; does not prove infinite game execution"},
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", type=Path, help="explicit graph .json or .mcstructure")
    parser.add_argument("--json", "--out", dest="output", type=Path, help="full JSON report path, or - for stdout")
    parser.add_argument("--schema", action="store_true", help="print input schema contract without an input")
    args = parser.parse_args(argv)
    try:
        if args.schema:
            report = schema_description()
        elif args.input is None:
            parser.error("input is required unless --schema is used")
        else:
            if args.output and str(args.output) != "-" and args.input.resolve() == args.output.resolve():
                raise GraphError("output must not overwrite the input source")
            report = analyze_graph(load_graph(args.input))
        encoded = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        if args.output and str(args.output) != "-":
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(encoded, encoding="utf-8")
            print(json.dumps({"report": str(args.output), "evidence_layer": "STATIC",
                              "nodes": len(report.get("nodes", [])), "in_game": "not_run"}, ensure_ascii=False))
        else:
            print(encoded, end="")
        return 0
    except (OSError, ValueError, TypeError, KeyError, RecursionError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
