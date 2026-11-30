#!/usr/bin/env python3
"""Generate Bedrock rawtext bars and per-player sound timelines with stdlib.

Output JSON contains ordered command lists. Target-version validation remains
necessary, especially for the optional community %%N rendering optimization.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import defaultdict
from pathlib import Path


def J(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def T(value):
    return {"text": str(value)}


def S(objective, holder="@s"):
    return {"score": {"name": holder, "objective": objective}}


def objective_name(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,15}", value):
        raise ValueError("Use an ASCII objective name of 1-16 letters/digits/underscores")
    return value


def selector(value):
    if not isinstance(value, str) or not re.fullmatch(r"@[apsr](?:\[[^\r\n]*\])?", value):
        raise ValueError("players must be a single player selector without newlines")
    return value


def integer(value, label, minimum=1, maximum=None):
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ValueError(f"{label} must be an integer >= {minimum}")
    if maximum is not None and value > maximum:
        raise ValueError(f"{label} must be <= {maximum}")
    return value


def number(value, label, minimum=0, strictly=False):
    if isinstance(value, bool):
        raise ValueError(f"{label} must be numeric")
    try:
        result = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{label} must be numeric") from None
    if not math.isfinite(result) or (result <= minimum if strictly else result < minimum):
        raise ValueError(f"{label} must be finite and {'>' if strictly else '>='} {minimum}")
    return result


def bar_label(filled, segments, full="▰", empty="▱", color="§a", empty_color="§8"):
    return color + full * filled + empty_color + empty * (segments - filled) + "§r"


def partitions(maximum, segments):
    """Integer buckets; negative/overflow values display empty/full."""
    rows = []
    for filled in range(segments):
        low = (filled * maximum + segments - 1) // segments
        high = ((filled + 1) * maximum + segments - 1) // segments - 1
        if low <= high:
            rows.append({"low": None if filled == 0 else low, "high": high, "filled": filled})
    rows.append({"low": maximum, "high": None, "filled": segments})
    return rows


def score_range(low, high):
    if low is None:
        return ".." + str(high)
    if high is None:
        return str(low) + ".."
    return str(low) if low == high else f"{low}..{high}"


def tiered_node(objective, caps, states):
    """At most eight candidates per layer; retain literal double percent."""
    if len(states) != len(caps) + 1 or not states:
        raise ValueError("tier states need one more entry than upper caps")
    if len(states) > 8:
        texts = states[:7] + [tiered_node(objective, caps[7:], states[7:])]
        selectors = [{"selector": f"@s[scores={{{objective}=..{cap}}}]"} for cap in caps[:7]]
    else:
        texts = states
        selectors = [{"selector": f"@s[scores={{{objective}=..{cap}}}]"} for cap in caps]
    selectors.append({"selector": "@s"})  # Unbounded sentinel, including overflow.
    return {"translate": "%%" + str(len(texts) + 1),
            "with": {"rawtext": selectors + [T(v) if isinstance(v, str) else v for v in texts]}}


def render_model(node, values):
    """Model only the emitted rawtext subset; not proof of game behavior."""
    if "rawtext" in node:
        return "".join(render_model(part, values) for part in node["rawtext"])
    if "text" in node:
        return node["text"]
    if "score" in node:
        return str(values.get(node["score"]["objective"], ""))
    if "selector" in node:
        if node["selector"] == "@s":
            return "player"
        match = re.fullmatch(r"@s\[scores=\{([A-Za-z0-9_]+)=\.\.(-?\d+)\}\]", node["selector"])
        if not match:
            raise ValueError("renderer supports only emitted cumulative @s selectors")
        return "player" if match[1] in values and values[match[1]] <= int(match[2]) else ""
    if "translate" in node:
        marker = node["translate"]
        if not re.fullmatch(r"%%[1-9]", marker):
            raise ValueError("literal %%N required")
        args = []
        for part in node["with"]["rawtext"]:
            value = render_model(part, values)
            if "selector" in part and value == "":
                continue
            args.append(value)
        index = int(marker[2:]) - 1
        return args[index] if index < len(args) else ""
    raise ValueError("unsupported rawtext model node")


def compile_bar(spec):
    objective = objective_name(spec.get("objective", "ui_bar"))
    maximum = integer(spec.get("maximum", 100), "maximum", maximum=2_147_483_647)
    segments = integer(spec.get("segments", 10), "segments", maximum=128)
    players = selector(spec.get("players", "@a"))
    mode = spec.get("mode", "fallback")
    if mode not in ("fallback", "translate"):
        raise ValueError("bar mode must be fallback or translate")
    channel = spec.get("channel", "actionbar")
    if channel not in ("actionbar", "title", "subtitle"):
        raise ValueError("channel must be actionbar, title or subtitle")
    prefix, suffix = str(spec.get("prefix", "")), str(spec.get("suffix", ""))
    show_score = bool(spec.get("show_score", False))
    rows = partitions(maximum, segments)
    labels = [bar_label(row["filled"], segments, str(spec.get("full", "▰")),
                        str(spec.get("empty", "▱")), str(spec.get("color", "§a")),
                        str(spec.get("empty_color", "§8"))) for row in rows]

    def payload(bar_node):
        parts = [T(prefix), bar_node, T("")]
        if show_score:
            parts.extend([T(" "), S(objective)])
        parts.append(T(suffix))
        return {"rawtext": parts}

    commands = []
    if mode == "fallback":
        for row, label in zip(rows, labels):
            match = score_range(row["low"], row["high"])
            commands.append(f"execute as {players} at @s if score @s {objective} matches {match} "
                            f"run titleraw @s {channel} {J(payload(T(label)))}")
    else:
        node = tiered_node(objective, [row["high"] for row in rows[:-1]], labels)
        commands.append(f"execute as {players} at @s run titleraw @s {channel} {J(payload(node))}")
    return {"kind": "bar", "mode": mode, "objective": objective,
            "maximum": maximum, "segments": segments,
            "setup_once": [f"scoreboard objectives add {objective} dummy"],
            "ensure_player_scores": [f"scoreboard players add {players} {objective} 0"],
            "commands": commands, "partitions": rows,
            "warning": ("%%N requires target-version calibration; fallback uses ordinary score conditions"
                        if mode == "translate" else "Check glyph width and refresh cadence on target devices")}


def semitone_pitch(semitones):
    semitones = float(semitones)
    if not math.isfinite(semitones):
        raise ValueError("semitones must be finite")
    try:
        return number(2 ** (semitones / 12), "pitch", strictly=True)
    except OverflowError:
        raise ValueError("semitones produce an unrepresentable pitch") from None


def catalog_effect(catalog_id, catalog_path=None):
    path = Path(catalog_path) if catalog_path else Path(__file__).resolve().parent.parent / "assets/audio-catalog.json"
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    for effect in data["effects"]:
        if effect["id"] == catalog_id:
            return effect
    raise ValueError(f"unknown catalog effect: {catalog_id}")


def compile_timeline(spec):
    objective = objective_name(spec.get("objective", "fx_t"))
    players = selector(spec.get("players", "@a"))
    events = spec.get("events")
    if events is None and spec.get("catalog_id"):
        events = catalog_effect(spec["catalog_id"], spec.get("catalog_path"))["events"]
    if not isinstance(events, list) or not events:
        raise ValueError("timeline needs a nonempty events list or catalog_id")
    default_volume = number(spec.get("default_volume", .6), "default_volume")
    mix = spec.get("mix", {})
    if not isinstance(mix, dict):
        raise ValueError("mix must be an object")
    volume_scale = number(mix.get("volume_scale", 1), "volume_scale")
    volume_cap = mix.get("volume_cap")
    if volume_cap is not None:
        volume_cap = number(volume_cap, "volume_cap", strictly=True)
    stagger = integer(mix.get("same_sound_stagger", 0), "same_sound_stagger", minimum=0)
    gains, offsets = mix.get("layer_gains", {}), mix.get("layer_offsets", {})
    if not isinstance(gains, dict) or not isinstance(offsets, dict):
        raise ValueError("layer_gains and layer_offsets must be objects")
    output, occupied = [], set()
    for index, event in enumerate(events):
        if not isinstance(event, dict):
            raise ValueError("each event must be an object")
        tick = integer(event.get("tick"), "event tick")
        sound = event.get("sound", "")
        if not isinstance(sound, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]+", sound):
            raise ValueError("sound must be one identifier without spaces/newlines")
        layer = str(event.get("layer", "default"))
        tick += integer(offsets.get(layer, 0), "layer offset", minimum=0)
        if stagger:
            while (tick, sound) in occupied:
                tick += stagger
        occupied.add((tick, sound))
        if "pitch" in event and "semitones" in event:
            raise ValueError("choose pitch or semitones per event, not both")
        pitch = (number(event["pitch"], "pitch", strictly=True) if "pitch" in event
                 else semitone_pitch(event.get("semitones", 0)))
        volume = default_volume if event.get("volume") is None else number(event["volume"], "volume")
        volume *= volume_scale * number(gains.get(layer, 1), "layer gain")
        volume = number(volume, "mixed volume")
        minimum = event.get("min_volume")
        if minimum is not None:
            minimum = number(minimum, "min_volume")
        output.append({"tick": tick, "sound": sound, "volume": volume, "pitch": pitch,
                       "layer": layer, "min_volume": minimum, "source_index": index})
    output.sort(key=lambda row: (row["tick"], row["source_index"]))
    by_tick = defaultdict(list)
    for row in output:
        by_tick[row["tick"]].append(row)
    if volume_cap is not None:
        for rows in by_tick.values():
            total = math.fsum(row["volume"] for row in rows)
            scale = min(1, volume_cap / total) if total else 1
            for row in rows:
                row["volume"] *= scale
    last = max(row["tick"] for row in output)
    commands = []
    for row in output:
        volume, pitch = format(row["volume"], ".9g"), format(row["pitch"], ".9g")
        minimum = "" if row["min_volume"] is None else " " + format(row["min_volume"], ".9g")
        commands.append(f"execute as {players} at @s if score @s {objective} matches {row['tick']} "
                        f"run playsound {row['sound']} @s ~ ~ ~ {volume} {pitch}{minimum}")
    commands.extend([
        f"execute as {players} if score @s {objective} matches 1.. run scoreboard players add @s {objective} 1",
        f"execute as {players} if score @s {objective} matches {last + 1}.. run scoreboard players set @s {objective} 0",
    ])
    return {"kind": "timeline", "objective": objective, "last_tick": last,
            "setup_once": [f"scoreboard objectives add {objective} dummy"],
            "ensure_player_scores": [f"scoreboard players add {players} {objective} 0"],
            "trigger_when_idle": f"execute as {players} if score @s {objective} matches 0 run scoreboard players set @s {objective} 1",
            "commands": commands, "events": output,
            "warning": "Per-player @s listeners. Sound IDs, pitches and mix require target-version checks and audition"}


def self_test():
    count = 0
    for maximum, segments in ((100, 10), (3, 10), (10, 3), (12, 12), (100, 1)):
        buckets = partitions(maximum, segments)
        labels = [bar_label(row["filled"], segments) for row in buckets]
        node = tiered_node("hp", [row["high"] for row in buckets[:-1]], labels)
        for value in (-50, -1, 0, 1, maximum // 2, maximum - 1, maximum, maximum + 1, 2_147_483_647):
            clamped = min(maximum, max(0, value))
            expected = (clamped * segments) // maximum
            matching = [row for row in buckets if (row["low"] is None or value >= row["low"])
                        and (row["high"] is None or value <= row["high"])]
            assert len(matching) == 1 and matching[0]["filled"] == expected
            assert render_model(node, {"hp": value}) == bar_label(expected, segments)
            count += 2
    encoded = J(compile_bar({"mode": "translate", "prefix": "100% %% literal"}))
    assert "%%9" in encoded and "100% %% literal" in encoded
    assert "%%%d" % 9 == "%9"
    assert math.isclose(semitone_pitch(0), 1) and math.isclose(semitone_pitch(12), 2)
    assert math.isclose(semitone_pitch(-12), .5)
    count += 5
    for events in ([{"tick": 1, "sound": "note.pling", "semitones": 0}],
                   [{"tick": 1, "sound": "note.pling"}, {"tick": 4, "sound": "note.bell"}]):
        timeline = compile_timeline({"objective": "fx", "events": events})
        assert all("playsound " not in cmd or " @s ~ ~ ~ " in cmd for cmd in timeline["commands"])
        seen, timer = [], 1
        for _ in range(timeline["last_tick"]):
            seen.extend(row["tick"] for row in timeline["events"] if row["tick"] == timer)
            if timer >= 1:
                timer += 1
            if timer >= timeline["last_tick"] + 1:
                timer = 0
        assert seen == [row["tick"] for row in timeline["events"]] and timer == 0
        assert " players add @s " in timeline["commands"][-2]
        count += 3
    mixed = compile_timeline({"events": [{"tick": 1, "sound": "note.pling", "volume": 1},
                                        {"tick": 1, "sound": "note.pling", "volume": 1}],
                              "mix": {"same_sound_stagger": 1, "volume_cap": .4}})
    assert [row["tick"] for row in mixed["events"]] == [1, 2]
    assert all(math.isclose(row["volume"], .4) for row in mixed["events"])
    # Independent player timers: B begins later and must not inherit A's frame.
    private = compile_timeline({"events": [{"tick": 1, "sound": "note.pling"},
                                          {"tick": 3, "sound": "note.bell"}]})
    timers, heard = {"A": 1, "B": 0}, {"A": [], "B": []}
    for world_tick in range(5):
        if world_tick == 2:
            timers["B"] = 1
        for player in timers:
            heard[player].extend((world_tick, row["tick"]) for row in private["events"]
                                 if row["tick"] == timers[player])
            if timers[player] >= 1:
                timers[player] += 1
            if timers[player] > private["last_tick"]:
                timers[player] = 0
    assert heard == {"A": [(0, 1), (2, 3)], "B": [(2, 1), (4, 3)]}
    count += 1
    invalid = [lambda: compile_bar({"maximum": 0}), lambda: compile_bar({"segments": -1}),
               lambda: compile_bar({"mode": "unknown"}), lambda: semitone_pitch(float("nan")),
               lambda: compile_timeline({"events": []}),
               lambda: compile_timeline({"events": [{"tick": 0, "sound": "note.pling"}]}),
               lambda: compile_timeline({"events": [{"tick": 1, "sound": "note.pling", "volume": -1}]}),
               lambda: compile_timeline({"events": [{"tick": 1, "sound": "bad sound"}]})]
    for operation in invalid:
        try:
            operation()
        except ValueError:
            continue
        raise AssertionError("illegal input accepted")
    return {"status": "passed", "observable_assertions": count + 2,
            "invalid_inputs_rejected": len(invalid),
            "scope": "Offline generator/model only; %%N rendering and audio not game verified"}


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="command", required=True)
    bar = sub.add_parser("bar", help="Generate a score bar; fallback is default")
    bar.add_argument("--fixture", type=Path, help="JSON bar specification")
    bar.add_argument("--objective")
    bar.add_argument("--maximum", type=int)
    bar.add_argument("--segments", type=int)
    bar.add_argument("--mode", choices=("fallback", "translate"))
    bar.add_argument("--prefix")
    bar.add_argument("--show-score", action="store_true", default=None)
    timeline = sub.add_parser("timeline", help="Generate an ordered per-player sound timeline")
    timeline.add_argument("--fixture", type=Path, help="JSON events and mix specification")
    timeline.add_argument("--catalog-id", help="Bundled audio-001 through audio-100")
    timeline.add_argument("--objective")
    timeline.add_argument("--default-volume", type=float)
    sub.add_parser("self-test", help="Check bars, literal %%, timers and invalid input")
    args = cli.parse_args(argv)
    try:
        if args.command == "self-test":
            result = self_test()
        else:
            spec = json.loads(args.fixture.read_text(encoding="utf-8-sig")) if args.fixture else {}
            if not isinstance(spec, dict):
                raise ValueError("fixture must contain a JSON object")
            for key, value in vars(args).items():
                if key not in ("command", "fixture") and value is not None:
                    spec[key] = value
            result = compile_bar(spec) if args.command == "bar" else compile_timeline(spec)
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8")
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    except (ValueError, OSError, KeyError, TypeError) as error:
        cli.error(str(error))
    return 0


if __name__ == "__main__":
    sys.exit(main())
