# 通用物理命令图：STATIC 合同

`scripts/structure_graph.py` 接受未压缩 little-endian `.mcstructure` 或明确节点图 `.json`。依赖仅为 Python 标准库及随包 `structure_io.py`、`command_audit.py`；不改结构，不运行命令或模拟 GAME。

```text
python scripts/structure_graph.py INPUT --json REPORT.json
python scripts/structure_graph.py INPUT --out REPORT.json
python scripts/structure_graph.py INPUT --json -
python scripts/structure_graph.py --schema
python -m unittest discover -s scripts -p test_structure_graph.py
```

省略 `--json` 时完整报告输出到 stdout；文件输出时 stdout 是摘要。`--out` 是 `--json` 的同义参数。输入错误返回 1，复核项返回 0。拒绝输出覆盖输入。报告记录源文件字节 SHA-256，证据层固定为 `STATIC`，`in_game`、`simulation` 均为 `not_run`。

JSON 根对象 `schema` 可省略或为 `mct.structure-graph.v1`，`nodes` 是必填数组，允许 0 节点。每个节点必填 `pos:[整数,整数,整数]`、`facing:0..5`（也接受 down/up/north/south/west/east）、`mode:impulse|repeat|chain`、`conditional:布尔`、`command:字符串`。方向编号为 0 下、1 上、2 北、3 南、4 西、5 东。可选 `id` 为唯一非空字符串；省略时按 `x,y,z` 生成。重复位置或 ID、重复 JSON 键、非有限 JSON 数值、显式输入边均拒绝。

可选节点元数据 `auto`、`powered`、`execute_on_first_tick`、`track_output` 为布尔或 null，`delay` 为非负整数或 null；缺失保留为未知，列入 `missing_metadata`。节点和根对象支持 `metadata`，其他未知字段保留在 `metadata.input_extra`，不解释为控制边。`.mcstructure` 通过现有 NBT 校验器回读；缺必需 Command/方块方向等字段会明确失败，不补 NBT。源世界原点、根元数据、命令块 states、palette_version 和全部 block_entity 值尽量保留；不复制原始块索引、非命令块记录或 NBT 数值位宽。报告独立列出可选 NBT 缺失和 conditional_bit/conditionalMode 分歧。

传播候选边为 `b + facing` 且目标必须是 chain；条件依赖为该条件块自己的 `b - facing`，两种边分别输出。条件 repeat/impulse 仍是独立入口候选；转角或侧读不判非法，记录 review。空命令按非业务连接器记账，其成功状态未知。没有内部成功源、从内部 impulse/repeat 入口不可达的 chain 也是 review，外部/动态来源仍可能存在。

输出包含传播停止点、条件源、入口、不可达节点、合流、全部 SCC 与环、直接或 `run` 命令位置的 `setblock`/`clone` 动态点。旧 execute 等模糊词法候选另留复核记录；间接函数、别名与运行时目标不展开。SCC、可达性和每入口不同节点潜在访问数使用迭代算法，避免递归深度，并共享 SCC 结果处理长公共尾部。

静态预算分别统计入口、命令块、非空命令、空连接器、文本字节、不同可达节点、选择器出现次数、execute 命令与动态写入点。每入口潜在访问数忽略供电、条件、延迟和调度；不是执行次数。选择器/上下文展开、每 tick 执行量、耗时和动态改图后的可达性均未知。保存的 SuccessCount 等仅为源元数据，不作为当前成功事实；静态闭环也不证明游戏无限执行。未进游戏验证。
