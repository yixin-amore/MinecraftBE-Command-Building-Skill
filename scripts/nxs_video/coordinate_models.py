#!/usr/bin/env python3
"""坐标教程的独立数学模型，只使用 Python 标准库。

成功结果输出 JSON；输入错误在 stderr 输出 JSON，退出码为 2。
不启动 Minecraft，不验证游戏命令、游戏浮点精度或实际性能。
二维坐标按 x,z 读取；三维坐标按 x,y,z 读取。
"""

from __future__ import annotations

import argparse
from collections import Counter
from fractions import Fraction
import json
import math
from pathlib import Path
import random
import re
import sys
from typing import Sequence


LIMITATION = "独立理想数学模型；未进行 Minecraft 运行、命令语法、数值精度或性能测试。"


class JsonParser(argparse.ArgumentParser):
    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        # argparse 默认不把负科学计数法/负分数当作数值位置参数。
        self._negative_number_matcher = re.compile(
            r"^-(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+|/\d+)?$")

    def error(self, message: str) -> None:
        self.exit(2, json.dumps({"ok": False, "error": message}, ensure_ascii=False) + "\n")


def finite(value: float, label: str) -> float:
    if not math.isfinite(value):
        raise ValueError(f"{label}必须是有限数值，不能为 NaN 或 Infinity")
    return value


def rational(value: str | int | float | Fraction) -> Fraction:
    try:
        result = value if isinstance(value, Fraction) else Fraction(str(value))
        finite(float(result), "有理数")
        return result
    except (ValueError, OverflowError, ZeroDivisionError) as exc:
        raise ValueError(f"必须是有限有理数（可用小数或分数）：{value}") from exc


def numbers(values: Sequence[Fraction]) -> list[int | float]:
    return [int(v) if v.denominator == 1 else finite(float(v), "输出坐标") for v in values]


def exacts(values: Sequence[Fraction]) -> list[str]:
    return [str(v) for v in values]


def nx_grid(steps: Sequence[str | Fraction], dimensions: int = 1,
            origin: Sequence[str | Fraction] | None = None) -> dict:
    if dimensions not in (1, 2, 3):
        raise ValueError("维数必须为 1、2 或 3")
    weights = [rational(v) for v in steps]
    if not weights or len(weights) > 64:
        raise ValueError("步长列表须包含 1 至 64 项")
    if any(v < 0 for v in weights):
        raise ValueError("步长须非负；每一步会自动分别取正负号")
    base = [rational(v) for v in origin] if origin is not None else [Fraction(0)] * dimensions
    if len(base) != dimensions:
        raise ValueError("原点分量数必须等于维数")
    sums = Counter({Fraction(0): 1})
    for weight in weights:
        next_sums: Counter = Counter()
        for coordinate, count in sums.items():
            next_sums[coordinate + weight] += count
            next_sums[coordinate - weight] += count
        if len(next_sums) > 100000:
            raise ValueError("单轴唯一坐标超过 100000 项；请缩小步长列表")
        sums = next_sums
    ordered = sorted(sums)
    leaf_count = (2 ** len(weights)) ** dimensions
    unique_count = len(sums) ** dimensions
    singles = sum(count == 1 for count in sums.values()) ** dimensions
    multiplicities = Counter(sums.values())
    grid_multiplicities = Counter({1: 1})
    for _ in range(dimensions):
        combined: Counter = Counter()
        for old_count, old_points in grid_multiplicities.items():
            for axis_count, axis_points in multiplicities.items():
                combined[old_count * axis_count] += old_points * axis_points
        grid_multiplicities = combined
    axes = []
    for axis, offset in enumerate(base):
        coordinates = [offset + value for value in ordered]
        gaps = {b - a for a, b in zip(coordinates, coordinates[1:])}
        axes.append({
            "axis": axis,
            "coordinates": numbers(coordinates),
            "coordinates_exact": exacts(coordinates),
            "leaf_multiplicity": [sums[v] for v in ordered],
            "minimum": numbers(coordinates[:1])[0],
            "maximum": numbers(coordinates[-1:])[0],
            "uniform_spacing_exact": str(next(iter(gaps))) if len(gaps) == 1 else None,
        })
    return {
        "dimensions": dimensions, "steps": numbers(weights), "steps_exact": exacts(weights),
        "origin": numbers(base), "origin_exact": exacts(base),
        "depth": len(weights), "branching_factor": 2 ** dimensions,
        "leaf_contexts": leaf_count, "unique_points": unique_count,
        "duplicate_leaf_contexts": leaf_count - unique_count,
        "points_with_multiple_leaves": unique_count - singles,
        "maximum_leaf_multiplicity": max(sums.values()) ** dimensions,
        "multiplicity_distribution": [
            {"leaves_per_point": count, "point_count": point_count}
            for count, point_count in sorted(grid_multiplicities.items())
        ],
        "axes": axes,
        "model": "各轴独立选取每个步长的正负号；网格是各轴唯一坐标的笛卡尔积。重复叶端按同一坐标合并计数。",
    }


