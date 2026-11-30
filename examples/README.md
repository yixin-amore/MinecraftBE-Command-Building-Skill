# Examples

示例按任务类型保留：命令链、FMBE、NXS、噪声地形、BDX、建筑、商店/菜单。
每个目录都是**结构与方法的样例**，不是可直接部署的游戏内容。

## 命令系统 / 教学 spec

| 目录 | 内容 | 入口 / 产物 |
|---|---|---|
| [toggle-lamp](toggle-lamp/) | 开关灯：T 翻转、`%=` 取模、并行分支、方块坐标与朝向 | `spec.json` + `plan.md` |
| [vending-machine](vending-machine/) | 自动售货机：条件流水线（all-or-nothing）、`hasitem`、`clear`、`c=1` | `spec.json` + `plan.md` |
| [arena-countdown](arena-countdown/) | 竞技场倒计时：repeat 秒时钟、计分板状态机、条件门 | `spec.json` + `plan.md` |
| [snowball-menu](snowball-menu/) | 雪球菜单三级 UI（网易 1.21.130） | `.spec.json` + `.bdx` + `ui-preview.png` |

## BDX / 建筑

| 目录 | 内容 | 入口 / 产物 |
|---|---|---|
| [bdx-generator](bdx-generator/) | 最小 BDX：3 个命令方块 | `demo.json` → `demo.bdx`（`scripts/bdxgen.py`） |
| [build-pipeline](build-pipeline/) | 建筑 plan → BDX 流水线 | `plan.json` → `build.bdx`（`scripts/buildgen.py`） |
| [arch-chapel](arch-chapel/) | 哥特小教堂：ArchBuilder 生成体素 + 三视图 + 回读 | `build_chapel.py` → `out/report.json` |
| [parliament-631](parliament-631/) | 国会大厦·石冠（631 深度立面） | `gen_parliament.py` + 三视图 + `import-report.md` |

## FMBE

| 目录 | 内容 | 入口 / 产物 |
|---|---|---|
| [fmbe-compiler](fmbe-compiler/) | FMBE 编译产物链 | `model.json` → `frames.json` → `model.bdx` + `readback.json` |
| [fmbe-player](fmbe-player/) | 6 部件 FMBE 1:1 玩家 | `fmbe-player.bdx` + 预览图 |
| [frostcrown-fmbe](frostcrown-fmbe/) | 霜冠·维丝佩拉：14 部件 FMBE + 隐形僵尸命中检测 | `build_frostcrown_fmbe.py` + 设计文档 + BDX |

## NXS

| 目录 | 内容 | 入口 / 产物 |
|---|---|---|
| [nxs-compiler](nxs-compiler/) | NXS 编译器环形样例 | `ring.json` → 模板/排程/回读 + `bench.py` |
| [nxs-program](nxs-program/) | NXS Program：空间程序（螺旋、玫瑰窗、轨道） | `demo.py` → `out/*.bdx` + `report.json` |

## 技术工程总演示 / 地形

| 目录 | 内容 | 入口 / 产物 |
|---|---|---|
| [mct-demo](mct-demo/) | DSL → spec → `.mcworld` / `.mcstructure` / `.bdx` 全链路 | `demo-spec.json` + `REPORT.md` + 语法报告 |
| [noise-terrain](noise-terrain/) | 值噪声 32×32 地形机（带邻域平滑） | `gen.py` / `sim.py` → `terrain.bdx` + `preview.png` |

## 使用方式

- 先读目录内的 `README.md` / `plan.md` / `design.md`；没有说明文件的目录以脚本和产物名为准。
- 示例用于说明结构和方法，不保证目标网易版本可直接导入；交付前按 [`../references/delivery.md`](../references/delivery.md) 做结构回读和实机验证。
- `out/`、`__pycache__/` 等是本地产物；重新生成前先确认不会覆盖你手改过的文件。
