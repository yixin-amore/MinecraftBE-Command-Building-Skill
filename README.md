# MinecraftBE Commands & Building — AI Skill

## 结构

```text
SKILL.md                 入口、模式路由、硬规则
references/              核心工程 / 技术 / 建筑 / UI 交付，见 README
scripts/                 旧构建脚本 + MCT 工具入口，见 README
assets/                  证据、目录、模板、FMMBE/NXS 资产，见 README
examples/                完整示例，见 README
tools/                   MCT Node 工具
dependencies/            可选离线依赖
```

建筑任务先读：[references/building-playbook.md](references/building-playbook.md)  
详细索引：[references/README.md](references/README.md)

## 技术工程模式

本 skill 包含技术工程工具链：设计/生成 DSL、spec、命令链和命令方块布局，构建/回读 mcstructure/BDX/schematic，生成/校验 FMBE、NXS、Molang 与几何，并做解析、离线模拟、拓扑审计和整包自检。

```text
python scripts/mct.py list -q <主题>
python scripts/mct.py doctor
python scripts/mct.py run <工具ID> -- <参数>
```

技术工程模式按任务意图选择，不要求 `mct/` 前缀；`mct/`、`mct/pv` 只是可选快捷方式。`mct/pv` 表示用户已选择预览优先流程：先做网页/视觉交互预览，再实施命令与结构，不只是检查。普通命令、建筑和 UI 仍走原有流程。技术工具需要 Python 3.10+，部分模拟工具需要 Node.js 24+。

一个面向 AI 的 Minecraft 基岩版（Bedrock Edition）技能包：教模型写**基岩版命令**、设计**命令方块链**，并完成**建筑/内饰/奇观**的体素设计与导出。

目标环境：**网易我的世界 1.21.130（协议 898）**。

> 只针对 Bedrock。Java 版的 `data`、NBT、`execute store`、`team`、`bossbar`、`attribute`、`item`、`forceload` 在这里都不存在。
> 网易 1.21.130 的边界：`schedule`/`function` 可用；`camera`/`inputpermission`/`dialogue`/`loot`/`place`/`recipe`/`scriptevent`/`fog` 未验证/未实装。

> 交流群：2166056402

## Special Thanks

**侠名** — 语言优先 DSL / 命令编译器与链布局思路（mct-skill）。

## 范围

- **命令**：命令方块链、计分板状态机、FMBE 显示、菜单、技能、系统逻辑。
- **建筑**：场地、体量、轮廓、材质、立面、屋顶、内饰、灯光；静态建筑走 ArchSpec/ArchBuilder，**不用命令方块逐块搭建**。
- **输出**：默认 `.mcworld`；`.mcstructure` / schematic / fill 清单仅在用户明确要求时生成。`.bdx` 仅旧格式兼容项，不默认交付。
- **工作模式**：Python DSL → spec → cbc 链布局 → 结构文件；不再直接让 AI 写整段命令字符串。

## 先学模型，不是背例子

这个 Skill 不把“例子”当知识本身。每个任务先建立：

1. **计算模型**：状态机 / 数据流事务 / 队列 / 树 / 图 / 几何采样。
2. **内存布局**：计分板、tag、数组、队列、树索引。
3. **数学**：整数、取模、钳制、坐标、距离、概率、几何表。
4. **复杂度**：分支数、实体数、每 tick 命令数、最坏情况。
5. **不变量**：幂等、可重置、有界、可观测。

- [命令计算基础](references/command-foundations.md)
- [命令数学](references/command-mathematics.md)
- [N 叉树 / NX 树](references/nx-tree.md)
- [坐标运算四思想](references/coordinate-arithmetic.md)（二分/NX/递归/大数圆规 + 计分板全语法）
- [指令计算机：实体像素/栅格](references/command-computer.md)
- [19 个社区指令文件 → 系统框架](references/command-corpus-framework.md)
- [Java→Bedrock 方块名映射](references/block-map.md)
- [值噪声 / 精度哈希](references/value-noise.md)
- [完整值噪声地形机](references/value-noise-terrain-machine.md)
- [提问、期待效果与联想创新](references/intake-and-reasoning.md)

## 命令语法表

`references/command-syntax.json` 是纯事实表：命令名、合法参数格式、共享 token 词表、版本差异。  
查询：

```bash
python3 scripts/command_syntax.py execute --version netease-vanilla
```

## 坐标策略

默认使用相对坐标（`~` / `^`）；绝对坐标只用于 `ANCHOR`。

