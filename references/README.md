# References 索引

## 阅读顺序

1. 先读根目录 `SKILL.md`，确定任务模式。
2. 常规命令/建筑读本索引的 Core / Building。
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
| [nxs-methods.md](nxs-methods.md) | NX 执行树、极大位移、局部近似 |
| [nxs-video-research.md](nxs-video-research.md) | NXS 视频研究状态与路由 |
| [nxs-research-evidence-schema.md](nxs-research-evidence-schema.md) | NXS 证据字段 |
| [fmbe-core.md](fmbe-core.md) | FMBE 载体、参数命令、几何校验 |
| [fmbe-ex.md](fmbe-ex.md) | EX 前置、Molang、矩阵边界 |
| [molang-expressions.md](molang-expressions.md) | Molang 符号、公式、检索 |
| [system-design.md](system-design.md) | 多模块状态、归属、事务、资源 |
| [branch-chains.md](branch-chains.md) | 条件 repeat 侧支、断链、拓扑回归 |
| [server-command-design.md](server-command-design.md) | 服务器经济、区域、清理、模块调度 |
| [versions-and-evidence.md](versions-and-evidence.md) | 版本和事实等级 |

## Building / Design

| 文件 | 什么时候读 |
|---|---|
| [building-design.md](building-design.md) | 场地、体量、立面、屋顶、动线 |
| [building-corpus-learning.md](building-corpus-learning.md) | 建筑/指令语料索引和风格卡 |
| [interior-design.md](interior-design.md) | 内饰、光、材质、教堂模板 |
| [spectacle-design.md](spectacle-design.md) | 奇观、剪影、对比、发光、运动 |
| [33-architecture-typology.md](33-architecture-typology.md) | 建筑类型卡 |
| [35-architecture-components.md](35-architecture-components.md) | 建筑组件 |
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

## 外部来源与工具

- `references/command-syntax.json`：命令格式和 token 词表
- `references/mct-playbook.md`：旧 MCT DSL/链布局/UI 调试全表
- `scripts/README.md`：脚本入口
- `assets/README.md`：资产入口
- `examples/README.md`：示例入口
