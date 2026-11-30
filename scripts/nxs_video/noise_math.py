#!/usr/bin/env python3
"""规范化四角噪声和小角平方差数学；不模拟Minecraft命令或浮点实现。"""
import argparse
import json
import math
import random
import sys


def finite(value):
    value = float(value)
    if not math.isfinite(value):
        raise ValueError("输入必须是有限数")
    return value


def fade(t, mode="quintic"):
    if mode == "linear":
        return t
    if mode == "cubic":
        return t * t * (3 - 2 * t)
    if mode == "quintic":
        return t ** 3 * (t * (6 * t - 15) + 10)
    raise ValueError("未知插值函数")


def sample(u, v, corners, mode="quintic", gradients=False, amplitude=1):
    u, v, amplitude = map(finite, (u, v, amplitude))
    if not (0 <= u <= 1 and 0 <= v <= 1):
        raise ValueError("u,v须在[0,1]；调用方先求格子和小数偏移")
    if not isinstance(corners, (list, tuple)) or len(corners) != 4:
        raise ValueError("角点按00,10,01,11顺序给四个")
    fu, fv = fade(u, mode), fade(v, mode)
    terms = []
    for index, (i, j) in enumerate(((0, 0), (1, 0), (0, 1), (1, 1))):
        weight = (fu if i else 1-fu) * (fv if j else 1-fv)
        if gradients:
            g = corners[index]
            if not isinstance(g, (list, tuple)) or len(g) != 2:
                raise ValueError("每个梯度须为二维数组")
            gx, gz = map(finite, g)
            contribution = gx * (u-i) + gz * (v-j)
        else:
            contribution = finite(corners[index])
        terms.append({"corner": [i, j], "weight": weight,
                      "local_value": contribution,
                      "weighted_contribution": contribution * weight})
    result = amplitude * math.fsum(t["weighted_contribution"] for t in terms)
    if not math.isfinite(result):
        raise ValueError("输出超出浮点范围")
    return {"value": result, "weight_sum": math.fsum(t["weight"] for t in terms),
            "corner_order": ["00", "10", "01", "11"], "terms": terms,
            "coordinates": "单位晶格；实际格长另行缩放", "fade": mode,
            "minecraft_runtime_tested": False}


def scaled_product(*values):
    """先合并二进制指数，避免可表示乘积的中间溢出/下溢。"""
    mantissa, exponent = 1.0, 0
    for value in values:
        if value == 0:
            return 0.0
        part, power = math.frexp(value)
        mantissa *= part
        exponent += power
    return math.ldexp(mantissa, exponent)


def square(r, baseline):
    r, a = finite(r), finite(baseline)
    if a <= 0:
        raise ValueError("基线须为正")
    # 等价于2a²(1-a/hypot(a,r))，避免1减去近1的数。
    h = math.hypot(a, r)
    ratio = a/h
    projected = r*ratio if abs(r) <= a else a*(r/h)
    value = scaled_product(2/(1+ratio), projected, projected)
    if not math.isfinite(value):
        raise ValueError("输出超出浮点范围")
    return value


def product(x, z, a):
    x,z,a = map(finite,(x,z,a))
    if a <= 0:
        raise ValueError("基线须为正")
    # 对平方差有理化，避免积接近0时相减丢光有效数字。
    if x == 0 or z == 0:
        return 0.0
    scale = max(a,abs(x),abs(z))
    xn,zn,an = x/scale,z/scale,a/scale
    if x == -z:
        # 差为零时直接处理，避免极端尺度使an下溢后h1归零。
        h2 = math.hypot(an,xn,zn)
        ratio = an/h2
        return -scaled_product(a,a,(xn/h2)**2+(zn/h2)**2,1/(1+ratio))
    h1,h2 = math.hypot(an,xn+zn),math.hypot(an,xn,zn)
    return scaled_product(a,a,a,xn/h1,zn/h2,1/scale,1/(h1/2+h2/2))