见 `references/38-relative-coordinates.md`。

## NXS Program

- `scripts/nxs_program.py`：Frame / Spiral / Radial / Path / Orbit / Array
- `references/37-nxs-program.md`
- `examples/nxs-program/`：螺旋楼梯、玫瑰窗棂、环绕激光

## NXS 编译器

- `scripts/nxs_ir.py`：Shape / CSG / NxsRaster / 自适应点阵
- `scripts/nxs_compile.py`：点阵 → 命令 → 预算
- `scripts/nxs_read.py`：JSON 回读
- `scripts/nxs_schedule.py`：每材料 1 函数 CB
- `scripts/nxs_template.py`：cell → execute 模板
- `scripts/nxs_import.py`：PNG/SVG → Shape
- `references/36-nxs-compiler.md`

## 建筑组件库

`scripts/arch_compile.py` 支持 8 个语义组件：

```text
curtain_wall / gatehouse / keep / cloister
bay / portal / flying_buttress / dormer
```


## FMBE 编译器

- `scripts/fmbe_ir.py`：FmbeModel / Animation / BoneGroup / 校验
- `scripts/fmbe_compile.py`：IR → pose/setup/frames → BDX
- `scripts/bdx_read.py`：BDX 命令方块回读
- `references/34-fmbe-compiler.md`

## 建筑类型学

- `references/33-architecture-typology.md`：日式/韩式/中式/古典/哥特/中世纪/庄园的类型卡 + 7 类山水园林
- `scripts/arch_style.py`：`ARCHETYPES` + `find_typology()`

## UI + 音效

- `references/30-command-ui-design.md`：24 种版式 / 配色 / 符号
- `references/31-command-ui-modern.md`：网易 1.21.130 新 execute 模板
- `references/32-ui-sound-design.md`：通道调度、标题顺序、音效分层、旋律目录

## 语言优先层（命令系统）

```text
corpus_search → dsl.py → spec.json → cbc.py → build_cbworld
```

- `scripts/dsl.py`：结构化选择器 / execute 上下文 / 动作
- `scripts/cbc.py`：三段式断链、条件块、链宽/链深
- `scripts/build_cbworld.py` / `mcworld_to_structure.py`：世界与结构文件
- `references/mct-playbook.md`：旧 MCT DSL/链布局/UI/调试全表；原始语料在本地 `references/legacy-corpus/`（不提交）

命令系统优先这条链；建筑、FMBE、真机回读是辅助层。BDX 仅为显式兼容项。

## 快速开始

```bash
# 1. 安装到用户级技能目录
git clone https://github.com/yixin-amore/MinecraftBE-Command-Building-Skill.git
mkdir -p "${DSH_PROFILE_DIR:-$HOME/.dsh/profiles/desktop}/skills"
cp -R MinecraftBE-Command-Building-Skill "${DSH_PROFILE_DIR:-$HOME/.dsh/profiles/desktop}/skills/mcbe-command-blocks"

# 2. 依赖（BDX 生成需要 brotli）
python3 -m pip install brotli

# 3. 验证
cd "${DSH_PROFILE_DIR:-$HOME/.dsh/profiles/desktop}/skills/mcbe-command-blocks"
python3 scripts/chain_lint.py examples/arena-countdown/spec.json
python3 scripts/bdxgen.py --spec examples/bdx-generator/demo.json /tmp/demo.bdx
python3 scripts/buildgen.py examples/build-pipeline/plan.json /tmp/build.bdx
```

## 目录

