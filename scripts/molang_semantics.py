"""Derived source annotations; no workbook repair or Molang execution.

Only the standard library is required. Variable roles are inferred from names,
not verified upstream assignments, types, ranges, units, or game behavior.
"""
from __future__ import annotations
import ast
import re

QUERY_LABELS = dict(line.split('|', 1) for line in '''anim_time|当前动画经过的时间，可推进动画相位，不等于实体年龄
life_time|实体生命周期时间，可乘角速度推进连续摆动或环绕相位
time_stamp|时间戳输入，可推进连续相位；起点、单位及跨重载连续性需核对
frame_alpha|游戏刻之间的渲染插值比例，不是帧率
key_frame_lerp_time|当前关键帧区间的插值进度
body_x_rotation|躯干 X 旋转，可驱动身体俯仰相关姿态
body_y_rotation|躯干 Y 旋转，可驱动身体偏航或头身相对朝向
camera_rotation|按实参轴索引读取摄像机旋转；(0)/(1) 必须分别保留，不能变成无参查询
eye_target_x_rotation|眼睛看向目标的 X 旋转分量，可驱动眼部俯仰跟随
eye_target_y_rotation|眼睛看向目标的 Y 旋转分量，可驱动眼部左右跟随
head_x_rotation|头部 X 旋转输入，调用参数须保留
head_y_rotation|头部 Y 旋转输入，不自动等于服务器实体 yaw
head_roll_angle|头部侧倾角输入，具体轴和混合层需查动画
target_x_rotation|目标朝向 X 旋转，可驱动瞄准俯仰
target_y_rotation|目标朝向 Y 旋转，可驱动瞄准偏航
sleep_rotation|睡眠朝向，可驱动睡姿方向，不证明世界位置变化
hurt_direction|受伤方向，可选择受击姿态方向，不是伤害数值
movement_direction|运动方向分量输入，实参及归一化规则须核对
position_delta|位置变化分量，可使姿态随移动变化；采样周期须核对
modified_distance_moved|修正后的累计移动距离，可按行进距离推进步态，不是时间
modified_move_speed|修正后的移动速度量，可驱动步态幅值；修正算法未在表内提供
vertical_speed|竖直运动速度，可驱动升降或下落姿态
walk_distance|步行距离输入，可推进步行相位，不保证等同物理位移
swim_amount|游泳姿态混合量，用于陆地/游泳过渡，不是游泳速度
cape_flap_amount|披风掀动量，可驱动披风姿态，不是通用风场
model_scale|模型显示缩放，不证明服务器碰撞箱同步变化
standing_scale|站立姿态缩放量，实体适用性和范围需核对
lie_amount|躺下姿态混合量，可驱动躺卧过渡
sit_amount|坐姿混合量，可驱动站姿/坐姿过渡
roll_counter|翻滚过程的计数或阶段，不能假定已经归一化
sneeze_counter|喷嚏过程的计数或阶段，可用于动作时间分段
tail_angle|尾部角度输入，生成方式需查对应实体控制器
structural_integrity|结构完整度相关输入，可驱动损坏显示，不是通用生命值接口
get_equipped_item_name|读取指定装备位置的物品名称，可作字符串判断，须保留槽位实参
get_root_locator_offset|读取模型根定位点偏移分量，不能直接替代实体世界坐标
item_remaining_use_duration|物品剩余使用时长，可驱动使用/蓄力进度，单位及槽位参数须核对
is_angry|愤怒状态真假输入，可切换敌对姿态
is_baby|幼年状态真假输入，可选择幼体姿态；随包模拟器没有实现真实幼年状态
is_eating|进食状态真假输入，不代表一次进食事件
is_interested|感兴趣状态真假输入，可驱动注意/歪头姿态，具体条件依实体
is_item_equipped|指定装备位置是否有物品；须保留槽位实参，不能自动识别任意自定义物品
is_laying_egg|产卵状态真假输入，不是可靠服务器产卵事件回调
is_pregnant|怀孕/待产状态真假输入，含义依实体类型
is_riding|乘骑状态真假输入，不自动提供坐骑身份
is_scared|受惊状态真假输入，可驱动躲避或收缩姿态
is_shaking_wetness|甩水动作状态真假输入，不是简单的是否湿润
is_sneaking|潜行状态真假输入，不是一次潜行按键事件
is_swimming|游泳状态真假输入，与连续 swim_amount 混合量分开
item_is_charged|物品是否已蓄力，可驱动蓄力完成姿态，物品/槽位支持须核对
position|按索引读取实体位置分量，随包实现把索引截断并限制为 0..2
is_alive|存活状态真假输入；随包实现恒为 1，未模拟真实死亡'''.splitlines())

