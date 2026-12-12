# 40 · 外部 mcsim 调用契约

> 外部工具：`guantou-guantou/Minecraft-Command-Simulator`（MIT）。
> 只在宿主机已配置 `MCSIM_BIN` / PATH 有 `mcsim` 时使用；**不在 worker 内安装 Node 或下载仓库**。

## 何时调用

- `lint_commands.py`、`check_chain_break.py` 已通过；
- 需要验证选择器、`execute`、计分板、`ride`、FMBE/Molang 或命令方块 tick 行为；
- `MCSIM_BIN` 存在，或 `command -v mcsim` 成功。

工具不存在时：跳过并标 `simulator unavailable`，不要因此阻塞交付，也不要在会话里执行 `npm install`。

## 命令

```bash
python3 scripts/mcsim_bridge.py check  <file.mcsim>
python3 scripts/mcsim_bridge.py run    <file.mcsim> --ticks 200
python3 scripts/mcsim_bridge.py test   <file.mcsim>
MCSIM_BIN=/path/to/dist-cli/mcsim.mjs python3 scripts/mcsim_bridge.py check <file.mcsim>
```

等价直接调用：

```bash
node "$MCSIM_BIN" check <file.mcsim> --json
node "$MCSIM_BIN" run   <file.mcsim> --ticks 200 --json
node "$MCSIM_BIN" test  <file.mcsim> --json
```

## 输入

只接受 `.mcsim`。**不自动把 `spec.json` 转成 `.mcsim`**；需要行为验证时，写一个最小场景：

```text
pos = (0, 0, 0)
ent(type=armor_stand, position=pos, name=subject)
/scoreboard objectives add smoke dummy
/scoreboard players set @e[name=subject] smoke 1
/execute as @e[name=subject] at @s run say SMOKE_OK
```

## 判定

| 退出码 | 含义 | 动作 |
|---|---|---|
| 0 | 检查/运行/测试通过 | 可继续；标 `simulated`，不是 `real-device` |
| 1 | 诊断、命令错误或测试失败 | 读第一条 diagnostic，改 `.mcsim`/命令后重跑 |
| 2 | 用法或文件错误 | 修参数/路径，不要当游戏行为失败 |
| 3 | mcsim 不可用 | 跳过，标 `simulator unavailable` |

`--json` 用于取结构化诊断；没有 JSON 时以退出码为准。

## 覆盖边界

- 每条命令有支持等级：完整模拟 / 只检查并记录 / 仅语法；以 `check` 输出为准。
- 自闭链/原地刷新、`structure load` 的 `structure_void` 行为存在已知差异。
- 上游数据是 1.26.60，本 skill 目标是网易 1.21.130；跨版本结论一律标 `unverified`。
- 模拟通过不等于网易真机通过；真机行为、客户端渲染、资源包、反作弊/账号/租赁服导入都不在覆盖内。

## 禁止

- 不调用租赁服导入器。
- 不复制/分发上游代码、资源包或客户端资源；只把本文件与 `scripts/mcsim_bridge.py` 当作调用契约。
- 不因模拟通过就删除 `references/versions/netease-1.21.130.md` 里的未验证标记。
