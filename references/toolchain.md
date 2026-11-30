# 通用工具链

下列相对路径以 Skill 根目录为基准；也可使用绝对路径从其他目录调用。可用 `python` 表示 Python 3.10+；MCTool 使用 Node.js 24+，直接执行捆绑 TypeScript，无需安装 npm 包。工具索引与统一入口见[全量工具包](full-toolkit.md)；先检索所需工具，避免加载全部源码。

## 统一离线工具

```text
node tools/mc-command-sim/mctool.ts help
node tools/mc-command-sim/mctool.ts syntax "execute as @a at @s run say probe"
node tools/mc-command-sim/mctool.ts simulate path/to/test.mcsim --test
node tools/mc-command-sim/mctool.ts simulate path/to/test.mcsim --chain clock --ticks 20
node tools/mc-command-sim/mctool.ts nxs path/to/nx-spec.json
node tools/mc-command-sim/mctool.ts molang "v.x=math.sin(30); return v.x > 0.4"
node tools/mc-command-sim/mctool.ts fmbe-command "playanimation ..."
node --test tools/mc-command-sim/vendor/tests/*.test.ts tools/mc-command-sim/tests/*.test.ts
```

`syntax` 的 JSON 将**语法**与**模拟器支持**分开：

- `syntax=valid`：固定版本 MCSim 的语法定义接受这条命令；不等于目标 Bedrock 接受。
- `syntax=invalid`：语法不匹配、未知，或命令文本格式错误。
- `syntax=not_parsed`：该快照认识命令名，但没有足够文法验证完整参数；退出码 3 表示需另查。
- `simulator=full`：存在引擎执行器，但仍只覆盖引擎实现的语义子集。
- `record_only`：只记录/检查而不模拟对应游戏副作用。
- `unsupported`：命令名已知但未实现执行器。

`simulate` 输出标注 `SIM`。`.mcsim --test` 运行的是测试脚本里的期望；命令模拟覆盖范围、选择器简化、计分板和时间调度均以随包源码为准。即时 `runChain` 按声明数组执行，忽略物理缺口、命令方块延时和 repeat 行为；调度测试必须使用 `activate/activateAt` 与 `advance` 或 CLI 的 `--ticks`。

分支链探针：`node --test tools/mc-command-sim/tests/branch-chain.test.ts`，25 项覆盖真实命令调度与模型缺口。当前引擎对条件 repeat 失败仍排无条件尾链，不能验证整支静态；另缺自动红石更新、新 clone repeat 自动登记和同刻重访去重，换块未清成功缓存。DSL 拒绝条件链头，需明确夹具表示层；`cap/reset` 不是实际游戏上限/存档模型。解释及证据见[分支链](branch-chains.md)，不要用缺口反证原片。

源码导航：`vendor/src/language/parser.ts` 是 `.mcsim` 场景解析；`grammar.ts` 与 `cmdlint.ts` 是随包命令文法/静态诊断；`vendor/src/engine/registry.ts` 和 `builtins.ts` 是模拟器执行器注册；`commands.ts`、`selector.ts`、`scoreboard.ts` 和 `simulation.ts` 分别是命令/上下文、选择器、分数状态和调度器；`vendor/src/plugins/nxtree/core.ts` 与 `plugins/fmbe/core.ts` 是 NX 与 FMBE 工具；`vendor/src/engine/molang*.ts` 是 Molang 子集；`vendor/src/nbt/` 是结构 NBT 读写。`KNOWN_COMMANDS` 只表示识别了原版命令名；Registry 才表示是否有离线执行器，执行器的 `record` 级别也不做游戏副作用。

随包模拟器包含 `damage` 等已知但未实现的命令名；对鱼钩不会自动生成抛竿事件/owner，实体也没有真实物理和碰撞。维度模型只有一个 World，跨维度语法不能据此证明独立世界行为。声音、粒子和 UI 在模拟器中最多形成记录事件，不会渲染或播放客户端表现。

`nxs` 调用固定 MCSim 版本内置 NX-tree generator/probe：生成执行式、创建测试场景、以粒子位置测叶端并比较预期网格。它验证**模拟器模型中的分支/坐标结果**，不验证真实方块更新、实体池行为、执行上限或游戏性能。

`molang` 调用固定 MCSim Molang 子集；只支持源码解析器列出的语法、math 函数与 query。未实现的 query/方程不得靠结果为零来解释成游戏语义。`fmbe-command` 只解析 `playanimation` 中的**常量变量赋值**；动态表达式与视觉效果仍须模拟/游戏检查。

源代码位于 `tools/mc-command-sim/vendor/src/`，上游 MIT 许可、固定 revision 和改动边界见 `tools/mc-command-sim/UPSTREAM.md`。不要把这份第三方模拟器改写成原版运行时或自动更新到不同 commit。

包清单登记了随包源码、语法快照、FMBE 命令摘录、provenance 文件和负载哈希。上游许可未确认时应明确记录为未知；署名或文件来自用户提供的压缩包，都不自动构成再分发许可。向用户要求的个人副本之外发布前，应核对来源条款。`python scripts/skill_selfcheck.py` 可校验已登记路径与哈希，但不会替代许可判断。

## 基岩命令与文件工具

