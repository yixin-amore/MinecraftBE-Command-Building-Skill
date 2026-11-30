#!/usr/bin/env python3
"""Offline neutral square-prism, case-camera and affine geometry.

Python 3.10+ standard library. Matrices are stored as rows and multiply
column vectors. This does not interpret Classic/Wiki/EX Molang or fox bones.
"""
from __future__ import annotations

import argparse
from itertools import product
import json
import math
from pathlib import Path
import random
import sys
from typing import Sequence


SCOPE = "Offline double-precision geometry only; no Molang, simulator or Minecraft execution."
ORTHOGONAL_TOLERANCE = 1e-7
CONDITION_LIMIT = 1e12
IDENTITY3 = ((1., 0., 0.), (0., 1., 0.), (0., 0., 1.))
IDENTITY4 = ((1., 0., 0., 0.), (0., 1., 0., 0.), (0., 0., 1., 0.), (0., 0., 0., 1.))
SIGNS = tuple(product((-1, 1), repeat=3))


def finite(value: object, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be a number, not a boolean or string")
    try:
        number = float(value)
    except OverflowError as error:
        raise ValueError(f"{label} is outside finite-float range") from error
    if not math.isfinite(number):
        raise ValueError(f"{label} must be finite")
    return number


def vector(values: object, size: int, label: str) -> tuple:
    if not isinstance(values, (list, tuple)) or len(values) != size:
        raise ValueError(f"{label} must contain exactly {size} numbers")
    return tuple(finite(value, f"{label}[{i}]") for i, value in enumerate(values))


def matrix(values: object, size: int, label: str) -> tuple:
    if not isinstance(values, (list, tuple)) or len(values) != size:
        raise ValueError(f"{label} must be a {size}x{size} array stored as rows")
    return tuple(vector(row, size, f"{label}[{i}]") for i, row in enumerate(values))


def dot(a: Sequence[float], b: Sequence[float]) -> float:
    try:
        value = math.fsum(x * y for x, y in zip(a, b))
    except (OverflowError, ValueError) as error:
        raise ValueError("geometry arithmetic exceeds finite-float range") from error
    if not math.isfinite(value):
        raise ValueError("geometry arithmetic exceeds finite-float range")
    return value


def matmul(a: Sequence[Sequence[float]], b: Sequence[Sequence[float]]) -> tuple:
    return tuple(tuple(dot(row, col) for col in zip(*b)) for row in a)


def determinant3(a: Sequence[Sequence[float]]) -> float:
    return math.fsum((a[0][0] * (a[1][1] * a[2][2] - a[1][2] * a[2][1]),
                      -a[0][1] * (a[1][0] * a[2][2] - a[1][2] * a[2][0]),
                      a[0][2] * (a[1][0] * a[2][1] - a[1][1] * a[2][0])))


def orientation_matrix(values: object) -> tuple:
    rotation = matrix(values, 3, "orientation")
    gram = matmul(tuple(zip(*rotation)), rotation)
    error = max(abs(gram[i][j] - IDENTITY3[i][j]) for i in range(3) for j in range(3))
    if error > ORTHOGONAL_TOLERANCE or abs(determinant3(rotation) - 1.) > ORTHOGONAL_TOLERANCE:
        raise ValueError("orientation needs right-handed orthonormal columns (det=+1); scale/shear belongs in parent")
    return rotation


def inverse_linear(a: Sequence[Sequence[float]]) -> tuple[tuple, float]:
    """Scaled pivoted Gauss-Jordan; refuse unreliable inverses."""
    scale = max(abs(value) for row in a for value in row)
    if not scale:
        raise ValueError("affine linear part is singular")
    normalized = tuple(tuple(value / scale for value in row) for row in a)
    aug = [list(normalized[i]) + list(IDENTITY3[i]) for i in range(3)]
    for column in range(3):
        pivot = max(range(column, 3), key=lambda row: abs(aug[row][column]))
        if abs(aug[pivot][column]) <= 1e-15:
            raise ValueError("affine linear part is singular or too ill-conditioned")
        aug[column], aug[pivot] = aug[pivot], aug[column]
        divisor = aug[column][column]
        aug[column] = [value / divisor for value in aug[column]]
        for row in range(3):
            if row == column:
                continue
            factor = aug[row][column]
            aug[row] = [aug[row][j] - factor * aug[column][j] for j in range(6)]
    inverse_normalized = tuple(tuple(row[3:]) for row in aug)
    norm = max(math.fsum(abs(v) for v in row) for row in normalized)
    inverse_norm = max(math.fsum(abs(v) for v in row) for row in inverse_normalized)
    condition = norm * inverse_norm
    if not math.isfinite(condition) or condition > CONDITION_LIMIT:
        raise ValueError(f"affine linear part exceeds condition limit {CONDITION_LIMIT:g}")
    inverse = tuple(tuple(finite(v / scale, "inverse linear coefficient") for v in row)
                    for row in inverse_normalized)
    return inverse, condition


def affine_matrix(values: object, label: str = "affine") -> tuple:
    result = matrix(values, 4, label)
    if result[3] != (0., 0., 0., 1.):
        raise ValueError(f"{label} final row must be exactly [0,0,0,1]; perspective is unsupported")
    inverse_linear(tuple(tuple(row[:3]) for row in result[:3]))
    return result


def affine_inverse(values: object) -> tuple:
    source = affine_matrix(values)
    linear_inverse, _ = inverse_linear(tuple(tuple(row[:3]) for row in source[:3]))
    translation = tuple(row[3] for row in source[:3])
    return tuple(tuple(row) + (-dot(row, translation),) for row in linear_inverse) + (IDENTITY4[3],)


def affine_compose(parent: object, child: object) -> dict:
    result = affine_matrix(matmul(affine_matrix(parent, "parent"), affine_matrix(child, "child")))
    return {"matrix": result, "order": "world = parent * child; child acts first", "scope": SCOPE}


def affine_relative(parent: object, world: object) -> dict:
    result = affine_matrix(matmul(affine_inverse(parent), affine_matrix(world, "world")))
    return {"matrix": result, "order": "local = inverse(parent) * world; full affine retained", "scope": SCOPE}


def transform_point(transform: Sequence[Sequence[float]], point: Sequence[float]) -> tuple:
    homogeneous = tuple(point) + (1.,)
    return tuple(dot(row, homogeneous) for row in transform[:3])


def _validate_vertices(vertices: Sequence[tuple]) -> None:
    if len(set(vertices)) != 8:
        raise ValueError("vertices collapse at this coordinate/size precision; move origin or change scale")
    # Check rounded edges, not merely the ideal input matrix.
    axes = []
    for other in (4, 2, 1):
        edge = tuple(vertices[other][i] - vertices[0][i] for i in range(3))
        norm = math.hypot(*edge)
        if not norm or not math.isfinite(norm):
            raise ValueError("vertex edge is degenerate or outside finite-float range")
        axes.append(tuple(value / norm for value in edge))
    if abs(determinant3(tuple(zip(*axes)))) <= 1e-12:
        raise ValueError("rounded vertex edges are coplanar or too ill-conditioned")


def box_geometry(center: object, orientation: object, cross_section: object,
                 length: object, parent: object | None = None) -> dict:
    center = vector(center, 3, "center")
    rotation = orientation_matrix(orientation)
    section, length = finite(cross_section, "cross_section"), finite(length, "length")
    if section <= 0 or length <= 0 or section / 2 == 0 or length / 2 == 0:
        raise ValueError("cross_section and length need positive, representable nonzero half-sizes")
    half = (section / 2, section / 2, length / 2)
    vertices = []
    transform = affine_matrix(parent, "parent") if parent is not None else None
    for signs in SIGNS:
        local = tuple(signs[i] * half[i] for i in range(3))
        vertex = tuple(finite(center[i] + dot(rotation[i], local), "vertex") for i in range(3))
        vertices.append(transform_point(transform, vertex) if transform is not None else vertex)
    _validate_vertices(vertices)
    lower = tuple(min(vertex[i] for vertex in vertices) for i in range(3))
    upper = tuple(max(vertex[i] for vertex in vertices) for i in range(3))
    extent = tuple(finite(upper[i] - lower[i], "aabb extent") for i in range(3))
    result = {
        "contract": "square prism; local a/b side=cross_section, local c side=length; units chosen by caller",
        "matrix_convention": "orientation rows=output axes, columns=local a/b/c; vertex=center+orientation*local",
        "center": center, "orientation": rotation, "cross_section": section, "length": length,
        "vertex_sign_order": SIGNS, "vertices": vertices,
        "aabb": {"min": lower, "max": upper, "extent": extent}, "scope": SCOPE,
    }
    if transform is not None:
        result["parent"] = transform
        result["parent_effect"] = "full vertices transformed; nonuniform scale/shear retained, no TRS fitting"
    return result


def camera_basis(pitch: object, yaw: object, offset: object | None = None) -> dict:
    pitch, yaw = finite(pitch, "pitch"), finite(yaw, "yaw")
    if not -90 <= pitch <= 90:
        raise ValueError("case-camera pitch must be in [-90,90] degrees")
    y = math.radians(math.remainder(yaw, 360.))
    p = math.radians(pitch)
    sp, cp, sy, cy = math.sin(p), math.cos(p), math.sin(y), math.cos(y)
    forward = (-sy * cp, -sp, cy * cp)
    up = (-sy * sp, cp, cy * sp)
    case_r = (-cy, 0., -sy)
    basis = orientation_matrix(tuple(zip(forward, up, case_r)))
    result = {
        "contract": "AX50/AK47 case basis; degrees; rows=world X/Y/Z, columns=F/U/case_R",
        "pitch": pitch, "yaw": yaw, "forward": forward, "up": up, "case_r": case_r,
        "basis_fur_to_xyz": basis,
        "case_r_note": "case_R points toward -X at yaw=0; preserve source signs, not an anatomical right label",
        "scope": SCOPE,
    }
    if offset is not None:
        offset = vector(offset, 3, "offset")
        result["offset_fur"] = offset
        result["offset_xyz"] = tuple(dot(row, offset) for row in basis)
    return result


def evaluate(spec: object) -> dict:
    if not isinstance(spec, dict):
        raise ValueError("JSON input must be an object")
    op = spec.get("op")
    allowed = {
        "box": {"op", "center", "orientation", "cross_section", "length", "parent"},
        "camera": {"op", "pitch", "yaw", "offset"},
        "compose": {"op", "parent", "child"},
        "relative": {"op", "parent", "world"},
    }
    if not isinstance(op, str) or op not in allowed:
        raise ValueError("op must be box, camera, compose or relative")
    if set(spec) - allowed[op]:
        raise ValueError(f"unknown {op} fields: {sorted(set(spec) - allowed[op])}")
    required = {"box": {"cross_section", "length"}, "camera": {"pitch", "yaw"},
                "compose": {"parent", "child"}, "relative": {"parent", "world"}}[op]
    if required - set(spec):
        raise ValueError(f"missing {op} fields: {sorted(required - set(spec))}")
    if op == "box":
        return box_geometry(spec.get("center", (0, 0, 0)), spec.get("orientation", IDENTITY3),
                            spec["cross_section"], spec["length"], spec.get("parent"))
    if op == "camera":
        return camera_basis(spec["pitch"], spec["yaw"], spec.get("offset"))
    if op == "compose":
        return affine_compose(spec["parent"], spec["child"])
    return affine_relative(spec["parent"], spec["world"])


def self_test() -> dict:
    checks = 0
    max_aabb_error = max_roundtrip_error = 0.

    def require(condition: bool, label: str) -> None:
        nonlocal checks
        if not condition:
            raise AssertionError(label)
        checks += 1

    reference = box_geometry((1, 2, 3), IDENTITY3, 2, 4)
    require(reference["aabb"] == {"min": (0., 1., 1.), "max": (2., 3., 5.), "extent": (2., 2., 4.)},
            "identity prism against hand-calculated bounds")
    frame = camera_basis(0, 0, (2, 3, 4))
    require(frame["offset_xyz"] == (-4., 3., 2.), "cardinal case camera signs")
    require(abs(camera_basis(90, 0)["forward"][1] + 1) < 1e-14, "vertical pitch")
    rng = random.Random(20261125)
    for _ in range(100):
        rotation = camera_basis(rng.uniform(-90, 90), rng.uniform(-720, 720))["basis_fur_to_xyz"]
        center = tuple(rng.uniform(-50, 50) for _ in range(3))
        section, length = rng.uniform(.01, 4), rng.uniform(.01, 15)
        result = box_geometry(center, rotation, section, length)
        half = (section / 2, section / 2, length / 2)
        # Independent support-function AABB: no corner enumeration.
        extent = tuple(sum(abs(rotation[i][j]) * half[j] for j in range(3)) for i in range(3))
        for i in range(3):
            error = max(abs(result["aabb"]["min"][i] - (center[i] - extent[i])),
                        abs(result["aabb"]["max"][i] - (center[i] + extent[i])))
            max_aabb_error = max(max_aabb_error, error)
            require(error < 1e-12, "support-function AABB reference")
    parent = ((2., .5, 0., 5.), (0., 3., .25, -7.), (0., 0., .5, 2.), (0., 0., 0., 1.))
    child = ((0., -1., 0., 1.), (1., 0., 0., 2.), (0., 0., 1., 3.), (0., 0., 0., 1.))
    world = affine_compose(parent, child)["matrix"]
    local = affine_relative(parent, world)["matrix"]
    max_roundtrip_error = max(abs(local[i][j] - child[i][j]) for i in range(4) for j in range(4))
    require(max_roundtrip_error < 1e-12, "nonuniform/sheared parent full affine inverse")
    point = (.7, -.9, 2.)
    sequential = transform_point(parent, transform_point(child, point))
    combined = transform_point(world, point)
    require(max(abs(a - b) for a, b in zip(sequential, combined)) < 1e-12,
            "composition against sequential point transform")
    failures = [
        lambda: box_geometry((0, 0, 0), IDENTITY3, 0, 1),
        lambda: box_geometry((0, 0, 0), IDENTITY3, True, 1),
        lambda: box_geometry((0, 0, 0), ((-1, 0, 0), (0, 1, 0), (0, 0, 1)), 1, 1),
        lambda: box_geometry((1e30, 1e30, 1e30), IDENTITY3, 1, 1),
        lambda: camera_basis(float("nan"), 0),
        lambda: affine_inverse(((1, 0, 0, 0), (0, 0, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1))),
        lambda: evaluate({"op": "box", "cross_section": 1, "length": 1, "lenght": 2}),
    ]
    for fail in failures:
        try:
            fail()
        except ValueError:
            checks += 1
        else:
            raise AssertionError("invalid input was accepted")
    return {"ok": True, "checks": checks, "independent_reference": "hand fixtures and support-function AABB",
            "max_aabb_reference_error": max_aabb_error, "affine_roundtrip_max_error": max_roundtrip_error,
            "scope": SCOPE}


def _unique_object(pairs: list[tuple]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON field {key!r}")
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise ValueError(f"non-finite JSON constant {value} is not accepted")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    box = commands.add_parser("box", help="neutral square-prism corners and AABB")
    box.add_argument("--center", type=float, nargs=3, default=(0, 0, 0))
    box.add_argument("--orientation", type=float, nargs=9, default=sum(IDENTITY3, ()),
                     help="nine row-major values; columns=local a/b/c; default identity")
    box.add_argument("--cross-section", type=float, required=True)
    box.add_argument("--length", type=float, required=True)
    camera = commands.add_parser("camera", help="AX50/AK47 F/U/case_R basis, no entity or camera queries")
    camera.add_argument("--pitch", type=float, required=True, help="degrees in [-90,90]")
    camera.add_argument("--yaw", type=float, required=True, help="degrees; yaw=0 faces +Z")
    camera.add_argument("--offset", type=float, nargs=3, metavar=("F", "U", "R"))
    file_parser = commands.add_parser("json", help="read op=box/camera/compose/relative JSON object")
    file_parser.add_argument("input", type=Path)
    tests = commands.add_parser("self-test", help="deterministic offline numeric invariants and rejection checks")
    for subparser in (box, camera, file_parser, tests):
        subparser.add_argument("--out", type=Path, help="optional JSON report; stdout also receives JSON")
    args = parser.parse_args()
    try:
        if args.command == "box":
            rotation = tuple(tuple(args.orientation[i:i + 3]) for i in range(0, 9, 3))
            result = box_geometry(args.center, rotation, args.cross_section, args.length)
        elif args.command == "camera":
            result = camera_basis(args.pitch, args.yaw, args.offset)
        elif args.command == "json":
            if args.out and args.input.resolve() == args.out.resolve():
                raise ValueError("input JSON and output report must be different files")
            spec = json.loads(args.input.read_text(encoding="utf-8-sig"),
                              parse_constant=_reject_constant, object_pairs_hook=_unique_object)
            result = evaluate(spec)
        else:
            result = self_test()
        text = json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2) + "\n"
        if args.out:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(text, encoding="utf-8")
        sys.stdout.write(text)
    except AssertionError as error:
        parser.exit(1, f"self-test failed: {error}\n")
    except (OSError, UnicodeError, ValueError, OverflowError) as error:
        parser.exit(2, f"error: {error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