```text
mcbe-command-blocks/
├── SKILL.md
├── references/
│   ├── command-block-mechanics.md
│   ├── command-foundations.md       # 计算模型/内存/控制流/算法/复杂度
│   ├── command-mathematics.md       # 整数/定点/坐标/几何/概率
│   ├── nx-tree.md                   # N 叉树/NX：执行分叉/圆/射线/体积
│   ├── coordinate-arithmetic.md     # 二分/NX/递归/大数圆规 + 计分板语法
│   ├── command-computer.md         # 指令计算机：item 像素/栅格/噪声
│   ├── command-corpus-framework.md  # 19 个社区指令语料的归类/统计框架
│   ├── value-noise.md               # 值噪声/精度哈希/四角锚点
│   ├── value-noise-7cmd.md          # 7 命令值噪声核拆解
│   ├── gaussian-filter.md           # 高斯滤波/NX 地形平滑
│   ├── value-noise-terrain-machine.md # 完整值噪声地形机（32×32/429 方块）
│   ├── block-map.md                 # Java→Bedrock 方块名映射（snow/snow_layer）
│   ├── chain-patterns.md
│   ├── bedrock-command-reference.md
│   ├── execute-and-selectors.md
│   ├── scoreboard-memory.md
│   ├── text-ui-and-effects.md
│   ├── fmbe-mbe.md
│   ├── render-controller-vars.md     # playanimation 改 render controller 变量
│   ├── dataization-rpg.md
│   ├── misc-map-systems.md
│   ├── one-pass-delivery.md
│   ├── bdx-chain-packaging.md
│   ├── building-design.md
│   ├── building-corpus-learning.md
│   ├── gothic-cathedral-case.md
│   ├── interior-design.md
│   ├── spectacle-design.md
│   ├── creative-thinking.md
│   ├── intake-and-reasoning.md      # 提问/期待效果/联想/创新协议
│   ├── debugging.md
│   ├── bedrock-vs-java.md
│   └── netease-1.21.130.md
├── assets/
│   ├── chain-spec.schema.json
│   ├── design-brief.template.md
│   ├── building-brief.template.md
│   └── interior-brief.template.md
├── scripts/
│   ├── chain_lint.py
│   ├── command_corpus.py          # 指令文本归类/统计
│   ├── block_map.py               # Java 方块名归一化
│   ├── bdxgen.py
│   ├── buildgen.py
│   ├── sunrain_index.py
│   ├── corpus_query.py
│   └── schematic_blocks.py
└── examples/
    ├── arena-countdown/
    ├── vending-machine/
    ├── toggle-lamp/
    ├── snowball-menu/
    ├── fmbe-player/
    ├── noise-terrain/               # 值噪声 32×32 地形机（429 方块，可复现）
    ├── frostcrown-fmbe/             # 14 部件 FMBE 僵尸 AI Boss + 真实命中（432 方块，可复现）
    ├── parliament-631/              # 631/内院/石族混色国会大厦（303,020 方块，可复现）
    ├── bdx-generator/
    └── build-pipeline/
```

## 1. 安装

### 项目级

```bash
git clone https://github.com/yixin-amore/MinecraftBE-Command-Building-Skill.git
mkdir -p <workspace>/.dsh/skills
cp -R MinecraftBE-Command-Building-Skill <workspace>/.dsh/skills/mcbe-command-blocks
```

DSH 启动时会扫描 `<workspace>/.dsh/skills`，目录里必须有 `SKILL.md`。

### 用户级

```bash
mkdir -p "${DSH_PROFILE_DIR:-$HOME/.dsh/profiles/desktop}/skills"
cp -R MinecraftBE-Command-Building-Skill "${DSH_PROFILE_DIR:-$HOME/.dsh/profiles/desktop}/skills/mcbe-command-blocks"
```

或软链接：

```bash
ln -sfn "$PWD/MinecraftBE-Command-Building-Skill" "${DSH_PROFILE_DIR:-$HOME/.dsh/profiles/desktop}/skills/mcbe-command-blocks"
```

### 环境

| 需求 | 说明 |
|---|---|
| Python 3.10+ | 所有脚本 |
| `brotli` | `bdxgen.py` / `buildgen.py` |
| BDX 导入器 | 导入 `.bdx` 时需要 |

```bash
python3 -m pip install brotli
```

## 2. 验证

```bash
cd "${DSH_PROFILE_DIR:-$HOME/.dsh/profiles/desktop}/skills/mcbe-command-blocks"
test -f SKILL.md && echo SKILL_OK

python3 scripts/chain_lint.py examples/arena-countdown/spec.json
python3 scripts/bdxgen.py --spec examples/bdx-generator/demo.json /tmp/check.bdx
python3 scripts/buildgen.py examples/build-pipeline/plan.json /tmp/check-build.bdx
ls -lh /tmp/check.bdx /tmp/check-build.bdx
```

## 3. 在 DSH 里使用

直接把需求说清楚，模型会读 `SKILL.md`，先定状态/时序/体量，再写 spec/plan 和默认 `.mcworld` 文件。

**好需求：**

> “设计一个 3 秒倒计时 + 开局传送的命令方块链，并生成 mcworld。”

> “在 `300 64 500` 建一座 20×20 的石屋，导出 mcworld。”

> “这个链为什么第二个方块不执行？”

> “把这段 Java 命令翻译成基岩版。”