def compass(offset: Sequence[float], baseline: float, readout: float | None = None) -> dict:
    values = [finite(float(v), "偏移分量") for v in offset]
    a = finite(float(baseline), "基线 a")
    b = a if readout is None else finite(float(readout), "读出距离 b")
    if len(values) not in (1, 2) or a <= 0 or b < 0:
        raise ValueError("偏移须有 1 或 2 个分量，基线 a > 0，读出距离 b >= 0")
    scale = max(a, *(abs(v) for v in values))
    scaled = [v / scale for v in values]
    scaled_a = a / scale
    h = math.hypot(scaled_a, *scaled)
    t = math.hypot(*scaled)
    finite_vector = [float(Fraction(b) * Fraction(v) / Fraction(scale)) / h for v in values]
    # 精确有理值避免 b/a 或 offset/a 的中间溢出。
    ideal = [finite(float(Fraction(b) * Fraction(v) / Fraction(a)), "理想读出") for v in values]
    # 1-a/hypot(a,t) 的有理化形式，避免相近数相减。
    attenuation = (t / h) * (t / (h + scaled_a))
    # 分步相乘还避免先平方微小 t 使误差过早下溢为零。
    error = [finite((v * (t / h)) * (t / (h + scaled_a)), "稳定误差") for v in ideal]
    return {
        "offset": values, "baseline_a": a, "readout_b": b,
        "finite_readout": finite_vector, "ideal_linear_readout": ideal,
        "ideal_minus_finite_stable": error,
        "absolute_error_norm": finite(math.hypot(*error), "误差长度"),
        "relative_attenuation": attenuation, "finite_to_ideal_ratio": scaled_a / h,
        "formula": "有限读出 = b*offset/sqrt(a²+||offset||²)；理想读出 = (b/a)*offset",
        "error_formula": "理想读出-有限读出 = 理想读出 * ||offset||²/[h*(h+a)]，h=sqrt(a²+||offset||²)",
        "model": "固定正基线的小角度坐标算子；误差用有理化公式计算。",
    }


def local_frame(yaw: float, pitch: float, local: Sequence[float] = (0, 0, 1),
                origin: Sequence[float] = (0, 0, 0)) -> dict:
    yaw, pitch = finite(float(yaw), "yaw"), finite(float(pitch), "pitch")
    values = [finite(float(v), "局部分量") for v in local]
    base = [finite(float(v), "原点分量") for v in origin]
    if len(values) != 3 or len(base) != 3:
        raise ValueError("局部坐标和原点都必须有三个分量")
    y, p = math.radians(yaw % 360.0), math.radians(pitch % 360.0)
    sy, cy, sp, cp = math.sin(y), math.cos(y), math.sin(p), math.cos(p)
    left = [cy, 0.0, sy]
    up = [-sy * sp, cp, cy * sp]
    forward = [-sy * cp, -sp, cy * cp]
    bases = (left, up, forward)
    delta = [finite(math.fsum(values[j] * bases[j][i] for j in range(3)), "世界偏移") for i in range(3)]
    point = [finite(math.fsum((base[i], delta[i])), "世界坐标") for i in range(3)]
    return {
        "yaw_degrees": yaw, "pitch_degrees": pitch,
        "local_left_up_forward": values, "origin_xyz": base,
        "basis_left": left, "basis_up": up, "basis_forward": forward,
        "world_offset_xyz": delta, "world_point_xyz": point,
        "basis_lengths": [math.hypot(*v) for v in bases],
        "basis_dot_products": {
            "left_up": math.fsum(a * b for a, b in zip(left, up)),
            "left_forward": math.fsum(a * b for a, b in zip(left, forward)),
            "up_forward": math.fsum(a * b for a, b in zip(up, forward)),
        },
        "convention": "Bedrock 局部坐标 ^左 ^上 ^前；yaw=0,pitch=0 时左为 +X，上为 +Y，前为 +Z；正 pitch 朝下。",
        "formula": "F=(-sin(yaw)cos(pitch),-sin(pitch),cos(yaw)cos(pitch)); L=(cos(yaw),0,sin(yaw)); U=F×L",
    }