VARIABLE_LABELS = dict(line.split('|', 1) for line in '''animation_speed|动画推进速度系数
animationamountblend|动画幅值混合权重
armor_stand.hurt_time|盔甲架受伤动作时间/阶段
attack|攻击动作状态/幅值
attack2|第二路攻击状态/幅值
attack_animation_tick|攻击动画刻/阶段计数
attack_body_rot_y|攻击时躯干 Y 旋转
attack_head_rot|攻击时头部旋转
attack_time|攻击动作时间/进度
backlegmultiplier|后腿动作倍率
bite_amount|咬合动作幅值/混合量
bite_anim_duration|咬合动画持续时长
bite_neck_length|咬合时颈部长度
bob_animation|起伏动画相位/幅值
body_base_rotation|身体基础旋转
body_rot_z|身体 Z 旋转
body_x_rot|身体 X 旋转
body_z_rot|身体 Z 旋转的另一中间值
bristle_flow|鬃毛/刚毛流动参数
bristle_range_mod|鬃毛动作范围修正倍率
bristle_speed_mod|鬃毛动作速度修正倍率
charge_amount|蓄力动作幅值/混合量
clamped_pitch|受限俯仰参数
clamped_roll|受限侧倾参数
crossbow_charge|弩蓄力参数
dance.x|舞蹈动作 X 分量
dance.y|舞蹈动作 Y 分量
eat_anim|进食动画进度/幅值
empty_handed|空手姿态条件
first_person_rotation_factor|第一人称旋转权重
flap_time|拍动时间/相位
frontlegmultiplier|前腿动作倍率
hand_bob|手部起伏参数
head_rot_z|头部 Z 旋转
head_x_rot|头部 X 旋转
head_z_rot|头部 Z 旋转的另一中间值
holding_trident|手持三叉戟姿态条件
hurt|受伤姿态幅值/状态
inverse_max_stand_eat|站立/进食相关最大值倒数系数，完整计算未提供
is_brandishing_spear|挥舞长矛姿态条件
is_holding_left|左侧持物姿态条件
is_holding_right|右侧持物姿态条件
is_holding_spyglass|手持望远镜姿态条件
is_horizontal_splitscreen|水平分屏显示条件
is_sneaking|动画变量中的潜行状态
is_using_bow|使用弓姿态条件，名称中 sin 字母不是正弦调用
is_using_vr|VR 显示/交互模式条件
is_vertical_splitscreen|垂直分屏显示条件
isholdingitem|持物姿态条件
item_use_normalized|归一化物品使用进度，范围仍需核验
jump_rotation|跳跃动作旋转
left_arm_swim_amount|左臂游泳混合量
leftarmswim_amount|左臂游泳混合量的另一命名
right_arm_swim_amount|右臂游泳混合量
rightarmswim_amount|右臂游泳混合量的另一命名
leg_rot|腿部旋转
leg_stand_factor|腿部站姿权重
leg_x_rot_anim|腿部动画 X 旋转
legspeedmultiplier|腿部步态速度倍率
liedownamount|躺卧姿态混合量
liedownamounttail|尾部躺卧姿态混合量
lieonplayer|躺在玩家身上的姿态条件/权重
map_angle|持地图姿态角度
modified_bob_cos|修正后的余弦型起伏输入，读取变量不等于本式调用 cos
modified_bob_sin|修正后的正弦型起伏输入，读取变量不等于本式调用 sin
modified_tcos0|修正后的 tcos0 中间输入，生成公式未提供
offer_flower_tick|递花动作刻/阶段计数
pitch|俯仰姿态参数
player_arm_height|玩家手臂高度
raise_arms|抬臂状态/幅值
ratio|动画局部比例，分子、分母和范围未提供
roar_length|吼叫动作长度/持续时长
rotation_factor_translate|旋转映射到位移的系数，具体映射未提供
shake_power|抖动强度
short_arm_offset_left|左侧短臂模型偏移
short_arm_offset_right|右侧短臂模型偏移
slime_squish_factor|史莱姆挤压/伸缩系数
speed|动画局部速度
spike_extension|尖刺伸出量
spike_shake|尖刺抖动量
squid.swim_rotation|鱿鱼游泳旋转
squid.tentacle_angle|鱿鱼触手角度
stand_anim|站立动作进度/幅值
swim_amount|动画变量中的游泳混合量
tail_base_angle|尾部基础角度
tail_rot_z|尾部 Z 旋转
tcos0|余弦型中间输入 tcos0，生成公式未提供
tcos_left_side|左侧余弦型步态/摆动中间输入
tcos_right_side|右侧余弦型步态/摆动中间输入
time_offset|动画相位时间偏移
timemultiplier|动画时间推进倍率
upper_body_rot_z|上半身 Z 旋转
upper_body_rotation|上半身旋转
use_item_interval_progress|物品使用间隔阶段进度
use_item_startup_progress|物品使用起始阶段进度
wing_flap|翅膀拍动参数
x_bob|X 方向起伏/摆动
x_head_rotation|头部 X 旋转中间值
xheadrot|头部 X 旋转的另一命名
y_head_rotation|头部 Y 旋转中间值
yheadrot|头部 Y 旋转的另一命名
y_offset|Y 位移偏置
z_bob|Z 方向起伏/摆动
zrot|Z 旋转参数
agent.armxrotationfactor|Agent 手臂 X 旋转系数
agent.armzrotation|Agent 手臂 Z 旋转
agent.easein|Agent 动作渐入权重
agent.ishovering|Agent 悬浮姿态条件
agent.legxrotationfactor|Agent 腿部 X 旋转系数
agent.movespeedscalar|Agent 移动速度倍率
agent.swinganimationduration|Agent 挥动持续时长
agent.swinganimationtick|Agent 挥动刻/阶段计数
shulker.eastfacing|潜影贝朝东姿态条件
shulker.facingdirection|潜影贝附着朝向编码
shulker.lidpositionfactor|潜影贝壳盖位移系数
shulker.lidrotationfactor|潜影贝壳盖旋转系数
shulker.northfacing|潜影贝朝北姿态条件
shulker.peekamount|潜影贝探出/开盖混合量
shulker.southfacing|潜影贝朝南姿态条件
shulker.upfacing|潜影贝朝上姿态条件
shulker.westfacing|潜影贝朝西姿态条件
shulker.xoffset|潜影贝 X 位移偏置
shulker.xprerotation|潜影贝 X 预旋转
shulker.yoffset|潜影贝 Y 位移偏置
shulker.zoffset|潜影贝 Z 位移偏置
shulker.zprerotation|潜影贝 Z 预旋转'''.splitlines())