**需要补参数的需求：**

> “建个好看的主城。”

需要先确认：坐标、尺寸、风格、功能、性能预算。

## 4. 命令方块：spec → BDX

`spec.json` 描述链；`chain_lint.py` 校验；`bdxgen.py` 生成命令方块 BDX。

```bash
python3 scripts/chain_lint.py examples/arena-countdown/spec.json
python3 scripts/chain_lint.py examples/arena-countdown/spec.json --write plan.md
python3 scripts/bdxgen.py --spec examples/bdx-generator/demo.json /tmp/demo.bdx
```

最小 spec：

```json
{
  "name": "my-chain",
  "setup": ["scoreboard objectives add obj dummy"],
  "blocks": [
    {"id": "clock", "type": "repeat", "redstone": "always_active",
     "command": "scoreboard players add fb_tick obj 1", "next": "step"},
    {"id": "step", "type": "chain", "command": "say 20 ticks", "next": null}
  ],
  "tests": ["..."],
  "notes": ["..."]
}
```

完整字段见 `assets/chain-spec.schema.json`。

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

## 6. 使用 BDX（导入由使用方负责）

用任意 BDX 导入器导入 `out.bdx`。导入后确认：

- 命令方块 mode / chain / facing 正确
- 坐标与世界匹配
- 需要时加 `tickingarea`
- 建筑方块没有被导入器过滤

## 7. 排错

| 症状 | 处理 |
|---|---|
| `ModuleNotFoundError: brotli` | `python3 -m pip install brotli` |
| DSH 不加载技能 | 确认目录里有 `SKILL.md`，路径是 `.dsh/skills/mcbe-command-blocks/` |
| BDX 无法导入 | 先 `chain_lint.py`；检查 BDX 头 `BD@` |
| 建筑没有出现 | 检查 plan 坐标/`from`/`to`，用 `buildgen.py` 回读统计 |
| 命令链不跑 | 检查 head mode、facing、conditional、tickingarea |
| 多人异常 | 检查每玩家状态/全局假玩家是否混用 |

## 8. 校验 spec / 生成构建表

```bash
python3 scripts/chain_lint.py examples/arena-countdown/spec.json
python3 scripts/chain_lint.py examples/arena-countdown/spec.json --format json
python3 scripts/chain_lint.py examples/arena-countdown/spec.json --write plan.md
```

退出码：`0` 无错误；`1` 有错误（或 `--strict` 下有警告）；`2` 文件/参数错误。

检查内容：

- Java 残留命令/选择器参数/方块状态/文本 JSON
- `dummy` 以外的计分板准则、`objectives modify`、`players get`
- 无头链、孤立块、环、多上游、非相邻、朝向错误、条件块身后不对
- 红石 10 Hz、repeat 每 tick 昂贵命令、延迟链条件语义
- 命令长度、`@e` 过宽、`hasitem` 误用 `count=`

## 主要事实来源

- [Command Block — Minecraft Wiki](https://minecraft.wiki/w/Command_Block)
- [Commands/execute — Minecraft Wiki](https://minecraft.wiki/w/Commands/execute)
- [Target selectors — Minecraft Wiki](https://minecraft.wiki/w/Target_selectors)
- [Scoreboard — Minecraft Wiki](https://minecraft.wiki/w/Scoreboard)
- [Minecraft Creator Docs — Commands](https://learn.microsoft.com/en-us/minecraft/creator/commands/)

## 说明

- 技能是**静态知识 + 静态校验**：linter 不能执行 Minecraft，最终以游戏内测试为准。
- 版本以**网易 1.21.130**为基准；`/help` 是版本差异的最终裁判。
- 旧导入图里的 `execute @a ~ ~ ~` 旧语法，新图不要用；先手工升级。

## License

**PolyForm Noncommercial License 1.0.0**

SPDX: `PolyForm-Noncommercial-1.0.0`

- 个人学习、研究、教学、实验和非商业使用：允许。
- 商业使用：本许可证不授予；需要单独联系作者取得书面商业授权。
- 必须保留许可证中的 `Required Notice`：
  - 原作者：**yixin-amore**
  - 项目地址：https://github.com/yixin-amore/MinecraftBE-Command-Building-Skill
- 完整条款见 [LICENSE](LICENSE)。

商业授权联系：

- GitHub Issues: https://github.com/yixin-amore/MinecraftBE-Command-Building-Skill/issues
- QQ 群：2166056402
