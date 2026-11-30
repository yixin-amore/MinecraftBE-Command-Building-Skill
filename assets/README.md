# Assets

| 目录/文件 | 用途 | 是否随包分发 |
|---|---|---|
| `tool-catalog.json` | MCT 工具目录（`mct.py list/doctor/run` 的数据源） | 是 |
| `fmbe-kernels/` | FMBE 命令核与来源记录 | 是 |
| `syntax/provenance.json` | CHelper 语法快照的来源、版本与变换记录 | 是 |
| `syntax/chelper-snapshot.json.gz` | CHelper 语法快照，`command-lookup` 的数据源 | **否**，仅本地可选数据 |
| `molang-*` | Molang 目录、来源、证据 | 是 |
| `nxs-*` | NXS 研究证据、视频语料、极大位移证据 | 是 |
| `audio-catalog.json` | UI/音效目录 | 是 |
| `building-brief.template.md` / `interior-brief.template.md` | 建筑/内饰 brief 模板 | 是 |
| `chain-spec.schema.json` | 命令链 spec schema | 是 |
| `upstream-source-map.json` | 上游 MCSim 源码映射 | 是 |
| `branch-chain-*.json` | 分支链/调度器研究证据 | 是 |
| `server-design-video-evidence.json` | 服务器设计视频观察记录 | 是 |

## 本地可选数据

CHelper 快照来自协作者提供的压缩包，**来源未声明可再分发许可**，因此：

- `syntax/provenance.json` 随包提交，记录来源、SHA-256 和变换方式；
- `syntax/chelper-snapshot.json.gz` 由 `.gitignore` 排除，只留在本地；
- 快照缺失时，`command-lookup` 报告 `missing_optional_data`，其他工具不受影响；
  `skill_selfcheck.py` 只在文件存在时校验其哈希；
- 需要完整命令资料查询时，从本地原始 skill 包恢复该文件，不要从不可信来源补文件。

资产是证据/模板，不是可直接部署的实机保证。