RUNTIME_QUERIES = {
    'life_time': 'playanimation 实体上下文为 (tick-born)/20；独立 mctool 为 tick/20，后者没有实体出生刻。',
    'anim_time': '(tick-animation_since)/20；动画启动时 since=tick，独立工具由调用方传入 since。',
    'position': '读取实体/调用方位置数组；索引截断并限制在 0..2。',
    'is_alive': '恒返回 1；没有模拟实体死亡。',
    'is_baby': '语法接受但没有实体幼年实现；落入查询默认分支返回 0。',
}


def _variable_role(base):
    if base in VARIABLE_LABELS:
        return 'animation/parameter', VARIABLE_LABELS[base]
    m = re.fullmatch(r'(neck|tail)_(\d+)_(position|rotation)_([xyz])', base)
    if m:
        part, number, transform, axis = m.groups()
        return 'animation/segmented-body', f"{'颈部' if part == 'neck' else '尾部'}第 {number} 节 {axis.upper()} {'位移' if transform == 'position' else '旋转'}分量"
    m = re.fullmatch(r'(main|off)_hand_first_person_(pos|rot)_([xyz])', base)
    if m:
        hand, transform, axis = m.groups()
        return 'animation/first-person', f"{'主手' if hand == 'main' else '副手'}第一人称模型 {axis.upper()} {'位移' if transform == 'pos' else '旋转'}分量"
    if base == 'off_hand_first_person_with_bow_pos_z':
        return 'animation/first-person', '使用弓时副手第一人称模型 Z 位移分量'
    m = re.fullmatch(r'head_(position|rotation)_([xyz])', base)
    if m:
        return 'animation/head', f"头部 {m[2].upper()} {'位移' if m[1] == 'position' else '旋转'}分量"
    m = re.fullmatch(r'(left|right)_(arm|leg|tendril)_x_rot', base)
    if m:
        part = {'arm': '手臂', 'leg': '腿部', 'tendril': '触须'}[m[2]]
        return 'animation/limb', f"{'左' if m[1] == 'left' else '右'}{part} X 旋转分量"
    m = re.fullmatch(r'rail_(offset|rotation)\.([xyz])', base)
    if m:
        return 'animation/rail', f"轨道相关模型 {m[2].upper()} {'偏移' if m[1] == 'offset' else '旋转'}分量"
    return 'animation/unknown', f'名为 {base} 的局部动画输入，名称不足以确定用途'


