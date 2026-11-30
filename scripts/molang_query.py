#!/usr/bin/env python3
"""Read the bundled Molang reference without loading its entire catalog.

This tool retrieves source evidence and derived notes, not game validation.
It needs only Python's standard library; rebuilding from XLSX is separate.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys

PACKAGE = Path(__file__).resolve().parents[1]
DEFAULT_CATALOG = PACKAGE / "assets" / "molang-expression-catalog.json"
BOUNDARY = "USER_SOURCE / DERIVED reference; parser acceptance, offline behavior and target-game verification are separate."


def load_catalog(path: Path | str = DEFAULT_CATALOG) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("schema") != "mctskill.molang-expression-catalog.v3":
        raise ValueError("expected an MCT Molang v3 catalog with merged context and stable formula IDs; rebuild or select the current catalog")
    for key in ("records", "symbol_index", "canonical_formulas"):
        if key not in data or not isinstance(data[key], (list, dict)):
            raise ValueError(f"catalog is missing collection: {key}")
    return data


def collection(data: dict, key: str) -> list[dict]:
    value = data.get(key, [])
    if isinstance(value, dict):
        return [{"id": identifier, **item} for identifier, item in value.items()]
    return value


def normalize_symbol(name: str) -> str:
    value = re.sub(r"\s+", "", name)
    if value.startswith("q."):
        value = "query." + value[2:]
    elif value.startswith("v."):
        value = "variable." + value[2:]
    return value


def context_value(record: dict, field: str):
    value = record.get("resolved_context", {}).get(field)
    if isinstance(value, dict):
        return value.get("value")
    return value if value is not None else record.get(field)


def snippet(value, limit: int = 140) -> str:
    text = " ".join(str(value or "").split())
    return text if len(text) <= limit else text[:limit - 1] + "…"


def row_brief(record: dict) -> dict:
    return {
        "source_row": record["source_row"],
        "kind": record.get("kind"),
        "name": record.get("name"),
        "animation_id": context_value(record, "animation_id"),
        "bone": context_value(record, "bone"),
        "formula_ids": record.get("formula_ids", []),
        "formula_instance_ids": record.get("formula_instance_ids", []),
    }


def paginate(items: list, offset: int = 0, limit: int = 10) -> dict:
    if offset < 0:
        raise ValueError("offset must be at least 0")
    if not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")
    if offset and offset >= len(items):
        raise ValueError(f"offset {offset} is outside {len(items)} results")
    end = offset + limit
    return {"total": len(items), "offset": offset, "limit": limit,
            "next_offset": end if end < len(items) else None,
            "items": items[offset:end]}


def summary(data: dict) -> dict:
    return {"schema": data["schema"], "source": data.get("source", {}),
            "summary": data.get("summary", {}),
            "catalog_sizes": {key: len(collection(data, key)) for key in
                              ("records", "symbol_index", "formula_instances", "canonical_formulas")},
            "boundary": BOUNDARY}


def get_row(data: dict, number: int) -> dict:
    matches = [item for item in collection(data, "records") if item.get("source_row") == number]
    if not matches:
        raise ValueError(f"Excel row {number} is absent; row 1 is the header")
    return matches[0]


def get_symbol(data: dict, name: str) -> dict:
    name = normalize_symbol(name)
    matches = [item for item in collection(data, "symbol_index")
               if normalize_symbol(item.get("name", "")) == name]
    if not matches:
        raise ValueError(f"symbol {name!r} is absent; use search for partial names")
    return matches[0]


def symbol_view(symbol: dict, *, offset: int = 0, limit: int = 10, full: bool = False) -> dict:
    if full:
        return symbol
    large_lists = {"source_rows", "animations", "bones", "formula_rows", "formula_ids", "formula_instance_ids"}
    result = {key: value for key, value in symbol.items() if key not in large_lists}
    result["source_rows_page"] = paginate(symbol.get("source_rows", []), offset, limit)
    for key in sorted(large_lists - {"source_rows"}):
        if key in symbol:
            values = symbol[key]
            result[f"{key}_count"] = len(values)
            result[f"{key}_preview"] = values[:3]
    result["note"] = "Lists are previews; use --full for the complete symbol record."
    return result


def get_formula(data: dict, identifier: str) -> dict:
    for key in ("canonical_formulas", "formula_instances"):
        for item in collection(data, key):
            if item.get("id") == identifier:
                return {"record_type": key, **item}
    raise ValueError(f"formula ID {identifier!r} is absent; use row or search to find an ID")


def search(data: dict, text: str, *, offset: int = 0, limit: int = 10, full: bool = False) -> dict:
    needle = text.strip().casefold()
    if not needle:
        raise ValueError("search text must not be empty")
    results = []
    for symbol in collection(data, "symbol_index"):
        searchable = " ".join(str(symbol.get(key, "")) for key in
                              ("name", "semantic", "semantic_group"))
        if needle in searchable.casefold():
            results.append({"type": "symbol", **symbol} if full else {
                "type": "symbol", "name": symbol.get("name"), "kind": symbol.get("kind"),
                "semantic_preview": snippet(symbol.get("semantic")),
                "source_row_count": len(symbol.get("source_rows", [])),
                "source_rows_preview": symbol.get("source_rows", [])[:3]})
    for formula in collection(data, "canonical_formulas"):
        searchable = " ".join(str(formula.get(key, "")) for key in
                              ("id", "formula", "animations", "bones", "analysis"))
        if needle in searchable.casefold():
            results.append({"type": "formula", **formula} if full else {
                "type": "formula", "id": formula.get("id"), "channel": formula.get("channel"),
                "formula_preview": snippet(formula.get("formula")),
                "source_row_count": len(formula.get("source_rows", [])),
                "source_rows_preview": formula.get("source_rows", [])[:3]})
    return {"query": text, "boundary": BOUNDARY, **paginate(results, offset, limit)}


def find_animation(data: dict, name: str, *, offset: int = 0, limit: int = 10,
                   full: bool = False) -> dict:
    needle = name.strip().casefold()
    if not needle:
        raise ValueError("animation name must not be empty")
    records = collection(data, "records")
    exact = [record for record in records
             if str(context_value(record, "animation_id") or "").casefold() == needle]
    matches = exact or [record for record in records
                        if needle in str(context_value(record, "animation_id") or "").casefold()]
    if not matches:
        raise ValueError(f"animation {name!r} is absent")
    matches.sort(key=lambda item: item["source_row"])
    items = matches if full else [row_brief(item) for item in matches]
    return {"query": name, "match": "exact" if exact else "substring",
            "boundary": BOUNDARY, **paginate(items, offset, limit)}


def _options(parser: argparse.ArgumentParser, *, suppress_defaults: bool = False):
    defaults = argparse.SUPPRESS if suppress_defaults else None
    parser.add_argument("--catalog", type=Path,
                        default=defaults if suppress_defaults else DEFAULT_CATALOG,
                        help="alternate catalog JSON (default: bundled asset)")
    parser.add_argument("--json", action="store_true",
                        default=defaults if suppress_defaults else False,
                        help="emit structured JSON")
    parser.add_argument("--full", action="store_true",
                        default=defaults if suppress_defaults else False,
                        help="include complete records; formula always returns its complete original")
    parser.add_argument("--offset", type=int, default=defaults if suppress_defaults else 0,
                        help="zero-based result offset, for search/animation or symbol source rows")
    parser.add_argument("--limit", type=int, default=defaults if suppress_defaults else 10,
                        help="results per page, 1..100 (default: 10)")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    _options(parser)
    commands = parser.add_subparsers(dest="command")
    for command, help_text, parameter, value_type in (
        ("summary", "catalog counts and source boundary", None, None),
        ("row", "one Excel source row, including merged context", "number", int),
        ("symbol", "one exact symbol; q./v. aliases are accepted", "name", str),
        ("formula", "complete canonical formula or formula instance by ID", "id", str),
        ("search", "search symbols and formula evidence", "text", str),
        ("animation", "source rows for an exact or partial animation ID", "name", str),
    ):
        sub = commands.add_parser(command, help=help_text)
        _options(sub, suppress_defaults=True)
        if parameter:
            sub.add_argument(parameter, type=value_type)
    return parser


def _text(result: dict, command: str, full: bool) -> str:
    if command == "formula":
        # Do not abbreviate an original expression, including multiline aliases.
        details = {key: value for key, value in result.items() if key != "formula"}
        return json.dumps(details, ensure_ascii=False, indent=2) + "\noriginal formula (complete):\n" + str(result.get("formula", ""))
    if command == "row" and not full:
        brief = row_brief(result)
        brief["resolved_context"] = result.get("resolved_context", {})
        # Context metadata may itself hold long inherited formulas; show formula
        # IDs as the retrieval route rather than silently truncating originals.
        brief["resolved_context"] = {
            key: ({field: value for field, value in item.items() if field != "value"}
                  if key in ("position", "rotation") and isinstance(item, dict) else item)
            for key, item in brief["resolved_context"].items()}
        brief["note"] = "Use formula <ID> for complete original expressions; --full includes the raw row."
        return json.dumps(brief, ensure_ascii=False, indent=2)
    return json.dumps(result, ensure_ascii=False, indent=2)


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.offset < 0 or not 1 <= args.limit <= 100:
            raise ValueError("offset must be at least 0 and limit must be between 1 and 100")
        data = load_catalog(args.catalog)
        command = args.command or "summary"
        if command == "summary":
            result = summary(data)
        elif command == "row":
            result = get_row(data, args.number)
        elif command == "symbol":
            result = symbol_view(get_symbol(data, args.name), offset=args.offset,
                                 limit=args.limit, full=args.full)
        elif command == "formula":
            result = get_formula(data, args.id)
        elif command == "search":
            result = search(data, args.text, offset=args.offset, limit=args.limit, full=args.full)
        else:
            result = find_animation(data, args.name, offset=args.offset, limit=args.limit, full=args.full)
        print(json.dumps(result, ensure_ascii=False, indent=2) if args.json
              else _text(result, command, args.full))
        return 0
    except (OSError, UnicodeError, ValueError, KeyError, TypeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
