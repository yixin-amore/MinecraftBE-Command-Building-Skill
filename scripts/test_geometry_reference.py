#!/usr/bin/env python3
"""Independent Decimal/random references for the bundled geometry calculators.

Offline numerical checks only, not Molang, selectors, performance or Minecraft
runtime validation. No reports or fixtures are written to disk.
"""
from __future__ import annotations

from decimal import Decimal, localcontext
import importlib.util
import math
from pathlib import Path
import random
import sys
import unittest


sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent


def load_sibling(name):
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


fmbe = load_sibling("fmbe_geometry")
nxs = load_sibling("nxs_geometry")
D = Decimal.from_float


def decimal_inverse(linear):
    """Adjugate reference, independent of production Gauss-Jordan."""
    a = [[D(float(v)) for v in row] for row in linear]

    def minor(i, j):
        rows = [r for r in range(3) if r != i]
        columns = [c for c in range(3) if c != j]
        return a[rows[0]][columns[0]] * a[rows[1]][columns[1]] - a[rows[0]][columns[1]] * a[rows[1]][columns[0]]

    cofactors = [[minor(i, j) * (-1) ** (i + j) for j in range(3)] for i in range(3)]
    determinant = sum(a[0][j] * cofactors[0][j] for j in range(3))
    return [[cofactors[j][i] / determinant for j in range(3)] for i in range(3)]


def decimal_lateral(radius, epsilon):
    with localcontext() as context:
        context.prec = 100
        r, e = D(radius), D(epsilon)
        return float((e * (2 * r - e)).sqrt())


def decimal_radius(lateral, epsilon):
    with localcontext() as context:
        context.prec = 100
        length, e = D(lateral), D(epsilon)
        return float((length * length + e * e) / (2 * e))


def multiply(a, b):
    return [[sum(x * y for x, y in zip(row, column)) for column in zip(*b)] for row in a]


class FmbeIndependentReferences(unittest.TestCase):
    def test_random_affine_inverse_against_decimal_adjugate(self):
        rng = random.Random(20261125)
        with localcontext() as context:
            context.prec = 70
            for case in range(150):
                linear = [[rng.uniform(1, 4) if i == j else rng.uniform(-.3, .3)
                           for j in range(3)] for i in range(3)]
                translation = [rng.uniform(-10, 10) for _ in range(3)]
                matrix = [linear[i] + [translation[i]] for i in range(3)] + [[0, 0, 0, 1]]
                actual = fmbe.affine_inverse(matrix)
                inverse = decimal_inverse(linear)
                for i in range(3):
                    for j in range(4):
                        expected = inverse[i][j] if j < 3 else -sum(inverse[i][k] * D(translation[k]) for k in range(3))
                        self.assertLess(abs(actual[i][j] - float(expected)), 1e-12, (case, i, j))
                self.assertEqual(actual[3], (0., 0., 0., 1.))

    def test_random_box_corners_against_decimal_linear_evaluation(self):
        rng = random.Random(2026112503)
        with localcontext() as context:
            context.prec = 70
            for case in range(100):
                rotation = fmbe.camera_basis(rng.uniform(-89, 89), rng.uniform(-180, 180))["basis_fur_to_xyz"]
                center = [rng.uniform(-100, 100) for _ in range(3)]
                section, length = rng.uniform(.05, 2), rng.uniform(.05, 10)
                result = fmbe.box_geometry(center, rotation, section, length)
                for signs, corner in zip(result["vertex_sign_order"], result["vertices"]):
                    local = [D(section) / 2 * signs[0], D(section) / 2 * signs[1], D(length) / 2 * signs[2]]
                    for i in range(3):
                        expected = D(center[i]) + sum(D(rotation[i][j]) * local[j] for j in range(3))
                        self.assertLess(abs(corner[i] - float(expected)), 5e-14, (case, signs, i))

    def test_camera_basis_matches_independent_rotation_product(self):
        for pitch in (-90, -45, 0, 31, 90):
            for yaw in (-180, -90, 0, 17, 90, 180):
                p, y = math.radians(pitch), math.radians(-yaw)
                rx = [[1, 0, 0], [0, math.cos(p), -math.sin(p)], [0, math.sin(p), math.cos(p)]]
                ry = [[math.cos(y), 0, math.sin(y)], [0, 1, 0], [-math.sin(y), 0, math.cos(y)]]
                expected = multiply(multiply(ry, rx), [[0, 0, -1], [0, 1, 0], [1, 0, 0]])
                actual = fmbe.camera_basis(pitch, yaw)["basis_fur_to_xyz"]
                for i in range(3):
                    for j in range(3):
                        self.assertLess(abs(actual[i][j] - expected[i][j]), 1e-14, (pitch, yaw, i, j))