def describe_symbol(name, kind):
    low = name.strip().lower()
    base = re.sub(r'^(?:query|q|variable|v)\.', '', low).split('(', 1)[0]
    if kind == 'query' or low.startswith(('query.', 'q.')):
        semantic = QUERY_LABELS.get(base, f'查询 {base} 的角色尚未核对；保留原始实参，不推断类型/范围')
        if base.endswith('rotation') or 'angle' in base or 'direction' in base:
            group = 'query/direction'
        elif 'time' in base or 'frame' in base:
            group = 'query/time'
        elif base.startswith('is_') or 'item' in base:
            group = 'query/state'
        else:
            group = 'query/movement-or-appearance'
        return {'semantic': semantic + '。', 'semantic_group': group,
                'certainty': 'QUERY_ROLE_NOT_TARGET_VERSION_VERIFICATION',
                'basis': '查询名称及表内用途的保守释义；模拟器状态另依据随包固定源码。',
                'parser_accepts': base in RUNTIME_QUERIES,
                'parser_condition': '仍须满足固定解析器实参数量；此字段不验证整条公式。',
                'runtime_behavior': RUNTIME_QUERIES.get(base, '固定 MCSim 解析器没有此查询，不能直接执行该查询。'),
                'upstream_assignment_known': None}
    group, role = _variable_role(base)
    return {'semantic': role + '。按名称和表内上下文推导；上游赋值、范围及单位未在工作簿中证明。',
            'semantic_group': group, 'certainty': 'DERIVED_NAME_ROLE_UPSTREAM_UNKNOWN',
            'basis': '变量名用于定位角色；variable.* 不是名称固定含义的官方查询。',
            'parser_accepts': bool(re.fullmatch(r'(?:variable|v)\.[a-z_][a-z0-9_.]*', low)),
            'parser_condition': '仅说明变量槽形式可接受，不表示原版控制器自动提供该变量。',
            'runtime_behavior': 'MCSim 读取调用方显式赋值的变量槽；缺值为 null，不注入原版同名参数。',
            'upstream_assignment_known': False}