def xyz(value: Sequence, label: str) -> tuple[Fraction, Fraction, Fraction]:
    if not isinstance(value, (list, tuple)) or len(value) not in (2, 3):
        raise ValueError(f"{label}须为 [x,z] 或 [x,y,z]")
    values = [rational(v) for v in value]
    return (values[0], Fraction(0), values[1]) if len(values) == 2 else tuple(values)


def cross(a: Sequence[Fraction], b: Sequence[Fraction], c: Sequence[Fraction]) -> Fraction:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def convex_hull(points: Sequence[Sequence[Fraction]]) -> list[tuple[Fraction, Fraction]]:
    ordered = sorted(set(tuple(v) for v in points))
    if len(ordered) < 2:
        return ordered
    lower, upper = [], []
    for p in ordered:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(ordered):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def hull_location(hull: Sequence[Sequence[Fraction]], query: Sequence[Fraction]) -> str:
    if len(hull) == 1:
        return "boundary" if tuple(query) == tuple(hull[0]) else "outside"
    if len(hull) == 2:
        a, b = hull
        on_segment = (cross(a, b, query) == 0 and
                      all(min(a[i], b[i]) <= query[i] <= max(a[i], b[i]) for i in (0, 1)))
        return "boundary" if on_segment else "outside"
    turns = [cross(hull[i], hull[(i + 1) % len(hull)], query) for i in range(len(hull))]
    if any(v < 0 for v in turns):
        return "outside"
    return "boundary" if any(v == 0 for v in turns) else "interior"


def polygon(vertices: Sequence[Sequence], point: Sequence, radius: str | Fraction = "4096",
            side: str = "left", details: bool = False) -> dict:
    if not isinstance(vertices, (list, tuple)) or not 1 <= len(vertices) <= 512:
        raise ValueError("顶点列表须包含 1 至 512 个二维或三维点")
    if side not in ("left", "right"):
        raise ValueError("side 必须为 left 或 right")
    verts = [xyz(v, f"顶点 {i}") for i, v in enumerate(vertices)]
    query, r = xyz(point, "查询点"), rational(radius)
    if r <= 0:
        raise ValueError("有限球半径 R 必须大于 0")
    vectors = [tuple(v[i] - query[i] for i in range(3)) for v in verts]
    norm_squared = [sum(component * component for component in v) for v in vectors]
    rows, undefined = [], []
    exact_results, finite_results = [], []
    side_sign = -1 if side == "left" else 1
    for i, u in enumerate(vectors):
        h2 = u[0] ** 2 + u[2] ** 2
        if h2 == 0:
            undefined.append(i)
            exact_results.append(None)
            finite_results.append(None)
            if details:
                rows.append({"ray_vertex_index": i, "exact": None, "finite": None,
                             "reason": "射线水平分量为零，左右侧法线未定义。"})
            continue
        exact_witnesses, finite_witnesses = [], []
        for j, v in enumerate(vectors):
            signed_cross = side_sign * (u[0] * v[2] - u[2] * v[0])
            if signed_cross > 0:
                exact_witnesses.append(j)
            # dot=signed_cross/sqrt(h2)。先检查符号再平方，全程 Fraction 精确比较。
            if (signed_cross >= 0 and
                    4 * r * r * signed_cross * signed_cross >= norm_squared[j] ** 2 * h2):
                finite_witnesses.append(j)
        exact_results.append(bool(exact_witnesses))
        finite_results.append(bool(finite_witnesses))
        if details:
            # 仅展示法线/球心使用浮点；上述布尔判定不使用这些近似值。
            scale = max(abs(u[0]), abs(u[2]))
            sx, sz = float(u[0] / scale), float(u[2] / scale)
            h = math.hypot(sx, sz)
            normal = [-side_sign * sz / h, 0.0, side_sign * sx / h]
            rows.append({
                "ray_vertex_index": i, "horizontal_ray_exact": exacts((u[0], u[2])),
                "exact": bool(exact_witnesses), "finite": bool(finite_witnesses),
                "exact_witness_indices": exact_witnesses,
                "finite_witness_indices": finite_witnesses,
                "side_unit_normal_xyz": normal,
                "sphere_center_xyz": [finite(float(query[k]) + float(r) * normal[k], "球心") for k in range(3)],
            })
    hull = convex_hull([(v[0], v[2]) for v in verts])
    location = hull_location(hull, (query[0], query[2]))
    ideal = None if undefined else all(exact_results)
    finite_result = None if undefined else all(finite_results)
    result = {
        "vertices_xyz": [numbers(v) for v in verts],
        "vertices_xyz_exact": [exacts(v) for v in verts],
        "point_xyz": numbers(query), "point_xyz_exact": exacts(query),
        "radius": numbers([r])[0], "radius_exact": str(r), "side": side,
        "exact_all_rays_have_strict_side_witness": ideal,
        "finite_all_rays_have_sphere_witness": finite_result,
        "undefined_horizontal_ray_indices": undefined,
        "convex_hull_xz_exact": [exacts(v) for v in hull],
        "convex_hull_location": location,
        "convex_hull_degenerate": len(hull) < 3,
        "convex_hull_strict_interior": location == "interior",
        "exact_agrees_with_hull_when_defined": ideal == (location == "interior") if ideal is not None else None,
        "finite_false_negative": ideal is True and finite_result is False,
        "exact_side_formula": "cross=u_x*v_z-u_z*v_x；left 要求 cross<0，right 要求 cross>0。",
        "finite_sphere_formula": "球心=query+R*n；闭球见证条件 n·v >= ||v||²/(2R)，||v||² 含高度差。",
        "exact_comparison": "输入小数/分数使用 Fraction；有限球比较先判 signed_cross>=0，再比较 4R²*signed_cross² >= ||v||⁴*||u_horizontal||²。",
        "model": "每条查询点→顶点的水平射线都须有同侧顶点。理想结果检测顶点集凸包的严格内部，不能检测凹多边形的凹陷；有限半径左右结果可能不同。",
        "zero_ray_policy": "任一顶点与查询点的水平位置重合时，整体射线判定为 null；凸包分类仍独立给出。",
    }
    if details:
        result["ray_details"] = rows
    return result


