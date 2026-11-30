# `.mcstructure`、BDX 与静态验收

本篇定义随包工具的交付合同，不定义玩法。二进制能生成/回读只证明文件层；命令解析、方块链时序、导入兼容和多人行为需要其他验证层。

## 选择格式

用户于 2026-11-28 确认其网易目标环境拒绝 `.mcpack`。向该环境交付时，不生成或依赖新建行为包；独立 `.mcstructure` 不得仅含外置 `function` 入口而把实际逻辑藏到包外。按用户选择交付结构、BDX 或纯命令。此限制只约束已确认的环境，不能外推为所有 Bedrock 平台的规则。

`.mcstructure` 是带方块调色板、方块状态和方块实体 NBT 的结构文件；适合命令方块/方块布局和结构导入器。BDX 是命令/放置操作流，工具写入 opcode 子集，并另写 manifest。保留用户指定格式；若需要两者，分别生成与验证。

通用结构构建器 `scripts/build_structure.py` 直接使用 JSON spec 写 `.mcstructure`，无需构造临时世界、行为包或 LevelDB。主要输入合同：

| 字段 | 含义 / 验证 |
|---|---|
| `target` | edition、来源/目标描述、`palette_version`、`command_version` 都要明确提供；生成器不猜发行版。 |
| `layout` | X/Y/Z 尺寸预算、蛇形行宽、链间距、源世界原点；预算为本项目配置，不自动代表引擎上限。 |
| `chains[]` | 唯一链 ID、链头模式/供电/延迟、命令序列、可选起点；第一命令为链头，后续为 chain block。 |
| 单命令对象 | 一行命令文本、条件位、延迟、名称、输出记录和首 tick 字段；未知字段拒绝。 |
| `button` | 可选安装物件；只服务结构布局，不包含逻辑安全证明。 |

构建器拒绝空链、重复 ID、越尺寸预算和位置冲突。其当前合同是独立线性链：不支持条件链头、背后成功源不是数组前项的条件转角，以及链尾接入另一条链。这是工具表示范围，不是 Bedrock 禁止有意侧向条件读取或合流；[分支链](branch-chains.md)需另有显式物理图合同，不能靠删除检查冒充支持。构建器不会替你添加初始化、时钟、局部清理、权限、HUD 或玩法事务。

## 结构文件核对

`scripts/structure_io.py` 实现 little-endian NBT 读写并保留 12 类 payload 类型。回读核对：

- 根 compound、结构尺寸、调色板项和两层 block index 长度/范围；
- `-1` 表示空索引，不可按 Python 负下标读取；
- 索引次序按工具合同为 `i=x*(sizeY*sizeZ)+y*sizeZ+z`；
- 命令方块 `facing_direction`、`conditional_bit`、方块实体 `conditionalMode`、`auto`、`ExecuteOnFirstTick`、`TickDelay` 等字段分别核对类型和值；
- command block 文本、坐标、链头/尾、朝向、延迟、条件位与 generator manifest 一致；
- 把 `palette_version` 与 block entity 的 command `Version` 分开读取；二者都不是单凭数值即可确认的 Bedrock/网易发行版本。

回读能证明文件中保存了什么，不证明结构方块/外部导入器会如何解释、游戏是否解析命令或方块是否按预期执行。世界坐标偏移、旋转、镜像、包含实体选项和相对坐标命令另做导入探针。

## 命令块几何

构建后按每个块的物理方向重建链：后继是否相邻、拐点方向是否正确、链首供电、末块是否意外连接其他链。条件位取决于该块朝向后方的成功状态，转弯处不一定对应“上一个逻辑执行块”。生成器的格式检查不取代人工回读与目标版本门测试。

结构尺寸、命令长度和性能限制由目标游戏、导入器和部署策略决定。工具的预算字段仅是构建保护；不得从未确认的“64×64×100”等约束推导通用规则。统计 command blocks 不等于 per-tick 调度负载。

## 工具调用

```text
python scripts/build_structure.py --example
python scripts/build_structure.py spec.json --out out/structure.mcstructure
python scripts/structure_io.py out/structure.mcstructure --json out/inspect.json
python scripts/command_audit.py spec.json --out out/spec-audit.json
python scripts/command_audit.py out/structure.mcstructure --out out/structure-audit.json
python scripts/command_audit.py out/structure.mcstructure --fmbe --out out/fmbe-audit.json
python scripts/bdx_io.py --help
```

`build_structure.py --example` 输出**schema 模板**，需填真实目标元数据和链输入；不可把模板未修改状态当作可导入工程。`command_audit.py` 是静态启发式检查：括号、JSON 片段、Java 痕迹、部分上下文/方向和可疑布局。0 errors 只表示未发现它识别的错误；逐项审 warnings 与未知项。

BDX 的 writer/reader 仅实现已列 opcode；拒绝未知 opcode 是能力边界，不代表外部文件损坏。压缩额外依赖 Python `brotli`。BDX 格式流本身不提供本工具 spec 中的全部目标版本说明，旁边的 manifest 必须与产物一并交付。

## 交付证据

保存输入 spec、工具/源码 revision、目标版本来源、生成输出 SHA-256、构建器 manifest、独立 NBT 回读、静态审计、离线模拟和实际游戏记录。任何修复后重新生成并重新回读；不要手工改 NBT 后沿用旧 report。最终交付清单区分：

1. 源码/spec 核对；
2. 二进制结构/BDX 回读；
3. 静态命令和几何审计；
4. 离线模拟/数学模型；
5. 目标游戏加载、命令执行、多人和性能实测。

没有 Minecraft 实测时明确写“未进游戏验证”，并列出依目标功能需要的最小探针；不得用更高层验证填补缺失层。
