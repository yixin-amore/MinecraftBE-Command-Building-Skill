#!/usr/bin/env python3
"""通用几何验算工具；独立数学推导，不代表任何 UP 主的原始实现。

仅使用 Python 标准库。成功结果输出 JSON；输入/数值错误在 stderr 输出 JSON。
此工具不启动 Minecraft，也不验证命令语法、游戏数值精度或真实运行耗时。
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Sequence


class JsonParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        self.exit(2, json.dumps({"ok": False, "error": message}, ensure_ascii=False) + "\n")


def finite(value: float, label: str) -> float:
    if not math.isfinite(value):
        raise ValueError(f"{label}必须是有限数值，不能为 NaN 或 Infinity")
    return value


def sphere_plane(radius: float, tangent_x: float, tangent_y: float,
                 tolerance: float | None = None) -> dict:
    radius = finite(radius, "半径 R")
    tangent_x = finite(tangent_x, "切向分量 1")
    tangent_y = finite(tangent_y, "切向分量 2")
    lateral = math.hypot(tangent_x, tangent_y)
    if radius <= 0 or not 0 < lateral < radius:
        raise ValueError("球面近侧验算要求 R > 0 且 0 < hypot(切向分量1, 切向分量2) < R")
    q = lateral / radius
    # L²/(R+sqrt(R²-L²)) 的缩放形式，避免消减误差以及 R² 溢出。
    root = math.sqrt(max(0.0, (1.0 - q) * (1.0 + q)))
    exact = (q * lateral) / (1.0 + root)
    approximate = (q * lateral) / 2.0
    result = {
        "R": radius,
        "tangent_components": [tangent_x, tangent_y],
        "L": lateral,
        "L_over_R": q,
        "exact_retreat": exact,
        "approximate_retreat": approximate,
        "approximation_underestimate": exact - approximate,
        "relative_underestimate": (exact - approximate) / exact if exact else None,
        "model": "理想欧氏几何；δ = R - sqrt(R²-L²)，近似 δ ≈ L²/(2R)",
    }
    if tolerance is not None:
        tolerance = finite(tolerance, "容差 epsilon")
        if tolerance <= 0:
            raise ValueError("容差 epsilon 必须大于 0")
        bound = {"epsilon": tolerance, "current_radius_meets_tolerance": exact <= tolerance}
        if tolerance < lateral:
            # (L²+epsilon²)/(2epsilon)，采用缩放避免直接求 L²。
            required = (lateral / 2.0) * (lateral / tolerance) + tolerance / 2.0
            finite(required, "容差反解半径")
            bound.update({
                "required_R_at_least": required,
                "strict_domain_R_greater_than_L": True,
                "formula": "R = (L² + epsilon²) / (2 epsilon)",
                "note": "在 0 < epsilon < L 的近侧分支，满足 δ <= epsilon 需 R >= 此值；同时保持 R > L。",
            })
        else:
            bound.update({
                "required_R_at_least": None,
                "strict_domain_R_greater_than_L": True,
                "note": "epsilon >= L 时任意 R > L 都满足容差；R=L 只是定义域边界，不能当作有效半径。",
            })
        result["tolerance"] = bound
    return result


def nx_cost(branches: int, depth: int) -> dict:
    if branches < 1 or depth < 0:
        raise ValueError("分叉因子必须为整数 b >= 1，深度必须为整数 d >= 0")
    # JSON 输出巨大整数会耗尽资源；该上界远超实际命令设计的计数需求。
    if branches > 1 and (depth + 1) * math.log10(branches) > 1000:
        raise ValueError("结果超过 1000 位十进制数；请缩小分叉因子或深度")
    leaves = branches ** depth
    total = depth + 1 if branches == 1 else (branches ** (depth + 1) - 1) // (branches - 1)
    return {
        "branching_factor": branches,
        "depth": depth,
        "root_depth": 0,
        "leaf_contexts": leaves,
        "total_contexts_including_root": total,
        "contexts_excluding_root": total - 1,
        "model": "根深度为0的均匀满b叉树；各分叉都产生b个分支，无筛选裁剪。",
        "limitation": "只统计理论上下文数，不能据此声称实际命令数、游戏耗时、卡顿或服务器负载。",
    }


def reflect(vector: Sequence[float], normal: Sequence[float]) -> dict:
    v = [finite(float(x), "速度分量") for x in vector]
    n = [finite(float(x), "法线分量") for x in normal]
    if len(v) != 3 or len(n) != 3:
        raise ValueError("速度向量和法线都必须有三个分量")
    normal_scale = max(abs(x) for x in n)
    if normal_scale == 0:
        raise ValueError("法线不能为零向量")
    scaled_n = [x / normal_scale for x in n]
    magnitude = math.hypot(*scaled_n)
    unit = [x / magnitude for x in scaled_n]
    v_scale = max(abs(x) for x in v)
    if v_scale:
        scaled_v = [x / v_scale for x in v]
        projection = math.fsum(x * y for x, y in zip(scaled_v, unit))
        reflected = [(x - 2.0 * projection * y) * v_scale for x, y in zip(scaled_v, unit)]
    else:
        reflected = [0.0, 0.0, 0.0]
    for x in reflected:
        finite(x, "反射结果")
    return {
        "vector": v,
        "normal": n,
        "unit_normal": unit,
        "reflected_vector": reflected,
        "formula": "v' = v - 2(v·n)n/|n|²",
        "model": "理想镜面反射；输入法线无需单位化，不模拟游戏碰撞或材质。",
    }


def negative_align(coordinates: Sequence[float]) -> dict:
    values = [finite(float(x), "坐标") for x in coordinates]
    floored = [math.floor(x) for x in values]
    return {
        "coordinates": values,
        "floor_coordinates": floored,
        "truncation_toward_zero": [math.trunc(x) for x in values],
        "fraction_within_floor_cell": [x - f for x, f in zip(values, floored)],
        "model": "数学向下取整 floor；例如 -0.1 -> -1，不是向零截断。",
        "limitation": "不模拟具体游戏版本、坐标存储精度或选择器边界。",
    }


def build_parser() -> argparse.ArgumentParser:
    parser = JsonParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True, help="选择数学验算模式")
    sphere = commands.add_parser("sphere-plane", help="大半径球面近似平面的精确误差与容差反解")
    sphere.add_argument("--radius", "-R", type=float, required=True, help="球半径 R，必须大于横向总距离 L")
    sphere.add_argument("--tangent-x", type=float, required=True, help="第一个切向分量；单位与 R 相同")
    sphere.add_argument("--tangent-y", type=float, default=0.0, help="第二个切向分量，默认 0；垂直边界时须计入高度偏移")
    sphere.add_argument("--tolerance", type=float, help="可选正容差 epsilon；输出满足误差容限的半径约束")
    nx = commands.add_parser("nx-cost", help="均匀满分叉树的叶端和累计上下文计数，不估算耗时")
    nx.add_argument("--branches", "-b", type=int, required=True, help="整数分叉因子 b >= 1")
    nx.add_argument("--depth", "-d", type=int, required=True, help="整数深度 d >= 0；根深度为 0")
    reflection = commands.add_parser("reflect", help="给定三维向量和非零法线，计算理想镜面反射")
    reflection.add_argument("--vector", type=float, nargs=3, required=True, metavar=("VX", "VY", "VZ"))
    reflection.add_argument("--normal", type=float, nargs=3, required=True, metavar=("NX", "NY", "NZ"))
    align = commands.add_parser("negative-align", help="展示正负坐标的 floor 及其与向零截断的差异")
    align.add_argument("coordinates", nargs="+", type=float, help="一个或多个有限坐标；科学计数法负数前使用 -- 分隔选项")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "sphere-plane":
            result = sphere_plane(args.radius, args.tangent_x, args.tangent_y, args.tolerance)
        elif args.command == "nx-cost":
            result = nx_cost(args.branches, args.depth)
        elif args.command == "reflect":
            result = reflect(args.vector, args.normal)
        else:
            result = negative_align(args.coordinates)
        print(json.dumps({"ok": True, "command": args.command, **result}, ensure_ascii=False, indent=2, allow_nan=False))
        return 0
    except (ValueError, OverflowError) as exc:
        print(json.dumps({"ok": False, "command": args.command, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    raise SystemExit(main())