def load_vertices(value: str) -> Sequence[Sequence]:
    text = value.strip()
    if not text.startswith("["):
        path = Path(text[1:] if text.startswith("@") else text)
        try:
            text = path.read_text(encoding="utf-8-sig")
        except OSError as exc:
            raise ValueError(f"无法读取顶点 JSON 文件：{path}") from exc
    try:
        return json.loads(text, parse_float=Fraction, parse_int=Fraction,
                          parse_constant=lambda value: (_ for _ in ()).throw(ValueError(f"无效数值：{value}")))
    except json.JSONDecodeError as exc:
        raise ValueError(f"顶点 JSON 无效：{exc.msg}") from exc


def self_test(cases: int = 200, seed: int = 20261125) -> dict:
    if not 200 <= cases <= 10000:
        raise ValueError("随机用例数须为 200 至 10000")
    assertions = 0

    def check(condition: bool, label: str) -> None:
        nonlocal assertions
        assertions += 1
        if not condition:
            raise AssertionError(label)

    grid = nx_grid(["32", "16", "8", "4", "2", "1", ".5"], 1, ["64"])
    check(grid["leaf_contexts"] == grid["unique_points"] == 128, "128 条射线无重复")
    check(grid["axes"][0]["minimum"] == .5 and grid["axes"][0]["maximum"] == 127.5, "128 射线端点")
    duplicate = nx_grid(["1", "1"], 2)
    check(duplicate["leaf_contexts"] == 16 and duplicate["unique_points"] == 9 and
          duplicate["duplicate_leaf_contexts"] == 7 and duplicate["points_with_multiple_leaves"] == 5, "重复叶端计数")
    tiny = compass([1e-6], 1e6)
    check(tiny["absolute_error_norm"] > 0 and math.isclose(tiny["absolute_error_norm"], 5e-31), "小偏移稳定误差")
    extreme = compass([1e-100], 1e100, 1e308)
    check(extreme["absolute_error_norm"] > 0 and
          math.isclose(extreme["absolute_error_norm"], 5e-293), "平方先下溢时仍保留可表示误差")
    check(compass([1e-308], 1e308)["finite_readout"][0] == 1e-308, "避免先除法下溢")
    nonlinear = compass([3, 4], 10, 20)
    check(nonlinear["ideal_linear_readout"] == [6, 8] and
          math.isclose(nonlinear["finite_readout"][0], 60 / math.sqrt(125)), "二维有限读出")
    frame = local_frame(0, 0, [1, 2, 3])
    check(frame["world_offset_xyz"] == [1, 2, 3], "零旋转局部坐标")
    frame90 = local_frame(90, 0)
    check(math.isclose(frame90["basis_forward"][0], -1) and
          abs(frame90["basis_forward"][2]) < 1e-14, "yaw=90 朝 -X")
    square = [[-1, -1], [1, -1], [1, 1], [-1, 1]]
    near = polygon(square, ["0", ".99999"], "4096")
    far = polygon(square, ["0", ".99999"], "1000000")
    check(near["exact_all_rays_have_strict_side_witness"] is True and
          near["finite_all_rays_have_sphere_witness"] is False, "4096 半径近边界漏判")
    check(far["finite_all_rays_have_sphere_witness"] is True, "1000000 半径恢复见证")
    asym = [[1, 0], [1, 2], [-3, -1]]
    asym_left = polygon(asym, [0, 0], "3", "left")
    asym_right = polygon(asym, [0, 0], "3", "right")
    check(asym_left["finite_all_rays_have_sphere_witness"] is False and
          asym_right["finite_all_rays_have_sphere_witness"] is True, "有限半径左右不对称")
    concave = polygon([[0, 0], [4, 0], [4, 4], [2, 1], [0, 4]], [2, 2])
    check(concave["exact_all_rays_have_strict_side_witness"] is True and
          concave["convex_hull_strict_interior"] is True, "凹多边形只检查凸包")
    boundary = polygon(square, [0, 1])
    check(boundary["exact_all_rays_have_strict_side_witness"] is False and
          boundary["convex_hull_location"] == "boundary", "边界不属于严格内部")
    zero = polygon(square, [-1, 9, -1])
    check(zero["exact_all_rays_have_strict_side_witness"] is None and
          zero["finite_all_rays_have_sphere_witness"] is None, "水平零射线未定义")
    high = [[-1, 100, -1], [1, 100, -1], [1, 100, 1], [-1, 100, 1]]
    check(polygon(high, [0, 0, 0], "3")["finite_all_rays_have_sphere_witness"] is False and
          polygon(square, [0, 0], "3")["finite_all_rays_have_sphere_witness"] is True, "有限球计入高度")
    tangent = polygon([[1, 0], [0, -2], [-1, 0], [0, 2]], [0, 0], "1", details=True)
    check(1 in tangent["ray_details"][0]["finite_witness_indices"], "闭球等号见证保留")
    line = polygon([[1, 0], [1, 0], [-1, 0]], [0, 0])
    check(line["convex_hull_degenerate"] and line["convex_hull_location"] == "boundary" and
          line["exact_all_rays_have_strict_side_witness"] is False, "重复与共线退化顶点")
    rng = random.Random(seed)
    for case in range(cases):
        vertices = [[rng.randrange(-20, 21), rng.randrange(-20, 21)] for _ in range(rng.randrange(3, 13))]
        query = [Fraction(rng.randrange(-100, 101), 4), Fraction(rng.randrange(-100, 101), 4)]
        radius = Fraction(rng.randrange(1, 101), 3)
        left = polygon(vertices, query, radius, "left")
        right = polygon(vertices, query, radius, "right")
        ideal = left["exact_all_rays_have_strict_side_witness"]
        f_left, f_right = left["finite_all_rays_have_sphere_witness"], right["finite_all_rays_have_sphere_witness"]
        check(ideal == right["exact_all_rays_have_strict_side_witness"], f"随机 {case} 理想左右等价")
        if ideal is not None:
            check(ideal == left["convex_hull_strict_interior"], f"随机 {case} 射线与凸包等价")
            check(not f_left or ideal, f"随机 {case} 有限左见证蕴含理想")
            check(not f_right or ideal, f"随机 {case} 有限右见证蕴含理想")
        larger = polygon(vertices, query, radius * 10, "left")
        check(not f_left or larger["finite_all_rays_have_sphere_witness"] is True, f"随机 {case} 半径单调性")
        dx, dz = Fraction(7, 3), Fraction(-11, 5)
        translated = polygon([[rational(v[0]) + dx, rational(v[1]) + dz] for v in vertices],
                             [query[0] + dx, query[1] + dz], radius, "left")
        check(translated["exact_all_rays_have_strict_side_witness"] == ideal and
              translated["finite_all_rays_have_sphere_witness"] == f_left, f"随机 {case} 平移不变")
        scaled = polygon([[rational(v[0]) * 3, rational(v[1]) * 3] for v in vertices],
                         [query[0] * 3, query[1] * 3], radius * 3, "left")
        check(scaled["finite_all_rays_have_sphere_witness"] == f_left, f"随机 {case} 同比缩放不变")
        frame = local_frame(rng.uniform(-720, 720), rng.uniform(-90, 90))
        check(all(abs(length - 1) < 1e-14 for length in frame["basis_lengths"]) and
              all(abs(dot) < 1e-14 for dot in frame["basis_dot_products"].values()), f"随机 {case} 正交单位基")
    return {
        "passed": True, "random_cases": cases, "seed": seed, "assertions": assertions,
        "regressions": {
            "nx_128": True, "duplicate_leaves": True, "stable_small_angle_error": True,
            "local_frame_convention": True, "near_boundary_4096_false_1000000_true": True,
            "finite_left_false_right_true": True, "concave_hull_only": True,
            "strict_boundary": True, "undefined_horizontal_ray": True, "height_in_sphere": True,
        },
    }


