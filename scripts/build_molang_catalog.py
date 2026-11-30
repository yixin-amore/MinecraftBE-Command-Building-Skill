"""Build a lossless, merged-context Molang reference catalog.

Only rebuilding from XLSX requires openpyxl. Queries of the generated JSON use
standard-library tools. Source expressions are never corrected or executed.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

PACKAGE = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = PACKAGE / "assets" / "molang-expression-source.xlsx"
DEFAULT_JSON = PACKAGE / "assets" / "molang-expression-catalog.json"
DEFAULT_PROV = PACKAGE / "assets" / "molang-expression-provenance.json"
COLUMNS = {"kind": 1, "name": 2, "animation_id": 3, "bone": 4, "position": 5, "rotation": 6}
CHANNELS = ("position", "rotation")
MATH_FUNCTIONS = {
    "abs", "acos", "asin", "atan", "atan2", "ceil", "clamp", "cos", "exp", "floor",
    "hermite_blend", "lerp", "lerprotate", "ln", "max", "min", "min_angle", "mod",
    "pi", "pow", "round", "sin", "sqrt", "trunc", "random", "random_integer",
    "die_roll", "die_roll_integer",
}
DETERMINISTIC_MATH = MATH_FUNCTIONS - {"random", "random_integer", "die_roll", "die_roll_integer"}
QUERY_ARITY = {"life_time": 0, "anim_time": 0, "position": 1, "is_alive": 0, "is_baby": 0}
CALL_RE = re.compile(r"\b([A-Za-z_][A-Za-z_0-9]*(?:\.[A-Za-z_][A-Za-z_0-9]*)*)\s*\(")
REFERENCE_RE = re.compile(r"\b(?:query|variable|q|v|temp|t)\.[A-Za-z_][A-Za-z_0-9.]*")
SOURCE_ISSUES = {
    2: "Both source alias assignments target q1; do not silently change the second to q2.",
    150: "Source contains returnlerp; preserve and verify against the original animation.",
    153: "Source contains returnlerp; preserve and verify against the original animation.",
    896: "Source combines keyframe object notation and alias notes; not a scalar Molang script.",
    910: "Source combines keyframe object notation and alias notes; not a scalar Molang script.",
}


def clean(value):
    """Treat source placeholders as empty while retaining expression text verbatim."""
    if value is None:
        return None
    text = str(value)
    return None if text.strip() in ("", "无", "—", "-") else text


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def strip_strings(text):
    """Hide quoted literals before lexical inspection; this is not a parser."""
    return re.sub(r"'(?:\\.|[^'\\])*'|\"(?:\\.|[^\"\\])*\"", lambda m: " " * len(m.group()), text)


def calls(text):
    result = []
    for match in CALL_RE.finditer(strip_strings(text)):
        name = match.group(1)
        lower = name.lower()
        base = lower.split(".")[-1]
        if lower.startswith(("query.", "q.")):
            category, canonical = "query", "query." + lower.split(".", 1)[1]
        elif lower.startswith("math.") and base in MATH_FUNCTIONS:
            category, canonical = "math", "math." + base
        elif lower in MATH_FUNCTIONS:
            category, canonical = "math", "math." + lower
        elif re.fullmatch(r"[qv]\d*", lower):
            category, canonical = "local-alias", lower
        else:
            category, canonical = "suspect-or-unclassified", lower
        result.append({"name": name, "canonical_name": canonical, "category": category, "offset": match.start(1)})
    return result


def features(text):
    lexical = strip_strings(text)
    found = calls(text)
    math_names = {item["canonical_name"] for item in found if item["category"] == "math"}
    checks = [
        ("periodic", bool(math_names & {"math.sin", "math.cos"})),
        ("interpolation", bool(math_names & {"math.lerp", "math.lerprotate"})),
        ("bounded", "math.clamp" in math_names),
        ("conditional", "?" in lexical and ":" in lexical),
        ("current-channel", bool(re.search(r"\bthis\b", lexical, re.I))),
        ("vector-or-keyframe-data", "[" in lexical or "{" in lexical),
        ("local-alias-call", any(item["category"] == "local-alias" for item in found)),
        ("assignment-alias", bool(re.search(r"\b[qv]\d*\s*=(?!=)", lexical))),
    ]
    return [key for key, enabled in checks if enabled]


def category(animation):
    text = (animation or "").lower()
    groups = [
        ("look-at/aim", ("look_at", "lookat")),
        ("locomotion", ("walk", "move", "run", "swim", "fly", "flop", "sprint")),
        ("idle/bob", ("idle", "bob", "resting", "general", "base")),
        ("attack/action", ("attack", "charge", "wield", "hold", "riposte", "bite", "hurt")),
        ("equipment/item", ("armor", "item", "crossbow", "bow", "trident", "spyglass", "map", "shield", "equipped")),
        ("state/condition", ("pregnant", "baby", "laying", "sneak", "riding", "angry", "scared", "eating")),
    ]
    return [name for name, keys in groups if any(key in text for key in keys)] or ["general animation transform"]


def merged_context(sheet):
    """Resolve every merged coordinate to its top-left cell and source range."""
    lookup = {}
    for merged in sheet.merged_cells.ranges:
        anchor = sheet.cell(merged.min_row, merged.min_col)
        for row in range(merged.min_row, merged.max_row + 1):
            for column in range(merged.min_col, merged.max_col + 1):
                if column <= 6:
                    lookup[(row, column)] = (anchor.coordinate, str(merged), anchor.value)
    return lookup


def context_cell(sheet, lookup, row, column):
    cell = sheet.cell(row, column)
    anchor, merged, value = lookup.get((row, column), (cell.coordinate, None, cell.value))
    return {"value": clean(value), "source_cell": anchor, "merged_range": merged, "inherited": anchor != cell.coordinate}


def canonical_id(channel, formula):
    digest = hashlib.sha256((channel + "\0" + formula).encode("utf-8")).hexdigest()[:20]
    return "mf-" + digest


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def build(source=DEFAULT_SOURCE, output_json=DEFAULT_JSON, output_prov=DEFAULT_PROV, output_md=None):
    """Return the catalog and write JSON/provenance. Markdown is maintained separately."""
    if output_md is not None:
        raise ValueError("The short Molang guide is maintained separately; output_md is no longer generated.")
    try:
        from openpyxl import load_workbook
    except ImportError as exc:
        raise RuntimeError("openpyxl is required only when rebuilding the Molang XLSX catalog") from exc
    from molang_semantics import analyze_formula, describe_symbol

    source = Path(source).resolve()
    workbook = load_workbook(source, data_only=False, read_only=False)
    sheet = workbook.active
    merged = merged_context(sheet)
    records = []
    instance_by_cell = {}
    canonical = {}
    instances = []
    kinds = Counter()
    raw_texts = set()
    channel_counts = Counter()
    inherited_counts = Counter()

    for row in range(2, sheet.max_row + 1):
        raw = {key: sheet.cell(row, column).value for key, column in COLUMNS.items()}
        if not any(value is not None for value in raw.values()):
            continue
        resolved = {key: context_cell(sheet, merged, row, column) for key, column in COLUMNS.items()}
        kind = str(raw["kind"] or "").strip()
        name = str(raw["name"] or "").strip()
        animation, bone = resolved["animation_id"]["value"], resolved["bone"]["value"]
        raw_expressions = {channel: clean(raw[channel]) for channel in CHANNELS}
        joined = "\n".join(resolved[channel]["value"] or "" for channel in CHANNELS)
        for key, item in resolved.items():
            if item["inherited"] and item["value"] is not None:
                inherited_counts[key] += 1
        kinds[kind] += 1
        records.append({
            "source_row": row, "kind": kind, "name": name,
            "raw_cells": raw, "resolved_context": resolved,
            "animation_id": animation, "bone": bone, "expressions": raw_expressions,
            "formula_instance_ids": [], "formula_ids": [],
            "features": features(joined), "categories": category(animation),
            "references": sorted(set(REFERENCE_RE.findall(strip_strings(joined)))),
            "raw_molang_status": "reference-only",
            "annotation_evidence": "DERIVED; raw source and merged-cell relationships are USER_SOURCE, not GAME evidence",
        })
        for channel, formula in raw_expressions.items():
            if formula is None:
                continue
            cell = sheet.cell(row, COLUMNS[channel]).coordinate
            identifier = canonical_id(channel, formula)
            instance_id = "mi-" + cell
            context = {"kind": kind, "name": name, "animation_id": animation, "bone": bone, "source_row": row}
            analysis = analyze_formula(formula, channel, context=context)
            item = {
                "id": instance_id, "source_row": row, "source_cell": cell,
                "channel": channel, "formula": formula, "canonical_id": identifier,
                "animation_id": animation, "bone": bone,
                "linked_rows": [], "analysis": analysis,
                "calls": calls(formula), "features": features(formula),
                "references": sorted(set(REFERENCE_RE.findall(strip_strings(formula)))),
            }
            instances.append(item)
            instance_by_cell[cell] = item
            channel_counts[channel] += 1
            raw_texts.add(formula)
            group = canonical.setdefault(identifier, {
                "id": identifier, "channel": channel, "formula": formula,
                "normalized": " ".join(formula.split()), "source_rows": [], "instance_ids": [],
                "linked_rows": [], "animations": set(), "bones": set(),
                "analysis": analysis,
            })
            group["source_rows"].append(row)
            group["instance_ids"].append(instance_id)
            if animation:
                group["animations"].add(animation)
            if bone:
                group["bones"].add(bone)

    for record in records:
        for channel in CHANNELS:
            context = record["resolved_context"][channel]
            instance = instance_by_cell.get(context["source_cell"])
            if instance is not None:
                record["formula_instance_ids"].append(instance["id"])
                record["formula_ids"].append(instance["canonical_id"])
                instance["linked_rows"].append(record["source_row"])
                canonical[instance["canonical_id"]]["linked_rows"].append(record["source_row"])
        record["channels"] = [channel for channel in CHANNELS if record["resolved_context"][channel]["value"] is not None]

    symbols = []
    for name in sorted({record["name"] for record in records}):
        matches = [record for record in records if record["name"] == name]
        kind = matches[0]["kind"]
        semantics = describe_symbol(name, kind)
        symbols.append({
            "name": name, "kind": kind, **semantics,
            "row_count": len(matches), "source_rows": [record["source_row"] for record in matches],
            "animations": sorted({record["animation_id"] for record in matches if record["animation_id"]}),
            "bones": sorted({record["bone"] for record in matches if record["bone"]}),
            "formula_ids": sorted({identifier for record in matches for identifier in record["formula_ids"]}),
            "formula_instance_ids": sorted({identifier for record in matches for identifier in record["formula_instance_ids"]}),
            "game_version_status": "target-version-required",
        })

    call_groups = {}
    for instance in instances:
        for item in instance["calls"]:
            key = (item["category"], item["canonical_name"])
            group = call_groups.setdefault(key, {
                "name": item["canonical_name"], "category": item["category"], "spellings": set(),
                "call_count": 0, "formula_instance_ids": set(), "formula_ids": set(),
            })
            group["call_count"] += 1
            group["spellings"].add(item["name"])
            group["formula_instance_ids"].add(instance["id"])
            group["formula_ids"].add(instance["canonical_id"])
    call_index = []
    for key in sorted(call_groups):
        group = call_groups[key]
        group["formula_instance_count"] = len(group["formula_instance_ids"])
        group["canonical_formula_count"] = len(group["formula_ids"])
        for field in ("spellings", "formula_instance_ids", "formula_ids"):
            group[field] = sorted(group[field])
        if group["category"] == "math":
            base = group["name"].split(".", 1)[1]
            group["mcsim_status"] = "deterministic scalar subset after math namespace conversion" if base in DETERMINISTIC_MATH else "random-family calls are rejected by this simulator"
        elif group["category"] == "query":
            base = group["name"].split(".", 1)[1]
            group["parser_accepts"] = base in QUERY_ARITY
            group["mcsim_status"] = "see symbol parser_accepts and runtime_behavior; acceptance does not imply game state simulation"
        else:
            group["mcsim_status"] = "not directly executable as a supported named function; source context required"
        call_index.append(group)

    canonical_formulas = []
    for identifier in sorted(canonical):
        group = canonical[identifier]
        for field in ("animations", "bones", "linked_rows"):
            group[field] = sorted(set(group[field]))
        # The same raw formula may bind different aliases at different anchors.
        # Retain per-instance analysis; the canonical analysis is explicitly representative.
        group["analysis_scope"] = "representative first anchor; inspect formula_instances for per-anchor context"
        canonical_formulas.append(group)

    issues = []
    for record in records:
        row = record["source_row"]
        raw = "\n".join(value or "" for value in record["expressions"].values())
        reasons = []
        if row in SOURCE_ISSUES:
            reasons.append(SOURCE_ISSUES[row])
        if re.search(r"(?:=\s+=|!\s+=|<\s+=|>\s+=)", raw):
            reasons.append("Spaced multi-character operator in source; do not normalize without verification.")
        if any(item["category"] == "local-alias" for item in calls(raw)):
            reasons.append("q/v alias call notation needs source alias/context resolution; it is not a declared official function.")
        if reasons:
            issues.append({"source_row": row, "issues": reasons, "status": "preserved-unmodified"})

    input_hash = sha256(source)
    bundled = DEFAULT_SOURCE.exists() and sha256(DEFAULT_SOURCE) == input_hash
    source_record = {
        "filename": source.name, "sha256": input_hash,
        "bundled_path": "assets/molang-expression-source.xlsx" if bundled else None,
        "worksheet": sheet.title, "header_row": [sheet.cell(1, column).value for column in range(1, 7)],
        "evidence": "USER_SOURCE text and merge relationships; DERIVED annotations; no target-game validation",
    }
    catalog = {
        "schema": "mctskill.molang-expression-catalog.v3", "source": source_record,
        "summary": {
            "rows": len(records), "kind_counts": dict(kinds),
            "merged_ranges": len(sheet.merged_cells.ranges),
            "expression_cells": len(instances), "expression_cells_by_channel": dict(channel_counts),
            "unique_expression_texts": len(raw_texts), "canonical_formula_groups": len(canonical_formulas),
            "unique_query_names": sum(item["kind"] == "query" for item in symbols),
            "unique_variable_names": sum(item["kind"] == "variable" for item in symbols),
            "raw_animation_id_anchors": sum(clean(record["raw_cells"]["animation_id"]) is not None for record in records),
            "raw_bone_anchors": sum(clean(record["raw_cells"]["bone"]) is not None for record in records),
            "inherited_context_cells_by_field": dict(inherited_counts),
            "missing_resolved_context_by_field": {field: sum(record["resolved_context"][field]["value"] is None for record in records) for field in ("animation_id", "bone")},
            "linked_formula_contexts": sum(len(record["formula_instance_ids"]) for record in records),
            "counting_rules": "Raw non-placeholder formula anchors only; inherited formula links do not increase expression_cells. Canonical IDs use exact channel + raw text; whitespace-normalized text is a search hint only.",
        },
        "simulator_boundary": {
            "raw_status": "reference-only", "supported_namespace": ["v/variable", "t/temp", "q/query", "math"],
            "not_directly_supported_from_workbook": ["bare sin/cos/lerp/etc.", "bone vector literals", "this", "table-local q/v aliases", "most animation queries"],
            "query_runtime": {
                "life_time": "(tick - entity.born) / 20", "anim_time": "(tick - animation.since) / 20",
                "position": "entity.pos[clamp(trunc(axis),0,2)]", "is_alive": "constant 1",
                "is_baby": "parser accepts; missing runtime branch defaults to 0",
            },
            "standalone_cli_query_runtime": {
                "life_time": "tick / 20 (no entity birth context)",
                "anim_time": "(tick - since) / 20",
                "position": "caller-provided position[clamp(trunc(axis),0,2)]",
                "is_alive": "constant 1", "is_baby": "parser accepts; default 0",
            },
            "unassigned_variable": "null in the evaluator; not a guaranteed numeric zero",
            "source_files": ["tools/mc-command-sim/vendor/src/engine/molang.ts", "tools/mc-command-sim/vendor/src/engine/molang-commands.ts", "tools/mc-command-sim/mctool.ts"],
        },
        "symbol_index": symbols,
        "call_counting_rules": "Lexical call tokens in original non-placeholder formula anchors, including nested occurrences; quoted strings are masked. Inherited context links are not counted again. Categories do not assert that an expression parses or executes in a target runtime.",
        "call_index": call_index,
        "function_index": [item for item in call_index if item["category"] == "math"],
        "query_call_index": [item for item in call_index if item["category"] == "query"],
        "alias_call_index": [item for item in call_index if item["category"] == "local-alias"],
        "suspect_call_index": [item for item in call_index if item["category"] == "suspect-or-unclassified"],
        "canonical_formulas": canonical_formulas, "formula_instances": instances,
        "source_issues": issues, "suspect_source_rows": [item["source_row"] for item in issues], "records": records,
    }
    provenance = {
        "schema": "mctskill.molang-expression-provenance.v2",
        "source": source_record, "rows_preserved": len(records),
        "interpretation": "Workbook cell text is preserved with separate merge resolution. Symbol and formula explanations are derived or source-checked annotations, not official version-independent or game-tested semantics. Canonical formula interpretation is representative; each anchor retains its own analysis.",
        "sha256": input_hash,
    }
    write_json(output_json, catalog)
    write_json(output_prov, provenance)
    workbook.close()
    return catalog


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", nargs="?", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--json", dest="output_json", type=Path, default=DEFAULT_JSON)
    parser.add_argument("--provenance", dest="output_prov", type=Path, default=DEFAULT_PROV)
    args = parser.parse_args()
    catalog = build(args.source, args.output_json, args.output_prov)
    print(json.dumps(catalog["summary"], ensure_ascii=False))


if __name__ == "__main__":
    main()
