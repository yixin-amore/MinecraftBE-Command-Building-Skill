# Scripts

## 技术工程工具链

统一入口：

```bash
python3 scripts/mct.py list -q <主题>
python3 scripts/mct.py doctor
python3 scripts/mct.py run <工具ID> -- <参数>
```

主要工具：`mct.py`、`command_lookup.py`、`structure_io.py`、`build_structure.py`、`bdx_io.py`、`structure_graph.py`、`command_audit.py`、`molang_query.py`、`fmbe_geometry.py`、`nxs_geometry.py`。

`command-lookup` 依赖本地可选的 CHelper 快照（`assets/syntax/chelper-snapshot.json.gz`）。
快照缺失时 `doctor` 报告 `missing_optional_data`，其余工具照常可用；详见
[`../assets/README.md`](../assets/README.md)。

## Legacy / building

旧命令 DSL、建筑构建、FMBE/NXS 编译脚本仍在根目录；使用前先读 [`../references/toolchain.md`](../references/toolchain.md)，不要把离线结果当作实机验证。
这些脚本没有编入 `assets/tool-catalog.json`，需要按 `references/` 中的说明直接调用。

## 维护

修改 `manifest.json` 里登记的脚本或资产后，需要同步哈希：

```bash
python3 scripts/refresh_manifest_hashes.py --check    # 只报告
python3 scripts/refresh_manifest_hashes.py --update   # 重写 manifest.json
```

`--update` 只改已存在文件的实际哈希，缺失文件保持原值；可选本地数据缺失属正常状态。
更新后运行 `python3 scripts/skill_selfcheck.py .` 确认。

## Tests

```bash
python3 -m unittest discover -s scripts -p 'test_*.py'
```
