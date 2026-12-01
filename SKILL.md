---
name: mcbe-command-blocks
description: "Minecraft 基岩版（网易 1.21.130）命令 + 建筑 + 技术工程三栈。技术工程：设计/生成/编译命令链、mcstructure/BDX 构建与回读、FMBE/NXS/Molang、几何/拓扑验证和证据分级；按任务意图选择技术工程模式，mct/ 与 mct/pv 只是可选快捷前缀。建筑：场地与体量、立面、屋顶、内饰、灯光、地形、schematic/BDX/mcstructure/fill。命令：DSL→spec→cbc、execute/选择器、dummy 计分板状态机、命令链、条件链、C-tick、数据化 RPG、菜单/门锁/波次。Use for Bedrock technical engineering, command blocks/systems, and Minecraft building. 静态建筑不要用命令方块逐块搭建。Do NOT use for Java Edition datapacks or Java-only syntax."
whenToUse: "当用户要求网易/基岩版/MCBE 命令解析、离线模拟、mcstructure/BDX 构建与回读、NXS/FMBE 研究验证、命令方块链、计分板逻辑、建筑/内饰/地形/结构复刻、UI/菜单/HUD/音效时使用。mct/ 和 mct/pv 只是可选快捷前缀，不是使用技术工程模式的前提。"
metadata:
  version: "5.0.1"
  optional_aliases: ["mct/", "mct/pv"]
---

# MCBE 命令与命令方块链

## 技术工程模式

技术工程模式负责**设计、生成、编译、预览和验证**，不只是检查：

- 设计契约与状态模型，生成 DSL / spec / 命令链 / 命令方块布局；
- 构建和回读 mcstructure / BDX / schematic，编译结构交付物；
- 生成和校验 FMBE / NXS / Molang 参数与几何；
- 解析命令、离线模拟 tick/分支、静态审计、拓扑检查；
- 用 `mct/pv` 进入预览优先流程：先做可编辑网页/视觉交互预览，再实施命令和结构。

按任务意图进入，不需要特定前缀。`mct/` 和 `mct/pv` 是可选快捷前缀，不是必需条件。

```text
python scripts/mct.py list -q <主题>
python scripts/mct.py doctor
python scripts/mct.py run <工具ID> -- <参数>
```

使用 `mct/pv` 前缀时表示用户已选择**预览优先流程**，直接开始，不再询问；它服务于视觉、交互和动画构思，不等于只做检查，也不等于已经完成实机验证。普通 `mct/` 不代表同意预览。自然语言技术任务按任务复杂度判断，大型且视觉/交互动画方案未定稿时，先简述流程并询问一次。

技术工程要求区分证据层级：命令可解析、模拟器已实现、静态审计通过、目标游戏实测是四件事；离线结果不得表述成 Minecraft 实机结果。工具目录、离线依赖、完整源码和整包验证见 [全量工具包](references/full-toolkit.md)、[通用工具链](references/toolchain.md)。

> **双栈，不是主从**：
> - 命令系统：`DSL → spec → cbc → 结构文件`；只负责动态机关、交互、演出。
> - 静态建筑：`brief → ArchSpec/ArchBuilder → 体素 → 预览 → schematic/BDX/mcstructure/fill`。
>
> **硬规则：静态建筑不要用命令方块逐块搭，也不要用 `setblock`/`fill` 命令链做几何作者层。** 命令方块是动态层；`fill` 只作为体素生成后的投放通道。

## 0.0.0 坐标策略：默认相对（硬规则）

> **所有新生成命令默认使用相对坐标。** 绝对坐标只用于世界锚点、固定结构原点、传送点，并显式标注 `ANCHOR`。

```text
默认：~ ~ ~ / ^ ^ ^ + execute as/at/positioned
例外：ANCHOR: <x y z>
```

写命令前先确定：

1. 执行者是谁：玩家 / 实体 / 命令方块 / execute 源；
2. 需要世界轴 `~` 还是局部朝向 `^`；
3. 选择器是否也用相对坐标；
4. 多命令是否共享同一个 `execute positioned` 源；
5. 绝对坐标是否只是锚点/BDX 放置点。

