# 游戏内 UI 与音效

用于基岩版 / 网易版的聊天卡片、HUD、菜单、横幅、动态条与命令声音时间轴。主入口决定交付形式，本参考不规定命令区尺寸、每个效果最低方块数或固定音效层数。

资料来自附件 `bedrock-ui-sound-design (1).skill` 的 v3 文本，以及 `mctskill.v2.4.0.zip` 中的 `references/ui-design-system.md`。原附件的 100 条谱全部提取为 [audio-catalog.json](../assets/audio-catalog.json)，共 1742 个音符/声音事件；这是一份资料转录，未在游戏内试听。谱里的音量只给了角色范围，没有逐音定值，因此目录中 `volume:null` 表示需要配置。目录里的声音 ID 与粒子建议也须对照目标版本的候选集合验证。

## 选通道并分配写入者

| 通道 | 输出 | 用途 | 调度关系 |
|---|---|---|---|
| 聊天 | `tellraw` | 奖励、公告、购买结果、历史记录 | 限制重复刷屏，适合多行卡片 |
| 动作栏 | `titleraw … actionbar` | 常驻 HUD、交互提示、动作栏菜单 | 同一玩家同刻只让一个写入者负责 |
| 标题 / 副标题 | `titleraw … title/subtitle` | 地点名、阶段横幅、短提示 | 二者属于标题显示机制，协调内容和计时 |

**actionbar 与 title 是不同通道**，不能无条件声称横幅会覆盖动作栏。项目可为视觉留白暂停 HUD；这是设计选择，不是通道必然互盖。真正需要互斥的是同一玩家、同一输出通道上的多个 HUD、菜单或技能提示。可用每玩家 `ui_mode` 约定 `0=HUD、1=菜单、2=短提示`，所有动作栏写入者都检查它；计时器结束时恢复原模式，避免一个提示清掉另一个提示。

标题横幅可按 `title times → titleraw subtitle → titleraw title` 编排，实际持续时间和副标题布局在目标客户端校准。常驻动作栏的刷新频率按目标设备的消隐行为和实际变化速度选择，不把“必须每 tick 刷新”写成普遍事实。低频状态变化可限频刷新，避免几十条链竞争同一通道。

## rawtext 组件

文字、数值、玩家名分别放在节点中，由 JSON 库编码，不手拼长 JSON：

```mcfunction
execute as @a run titleraw @s actionbar {"rawtext":[{"text":"§b能量 §f"},{"score":{"name":"@s","objective":"energy"}},{"text":"§r"}]}
```

计分项先一次性创建，并为新玩家补 `scoreboard players add @a energy 0`。`score` 的 holder 使用 `@s`，外层逐玩家执行，避免在一条命令里把多个玩家的数值串在一起。固定全局数值可用明确的假玩家 holder。

配色、符号和宽度是可改的设计起点：同一子系统固定主题色；资源色保持一致；文字去掉颜色后仍可读；同一界面只选一种括号/竖条体系。较长界面用“标题 → 字段 → 操作提示”三段，行宽约 30 个全角字符只作初步排版预算。Unicode 块宽、扩展色码和换行偏移须在目标设备看过再定，不照搬旧项目的品牌签名。

常用组合：聊天购买卡片、动作栏“弹药 + 冷却”、选中项高亮菜单、升阶横幅、鉴定逐行揭示、蓄力条、结算字段。按信息量选组件，不为追求复杂度增加无用帧数。

## 动态条：普通分档先行

设计分值为 v、最大值 M、显示槽数 N，条的填充数采用：

```text
filled = floor(clamp(v,0,M) * N / M)
```

负值显示空条，超界显示满条；这只是显示钳制，不会改写业务计分。M 必须为正整数。对没有对应整数分值的空档，生成器会省去该档，因而 `M<N` 也不会产生重叠或永远不命中的命令。

默认用互斥的 `execute if score … matches` 分档，普通 rawtext 显示条和独立 score 节点：

```mcfunction
execute as @a at @s if score @s hp matches ..9 run titleraw @s actionbar {"rawtext":[{"text":"§8▱▱▱▱▱▱▱▱▱▱§r"}]}
execute as @a at @s if score @s hp matches 10..19 run titleraw @s actionbar {"rawtext":[{"text":"§a▰§8▱▱▱▱▱▱▱▱▱§r"}]}
```

上面只展示两档语法；完整覆盖范围由脚本生成，每个 v 恰好命中一档。若多个界面共享动作栏，在外层玩家选择器增加项目约定的可见状态，保持唯一写入者。

## 可选的 `%%N` 优化

旧资料利用 `translate` 参数展开和未命中 selector 的表现，使多个状态压进一条命令。它可能受到版本、文本展开、嵌套或字体行为影响，**只作为在目标版本校准后的优化**。离线模型能证明我们构造的索引一致，不能证明游戏按这个模型渲染；没有实机证据时保留普通 execute 分档。

条件块的传统形状：

```json
{"rawtext":[{"translate":"%%2","with":{"rawtext":[{"selector":"@s[scores={ready=1}]"},{"text":"§a就绪"}]}},{"text":""}]}
```

分档优化把累进 `..cap` 选择器和候选文本放进 `with.rawtext`；少于等于 8 个候选一层，更多时把最后候选换为下一层。随包脚本使用无界的 `@s` 作为末尾哨兵，避免旧模板 `..99999` 在大分数时失效；该变体同样需要目标版本校准。保留尾部空文本兜底；动态文字和分数拆成独立节点。