CALL_RE = re.compile(r'\b([A-Za-z_][A-Za-z0-9_.]*)\s*\(')
REF_RE = re.compile(r'\b(?:query|variable|q|v|temp|t)\.[A-Za-z_][A-Za-z0-9_.]*(?:\([^()\n]*\))?')
ALIAS_RE = re.compile(r'(?<![\w.])([qv]\d*)\s*=\s*((?:query|variable|q|v)\.[A-Za-z_][\w.]*(?:\([^()\n]*\))?)')
OPERATION_ROLES = {
    'sin': '角度相位的正弦变化；周期单位跟随相位输入，不必是秒',
    'cos': '角度相位的余弦变化；同频 sin/cos 可形成正交分量',
    'lerp': '两端值按权重线性插值；权重不自动限制在 0..1',
    'lerprotate': '角度旋转插值，不自动以普通 lerp 替代',
    'clamp': '把输入限制在指定上下界', 'min': '选择较小值形成上界或组合限制',
    'max': '选择较大值形成下界或组合限制', 'abs': '绝对值去除符号，可能折叠周期波形',
    'mod': '余数/取模，用于折返周期或阶段；负数规则需核对',
    'pow': '幂函数改变响应曲线，需检查底数/指数有效域', 'sqrt': '平方根形成非线性幅值，需检查负输入',
    'floor': '向下取整形成离散阶段', 'ceil': '向上取整形成离散阶段',
    'round': '舍入形成离散值，半值规则依实现', 'atan2': '由两个分量求角度，须保留实参顺序',
    'atan': '反正切求角度', 'asin': '反正弦求角度，需检查有效域', 'acos': '反余弦求角度，需检查有效域',
}


def _mask_strings(text):
    """Keep character positions while excluding quoted data from token scans."""
    chars, quote, escaped = list(text), None, False
    for index, char in enumerate(text):
        if quote:
            chars[index] = ' '
            if escaped:
                escaped = False
            elif char == '\\':
                escaped = True
            elif char == quote:
                quote = None
        elif char in "\"'":
            quote = char
            chars[index] = ' '
    return ''.join(chars)


def _split_vector(text):
    text = text.lstrip()
    if not text.startswith('['):
        return None
    parts, start, stack, quote, escaped = [], 1, ['['], None, False
    for i, c in enumerate(text[1:], 1):
        if quote:
            if escaped:
                escaped = False
            elif c == '\\':
                escaped = True
            elif c == quote:
                quote = None
            continue
        if c in "\"'":
            quote = c
        elif c in '([{':
            stack.append(c)
        elif c in ')]}':
            if not stack or stack[-1] != {')': '(', ']': '[', '}': '{'}[c]:
                return None
            stack.pop()
            if not stack:
                parts.append(text[start:i].strip())
                return parts if len(parts) == 3 else None
        elif c == ',' and len(stack) == 1:
            parts.append(text[start:i].strip())
            start = i + 1
    return None


def _constant(node):
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return float(node.value)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        n = _constant(node.operand)
        return None if n is None else n * (-1 if isinstance(node.op, ast.USub) else 1)
    if isinstance(node, ast.BinOp):
        a, b = _constant(node.left), _constant(node.right)
        if a is None or b is None:
            return None
        if isinstance(node.op, ast.Add): return a + b
        if isinstance(node.op, ast.Sub): return a - b
        if isinstance(node.op, ast.Mult): return a * b
        if isinstance(node.op, ast.Div) and b: return a / b
    return None


def _affine(node):
    """Recognize a*x+b with one simple local input; do not execute expressions."""
    n = _constant(node)
    if n is not None:
        return None, 0.0, n
    if isinstance(node, ast.Name):
        return node.id, 1.0, 0.0
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        a = _affine(node.operand)
        s = -1 if isinstance(node.op, ast.USub) else 1
        return (a[0], a[1]*s, a[2]*s) if a else None
    if isinstance(node, ast.BinOp):
        a, b = _affine(node.left), _affine(node.right)
        if a is None or b is None or (a[0] and b[0] and a[0] != b[0]):
            return None
        var = a[0] or b[0]
        if isinstance(node.op, ast.Add): return var, a[1]+b[1], a[2]+b[2]
        if isinstance(node.op, ast.Sub): return var, a[1]-b[1], a[2]-b[2]
        if isinstance(node.op, ast.Mult):
            if a[0] is None: return var, b[1]*a[2], b[2]*a[2]
            if b[0] is None: return var, a[1]*b[2], a[2]*b[2]
        if isinstance(node.op, ast.Div) and b[0] is None and b[2]:
            return var, a[1]/b[2], a[2]/b[2]
    return None