禁止：

```mcfunction
setblock 100 64 100 minecraft:stone
```

默认：

```mcfunction
execute as @p at @s run setblock ~ ~-1 ~ minecraft:stone
```

完整规则、示例、反例见 `references/38-relative-coordinates.md`。

## 0.0.1 建筑模式入口（与命令系统并列）

> **建筑任务先读 [建筑模式 Playbook](references/building-playbook.md)。** 不要把建筑任务只当命令链；静态建筑走 ArchSpec/ArchBuilder，命令栈只做动态层。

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

## 0.0 语言优先工作流（命令系统默认）

```text
需求
  ↓
corpus_search        找同类实现/命名
  ↓
dsl.py               结构化选择器 / execute 上下文 / 动作
  ↓
spec.json            链、计分项、条件、布局
  ↓
cbc.py               三段式断链 / 条件块 / 宽度 / 链头
  ↓
build_cbworld        .mcworld
  → mcworld_to_structure
  ↓
真机回读             实体 / 计分 / 链 / 位置
```

### 默认命令

```bash
python3 scripts/command_syntax.py execute --version netease-vanilla
python3 scripts/corpus_search.py '拔刀剑' --category weapon --limit 5
python3 scripts/example_dsl.py --dump-spec demo.json
python3 scripts/build_pipeline.py --build-script build_x.py --outdir out --name X
```

### 任务路由

| 任务 | 先查 | 生成 |
|---|---|---|
| 命令格式/参数 | `references/command-syntax.json` | `scripts/command_syntax.py` |
| 武器/拔刀剑/鱼竿枪 | `corpus_search weapon` | `dsl.py` + `build_cbworld.py` |
| 数据化/属性/T显 | `corpus_search data` | `dsl.py` + `cbc.py` |
| 菜单/公告/HUD | `references/30-command-ui-design.md` + `31-command-ui-modern.md` + `32-ui-sound-design.md` | `Tellraw/Title` + 动作栏/副标题 |
| 商店/开箱/经济 | `corpus_search economy` | inventory/scoreboard/structure |
| 音效/打击感/旋律 | `references/32-ui-sound-design.md` §6–§7 | `playsound` + 白名单 + 时间轴 |
| 传送/圆规/二分 | `corpus_search teleport/math` | `positioned/rotated/facing` |
| FMBE/展示体 | `references/24-fmbe-model-ir.md` + `34-fmbe-compiler.md` | `scripts/fmbe_compile.py` |
| NXS/递归几何 | `references/23-nxs.md` + `36-nxs-compiler.md` + `37-nxs-program.md` | `scripts/nxs_compile.py` / `nxs_program.py` |
| BDX/文件 | `references/25-bdx-bridge.md` | `cbjson_to_bdx.py`（文件回读） |
| 建筑类型/风格 | `references/33-architecture-typology.md` + `29-architecture-corpus.md` | `scripts/arch_style.py` |
| 建筑组件 | `references/35-architecture-components.md` | `scripts/arch_compile.py` |
| 山水/园林 | `references/33-architecture-typology.md` §8 | `Site` + `Water/Rock/Plant` 模块 |

### 三层资料

| 层 | 路径 | 用途 |
|---|---|---|
| 语料 | `work/command-corpus/`（2,517 文件 / 1,644 训练记录；可用 `CMD_CORPUS` 指定） | 意图/命名检索；不照抄旧字符串 |
| 语言优先参考 | `references/mct-playbook.md` | DSL / cbc / 链布局 / UI / 调试全表 |

### 边界

- FMBE/NXS 目前有 IR/矩阵/参考，**还不是完整编译器**；不要声称已全自动。
- **交付边界**：本 skill 只负责生成 `.bdx` / `.mcstructure` / `.schematic` / fill 清单；导入由使用方负责，导入失败不计入 skill 缺陷。
- `command-lookup` 依赖本地可选的 CHelper 快照；缺失时改查 `references/command-syntax.json` 或 `scripts/command_syntax.py`，不要从不可信来源补文件。
- BDX 命令方块桥已文件回读 99/99；文件格式、命令文本、条件位、红石位已核对。
- 本 skill 后半的建筑/BDX 章节保留；命令系统优先 0.0。