class NxsIndependentReferences(unittest.TestCase):
    def assertRelative(self, actual, expected, tolerance):
        self.assertTrue(math.isclose(actual, expected, rel_tol=tolerance, abs_tol=0),
                        f"{actual!r} differs from independent reference {expected!r}")

    def test_lateral_budget_decimal_boundaries_and_extreme_scales(self):
        cases = [(2000., .025), (2000., 0.), (2000., 2000.),
                 (1e308, 1e308), (1e308, 1e-320), (1e-300, 5e-324),
                 (5e-324, 5e-324), (1., math.nextafter(1., 0.)), (1e300, 1e-300)]
        for radius, epsilon in cases:
            with self.subTest(radius=radius, epsilon=epsilon):
                actual = nxs.lateral_budget(radius, epsilon)["maximum_tangential_distance"]
                self.assertRelative(actual, decimal_lateral(radius, epsilon), 4e-16)
                self.assertLessEqual(0, actual)
                self.assertLessEqual(actual, radius)

    def test_random_decimal_lateral_and_two_way_geometry_inverses(self):
        rng = random.Random(2026112501)
        for case in range(1000):
            radius = 10 ** rng.uniform(-250, 250)
            ratio = 10 ** rng.uniform(-12, -.01) if case % 2 else rng.uniform(.01, .95)
            epsilon = radius * ratio
            lateral = nxs.lateral_budget(radius, epsilon)["maximum_tangential_distance"]
            self.assertRelative(lateral, decimal_lateral(radius, epsilon), 8e-16)
            self.assertRelative(nxs.radius_budget(lateral, epsilon)["minimum_radius_under_R_ge_Lmax"], radius, 2e-14)
            self.assertRelative(nxs.sagitta(radius, lateral)["near_boundary"], epsilon, 2e-12)

    def test_margin_plan_matches_decimal_and_monotonic_allocation(self):
        total, previous_radius, previous_lateral = .1, 0, math.inf
        for margin in (0., .01, .025, .05, .09):
            by_lateral = nxs.error_plan(total, margin, lateral_max=10)
            by_radius = nxs.error_plan(total, margin, radius=2000)
            required = by_lateral["geometry"]["minimum_radius_under_R_ge_Lmax"]
            allowed = by_radius["geometry"]["maximum_tangential_distance"]
            for plan in (by_lateral, by_radius):
                self.assertEqual(plan["curvature_budget"], total - margin)
                self.assertEqual(plan["precision_margin"], margin)
                self.assertIn("user", plan["precision_margin_source"].lower())
            self.assertRelative(required, decimal_radius(10., total - margin), 5e-16)
            self.assertRelative(allowed, decimal_lateral(2000., total - margin), 5e-16)
            self.assertGreaterEqual(required, previous_radius)
            self.assertLessEqual(allowed, previous_lateral)
            previous_radius, previous_lateral = required, allowed
        for total, margin in ((3., 1.), (2., 1.)):
            plan = nxs.error_plan(total, margin, radius=1)
            self.assertEqual(plan["geometry"]["maximum_tangential_distance"], 1)
            self.assertTrue(plan["tangential_domain_saturated"])

    def test_normal_direction_preserved_from_subnormal_to_large_scale(self):
        for normal in ((1., 1., 0.), (1., 1., 1.), (1., 2., -2.)):
            for point in ((15., 15., 0.), (1., 1., 1.), (-2., -1., 0.)):
                baseline = nxs.check_point(10, point, normal=normal)
                for scale in (5e-324, 1e-300, 1., 1e300, 4e307):
                    result = nxs.check_point(10, point, normal=tuple(v * scale for v in normal))
                    self.assertRelative(math.hypot(*result["unit_normal"]), 1., 3e-16)
                    for key in ("sphere_inside_by_direct_distance", "sphere_inside_by_cap_interval"):
                        self.assertEqual(result[key], baseline[key])
                    for actual, expected in zip(result["unit_normal"], baseline["unit_normal"]):
                        self.assertRelative(actual, expected, 4e-16)
        regression = nxs.check_point(10, (15, 15, 0), normal=(5e-324, 5e-324, 0))
        self.assertFalse(regression["sphere_inside_by_direct_distance"])
        self.assertFalse(regression["sphere_inside_by_cap_interval"])

    def test_random_normal_power_of_two_scaling_invariance(self):
        rng = random.Random(2026112502)
        for _ in range(500):
            direction = (0, 0, 0)
            while not any(direction):
                direction = tuple(rng.randint(-4, 4) for _ in range(3))
            point = tuple(rng.uniform(-12, 12) for _ in range(3))
            exponent = rng.randint(-1000, 1000)
            scaled = tuple(math.ldexp(v, exponent) for v in direction)
            baseline = nxs.check_point(2000, point, normal=direction)
            result = nxs.check_point(2000, point, normal=scaled)
            self.assertEqual(result["unit_normal"], baseline["unit_normal"])
            self.assertEqual(result["sphere_inside_by_direct_distance"], baseline["sphere_inside_by_direct_distance"])


if __name__ == "__main__":
    unittest.main()