def _oscillation(expression):
    """Recognize bias+A*sin/cos(a*x+b), with numeric A,a,b,bias only."""
    try:
        tree = ast.parse(expression.strip(), mode='eval').body
    except (SyntaxError, ValueError, RecursionError):
        return None

    def extract(node):
        if isinstance(node, ast.Call) and len(node.args) == 1:
            fname = node.func.id if isinstance(node.func, ast.Name) else node.func.attr if isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name) and node.func.value.id == 'math' else ''
            if fname in ('sin', 'cos'):
                arg = _affine(node.args[0])
                return (fname, arg, 1.0, 0.0) if arg else None
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
            item = extract(node.operand)
            s = -1 if isinstance(node.op, ast.USub) else 1
            return (item[0], item[1], item[2]*s, item[3]*s) if item else None
        if isinstance(node, ast.BinOp):
            a, b = extract(node.left), extract(node.right)
            ac, bc = _constant(node.left), _constant(node.right)
            if isinstance(node.op, ast.Mult):
                if a and bc is not None: return a[0], a[1], a[2]*bc, a[3]*bc
                if b and ac is not None: return b[0], b[1], b[2]*ac, b[3]*ac
            if isinstance(node.op, ast.Div) and a and bc:
                return a[0], a[1], a[2]/bc, a[3]/bc
            if isinstance(node.op, ast.Add):
                if a and bc is not None: return a[0], a[1], a[2], a[3]+bc
                if b and ac is not None: return b[0], b[1], b[2], b[3]+ac
            if isinstance(node.op, ast.Sub):
                if a and bc is not None: return a[0], a[1], a[2], a[3]-bc
                if b and ac is not None: return b[0], b[1], -b[2], ac-b[3]
        return None

    result = extract(tree)
    if not result:
        return None
    function, (input_name, rate, phase), amplitude, bias = result
    # Constant-phase calls and an algebraically cancelled input are fixed
    # values, not a varying wave with a physically reachable amplitude range.
    if input_name is None or rate == 0:
        return None
    return {'function': function, 'input': input_name, 'signed_amplitude': amplitude,
            'amplitude': abs(amplitude), 'bias': bias, 'phase_degrees': phase,
            'phase_coefficient_degrees_per_input_unit': rate,
            'period_in_input_units': 360/abs(rate) if rate else None,
            'range_if_real_input': [bias-abs(amplitude), bias+abs(amplitude)]}