> **只适用于 Minecraft 基岩版（Bedrock Edition）**。Java 版的 `data`、NBT、`attribute`、`bossbar`、`team`、`item`、`forceload` 等在这里**不存在**。
>
> **硬规则：禁止 `scoreboard players get/enable/display`**；基岩版读取/判断分数只能用 `scoreboard players test` 或 `execute if score`。命令预检会拒绝并重试。
> 目标版本：**网易我的世界 1.21.130（协议 898）**。命令边界以网易开发者文档 + 游戏内 `/help` 为准；
> 国际版 1.21.x 的部分新命令（`camera`、`inputpermission` 等）网易未验证，默认不要用。

## 0. 开工前先确认

1. **运行环境**：命令方块地图？聊天栏手动执行？还是导入 BDX？
2. **触发方式**：玩家操作、红石信号、还是每 tick 轮询？
3. **玩家规模**：单人、本地联机、还是服务器（决定选择器与状态归属）。
4. **版本**：`/help` 里是否有目标命令；不同版本的方块状态名可能不同。

如果用户给的是 Java 语法，先翻译成基岩版；如果用户明确要 Java 版，说明本技能不适用。

### 0.1 不是背例子：先选计算模型

写命令前先用 3–5 行说清模型，不能直接套模板：

- 这是**状态机**、**数据流/事务**、**队列/调度器**、**树/图**，还是**几何采样**？
- 状态存在哪里：计分板、tag、方块、实体？
- 需要什么数学：整数、取模、钳制、坐标、距离、概率、几何表？
- 复杂度：分支数/实体数/每 tick 命令数/最坏情况？
- 是否用 **N 叉树/执行分叉**（射线、圆、椭圆、体积扫描）？见 `references/nx-tree.md`。

基础模型、内存布局、算法与复杂度见 `references/command-foundations.md`；  
整数/坐标/几何/概率见 `references/command-mathematics.md`。
二分/NX/递归/大数圆规四套坐标运算见 `references/coordinate-arithmetic.md`。

### 0.2 先问用户，再开始设计

设计类请求先做 **3–7 个高杠杆问题**，不要一上来写命令：

1. **期待效果**：玩家第一眼/前 30 秒要看到、听到、感受到什么？（震撼/紧张/爽/神秘/仪式/压迫/治愈）
2. **玩家在做什么**：战斗/解谜/探索/建造/经营/社交？
3. **成功/失败长什么样**：通关瞬间、团灭瞬间各一句话。
4. **约束**：坐标/尺寸/单人多人/版本/性能/现有系统。
5. **输出**：设计/spec/命令/BDX/建筑体块。
6. **差异点**：最不想像什么、参考作品/关键词。

问完先复述“目标 / 期待效果 / 硬约束 / 未知”，再给 **稳健/联动/大胆 3 个方向**，用 6 维评分选一个；红队后再冻结 spec。  
用户说“直接做”时不要追问，但要在开头写清假设。  
完整问题库、期待效果→设计杠杆、联想/SCAMPER/约束/视角/组合法见 `references/intake-and-reasoning.md`。

## 5. 交付物与工具

被要求设计命令方块链时，**不要只丢一堆命令**。交付：

1. `design.md`：行为契约、状态表、时序、ASCII 排布、失败/重置路径。
2. `spec.json`：按 `assets/chain-spec.schema.json` 描述每个方块（类型、条件、红石、延迟、命令、next）。
3. **运行 linter**：

   ```bash
   python3 scripts/chain_lint.py spec.json --format markdown
   ```

   把输出的构建表（方块顺序、设置、坐标、命令）和错误/警告一并交付。
4. 测试清单（单次/连续/边界/多人/重载/重置）。
5. 游戏内搭建步骤：先放哪个、朝哪、每个方块的设置、需要的计分板与 gamerule。

