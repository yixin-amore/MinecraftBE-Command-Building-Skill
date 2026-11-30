# Molang：检索、作用解释与验证边界

按当前问题检索，不把整个目录加载进上下文。用户工作簿原件保存在 `assets/molang-expression-source.xlsx`；完整原文、单元格来源、符号释义与公式分析在 `assets/molang-expression-catalog.json`。这是动画研究资料，不是可直接部署的玩法实例或官方完整语言规范。

## 先查什么

从 Skill 根目录调用，普通检索仅需 Python 标准库：

```text
python scripts/molang_query.py summary
python scripts/molang_query.py row 5
python scripts/molang_query.py symbol query.life_time
python scripts/molang_query.py search wing --limit 5
python scripts/molang_query.py animation bee --limit 5
python scripts/molang_query.py --help
```

用返回的公式 ID 调用 `formula <id>`，读取完整原式与分析；默认检索分页，使用 `--offset` / `--limit` 控制范围。需要程序读取时用 `--json`，其他目录文件用 `--catalog`。行查询可用 `--full`。ID 不存在或参数非法时返回失败，不会悄悄取第一项代替。

## 来源和计数

- 源表 `molang` 含 1,160 条数据行：query 533 行、variable 627 行，独立名称分别为 50 和 257 个。
- 原始非空 position / rotation 公式锚点共 745 个；跨通道原文 565 种，按通道分别分组为 566 组。公式去重保留原文，不自动修复拼写或归一化运算。
- 表中有 1,049 个合并区域。续行继承动画 ID、骨骼与公式上下文，不能把空白单元格当作没有上下文，也不能重复计入公式锚点。
- `raw_cells` 和 `expressions` 保存直接读出的值；`resolved_context` 另列继承值、`source_cell`、`merged_range` 及是否继承。每行通过 `formula_instance_ids` / `formula_ids` 指向相关锚点与公式组。

例如查询第 5 行会追到动画 `C4:C22`、骨骼 `D4:D6` 以及位移公式 `E4:E6` 的锚点；这是来源关系，不代表查询工具执行了动画。公式 ID 依据通道与原文计算，调整记录顺序不会改变 ID。

## 如何理解每个符号和公式

符号索引区分查询输入、动画变量和按名称推导的参数族。查询的含义、参数和单位依赖目标 Bedrock 版本；控制器变量的名字不等于官方固定接口。变量释义中的名称推导会标注依据，上游赋值未查明时保持未知，不能擅自补成引擎内建状态。

公式分析先列输入依赖与局部别名，再列 position / rotation 的各轴表达式、条件、周期项、插值、钳位及可提取的振幅、基线和角频率。能静态推导的数学关系与未知控制器语义分开：

- `sin/cos` 按真正函数调用识别；变量名含 sin/cos 或 `is_using_bow` 不表示公式计算了三角函数。
- 按 Molang 三角函数的角度约定解释周期项；从角频率换算周期还需确认自变量是否为秒、位移或归一化进度。
- position 是模型变换通道，不能直接等同于世界方块坐标；rotation 的轴序、父变换和混合层需结合模型。单轴振幅不能推出完整模型运动范围。
- `this` 依赖当前骨骼通道上下文；不能当作世界坐标、最终叠加结果或服务器实体位置。
- 向量、关键帧对象和裸函数写法来自表格的动画摘录；不等于 MCSim 支持该数据格式，也不能直接粘进命令字符串。

每个公式均保留分析与限制；静态无法展开的部分仍返回完整原式与依赖，不用泛化的一句“产生动画”代替，也不把未知内容伪装成已验证行为。

## 模拟器能力必须分开看

`parser_accepts` 表示固定版本解析器是否接受对应符号形式；`runtime_behavior` 表示实际求值路径。二者都不是目标游戏兼容保证。依据为随包 `tools/mc-command-sim/vendor/src/engine/molang.ts`、`molang-commands.ts` 与 `mctool.ts`：

| 输入 | 随包运行时行为 | 限制 |
|---|---|---|
| `life_time` | 实体动画上下文为出生后 tick 差除以 20；独立 CLI 为传入 tick 除以 20 | 两个调用入口的时间原点不同 |
| `anim_time` | 当前 tick 与动画起始 tick 差除以 20 | 不模拟游戏控制器的完整生命周期 |
| `position(axis)` | 读取传入实体/测试位置，并按实现处理轴索引 | 不是客户端骨骼位置 |
| `is_alive` | 固定返回 1 | 不模拟死亡状态 |
| `is_baby` | 解析器接受，运行时走未实现查询的默认 0 | 0 不能解读为已检测“成年” |
| 其他未接受的查询 | 解析阶段拒绝 | 不能靠传入变量补齐引擎查询 |
| `variable.*` | 用户赋值槽；初始化和生命周期由脚本决定 | 不会自动产生原版控制器变量 |

数学函数、查询调用、表格局部别名和可疑调用分别计数；同时记录真实调用次数与涉及的公式实例数，不能把这两种统计混用。固定前缀转换也不能使未知查询自动受支持。

## 源表疑点与重建

保留并标记第 2 行重复 `q1` 赋值、若干 `q(...)` 局部别名、150/153 行的 `returnlerp`、对象/关键帧数组，以及 `=  =`、`! =` 等格式化空格。检查原控制器及目标版本后再决定修复；目录不会自动修改源表。

重新导入工作簿时运行 `python scripts/build_molang_catalog.py`，仅此步骤额外需要 `openpyxl`。指定其他输入时，来源记录必须计算实际输入文件的 SHA-256；输出与包内副本只有哈希一致时才登记为同一来源。修改目录后同步更新 manifest 的负载哈希，再运行包自检和 Molang 回归。

数学分析、语法接受、离线求值、动画表现和多人实机结果分别记录。工具没有读取完整原版控制器与资源，不能据“每行有分析”声称每个表达式的真实动画效果均已验证。
