# 40 · 命令模拟器桥（MC Command Simulator）

> 外部工具：[guantou-guantou/Minecraft-Command-Simulator](https://github.com/guantou-guantou/Minecraft-Command-Simulator)（MIT，TypeScript/Node，v0.8.1）。
> 定位：在 `lint_commands.py` / `check_chain_break.py` 之后，补一层**离线行为验证**；它不是真机替代品，也不替代本 skill 的 DSL/CBC 引擎。
> 当前不把模拟器或其 Node 运行时打进 worker 镜像；在开发机/CI 上使用。

## 1. 它能补什么

| 我们已有 | 模拟器补的 |
|---|---|
| 命令语法白名单、JSON/音效/粒子检查 | 选择器、`execute`、维度换算、计分板、`ride`、FMBE/Molang 的**实际执行结果** |
| `chain_lint` 检查链布局/断链 | 命令方块按 tick 执行、conditional、`maxcommandchainlength`、单步/性能 |
| 手工真机回读 | `test` 断言、`run --json`、可接 CI 的退出码 |
| BDX/结构生成 | 结构/BDX 导入导出、结构→脚本、命令链 3D 图（GUI） |

它**不能**替代：网易真机行为、客户端渲染、资源包效果、反作弊/账号/租赁服导入。

## 2. 安装（外部，不 vendored）

要求：Node.js 22+（本机已验证 Node 26）。

```bash
git clone https://github.com/guantou-guantou/Minecraft-Command-Simulator
cd Minecraft-Command-Simulator
git checkout v0.8.1        # 或固定 commit
npm ci --ignore-scripts    # 跳过 Electron 二进制下载，CLI 不需要 GUI
npm run cli:build          # 生成 dist-cli/mcsim.mjs
export MCSIM_BIN="$PWD/dist-cli/mcsim.mjs"
```

> 只做命令验证时不要用桌面版；Windows 安装包、Electron、资源包预览都不是 CI 需要的。

## 3. CLI

```bash
node "$MCSIM_BIN" check  file.mcsim --json   # 只检查，不执行
node "$MCSIM_BIN" run    file.mcsim --ticks 200 --json
node "$MCSIM_BIN" test   file.mcsim --json   # 跑 test 块
node "$MCSIM_BIN" export file.mcsim --format commands
```

退出码：`0` 正常，`1` 有诊断/命令错误/测试失败，`2` 用法或文件错误。

本 skill 的薄封装：

```bash
python3 scripts/mcsim_bridge.py check examples/mcsim/smoke.mcsim
MCSIM_BIN=/path/to/dist-cli/mcsim.mjs \
  python3 scripts/mcsim_bridge.py test examples/mcsim/smoke.mcsim
```

封装只负责定位 CLI、透传参数和退出码；**不做 spec.json → .mcsim 的自动转换**（后续可加）。

## 4. 最小 `.mcsim` 样例

`examples/mcsim/smoke.mcsim`：

```text
pos = (0, 0, 0)
ent(type=armor_stand, position=pos, name=subject)
/scoreboard objectives add smoke dummy
/scoreboard players set @e[name=subject] smoke 1
/execute as @e[name=subject] at @s run say SMOKE_OK
```

先跑 `check`，再跑 `run --ticks 20`，确认：

- 没有解析/命令错误；
- 聊天输出包含 `SMOKE_OK`；
- 计分板 `smoke` 为 1。

`test` 块的写法、断言和批量运行见上游 `docs/语法教学.md` 第 7 章；不同版本的测试语法可能变化，按固定版本使用。

## 5. 接到现有流水线

```text
cbc.py / build_pipeline.py
  → lint_commands.py        （静态：语法/JSON/音效/粒子）
  → check_chain_break.py    （链布局/断链）
  → mcsim check             （解析/命令错误）
  → mcsim run --ticks N     （tick 行为/输出）
  → mcsim test              （断言）
  → 真机回读                 （最终验收）
```

建议：

1. 先只把 `check` 接进 CI；零行为假设，收益最快。
2. 再给每个核心链写 1~3 条 `test` 断言（入口触发、条件跳过、计分板结果）。
3. 每条结论标证据等级：`simulated` / `syntax` / `real-device`；模拟通过不等于真机通过。
4. 版本固定：上游 `@minecraft/vanilla-data` 是 1.26.60，本 skill 目标是网易 1.21.130；跨版本结论必须复核。

## 6. 已知边界（别踩）

- 不是全量游戏模拟：每条命令标注“完整模拟 / 只检查并记录 / 仅语法”，以 `check` 输出为准。
- 上游路线图明确：**自闭链/原地刷新暂不支持**；`structure load` 对 `structure_void` 的行为与真机可能不同。
- 资源包/场景/FMBE 视觉预览需要你自备基岩版资源包；它不分发 Mojang/网易资源。
- 租赁服导入器要登录网易账号、有 ToS/风控风险；**AuroraBot 不接这个功能**。
- 上游项目较新（0.8.x），API/DSL 可能变；固定 tag/commit，升级先跑回归。

## 7. 许可

上游是 **MIT**。本 skill 不复制其代码；如果以后把 `dist-cli/mcsim.mjs` 或源码放进仓库，必须保留上游 MIT LICENSE 和版权声明，并在 `THIRD-PARTY-NOTICES` 中列出。MIT 部分不能被本 skill 的 PolyForm 条款重新限制。

## 8. 和真机方案的关系

- 模拟器用于**开发期行为预检**；
- Android/租赁服 ADB 采集用于**真机证据**；
- 两者冲突时以真机为准，并把差异写进 `references/versions/netease-1.21.130.md`。