linter 会检查：Java 残留语法、Bedrock 不存在的命令/选择器参数、条件链拓扑、孤立块、环、相邻性、红石频率、延迟语义、`dummy` 计分板误用等。

### 交付模板

```markdown
## 设计：<名字>

### 1. 行为契约
- 触发 / 起始状态 / 结束状态 / 失败行为 / 重置

### 2. 状态表
| 变量 | 载体 | 归属 | 范围 | 初值 | 写入 | 读取 |

### 3. 时序与链图
- 时钟：20 Hz / 10 Hz / 事件驱动
- 链图（repeat → chain → ...）
- 延迟/超时/取消

### 4. 构建表
| # | 方块 | 类型 | 条件 | 红石 | 延迟 | 坐标/朝向 | 命令 |

### 5. 测试
- [ ] 单次 / 连续 / 边界 / 多人 / 重载 / 重置
```

## 6. 回答前自检

- [ ] 每条命令都能在基岩版解析（没有 Java 残留）。
- [ ] 每个链段都有明确的头（`repeat` 或 `impulse`），没有孤立 `chain`。
- [ ] 条件方块紧贴在判断对象的正后方；拐弯处重新确认“身后”。
- [ ] 每个状态变量都有初值、写入点和清理点。
- [ ] 多人：选择器不会把 A 的状态用到 B 身上。
- [ ] 区块加载：远处机关有 `tickingarea`。
- [ ] 时序：红石 10 Hz vs Always Active 20 Hz 说清楚。
- [ ] 存在重置路径，且重置链本身不会被旧状态卡住。
- [ ] 已运行 linter，0 error。
- [ ] 静态建筑没有用 `setblock`/`fill` 命令链做几何作者层；`fill` 只用于投放。
- [ ] 建筑任务已输出 front/top/iso + report，而不是只给命令链。

## 7. 参考文件导航

- [References 索引](references/README.md)：按 Core / Technical / Building / UI-Delivery 分组
- [核心工程 Playbook](references/core-playbook.md)：设计流程、命令方块速查、状态/门/配方
- [MCT 工具链](references/toolchain.md) 与 [全量工具包](references/full-toolkit.md)
- [脚本入口](scripts/README.md) / [资产入口](assets/README.md) / [示例入口](examples/README.md)
- [旧 MCT Playbook](references/mct-playbook.md)：历史 DSL/链布局参考

## 8. 主要事实来源

- [Command Block — Minecraft Wiki](https://minecraft.wiki/w/Command_Block)（类型、条件、延迟、C-tick、链式触发）
- [Commands/execute — Minecraft Wiki](https://minecraft.wiki/w/Commands/execute)（基岩版 11 个子命令、深度优先 fork）
- [Target selectors — Minecraft Wiki](https://minecraft.wiki/w/Target_selectors)（基岩版参数：`r/rm`、`c`、`family`、`hasitem`、`haspermission`）
- [Commands/scoreboard — Minecraft Wiki](https://minecraft.wiki/w/Commands/scoreboard)（仅 `dummy`、`random`、`test`、`operation`）
- [Minecraft Creator Docs — Commands](https://learn.microsoft.com/en-us/minecraft/creator/commands/)（各命令的基岩版签名）
- [网易开发者官网 — 命令列表及概述](https://dev.mc.163.com/dev/mcmanual/mc-dev/mconline/10-addon教程/第04章：指令系统，你的创作管家/课程04.命令列表及概述.html)（网易 1.21.130 命令边界；明确列出 `schedule`，标注 `fog` 未实装）


## License

**PolyForm Noncommercial License 1.0.0**（SPDX: `PolyForm-Noncommercial-1.0.0`）

个人学习、研究、教学、参考和非商业使用允许。商业使用需单独联系作者取得书面授权。  
必须保留许可证中的 Required Notice：原作者 **yixin-amore**，项目地址 https://github.com/yixin-amore/MinecraftBE-Command-Building-Skill 。  
完整条款见 [LICENSE](LICENSE)。