def build_parser() -> argparse.ArgumentParser:
    parser = JsonParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True, help="选择数学模型")
    grid = commands.add_parser("nx-grid", help="各轴正负步长累加，统计叶端、唯一坐标及重复")
    grid.add_argument("--steps", nargs="+", required=True, help="非负步长列表，小数或分数")
    grid.add_argument("--dimensions", type=int, choices=(1, 2, 3), default=1, help="独立轴数，默认 1")
    grid.add_argument("--origin", nargs="+", help="原点分量列表，数量须等于维数；默认全零")
    angle = commands.add_parser("compass", help="有限小角度算子、理想线性读出与稳定误差")
    angle.add_argument("--offset", nargs="+", type=float, required=True, help="1 或 2 个横向偏移分量")
    angle.add_argument("--baseline", "-a", type=float, required=True, help="正基线 a")
    angle.add_argument("--readout", "-b", type=float, help="非负读出距离 b，默认与 a 相同")
    frame = commands.add_parser("local-frame", help="按角度和 ^左 ^上 ^前计算局部正交基及世界坐标")
    frame.add_argument("--yaw", type=float, required=True, help="yaw，单位为度")
    frame.add_argument("--pitch", type=float, required=True, help="pitch，单位为度")
    frame.add_argument("--local", type=float, nargs=3, default=[0, 0, 1], metavar=("LEFT", "UP", "FORWARD"), help="默认 ^0 ^0 ^1")
    frame.add_argument("--origin", type=float, nargs=3, default=[0, 0, 0], metavar=("X", "Y", "Z"))
    poly = commands.add_parser("polygon", help="有理数射线左右见证、凸包严格内部及有限球误差")
    poly.add_argument("--vertices", required=True, help="顶点 JSON 数组，或 JSON 文件路径（可加 @ 前缀）")
    poly.add_argument("--point", nargs="+", required=True, help="查询点 x z 或 x y z；小数/分数保持精确")
    poly.add_argument("--radius", "-R", default="4096", help="正球半径，默认 4096")
    poly.add_argument("--side", choices=("left", "right"), default="left", help="所选水平侧，默认 left")
    poly.add_argument("--details", action="store_true", help="附加逐射线见证索引、近似法线及球心")
    test = commands.add_parser("self-test", help="运行固定回归与至少 200 个可复现随机用例")
    test.add_argument("--cases", type=int, default=200, help="200 至 10000，默认 200")
    test.add_argument("--seed", type=int, default=20261125, help="随机种子")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "nx-grid":
            result = nx_grid(args.steps, args.dimensions, args.origin)
        elif args.command == "compass":
            result = compass(args.offset, args.baseline, args.readout)
        elif args.command == "local-frame":
            result = local_frame(args.yaw, args.pitch, args.local, args.origin)
        elif args.command == "polygon":
            result = polygon(load_vertices(args.vertices), args.point, args.radius, args.side, args.details)
        else:
            result = self_test(args.cases, args.seed)
        print(json.dumps({"ok": True, "command": args.command, **result, "limitation": LIMITATION},
                         ensure_ascii=False, indent=2, allow_nan=False))
        return 0
    except (ValueError, OverflowError, ZeroDivisionError, TypeError, AssertionError) as exc:
        print(json.dumps({"ok": False, "command": args.command, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    raise SystemExit(main())
