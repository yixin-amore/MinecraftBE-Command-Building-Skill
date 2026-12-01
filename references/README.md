# References 索引

## 阅读顺序

1. 先读根目录 `SKILL.md`，确定任务模式。
2. **建筑任务先读 [building-playbook.md](building-playbook.md)**，再读本索引的 Building。
3. 常规命令读本索引的 Core。
3. `mct/`、`mct/pv` 技术任务先读 `toolchain.md` 和 `full-toolkit.md`。
4. 只在需要时打开具体参考，避免把全部资料塞进上下文。

## Core

| 文件 | 什么时候读 |
|---|---|
| [core-playbook.md](core-playbook.md) | 设计流程、命令方块速查、状态/门/配方 |
| [command-foundations.md](command-foundations.md) | 命令计算模型、内存、控制流、复杂度 |
| [command-mathematics.md](command-mathematics.md) | 整数、坐标、几何、概率、位集 |
| [coordinate-arithmetic.md](coordinate-arithmetic.md) | 二分/NX/递归/大数圆规坐标运算 |
| [bedrock-command-reference.md](bedrock-command-reference.md) | 查基岩版命令语法和坑 |
| [execute-and-selectors.md](execute-and-selectors.md) | execute、选择器、条件表达式 |
| [scoreboard-memory.md](scoreboard-memory.md) | dummy 计分板状态和数学 |
| [chain-patterns.md](chain-patterns.md) | 时钟、门、状态机、队列、波次、冷却 |
| [command-block-mechanics.md](command-block-mechanics.md) | 方块时序、条件链、成功次数、限制 |
| [bedrock-vs-java.md](bedrock-vs-java.md) | 用户给的是 Java 语法时翻译；判断需求在基岩版是否可行 |
| [netease-1.21.130.md](netease-1.21.130.md) | 目标网易版本命令边界（`schedule` 等）和语料实测结论 |
| [debugging.md](debugging.md) | 命令链不触发、条件链误判、静默失败时排查 |
| [block-map.md](block-map.md) | Java → Bedrock 方块名/状态映射（重点：雪） |
| [dataization-rpg.md](dataization-rpg.md) | 计分板属性、伤害公式、T 显、RPG 数据层 |
| [command-computer.md](command-computer.md) | 实体像素、栅格、时钟等指令计算机做法 |
| [misc-map-systems.md](misc-map-systems.md) | 菜单/商店/开箱/反作弊/小游戏等杂项系统 |
| [command-corpus-framework.md](command-corpus-framework.md) | 从指令语料抽象成系统框架的方法 |
| [netease-corpus-patterns.md](netease-corpus-patterns.md) | 网易真实地图命令方块语料的模式和统计 |

## 技术工程

技术工程同时包含设计/生成/编译/预览/验证；不是只做静态检查。

| 文件 | 什么时候读 |
|---|---|
| [toolchain.md](toolchain.md) | 工具目录、解析器、模拟器、组合方式 |
| [full-toolkit.md](full-toolkit.md) | `mct.py`、离线依赖、源码和整包验证 |
| [command-engineering.md](command-engineering.md) | 状态、上下文、顺序、可复用方法 |
| [common-errors.md](common-errors.md) | 故障目录和常见错误 |
| [structure-graph.md](structure-graph.md) | 命令方块拓扑、朝向、入口、环 |
| [delivery.md](delivery.md) | BDX/mcstructure 交付与回读 |
| [38-relative-coordinates.md](38-relative-coordinates.md) | 默认相对坐标的完整规则、示例和反例 |
| [nx-tree.md](nx-tree.md) | 用 execute 分叉做射线、圆、椭圆、体积扫描 |
| [nxs-methods.md](nxs-methods.md) | NX 执行树、极大位移、局部近似 |
| [nxs-video-research.md](nxs-video-research.md) | NXS 视频研究状态与路由 |
| [nxs-research-evidence-schema.md](nxs-research-evidence-schema.md) | NXS 证据字段 |
| [23-nxs.md](23-nxs.md) | NXS 递归坐标架与点阵光栅（NxsRaster） |
| [36-nxs-compiler.md](36-nxs-compiler.md) | NXS 编译器：点阵 + CSG + 预算 + 回读 |
| [37-nxs-program.md](37-nxs-program.md) | NXS Program：空间程序，不只是光栅器 |
| [21-fmbe-nxs.md](21-fmbe-nxs.md) | FMBE / NXS 领域层补充 |
| [fmbe-core.md](fmbe-core.md) | FMBE 载体、参数命令、几何校验 |
| [fmbe-ex.md](fmbe-ex.md) | EX 前置、Molang、矩阵边界 |
| [fmbe-mbe.md](fmbe-mbe.md) | FMBE / MBE 显示实体的命令方块做法 |
| [24-fmbe-model-ir.md](24-fmbe-model-ir.md) | FMBE 建模器逆向：方块模型、矩阵、导出、动画 |
| [34-fmbe-compiler.md](34-fmbe-compiler.md) | FMBE 编译器：IR → 校验 → 命令 → BDX |
| [render-controller-vars.md](render-controller-vars.md) | 用 `playanimation` 改渲染控制器变量 |
| [molang-expressions.md](molang-expressions.md) | Molang 符号、公式、检索 |
| [25-bdx-bridge.md](25-bdx-bridge.md) | BDX 桥：cb.json → .bdx |
| [gaussian-filter.md](gaussian-filter.md) | 高斯滤波 / NX 地形平滑样本拆解 |
| [value-noise.md](value-noise.md) | 值噪声与精度哈希：用坐标精度算随机 |
| [value-noise-7cmd.md](value-noise-7cmd.md) | 7 命令值噪声核（视频样本拆解） |
| [value-noise-terrain-machine.md](value-noise-terrain-machine.md) | 值噪声地形机：7 条核 → 32×32 完整机器 |
| [system-design.md](system-design.md) | 多模块状态、归属、事务、资源 |
| [branch-chains.md](branch-chains.md) | 条件 repeat 侧支、断链、拓扑回归 |
| [server-command-design.md](server-command-design.md) | 服务器经济、区域、清理、模块调度 |
| [19-constraints-64x64x100.md](19-constraints-64x64x100.md) | 指令区 64×64×100 硬约束与大规模装箱 |
| [20-corpus-patterns.md](20-corpus-patterns.md) | 语料蒸馏：反复出现的可复用模式 |
| [versions-and-evidence.md](versions-and-evidence.md) | 版本和事实等级 |

