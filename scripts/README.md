# Scripts

## 技术工程工具链

统一入口：

```bash
python3 scripts/mct.py list -q <主题>
python3 scripts/mct.py doctor
python3 scripts/mct.py run <工具ID> -- <参数>
```

主要工具：`mct.py`、`command_lookup.py`、`structure_io.py`、`build_structure.py`、`bdx_io.py`、`structure_graph.py`、`command_audit.py`、`molang_query.py`、`fmbe_geometry.py`、`nxs_geometry.py`。

## Legacy / building

旧命令 DSL、建筑构建、FMBE/NXS 编译脚本仍在根目录；使用前先读 [`../references/toolchain.md`](../references/toolchain.md)，不要把离线结果当作实机验证。

## Tests

```bash
python3 -m unittest discover -s scripts -p 'test_*.py'
```
