#!/usr/bin/env python3
"""Query bundled CHelper syntax snapshots; this is NOT a command validator."""
from __future__ import annotations

import argparse
import gzip
import json
import re
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "assets" / "syntax" / "chelper-snapshot.json.gz"


def load() -> dict:
    if not DATA.is_file():
        raise ValueError(
            "local-only CHelper syntax snapshot is absent: "
            f"{DATA.relative_to(DATA.parents[2]).as_posix()}. It is optional local data and is not "
            "redistributed with this package; see assets/README.md and manifest "
            "source_records[chelper-syntax-snapshot].optional_payload_files."
        )
    with gzip.open(DATA, "rt", encoding="utf-8") as stream:
        return json.load(stream)


def select_version(data: dict, name: str) -> dict:
    matches = [v for v in data["versions"] if v["cpack"].startswith(name)]
    if len(matches) != 1:
        raise ValueError("version must identify exactly one snapshot; use --versions")
    return matches[0]


def lookup(data: dict, version: str, command: str) -> dict:
    current = select_version(data, version)
    matches = [c for c in current["commands"] if c["name"] == command.lstrip("/")]
    if not matches:
        raise ValueError("command absent from this snapshot; absence is not a game capability test")
    return {"source": data["source"], "extractedAt": data["extractedAt"],
            "snapshot": current["cpack"], "validation": "reference_only", **matches[0]}


def sound_candidates(data: dict, version: str) -> dict[str, str]:
    vocab = lookup(data, version, "playsound")["tokenVocab"]
    # Dotted event IDs selected from mixed third-party completion vocabulary.
    # This is not an official registry or proof of audible playback.
    result = {}
    for entry in vocab:
        token, _, description = entry.partition("\t")
        if re.fullmatch(r"[a-z0-9_]+(?:\.[a-z0-9_]+)+", token):
            result[token] = description
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", nargs="?", help="command name, not a complete command line")
    parser.add_argument("--version", default="netease-vanilla", help="snapshot prefix; default netease-vanilla")
    parser.add_argument("--versions", action="store_true")
    parser.add_argument("--tokens", action="store_true", help="include completion vocabulary")
    parser.add_argument("--sounds", action="store_true", help="print candidate sound IDs and descriptions")
    parser.add_argument("--sound", help="look up one candidate sound ID")
    args = parser.parse_args()
    try:
        data = load()
        if args.versions:
            result = [{k: v[k] for k in ("cpack", "commandCount", "structureCount")} for v in data["versions"]]
        elif args.sounds or args.sound:
            sounds = sound_candidates(data, args.version)
            result = {"snapshot": select_version(data, args.version)["cpack"],
                      "source": data["source"], "status": "third_party_completion_candidates",
                      "count": len(sounds)}
            if args.sound:
                result.update(sound=args.sound, candidate=args.sound in sounds,
                              description=sounds.get(args.sound))
            else:
                result["sounds"] = sounds
        elif args.command:
            result = lookup(data, args.version, args.command)
            if not args.tokens:
                result.pop("tokenVocab", None)
        else:
            parser.error("provide a command, --versions, --sounds, or --sound")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(1, f"error: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
