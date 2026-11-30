#!/usr/bin/env python3
"""Ideal geometry calculator for the NXS large-sphere approximation.

No third-party dependencies. Tests Euclidean geometry and Python arithmetic;
does not emulate Minecraft selector internals.
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
from typing import Sequence


def finite(value: float, label: str) -> float:
    value = float(value)
    if not math.isfinite(value):
        raise ValueError(f"{label} must be finite")
    return value


def positive(value: float, label: str) -> float:
    value = finite(value, label)
    if value <= 0:
        raise ValueError(f"{label} must be greater than zero")
    return value


def sagitta(radius: float, lateral: float) -> dict:
    """Near-cap sagitta; valid only for R > 0 and 0 <= L <= R."""
    radius = positive(radius, "radius")
    lateral = finite(lateral, "lateral")
    if not 0 <= lateral <= radius:
        raise ValueError("lateral must satisfy 0 <= L <= radius")
    ratio = lateral / radius
    root_ratio = math.sqrt((1.0 - ratio) * (1.0 + ratio))
    # L^2/(R+sqrt(R^2-L^2)), evaluated without large squares or R-root.
    scaled_square = lateral * ratio
    exact = scaled_square / (1.0 + root_ratio)
    approximation = scaled_square / 2.0
    upper = scaled_square / (2.0 - ratio)
    return {
        "radius": radius,
        "lateral": lateral,
        "lateral_over_radius": ratio,
        "near_boundary": exact,
        "quadratic_approximation": approximation,
        "mathematical_bounds": {
            "lower": approximation,
            "upper": upper,
            "inequality": "L^2/(2R) <= delta <= L^2/(2R-L)",
            "domain": "R > 0 and 0 <= L <= R",
        },
        "approximation_underestimate": exact - approximation,
        "warning": "Ideal geometry in Python floats; not a measured game error bound",
    }


def radius_budget(lateral_max: float, epsilon: float) -> dict:
    """Sufficient R for curvature error <= epsilon, constrained to R >= Lmax."""
    lateral_max = positive(lateral_max, "lateral_max")
    epsilon = positive(epsilon, "epsilon")
    if epsilon >= lateral_max:
        required = lateral_max
        formula = "R_min=Lmax when epsilon>=Lmax, under R>=Lmax"
    else:
        # Evaluate L^2/(2*epsilon) without requiring either L^2 or
        # L/epsilon to be representable as an intermediate float.
        lateral_mantissa, lateral_exponent = math.frexp(lateral_max)
        epsilon_mantissa, epsilon_exponent = math.frexp(epsilon)
        coefficient = lateral_mantissa * lateral_mantissa / (2.0 * epsilon_mantissa)
        try:
            quadratic_term = math.ldexp(coefficient, 2 * lateral_exponent - epsilon_exponent)
        except OverflowError as error:
            raise ValueError("required radius exceeds finite-float range; reduce scale") from error
        required = quadratic_term + epsilon / 2.0
        formula = "R_min=(Lmax^2+epsilon^2)/(2*epsilon), for 0<epsilon<Lmax"
    if not math.isfinite(required):
        raise ValueError("required radius exceeds finite-float range; reduce scale")
    evaluated = sagitta(required, lateral_max)
    return {
        "lateral_max": lateral_max,
        "requested_max_curvature_error": epsilon,
        "minimum_radius_under_R_ge_Lmax": required,
        "formula": formula,
        "evaluated_boundary_error": evaluated["near_boundary"],
        "warning": "Budget covers ideal curvature only; add a measured game precision margin",
    }


def lateral_budget(radius: float, epsilon: float) -> dict:
    """Maximum tangential L for fixed R, with 0 <= epsilon <= R.

    This is tangential distance from the normal line, not the spherical
    candidate-window radius accepted by ``check --window``.
    """
    radius = positive(radius, "radius")
    epsilon = finite(epsilon, "epsilon")
    if not 0 <= epsilon <= radius:
        raise ValueError("epsilon must satisfy 0 <= epsilon <= radius")
    if epsilon == 0:
        lateral = 0.0
    elif epsilon == radius:
        lateral = radius
    else:
        # sqrt(epsilon*(2*R-epsilon)), avoiding 2*R/product overflow
        # and epsilon/R underflow when the final L is representable.
        epsilon_mantissa, epsilon_exponent = math.frexp(epsilon)
        radius_mantissa, radius_exponent = math.frexp(radius)
        mantissa = epsilon_mantissa * radius_mantissa * (2.0 - epsilon / radius)
        exponent = epsilon_exponent + radius_exponent
        if exponent % 2:
            mantissa *= 2.0
            exponent -= 1
        lateral = min(radius, math.ldexp(math.sqrt(mantissa), exponent // 2))
    evaluated = sagitta(radius, lateral)["near_boundary"]
    return {
        "radius": radius,
        "requested_max_curvature_error": epsilon,
        "maximum_tangential_distance": lateral,
        "formula": "Lmax=sqrt(epsilon*(2*R-epsilon)), for 0<=epsilon<=R and L<=R",
        "evaluated_boundary_error": evaluated,
        "domain": "R>0, 0<=epsilon<=R; near-cap tangential domain only",
        "warning": "Ideal geometry in Python floats; boundary roundoff is possible. Not a selector radius or measured game limit",
    }


def error_plan(total_error: float, precision_margin: float, *,
               lateral_max: float | None = None, radius: float | None = None) -> dict:
    """Allocate user-supplied non-curvature allowance before geometric planning."""
    total_error = positive(total_error, "total_error")
    precision_margin = finite(precision_margin, "precision_margin")
    if precision_margin < 0:
        raise ValueError("precision_margin must be nonnegative")
    if precision_margin >= total_error:
        raise ValueError("precision_margin must be less than total_error to leave a positive curvature budget")
    if (lateral_max is None) == (radius is None):
        raise ValueError("provide exactly one of lateral_max or radius")
    curvature_budget = total_error - precision_margin
    if lateral_max is not None:
        mode = "minimum_radius_for_requested_tangential_window"
        geometry = radius_budget(lateral_max, curvature_budget)
        domain_saturated = False
    else:
        radius = positive(radius, "radius")
        mode = "maximum_tangential_window_for_fixed_radius"
        # Under L<=R, sagitta never exceeds R. A larger remaining error
        # allowance permits the full domain rather than extending past it.
        domain_saturated = curvature_budget >= radius
        geometry = lateral_budget(radius, min(curvature_budget, radius))
    return {
        "mode": mode,
        "total_error": total_error,
        "precision_margin": precision_margin,
        "curvature_budget": curvature_budget,
        "precision_margin_source": "Explicit user input; not inferred, measured, or verified by this tool",
        "tangential_domain_saturated": domain_saturated,
        "geometry": geometry,
        "budget_assumption": "Treat the supplied precision margin as an applicable additive non-curvature bound in the same distance units",
        "warning": "Planning only; validity of the supplied margin depends on its measurement conditions. No engine precision, performance, or compatibility guarantee",
    }


def vector(values: Sequence[float], label: str) -> tuple:
    if len(values) != 3:
        raise ValueError(f"{label} needs exactly three coordinates")
    return tuple(finite(v, label) for v in values)


def check_point(radius: float, point: Sequence[float], origin: Sequence[float] = (0, 0, 0),
                normal: Sequence[float] = (0, 0, 1), window: float | None = None) -> dict:
    radius = positive(radius, "radius")
    point = vector(point, "point")
    origin = vector(origin, "origin")
    raw_normal = vector(normal, "normal")
    normal_scale = max(abs(value) for value in raw_normal)
    if normal_scale == 0:
        raise ValueError("normal must have a finite, nonzero length")
    # Scaling first prevents subnormal hypot rounding and norm overflow;
    # positive rescaling of a normal should preserve its direction.
    scaled_normal = tuple(value / normal_scale for value in raw_normal)
    norm = math.hypot(*scaled_normal)
    normal_unit = tuple(value / norm for value in scaled_normal)
    displacement = tuple(finite(point[i] - origin[i], "displacement") for i in range(3))
    center = tuple(finite(origin[i] + radius * normal_unit[i], "center") for i in range(3))
    signed = finite(math.fsum(displacement[i] * normal_unit[i] for i in range(3)), "signed distance")
    tangent = tuple(displacement[i] - signed * normal_unit[i] for i in range(3))
    lateral = finite(math.hypot(*tangent), "lateral distance")
    distance_to_origin = finite(math.hypot(*displacement), "distance to origin")
    distance_to_center = finite(math.dist(point, center), "distance to center")
    distance_margin = distance_to_center - radius
    sphere_inside = distance_to_center <= radius
    plane_inside = signed >= 0
    cap = None
    stable_classification = False
    if lateral <= radius:
        near = sagitta(radius, lateral)["near_boundary"]
        root = radius * math.sqrt((1.0 - lateral / radius) * (1.0 + lateral / radius))
        far = finite(radius + root, "far boundary")
        cap = {"near": near, "far": far}
        stable_classification = near <= signed <= far
    in_window = None if window is None else distance_to_origin <= positive(window, "window")
    return {
        "point": point, "origin": origin, "unit_normal": normal_unit,
        "radius": radius, "center": center,
        "signed_plane_distance": signed, "tangential_distance": lateral,
        "distance_to_origin": distance_to_origin,
        "distance_to_sphere_center": distance_to_center,
        "distance_minus_radius": distance_margin,
        "ideal_forward_halfspace": plane_inside,
        "sphere_inside_by_direct_distance": sphere_inside,
        "sphere_inside_by_cap_interval": stable_classification,
        "sphere_normal_interval": cap,
        "inside_requested_local_window": in_window,
        "warning": "Ideal point test only; direct/cap results can diverge near float boundaries. No game validation",
    }


def self_test() -> dict:
    checks = 0
    examples = [(2000, 10, 0.025000156251953155), (2000, 20, 0.10000250012500781),
                (4000, 10, 0.012500019531311035), (200, 10, 0.2501564456182108)]
    for radius, lateral, expected in examples:
        result = sagitta(radius, lateral)
        assert math.isclose(result["near_boundary"], expected, rel_tol=1e-12)
        bounds = result["mathematical_bounds"]
        assert bounds["lower"] <= result["near_boundary"] <= bounds["upper"]
        checks += 2
    assert sagitta(5, 0)["near_boundary"] == 0
    assert sagitta(5, 5)["near_boundary"] == 5
    assert math.isfinite(sagitta(1e300, 1e290)["near_boundary"])
    assert math.isclose(radius_budget(10, .025)["minimum_radius_under_R_ge_Lmax"], 2000.0125)
    assert radius_budget(10, 20)["minimum_radius_under_R_ge_Lmax"] == 10
    checks += 5
    assert lateral_budget(2000, 0)["maximum_tangential_distance"] == 0
    assert lateral_budget(2000, 2000)["maximum_tangential_distance"] == 2000
    inverse_lateral = lateral_budget(2000.0125, .025)["maximum_tangential_distance"]
    assert math.isclose(inverse_lateral, 10, rel_tol=1e-14)
    planned = error_plan(.1, .025, lateral_max=10)
    assert math.isclose(planned["curvature_budget"], .075)
    assert planned["precision_margin"] == .025
    assert error_plan(3, 1, radius=1)["tangential_domain_saturated"]
    checks += 6
    # Decimal uses the exact input-float values and a separately evaluated
    # formula, catching false overflow/underflow in float intermediates.
    from decimal import Decimal, localcontext
    budget_edge_checks = 0
    with localcontext() as context:
        context.prec = 80
        for lateral, epsilon in ((1e-10, 1e-320), (1e-200, 1e-320), (1e150, 1e100)):
            decimal_lateral = Decimal.from_float(lateral)
            decimal_epsilon = Decimal.from_float(epsilon)
            expected = float((decimal_lateral ** 2 + decimal_epsilon ** 2) / (2 * decimal_epsilon))
            actual = radius_budget(lateral, epsilon)["minimum_radius_under_R_ge_Lmax"]
            assert math.isfinite(actual) and math.isclose(actual, expected, rel_tol=3e-16)
            budget_edge_checks += 1
    rejected = 0
    invalid = [lambda: sagitta(0, 1), lambda: sagitta(-1, 0), lambda: sagitta(2, -1),
               lambda: sagitta(2, 3), lambda: sagitta(float("inf"), 1),
               lambda: sagitta(2, float("nan")), lambda: radius_budget(0, 1),
               lambda: radius_budget(10, 0), lambda: radius_budget(1e300, 1e-300),
               lambda: check_point(10, (0, 0, 0), normal=(0, 0, 0)),
               lambda: check_point(10, (0, 0, 0), window=-1),
               lambda: lateral_budget(10, -1), lambda: lateral_budget(10, 11),
               lambda: lateral_budget(10, float("nan")), lambda: error_plan(.1, .1, radius=10),
               lambda: error_plan(.1, -.01, radius=10), lambda: error_plan(.1, 0),
               lambda: error_plan(.1, 0, radius=10, lateral_max=1)]
    for operation in invalid:
        try:
            operation()
        except ValueError:
            rejected += 1
        else:
            raise AssertionError("invalid input was accepted")
    rng = random.Random(20261125)
    random_checks = 8000
    for i in range(random_checks):
        radius = (20, 200, 2000, 20000)[i % 4]
        point = tuple(rng.uniform(-12, 12) for _ in range(3))
        result = check_point(radius, point)
        assert result["sphere_inside_by_direct_distance"] == result["sphere_inside_by_cap_interval"]
        # A sphere tangent at O cannot include any strictly negative normal point.
        assert not result["sphere_inside_by_cap_interval"] or result["ideal_forward_halfspace"]
    tangent = check_point(2000, (1, 0, 0))
    far = check_point(2000, (0, 0, 4001))
    assert tangent["ideal_forward_halfspace"] and not tangent["sphere_inside_by_cap_interval"]
    assert far["ideal_forward_halfspace"] and not far["sphere_inside_by_cap_interval"]
    shifted = check_point(2000, (101, 64, 101), origin=(100, 64, 100), normal=(0, 0, 2), window=12)
    assert shifted["inside_requested_local_window"] and shifted["sphere_inside_by_cap_interval"]
    oriented_checks = 0
    origin = (100.0, 64.0, -120.0)
    for raw_normal in ((1, 0, 0), (0, 1, 0), (0, 0, -7), (2, -3, 5)):
        normal_length = math.hypot(*raw_normal)
        unit = tuple(value / normal_length for value in raw_normal)
        # Pick a perpendicular unit tangent, including a vertical normal.
        tangent = (unit[2], 0.0, -unit[0])
        tangent_length = math.hypot(*tangent)
        tangent = (1.0, 0.0, 0.0) if tangent_length == 0 else tuple(value / tangent_length for value in tangent)
        for signed, expected_inside in ((-0.1, False), (0.01, False), (0.05, True), (4000.1, False)):
            point = tuple(origin[i] + signed * unit[i] + 10 * tangent[i] for i in range(3))
            result = check_point(2000, point, origin=origin, normal=raw_normal)
            assert math.isclose(result["signed_plane_distance"], signed, rel_tol=0, abs_tol=1e-10)
            assert result["sphere_inside_by_direct_distance"] == expected_inside
            assert result["sphere_inside_by_cap_interval"] == expected_inside
            oriented_checks += 1
    normal_scale_checks = 0
    for raw_normal in ((5e-324, 5e-324, 0), (1e308, 1e308, 0)):
        result = check_point(10, (15, 15, 0), normal=raw_normal)
        assert math.isclose(math.hypot(*result["unit_normal"]), 1, rel_tol=3e-16)
        assert not result["sphere_inside_by_direct_distance"]
        assert not result["sphere_inside_by_cap_interval"]
        normal_scale_checks += 1
    return {"status": "passed", "scope": "Python/ideal geometry only; no Minecraft runtime test",
            "practical_assertions": checks + 3, "invalid_inputs_rejected": rejected,
            "random_geometry_checks": random_checks,
            "extreme_scale_budget_checks": budget_edge_checks,
            "translated_oriented_point_checks": oriented_checks,
            "extreme_normal_scale_checks": normal_scale_checks}


def parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="command", required=True)
    sag = sub.add_parser("sagitta", help="Near-cap error for R > 0 and 0 <= L <= R")
    sag.add_argument("--radius", type=float, required=True)
    sag.add_argument("--lateral", type=float, required=True)
    budget = sub.add_parser("budget", help="Minimum R for an ideal curvature budget")
    budget.add_argument("--lateral-max", type=float, required=True)
    budget.add_argument("--epsilon", type=float, required=True)
    lateral = sub.add_parser("lateral-budget", help="Maximum tangential L for fixed R and 0<=epsilon<=R; not a selector radius")
    lateral.add_argument("--radius", type=float, required=True)
    lateral.add_argument("--epsilon", type=float, required=True)
    plan = sub.add_parser("plan", help="Subtract an explicit user precision allowance before planning R or tangential L")
    plan.add_argument("--total-error", type=float, required=True)
    plan.add_argument("--precision-margin", type=float, required=True,
                      help="User-supplied non-curvature allowance; no engine value is assumed")
    known = plan.add_mutually_exclusive_group(required=True)
    known.add_argument("--lateral-max", type=float)
    known.add_argument("--radius", type=float)
    check = sub.add_parser("check", help="Compare one ideal point with a plane and sphere")
    check.add_argument("--radius", type=float, required=True)
    check.add_argument("--point", type=float, nargs=3, required=True, metavar=("X", "Y", "Z"))
    check.add_argument("--origin", type=float, nargs=3, default=(0, 0, 0))
    check.add_argument("--normal", type=float, nargs=3, default=(0, 0, 1))
    check.add_argument("--window", type=float, help="Optional Euclidean distance limit around O")
    sub.add_parser("self-test", help="Check formulas, practical points, and rejected inputs")
    return cli


def main(argv: Sequence[str] | None = None) -> int:
    cli = parser()
    args = cli.parse_args(argv)
    try:
        if args.command == "sagitta":
            result = sagitta(args.radius, args.lateral)
        elif args.command == "budget":
            result = radius_budget(args.lateral_max, args.epsilon)
        elif args.command == "lateral-budget":
            result = lateral_budget(args.radius, args.epsilon)
        elif args.command == "plan":
            result = error_plan(args.total_error, args.precision_margin,
                                lateral_max=args.lateral_max, radius=args.radius)
        elif args.command == "check":
            result = check_point(args.radius, args.point, args.origin, args.normal, args.window)
        else:
            result = self_test()
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    except (ValueError, OverflowError) as error:
        cli.error(str(error))
    return 0


if __name__ == "__main__":
    sys.exit(main())