def analyze_formula(text, channel, context=None):
    context = context or {}
    scanned = _mask_strings(text)
    calls = [m.group(1) for m in CALL_RE.finditer(scanned)]
    direct_inputs = sorted(set(REF_RE.findall(scanned)))
    aliases = {m.group(1): m.group(2) for m in ALIAS_RE.finditer(scanned)}
    implicit = {}
    name = context.get('name') if isinstance(context, dict) else None
    if name:
        short = 'q' if str(name).startswith(('query.', 'q.')) else 'v'
        if re.search(rf'\b{short}\b(?!\.)', scanned) and short not in aliases:
            implicit[short] = str(name)
    operations = []
    for call in sorted(set(calls)):
        base = call.removeprefix('math.')
        if base in OPERATION_ROLES:
            operations.append({'name': call, 'role': OPERATION_ROLES[base]})
    if '?' in scanned:
        operations.append({'name': 'conditional', 'role': '按条件选择分支；状态来源和分支互斥性未由结构分析证明'})
    if re.search(r'\bthis\b', scanned):
        operations.append({'name': 'this', 'role': '读取当前骨骼通道上下文，不推断为服务器坐标或最终混合结果'})
    axes = []
    vector = _split_vector(text)
    transform = '旋转' if channel == 'rotation' else '位移'
    if vector:
        for axis, expression in zip('XYZ', vector):
            axis_scanned = _mask_strings(expression)
            local_aliases = sorted(key for key in {**aliases, **implicit} if re.search(rf'\b{re.escape(key)}\b(?!\.)', axis_scanned))
            item = {'axis': axis, 'expression': expression,
                    'inputs': sorted(set(REF_RE.findall(axis_scanned))),
                    'alias_inputs': {key: {**aliases, **implicit}[key] for key in local_aliases},
                    'role': f'计算模型局部 {axis} {transform}通道，世界轴和混合层须另核对'}
            try:
                n = _constant(ast.parse(expression, mode='eval').body)
            except (SyntaxError, ValueError, RecursionError):
                n = None
            if n is not None:
                item.update({'constant': n, 'role': f'固定 {axis} {transform}分量 {n:g}，不随该式输入改变'})
            else:
                try:
                    linear = _affine(ast.parse(expression, mode='eval').body)
                except (SyntaxError, ValueError, RecursionError):
                    linear = None
                if linear and linear[0] is not None:
                    item['linear'] = {'input': linear[0], 'scale': linear[1], 'bias': linear[2]}
                    item['role'] = f'{axis} {transform}为输入 {linear[0]} 乘 {linear[1]:g} 后加 {linear[2]:g}；输入定义由别名/控制器提供'
            wave = _oscillation(expression)
            if wave:
                item['oscillation'] = wave
                item['role'] = f"{axis} {transform}以 {wave['bias']:g} 为中心、振幅 {wave['amplitude']:g} 做 {wave['function']} 变化；相位每输入单位变化 {wave['phase_coefficient_degrees_per_input_unit']:g} 度"
            axes.append(item)
    uncertainties = ['这是源表结构与数学推导；控制器、骨骼框架、模型单位和目标版本实机效果未由本分析验证。']
    if implicit:
        uncertainties.append('未显式赋值的 q/v 按本源行符号推定为缩写；属于表格上下文解释，不是游戏语法转换。')
    if text.lstrip().startswith('{'):
        uncertainties.append('对象/时间键帧形式需按动画 JSON 解释，未当成单个可执行 Molang 表达式。')
    if 'returnlerp' in text:
        uncertainties.append('原文含 returnlerp 疑似拼接，未自动修正。')
    if re.search(r'=\s+=|!\s+=|<\s+=|>\s+=', text):
        uncertainties.append('原文运算符被空白分隔，未自动合并或证明目标解析器接受。')
    if any(len(re.findall(rf'(?<![\w.]){re.escape(key)}\s*=', scanned)) > 1 for key in aliases):
        uncertainties.append('别名存在重复赋值，当前索引不能替代完整执行顺序语义。')
    geometries = []
    if channel == 'position' and len(axes) == 3:
        x, z = axes[0].get('oscillation'), axes[2].get('oscillation')
        keys = ('input', 'signed_amplitude', 'phase_coefficient_degrees_per_input_unit', 'phase_degrees')
        if x and z and x['function'] == 'cos' and z['function'] == 'sin' and all(x[k] == z[k] for k in keys):
            geometries.append({'kind': 'horizontal-circle', 'radius_model_units': x['amplitude'], 'description': 'X/Z 为同相位等幅 cos/sin，形成模型局部水平圆；Y 可独立起伏。'})
    keyframes = []
    if not vector and text.lstrip().startswith('{'):
        time_label = None
        for match in re.finditer(r'(?P<key>pre|post|-?\d+(?:\.\d+)?)\s*:\s*(?P<opening>[\[{])', scanned):
            key = match.group('key')
            if key not in ('pre', 'post'):
                time_label = key
            if match.group('opening') == '[':
                components = _split_vector(text[match.end()-1:])
                if components:
                    alias_suffix = ''.join(f'\n{k} = {v}' for k, v in aliases.items())
                    child = analyze_formula('[' + ','.join(components) + ']' + alias_suffix, channel, context)
                    keyframes.append({'time_label': time_label, 'side': key if key in ('pre', 'post') else 'value',
                                      'axes': child['axes'], 'operations': child['operations']})
    return {'evidence': 'DERIVED', 'scope': 'source-structure-and-recognized-mathematics',
            'interpretation': f"{'三分量向量分别写入 XYZ' if vector else '按源顺序保留时间键帧/数据表达式'}{transform}通道；不替代控制器语义。",
            'inputs': sorted(set(direct_inputs) | set(implicit.values())),
            'direct_inputs': direct_inputs, 'inferred_inputs': sorted(set(implicit.values())),
            'explicit_aliases': aliases, 'context_aliases': implicit,
            'axes': axes, 'keyframes': keyframes, 'operations': operations, 'geometries': geometries, 'uncertainties': uncertainties}
