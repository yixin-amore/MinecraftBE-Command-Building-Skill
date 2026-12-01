# 建筑模式 Playbook

完整取自 `466467d` 的建筑能力（建筑文档、组件、类型学、编译链和示例）。建筑任务先读本文；常规命令/技术工程仍按 `SKILL.md`。

## 0.0.1 建筑任务入口（与命令系统并列）

先判断任务：

| 任务 | 默认栈 | 产物 |
|---|---|---|
| 静态建筑 / 内饰 / 地形 / 地标 | **ArchSpec / ArchBuilder** | brief + spec + front/top/iso + `.bdx` / `.mcstructure` / `.schematic` + report |
| 大体积投放 | 体素 / BDX / `fill` 批（按使用方导入规范拆分） | fill 清单 + 文件回读点 |
| 可复用模块 | schematic / AuroraBuild | `.schematic` + 放置坐标 |
| 动态机关 / 门 / 演出 / HUD | 命令栈（0.0） | `spec.json` + `cbc.py` + `.mcworld` / BDX |
| 交互建筑的“动”部分 | 建筑栈做体量，命令栈只做触发 | 两者分开交付 |

**禁止**：

- 用 `setblock` / `fill` 命令链手工设计/逐块搭静态建筑（`fill` 仅可用于已生成体素的投放）；
- 用命令方块、FMBE、`playanimation` 当建筑主结构；
- 用 `cbc.py` 排建筑体量。

**建筑 6 问**：场地 / 风格 / 尺度 / 功能 / 主焦点 / 硬约束（版本·性能·高度·投放方式）。

**最小交付**：

```text
brief（场地/体量/焦点/材质）
→ spec（ArchSpec 或 builder 参数）
→ front/top/iso 三视图
→ report（bounds/blocks/issues=0）
→ 文件清单（BDX / mcstructure / schematic / fill 批 + 回读点）
```

如果用户明确要求“用命令方块建静态建筑”，先说明代价（链数、tickingarea、64×64×100、每 tick 预算），再建议建筑栈；只有小体量互动装饰才允许命令方块。

**提示模板**：

```text
用建筑栈做：<类型>，场地 <W×D>，风格 <...>，功能 <...>，
主焦点 <...>，硬约束 <高度/材质/性能/版本>，
输出 brief + spec + front/top/iso + report + 可导入文件清单。
不要用命令方块逐块搭静态体量。
```

### 4.9 生成 BDX（命令 + 建筑）

**BDX 零偏移硬规则**：输出 BDX 的方块局部坐标最小值必须是 `(0,0,0)`。生成器会拒绝 `minPos != (0,0,0)` 的输入；先把所有方块平移到局部原点，命令内容使用相对坐标（`~`/`^`），不要用带世界偏移的方块坐标配绝对命令。

- **BDX** = `BD@` + brotli(`BDX` + `0x00` + `0x00` + command-stream + `ID 88`)；author 保持空；不是 NBT，也不是 zip。
- 命令方块用 `PlaceBlockWithCommandBlockData`（ID 27）；普通方块用 `PlaceBlock` / `PlaceBlockWithBlockStates`。
- `scripts/bdxgen.py`：命令方块，或 `BuildBlock` 普通方块 + 命令方块混排。
- `scripts/buildgen.py`：建筑 plan 的 `fills`/`blocks`/`commands` → 完整 BDX。
- 生成后回读：`mcbeextract` / `BDX.FromFile`，核对方块数、坐标、mode、命令。
- **不生成 MCWorld，不做行为包**；需要世界时由用户用 BDX 导入器导入现有世界。

### 4.12 建筑/语料学习

用户给大量建筑/指令文件时，先建索引，不要逐文件读：

- **资产分四类**：schematic/schem、BDX、参考图、目录分类。
- **索引**：`scripts/sunrain_index.py` 输出 index.jsonl / stats / catalog / contact sheet；查询用 `scripts/corpus_query.py`。
- **归类三层**：功能（主城/Lobby/空岛/起床/玩法）、风格（中式/日式/中世纪/现代/幻想）、元素（塔/桥/树/内饰/灯光）。
- **风格卡**：尺寸、轮廓、Palette Top、层高、细节密度、动线、可借鉴/不照搬。
- **模仿**：至少改 3 个约束（场地/功能/尺度/母题/材质），保留结构逻辑，不复制坐标。
- **建造顺序**：场地→体块→屋顶→立面→材质→内部→内饰/灯光→环境→截图→导出。
- **构图三把尺**：631（60/30/10 主次）、黄金比例（0.382/0.618 停顿点）、视觉重量（实体/深色/粗线更重；远处小重量有杠杆）。焦点 10% 区域放 50% 细节。
- **立面进深**：至少四层（背墙→凹进→前凸→剪影）；不要一堵白墙贴玻璃。
- **石族/虚空间**：3–5 族石料混色，下重上轻；长翼挖内院/回廊，别做实心盒子。
- 完整方法见 `references/building-corpus-learning.md` 和 `references/building-design.md`；模板 `assets/building-brief.template.md`。

