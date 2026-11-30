# MCT 5.0 全量工具包

完整工具与源码放在文件中，入口保持简短。按任务找工具，再读取对应协议和源码；工具登记、来源、证据层级与实际执行结果分别记录。

## 一个入口

以下相对路径以包根目录为基准；使用绝对脚本路径时可从任意目录调用。

```text
python scripts/mct.py list
python scripts/mct.py list -q Molang --offset 0 --limit 5 --json
python scripts/mct.py doctor --json
python scripts/mct.py run syntax -- "execute as @a at @s run say probe"
python scripts/mct.py run knowledge-query -- search "conditional" --scope source --limit 5 --json
python scripts/mct.py run structure-graph -- path/to/file.mcstructure --json path/to/graph.json
python scripts/mct.py run artifact-inspect -- path/to/file.bdx
python scripts/mct.py run verify-toolkit -- --mode full --out path/to/report.json --logs path/to/logs
```

`list` 的 ID、参数、依赖与能力以 [tool-catalog.json](../assets/tool-catalog.json) 为准。`run` 保留调用者工作目录，所以输入/输出相对路径仍相对于调用者。Python 工具使用当前解释器；Node 工具可通过 `--node EXE` 或环境变量 `MCT_NODE` 指定单个可执行文件。不会自动安装依赖或下载运行时。

## 能力与选择

| 任务 | 工具组 | 读取依据 |
|---|---|---|
| 查语法、解析完整命令、检查实现覆盖 | command-lookup、syntax、command-audit | [工具链](toolchain.md)：快照资料、语法接受和离线执行器各有边界 |
| 场景执行与调度测试 | simulate、分支链回归 | [分支链](branch-chains.md)：即时链与真实 tick 调度分开 |
| NX 树与空间算法 | nxs、nxs-geometry、NXS 数学工具 | [NXS 方法](nxs-methods.md)：数学结果不证明游戏坐标/性能 |
| Molang 逐行/符号/公式与子集求值 | molang-query、molang、catalog builder | [表达式目录](molang-expressions.md)：原式、解释、求值分别保留 |
| FMBE 参数、几何与前置提取 | fmbe-command、fmbe-geometry、extract-ex-prelude | [FMBE](fmbe-core.md) 与 [EX](fmbe-ex.md)：无通用网格/骨骼端到端编译器 |
| 构建、NBT 回读、BDX 与 DSL 转换 | build-structure、structure-io、bdx-io、artifact-inspect、artifact-to-mcsim | [交付](delivery.md)：typed NBT 与模拟器文件模型不等价 |
| 物理连线与条件成功源 | structure-graph | [拓扑](structure-graph.md)：传播边和物理后方条件边分开，不自动修图 |
| 找证据与源码位置 | knowledge-query | literal 默认、分页、包内真实行列，不把检索摘要当执行证明 |
| HUD、rawtext 与声音时间轴 | ui-audio | [UI/音效](ui-audio.md)：允许具体设计，仍需客户端试听/查看 |
| 可复现整包验证 | verify-toolkit、skill-selfcheck | 离线报告和日志；不是每个小任务都必须运行全套 |

`artifact-to-mcsim` 默认省略实体，显式请求实体时仍不恢复玩家状态；转换后有 DSL 诊断返回 2，普通失败返回 1。默认不覆盖文件，即使 `--force` 也拒绝覆盖输入及其硬链接/真实路径别名。转换采用固定上游文件模型，不承诺无损 NBT 编辑。

## 完整源码与离线依赖

`tools/mc-command-sim/vendor/` 包含固定提交的命令引擎、DSL、选择器/分数/库存/调度、NBT/BDX、Molang、NX/FMBE 等插件、React/Electron 应用源码、构建配置、测试和中性夹具。原路径与包内路径的逐文件 SHA-256 对照见 [源码映射](../assets/upstream-source-map.json)，许可和应用启动限制见 [上游说明](../tools/mc-command-sim/UPSTREAM.md)。上游 `AGENTS.md` 和 README 作为 `.source.txt` 保存原文，不作为此 Skill 的活跃指令。

Node 24+ 可直接运行随包 TypeScript CLI；没有捆绑 Node、Python 或 Electron 本体。React 编辑器需要 Electron bridge，不能把 `index.html` 当普通网页直接打开。应用源码齐备不等于已经编译 GUI。

`dependencies/` 提供固定版本 wheel、哈希和许可。标准库工具与 Node CLI 不需要这些 Python wheel；Python BDX 压缩需要 Brotli，重建 XLSX 目录需要 openpyxl 和 et_xmlfile。具体适用平台、离线安装及来源见[依赖说明](../dependencies/README.md)。当前 Brotli wheel 仅适配 CPython 3.12 / Windows x64，其他环境可用 Node BDX 入口或自行准备匹配的依赖；不要把一个平台的 wheel 当跨平台运行时。

## 选择验证规模

- `quick`：包完整性、Python 回归、Node 本地工具测试。
- `full`：上述内容，Node 改为全部上游与本地测试，并运行 FMBE、NXS、UI/音效自测。
- 报告包括逐步退出码、耗时和输出尾部；`--logs` 保留完整日志。缺少 Node 24+ 会明确失败，不会把跳过写成通过。

报告固定为 `OFFLINE`、`in_game=not_run`。入口不会验证真实抛竿 owner、Minecraft 碰撞/伤害、客户端动画、多人实机安全或实际 tick 性能；这些仍按目标环境验收。第三方摘录和用户工作簿的既有来源/许可限制保留在 manifest，不因打包升级而变为已授权公开发布。