def self_test():
    assertions = 0
    rng = random.Random(20261125)
    for mode in ("linear", "cubic", "quintic"):
        assert fade(0, mode) == 0 and fade(1, mode) == 1
        assertions += 2
        for _ in range(250):
            u, v = rng.random(), rng.random()
            assert math.isclose(sample(u, v, [7]*4, mode)["value"], 7, abs_tol=1e-12)
            # 四角均为同一线性面时，linear精确恢复a+b*u+c*v。
            b, c = rng.uniform(-3, 3), rng.uniform(-3, 3)
            assert math.isclose(sample(u, v, [2,2+b,2+c,2+b+c], "linear")["value"],
                                2+b*u+c*v, abs_tol=1e-12)
            # 两相邻格共享边上的标量值/梯度必须复用同一对数据。
            left = [rng.random() for _ in range(4)]
            right = [left[1], rng.random(), left[3], rng.random()]
            assert math.isclose(sample(1,v,left,mode)["value"],sample(0,v,right,mode)["value"],abs_tol=1e-12)
            grads = [[rng.uniform(-1,1),rng.uniform(-1,1)] for _ in range(4)]
            adj = [grads[1], [1,0], grads[3], [0,1]]
            assert math.isclose(sample(1,v,grads,mode,True)["value"],sample(0,v,adj,mode,True)["value"],abs_tol=1e-12)
            assertions += 4
    for corner, (u,v) in enumerate(((0,0),(1,0),(0,1),(1,1))):
        assert sample(u,v,[3,5,7,11])["value"] == [3,5,7,11][corner]
        assert sample(u,v,[[1,0]]*4,gradients=True)["value"] == 0
        assertions += 2
    for _ in range(250):
        x,z = rng.uniform(-4,4), rng.uniform(-4,4)
        for r in (x,z,math.hypot(x,z)):
            assert 0 <= square(r,256) <= r*r+1e-12
            assert abs(square(r,4096)-r*r) <= abs(square(r,256)-r*r)+1e-12
            assert square(-r,256) == square(r,256)
            assertions += 3
        assert abs(product(x,z,4096)-x*z) <= abs(product(x,z,256)-x*z)+1e-10
        assertions += 1
    return {"passed": True, "assertions": assertions,
            "scope": "规范化插值、共享边、端点、小角平方与乘法数学；不验证游戏运行",
            "minecraft_runtime_tested": False}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("self-test", help="执行确定性不变量测试")
    for name in ("value", "gradient"):
        q = sub.add_parser(name, help="四角值噪声或梯度噪声")
        q.add_argument("--uv", nargs=2, type=float, required=True)
        q.add_argument("--corners", required=True, help="JSON，顺序00,10,01,11")
        q.add_argument("--fade", choices=("linear","cubic","quintic"),default="quintic")
        q.add_argument("--amplitude", type=float, default=1)
    q = sub.add_parser("arithmetic", help="小角平方差误差，不是整条源码模拟")
    q.add_argument("--x", type=float, required=True)
    q.add_argument("--z", type=float, default=0)
    q.add_argument("--baseline", type=float, required=True)
    args = p.parse_args()
    try:
        if args.command == "self-test":
            result = self_test()
        elif args.command in ("value", "gradient"):
            result = sample(*args.uv, json.loads(args.corners), args.fade,
                            args.command == "gradient", args.amplitude)
        else:
            x,z,a = map(finite,(args.x,args.z,args.baseline))
            s = square(x,a)
            prod = product(x,z,a)
            result = {"square_approx": s, "square_ideal": x*x,
                      "square_error": s-x*x, "product_approx": prod,
                      "product_ideal": x*z, "product_error": prod-x*z,
                      "minecraft_runtime_tested": False}
        print(json.dumps({"ok":True,"command":args.command,**result},ensure_ascii=False,indent=2,allow_nan=False))
    except (ValueError, OverflowError, TypeError) as exc:
        print(json.dumps({"ok":False,"error":str(exc)},ensure_ascii=False),file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout,"reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    raise SystemExit(main())
