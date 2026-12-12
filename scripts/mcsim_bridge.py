#!/usr/bin/env python3
"""Thin bridge to the MIT `MC Command Simulator` CLI.

The simulator is an *external* tool: it is not vendored in this skill (and the
worker image does not ship Node.js).  Point MCSIM_BIN at a built
`dist-cli/mcsim.mjs` (or an executable named `mcsim`) and this wrapper will run
`check`, `run`, `test` or `export` with the CLI's normal exit codes.

Examples:
    python3 scripts/mcsim_bridge.py check examples/mcsim/smoke.mcsim
    MCSIM_BIN=/path/to/dist-cli/mcsim.mjs \
      python3 scripts/mcsim_bridge.py test examples/mcsim/smoke.mcsim
    python3 scripts/mcsim_bridge.py run examples/mcsim/smoke.mcsim --ticks 20

Exit codes:
    0  simulator reported success
    1  simulator reported diagnostics / failed test
    2  simulator usage error
    3  simulator not found or not configured
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

DEFAULT_CANDIDATES = (
    "tools/Minecraft-Command-Simulator/dist-cli/mcsim.mjs",
    "tools/mcsim/dist-cli/mcsim.mjs",
    "dist-cli/mcsim.mjs",
)


def _candidate_paths() -> list[Path]:
    here = Path(__file__).resolve().parent.parent
    return [here / p for p in DEFAULT_CANDIDATES]


def find_runner(explicit: str | None) -> list[str] | None:
    """Return the argv prefix for the simulator, or None if unavailable."""
    if explicit:
        p = Path(explicit).expanduser()
        if p.suffix in (".mjs", ".js"):
            return ["node", str(p)]
        return [str(p)]

    env = os.environ.get("MCSIM_BIN", "").strip()
    if env:
        p = Path(env).expanduser()
        if p.suffix in (".mjs", ".js"):
            return ["node", str(p)]
        return [str(p)]

    exe = shutil.which("mcsim")
    if exe:
        return [exe]
    for p in _candidate_paths():
        if p.is_file():
            return ["node", str(p)]
    return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Run the external MC Command Simulator CLI")
    ap.add_argument("--bin", help="path to mcsim executable/mcsim.mjs; default MCSIM_BIN or PATH")
    ap.add_argument("--no-json", action="store_true", help="do not append --json to check/run/test")
    ap.add_argument("action", choices=("check", "run", "test", "export"))
    ap.add_argument("file", help=".mcsim script (or - for stdin)")
    ap.add_argument("args", nargs=argparse.REMAINDER, help="extra args passed to the simulator")
    ns = ap.parse_args(argv)

    runner = find_runner(ns.bin)
    if runner is None:
        print(
            "mcsim not found. Build the MIT simulator and set MCSIM_BIN:\n"
            "  git clone https://github.com/guantou-guantou/Minecraft-Command-Simulator\n"
            "  npm ci --ignore-scripts && npm run cli:build\n"
            "  export MCSIM_BIN=$PWD/dist-cli/mcsim.mjs\n"
            "See references/40-command-simulator.md.",
            file=sys.stderr,
        )
        return 3
    if shutil.which(runner[0]) is None:
        print(f"mcsim runner not executable: {' '.join(runner)}", file=sys.stderr)
        return 3

    cmd = [*runner, ns.action, ns.file]
    if ns.action in ("check", "run", "test") and not ns.no_json:
        cmd.append("--json")
    cmd.extend(ns.args)
    print("[mcsim]", " ".join(cmd), file=sys.stderr)
    try:
        proc = subprocess.run(cmd)
    except KeyboardInterrupt:
        return 130
    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())