### 4.12.1 建筑编译器

```bash
python3 scripts/arch_pipeline.py --builder examples/arch-chapel/build_chapel.py --outdir examples/arch-chapel/out --start 900,0,900
```

```text
ArchBuilder → arch_compile → .bdx
  → arch_preview（front/top/iso）
  → arch_readback（count/bounds）
  → report.json
```

- `references/28-arch-compiler.md`
- `references/35-architecture-components.md`（8 个组件：幕墙/门楼/主堡/回廊/开间/门廊/飞扶壁/老虎窗）

### 4.13 内饰设计

室内不是“把家具摆满”，先定功能/动线/焦点/层高：

- **1/3/5 法则**：1 个主焦点、3 个层次（地面/家具/顶部）、每 5~8 格一个变化。
- **先空壳后家具**：先做墙/柱/屋顶/地面，再放座椅/柜台/祭坛；主通道 ≥2 格。
- **光**：暖色吊灯/壁灯 + 冷色彩窗；要有明暗，不要全屋插火把。
- **材质**：地面/墙面/顶部/强调四层；≤5 家族，强调 ≤10%。
- **教堂**：narthex→nave→aisles（侧祭坛/忏悔室）→transept→choir→apse；肋拱+吊灯+彩窗。
- **高级 pass**：切深窗洞、slab 肋拱、rood screen、pulpit、altar rail、mural、censer、地面金带；block states 先实测。
- **检查**：入口识别、主路径不堵、焦点层次、家具尺度、多人碰撞、性能。
- 完整清单、模板、反模式见 `references/interior-design.md`；模板 `assets/interior-brief.template.md`。

### 4.14 亮眼/奇观设计

用户说“不够亮眼”时，不要只加方块：

- 先给 3 个方向（稳健/联动/大胆），选一个**主焦点**。
- 6 个杠杆：剪影、尺度对比、色彩对撞、发光体、运动/声音、叙事焦点。
- 夜景：檐口/扶壁/塔尖 lantern/sea_lantern；内部吊灯/浮空烛/祭坛发光十字；主焦点亮 2~3 档。
- 避免土味：颜色 ≤5 家族；粒子/钟声只放 2~3 个点，节流。
- 工程：fill + 隐藏命令方块；先离线渲染，再服务器回读。
- 详见 `references/spectacle-design.md`；教堂案例见 `references/gothic-cathedral-case.md`。

## 建筑组件库

`scripts/arch_compile.py` 支持 8 个语义组件：

```text
curtain_wall / gatehouse / keep / cloister
bay / portal / flying_buttress / dormer
```

## 建筑类型学

- `references/33-architecture-typology.md`：日式/韩式/中式/古典/哥特/中世纪/庄园的类型卡 + 7 类山水园林
- `scripts/arch_style.py`：`ARCHETYPES` + `find_typology()`

## 5. 建筑：plan → BDX

一份 `plan.json` 生成完整方块 BDX：

```json
{
  "name": "My Build",
  "fills": [
    {"from": [0, 64, 0], "to": [8, 64, 8], "block": "stone_bricks"}
  ],
  "blocks": [
    {"pos": [4, 65, 4], "block": "sea_lantern"}
  ],
  "commands": [
    {"pos": [0, 65, 0], "type": "chain", "command": "say build ready"}
  ]
}
```

```bash
python3 scripts/buildgen.py plan.json out.bdx
```

| 字段 | 说明 |
|---|---|
| `fills` | `from` / `to` / `block`，可加 `data` / `states` |
| `blocks` | 单方块 `pos` / `block` |
| `commands` | 命令方块 `pos` / `type` / `command` |

- `buildgen.py` 把 plan 展开成普通方块 + 命令方块 BDX。
- `bdxgen.py` 也可直接写 `BuildBlock` / `Block`。
- 大建筑会展开成很多方块；脚本有 2,000,000 块上限，超了拆 plan。