Python 必须输出字面双百分号：

```python
marker = "%%" + str(n)
```

不要写 `"%%%d" % n`，它会产生单百分号 `%9`。JSON 序列化不会吞掉 `%%`；生成文件还要检查实际文本，而不是只看 Python 源码。

## 音效：音高、层次与节奏

基岩版命令骨架：

```text
playsound <sound> <players> ~ ~ ~ <volume> <pitch> [minimumVolume]
pitch = 2^(semitones/12)
```

`0` 半音为 pitch 1，`+12` 为 2，`−12` 为 0.5。脚本按公式计算，不手填近似音高。不同音色在目标客户端的可用音高、音量和衰减行为需试听，不把旧资料的 `[-18,+12]` 当普遍合法范围，也不擅自把旋律自动折回八度。

按事件需要选择主音、低音、打击、和声、余响：轻点击可很短，重击可加低频，奖励可用上行动机，取消可下行，错误可用短小的不协和音程。没有“每次必须四层”“每个效果至少 20 块”或“补够约 30 块”的规则。旧目录里为凑目标数量补出的尾音也可以删；保留事件辨识度、空间信息与实际性能预算即可。

同刻叠层负责音色厚度，错开 1–3 刻可让起音更清楚，余响可晚几刻且降低音量。这些是可选参数，不是固定定律。`volume_cap` 是同一播放者同一刻的参数和上限，不能当作声压或混音响度保证；听感还受音色、距离和重复触发影响。

玩家私有 UI 声，使用逐玩家循环中的 `playsound … @s`。不要在 `execute as @a` 中再无意广播给 `@a`，否则每个触发玩家会重复向全体播放。空间战斗声若要让附近的人听见，应单独定义事件源和听众，检查多人同时触发的次数；随包脚本默认生成每玩家私有时间轴。`minimumVolume` 需要时才配置，不能把它当作普通音量的别名。

## 时间轴顺序

触发把每玩家计时器从 0 置为 1，运行顺序必须是：

1. 检查当前 tick 的所有事件，输出声音/UI/粒子。
2. 所有事件之后，把活动计时器加 1。
3. 若已超过末帧，则置 0。

单帧效果也按此顺序，确保第 1 帧播放后再复位。触发、事件和尾部递增放在顺序明确的同一功能链，或显式保证调度顺序；不要把递增随意放在另一条独立循环链。防重入默认只在 `timer=0` 时触发；若设计为重启或排队，应明确替换策略。

## 生成脚本

[ui_audio.py](../scripts/ui_audio.py) 只依赖标准库，输出 JSON，包括 `setup_once`、`ensure_player_scores`、有序 `commands`。它采用短 ASCII 计分项作为辅助工具的输入约定，不是对 Bedrock 所有可用计分名的断言。

```sh
python scripts/ui_audio.py bar --objective hp --maximum 100 --segments 10 --show-score
python scripts/ui_audio.py bar --objective hp --maximum 100 --segments 10 --mode translate
python scripts/ui_audio.py timeline --catalog-id audio-002 --objective fx_ok --default-volume 0.35
python scripts/ui_audio.py bar --fixture bar.json
python scripts/ui_audio.py timeline --fixture sound.json
python scripts/ui_audio.py self-test
```

条的 fixture：

```json
{"objective":"energy","maximum":100,"segments":10,"mode":"fallback","players":"@a[scores={ui_mode=0}]","channel":"actionbar","prefix":"§b能量 ","suffix":"§r","show_score":true}
```

时间轴 fixture：

```json
{
  "objective":"fx_ok",
  "players":"@a",
  "default_volume":0.5,
  "events":[
    {"tick":1,"sound":"note.pling","volume":0.6,"semitones":0,"layer":"melody"},
    {"tick":3,"sound":"note.pling","volume":0.6,"semitones":7,"layer":"melody"},
    {"tick":5,"sound":"note.bell","volume":0.35,"semitones":12,"layer":"tail"}
  ],
  "mix":{"volume_scale":0.8,"volume_cap":1.5,"same_sound_stagger":1,"layer_gains":{"tail":0.6},"layer_offsets":{"tail":2}}
}
```

`mix` 默认不自动封顶、不改错拍、不移层；显式配置才改变谱。可以用 `catalog_id` 代替 `events`，例如 `audio-001`，并通过 `default_volume` 填补原谱未给的逐音音量。目录不预设 layer；要单独调某层，可复制所需事件到 fixture 并标注 `layer`。

脚本拒绝空时间轴、零/负帧号、负音量、非法标识符、非有限参数，以及同时给 pitch 和 semitones 的事件。每个事件的声音 ID 只做标识符形状检查，版本候选核对由交付时的语法/数据检查负责。音效目录的粒子与震屏只是建议数据，脚本不会自动生成未经版本核验的附加命令。

## 验证重点

自测覆盖空/中/满条、负数与超界、最大值小于槽数、嵌套分档、字面 `%%`、单帧与末帧、私有 `@s` 接收、音高公式和可配错拍/封顶。再在目标客户端看文字宽度、标题计时、`%%N` 展开和多人归属，试听音色及音量。离线通过不得改写为已在游戏内验收。