| 工具 | 用法 | 能证明什么 / 边界 |
|---|---|---|
| `scripts/command_lookup.py` | `python scripts/command_lookup.py --versions`；`python scripts/command_lookup.py execute --version netease-vanilla` | 查询随包 CHelper 语法快照；位置参数是命令名，不是整条命令；资料查询不是解析器或游戏测试。 |
| `scripts/command_audit.py` | `python scripts/command_audit.py file.mcstructure --out out/audit.json` | 保守文本/布局检查；报告未发现问题不证明语义正确或多人安全。 |
| `scripts/build_structure.py` | `python scripts/build_structure.py --example`；`python scripts/build_structure.py spec.json --out out/result.mcstructure` | JSON spec 直接生成 `.mcstructure`；不需要 mcworld/LevelDB，不会验证命令在游戏内工作。 |
| `scripts/structure_io.py` | `python scripts/structure_io.py out/result.mcstructure --json out/readback.json` | 小端 NBT 解码和结构回读；不是游戏解析器。 |
| `scripts/bdx_io.py` | `python scripts/bdx_io.py --help` | BDX 子集读写；压缩额外依赖 `brotli`；不支持的 opcode 会拒绝。 |

结构 builder 的 schema 与 NBT 类型/索引合同见 [交付与验证](delivery.md)。版本整数必须从可靠目标产物或文档获得，不能用修改整数来伪造兼容。

## NXS 与几何工具

```text
python scripts/nxs_geometry.py self-test
python scripts/nxs_geometry.py budget --lateral-max 10 --epsilon 0.025
python scripts/nxs_video/geometry_check.py nx-cost -b 2 -d 8
python scripts/nxs_video/coordinate_models.py nx-grid --steps 1 0.5 --dimensions 2
python scripts/nxs_video/coordinate_models.py compass --offset 10 --baseline 1000
python scripts/nxs_video/coordinate_models.py local-frame --yaw 90 --pitch 0
python scripts/nxs_video/coordinate_models.py polygon --vertices "[[-1,-1],[1,-1],[1,1],[-1,1]]" --point 0 0.5 --radius 100
python scripts/nxs_video/noise_math.py value --uv 0.25 0.5 --corners "[0,1,2,3]"
python scripts/nxs_video/verify_geometry_invariants.py
```

它们是精确/高精度的数学工具与不变量检查，不运行 Minecraft 命令、客户端、Molang 或原始红石链。极大位移编码是否落入目标版本有效坐标域，以及坐标回写/角度/实体行为是否一致，必须另行验证。

## FMBE 命令、预览、几何与 EX 提取

```text
python scripts/fmbe_geometry.py --help
python scripts/fmbe_geometry.py self-test
python scripts/extract_ex_prelude.py --help
python scripts/command_audit.py file.mcstructure --fmbe --out out/fmbe-audit.json
node tools/mc-command-sim/mctool.ts fmbe-command 'playanimation @e[tag=probe] animation.player.attack.positions none 0 "v.xrot=35;v.ypos=16;" wiki:setvariable'
node --test tools/mc-command-sim/vendor/tests/fmbe.test.ts
```

MCT **有 FMBE 工具**，但没有通用端到端模型工程编译器：随包 MCSim 的 `FmbePanel` 可生成一只狐狸载体/手持物品设置、Basic Edition 八命令前置和变量 setter，解析常量赋值，并在模拟世界预览单位立方体的变换；它不是任意网格/骨骼导入器，也不产出完整多部件模型包。`mctool.ts fmbe-command` CLI 仅提取命令内的常量赋值，不能代替图形面板或目标客户端。

`fmbe_geometry.py` 处理中性三维几何和仿射矩阵，不是 FMBE 内核模拟器，也不编译模型。EX 提取器只从用户提供的本地 HTML 解析匹配前置；包内没有 HTML 输入且脚本不联网。`--fmbe` 静态审计列出可能的参数写入关系，不判断完整集合交集、控制器调度或实际渲染。生成器/预览/解析/静态审计通过都不能证明模型已在目标游戏正确运行。

## Molang 工作簿检索与重建

```text
python scripts/molang_query.py summary
python scripts/molang_query.py row 5
python scripts/molang_query.py symbol query.life_time --json
python scripts/molang_query.py animation bee --limit 5
python scripts/molang_query.py search wing --offset 0 --limit 5
python scripts/build_molang_catalog.py
```

查询工具仅需标准库；重建目录额外需要 `openpyxl`。`formula <id>` 输出完整原式，`row` / `symbol` 可用 `--full`，不要默认加载整个 JSON。目录保留原始单元格与合并继承上下文，按原始锚点统计公式；数学解释、名称推导、解析接受及模拟器实际运行路径分别登记。工具并不执行原版控制器。使用方式、来源疑点和单位边界见 [Molang 检索与解释](molang-expressions.md)。

## UI 与音效生成器

```text
python scripts/ui_audio.py self-test
python scripts/ui_audio.py bar --objective energy --maximum 100 --segments 10 --show-score
python scripts/ui_audio.py timeline --catalog-id audio-002 --objective fx_ok --default-volume 0.35
```

这两个生成器提供可编辑 UI/音效设计输出；语法、字体、客户端音色、多人接收和实际可见/可听仍按目标版本验收。具体设计实例只放在 [UI 与音效设计](ui-audio.md)。
