"""独立数值不变量核对，研究用；不启动游戏。"""
from __future__ import annotations

import importlib.util
import itertools
import json
import math
import sys
from decimal import Decimal, localcontext
from pathlib import Path
from random import Random

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

source = Path(__file__).resolve().with_name("geometry_check.py")
spec = importlib.util.spec_from_file_location("geometry", source)
geometry = importlib.util.module_from_spec(spec)
spec.loader.exec_module(geometry)
rng = Random(20261125)
checks = 0

for _ in range(1000):
    radius = 10 ** rng.uniform(-3, 9)
    lateral = radius * 10 ** rng.uniform(-7, -0.01)
    result = geometry.sphere_plane(radius, lateral, 0)
    with localcontext() as context:
        context.prec = 80
        r, ell = Decimal.from_float(radius), Decimal.from_float(lateral)
        expected = r - (r * r - ell * ell).sqrt()
    assert math.isclose(result["exact_retreat"], float(expected), rel_tol=2e-14)
    assert result["exact_retreat"] >= result["approximate_retreat"] * (1 - 1e-14)
    # Near-side surface has sphere distance exactly R in the ideal model.
    delta = result["exact_retreat"]
    assert math.isclose(math.hypot(lateral, radius - delta), radius, rel_tol=5e-15)
    # Inverting a desired tolerance and increasing the radius must meet it.
    epsilon = lateral * rng.uniform(0.0001, 0.99)
    inverse = geometry.sphere_plane(radius, lateral, 0, epsilon)["tolerance"]["required_R_at_least"]
    actual = geometry.sphere_plane(inverse * (1 + 1e-12), lateral, 0)["exact_retreat"]
    assert actual <= epsilon * (1 + 2e-14)
    checks += 4

for _ in range(1000):
    vector = [rng.uniform(-1000, 1000) for _ in range(3)]
    normal = [rng.uniform(-1000, 1000) for _ in range(3)]
    result = geometry.reflect(vector, normal)
    reflected, unit = result["reflected_vector"], result["unit_normal"]
    assert math.isclose(math.hypot(*vector), math.hypot(*reflected), rel_tol=2e-14)
    original_dot = math.fsum(v * n for v, n in zip(vector, unit))
    reflected_dot = math.fsum(v * n for v, n in zip(reflected, unit))
    assert math.isclose(original_dot, -reflected_dot, rel_tol=2e-12, abs_tol=1e-10)
    twice = geometry.reflect(reflected, normal)["reflected_vector"]
    assert all(math.isclose(a, b, rel_tol=2e-12, abs_tol=1e-10) for a, b in zip(vector, twice))
    checks += 3

for branches in range(1, 5):
    for depth in range(0, 7):
        result = geometry.nx_cost(branches, depth)
        enumerated = sum(1 for _ in itertools.product(range(branches), repeat=depth))
        assert result["leaf_contexts"] == enumerated
        assert result["total_contexts_including_root"] == sum(branches ** level for level in range(depth + 1))
        checks += 2

for _ in range(1000):
    x = rng.uniform(-10000, 10000)
    result = geometry.negative_align([x])
    floor = result["floor_coordinates"][0]
    assert floor <= x < floor + 1
    assert 0 <= result["fraction_within_floor_cell"][0] < 1
    checks += 2

# Binary sign sums yield a regular 16-point lattice, not a progressive ray.
positions = sorted(sum(sign * weight for sign, weight in zip(signs, [4, 2, 1, 0.5]))
                   for signs in itertools.product([-1, 1], repeat=4))
assert positions == [i - 7.5 for i in range(16)]
checks += 1

print(json.dumps({"ok": True, "mathematical_invariant_checks": checks,
                  "seed": 20261125, "scope": "数学与脚本数值结果；未验证Minecraft运行或命令解析"}, ensure_ascii=False, indent=2))