## Building / Design

| 文件 | 什么时候读 |
|---|---|
| [building-playbook.md](building-playbook.md) | 从重构前恢复的完整建筑 playbook（优先） |
| [building-design.md](building-design.md) | 场地、体量、立面、屋顶、动线 |
| [building-corpus-learning.md](building-corpus-learning.md) | 建筑/指令语料索引和风格卡 |
| [interior-design.md](interior-design.md) | 内饰、光、材质、教堂模板 |
| [spectacle-design.md](spectacle-design.md) | 奇观、剪影、对比、发光、运动 |
| [27-architecture-dsl.md](27-architecture-dsl.md) | 建筑 DSL：从 mc-ai-builder 提炼的架构做法 |
| [28-arch-compiler.md](28-arch-compiler.md) | Arch compiler：建筑 → BDX / 预览 / 回读 |
| [29-architecture-corpus.md](29-architecture-corpus.md) | 建筑语料与风格索引 |
| [33-architecture-typology.md](33-architecture-typology.md) | 建筑类型卡 |
| [35-architecture-components.md](35-architecture-components.md) | 建筑组件 |
| [case-studies.md](case-studies.md) | 参考案例：从“好看”到“可建造” |
| [gothic-cathedral-case.md](gothic-cathedral-case.md) | 哥特教堂案例 |
| [creative-thinking.md](creative-thinking.md) | 多方向、联动、红队 |
| [intake-and-reasoning.md](intake-and-reasoning.md) | 提问协议和设计推理 |

## UI / Delivery

| 文件 | 什么时候读 |
|---|---|
| [ui-audio.md](ui-audio.md) | HUD、rawtext、菜单、横幅、声音时间轴 |
| [30-command-ui-design.md](30-command-ui-design.md) | UI 设计库 |
| [31-command-ui-modern.md](31-command-ui-modern.md) | 网易现代 UI 模板 |
| [32-ui-sound-design.md](32-ui-sound-design.md) | UI 通道和音效分层 |
| [text-ui-and-effects.md](text-ui-and-effects.md) | 标题、actionbar、tellraw、音效、粒子 |
| [one-pass-delivery.md](one-pass-delivery.md) | 一遍过交付检查 |
| [bdx-chain-packaging.md](bdx-chain-packaging.md) | BDX 命令链打包 |

## Legacy 编号笔记（01–18）

这些文件沿用旧 `mct` skill 的章号，正文里会出现「主文件 `../SKILL.md`」和旧章号，
指向的旧文件已不存在。内容仍是有效的技巧与台账，但**版本基线可能早于当前目标版本**；
与上面的 Core / 技术工程冲突时，以上面的文件为准。

| 文件 | 内容 |
|---|---|
| [01-save-format.md](01-save-format.md) | 存档格式与自检：`.mcworld` / `.mcstructure` 字节格式 |
| [02-chain-break.md](02-chain-break.md) | 断链深入：红石启停、条件位、业务块排序 |
| [03-layout.md](03-layout.md) | 布局、报错开关、常加载区、真实布局 |
| [04-scoreboard.md](04-scoreboard.md) | 计分板与系统骨架 |
| [05-ui.md](05-ui.md) | UI 全表与出处 |
| [06-combat.md](06-combat.md) | 战斗系统与技能 |
| [07-audio.md](07-audio.md) | 音效用法与实例 |
| [08-particles.md](08-particles.md) | 粒子系统 |
| [09-tricks.md](09-tricks.md) | 技巧集、静默失败清单、脚本清单 |
| [10-original.md](10-original.md) | 原文参考与实例 |
| [11-nbt-props.md](11-nbt-props.md) | 箱子/告示牌/物品 NBT |
| [12-ledger.md](12-ledger.md) | 踩坑台账 |
| [13-open-questions.md](13-open-questions.md) | 待解技术问题（攻击判定为主） |
| [14-fmbe.md](14-fmbe.md) | FMBE 狐狸投影基础 |
| [15-showcase.md](15-showcase.md) | 演出类技能：展示体 + 粒子 + 运镜 |
| [16-case-studies.md](16-case-studies.md) | 七个实战作品拆解 |
| [17-stretch.md](17-stretch.md) | 拉伸：两点 → 旋转 + 长度 |
| [18-maintenance.md](18-maintenance.md) | 维护旧版 skill 的操作手册 |

## 外部来源与工具

- `references/command-syntax.json`：命令格式和 token 词表
- [mct-playbook.md](mct-playbook.md)：旧 MCT DSL/链布局/UI 调试全表
- `references/22-syntax-foundation.md`：本地派生语法基座（仅本地，不随包分发；缺失不影响以上内容）
- `scripts/README.md`：脚本入口
- `assets/README.md`：资产入口（含仅本地可用的语法快照）
- `examples/README.md`：示例入口
