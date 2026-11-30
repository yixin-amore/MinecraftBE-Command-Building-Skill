# 可选 Python 依赖

MCT 的多数检查、查询和几何工具只用 Python 标准库。这里附带三个现有 wheel，供需要 Python BDX 压缩或从原始 XLSX 重建 Molang 目录时离线安装；不包含 Python 解释器。轮包名称、大小、SHA-256、兼容标签与许可来源见 [wheel-manifest.json](wheel-manifest.json)，完整许可与 METADATA 见 [第三方说明](THIRD-PARTY-NOTICES.md)。

全部命令入口与功能范围见[全量工具说明](../references/full-toolkit.md)。本轮发布准备从 PyPI 下载这些固定版本轮包；[原始下载日志](download.log)记录了轮包名称、下载和保存操作，未记录具体文件 URL 或索引 URL。PyPI 来源按本轮发布准备记录登记，原始下载 URL 未独立记录。

|依赖|用途|本包轮包的兼容范围|
|---|---|---|
|Brotli 1.1.0|Python BDX Brotli 压缩/解压|CPython 3.12、Windows AMD64；其他系统或 Python 版本不能使用此二进制轮包|
|openpyxl 3.1.5|从 XLSX 重建 Molang 目录|Python 3.8+，纯 Python 通用轮包|
|et_xmlfile 2.0.0|openpyxl 所需的 XML 写入组件|Python 3.8+，纯 Python 通用轮包|

MCT 自身仍要求 Python 3.10+。查询已经打包的 Molang JSON 不需要 openpyxl。Node.js 的 `artifacts.ts` 使用内置 Brotli，不需要 Python Brotli 包。

## 离线安装到独立目录

在解压后的 `mctskill` 目录打开 PowerShell。下面的命令从本包轮包安装到临时目录，不修改全局 Python 环境：

```powershell
$mctRoot = (Resolve-Path .).Path
$mctDeps = Join-Path $env:TEMP 'mct-python-deps'
python -m pip install --no-index --no-cache-dir --only-binary=:all: --require-hashes --no-compile --find-links (Join-Path $mctRoot 'dependencies/wheels') --target $mctDeps -r (Join-Path $mctRoot 'dependencies/requirements.txt')
```

完整 `requirements.txt` 要求 **CPython 3.12、Windows AMD64**。其他平台只需要表格重建功能时，把最后的文件名改为 `requirements-openpyxl.txt`。只安装本包二进制 Brotli 时使用 `requirements-brotli-cp312-win_amd64.txt`。三个清单均锁定版本与 SHA-256；`--no-index` 禁止索引下载，`--require-hashes` 拒绝不匹配轮包。

使用独立目录中的依赖时，为当前 PowerShell 会话设置模块路径，再运行工具：

```powershell
$env:PYTHONPATH = $mctDeps
python scripts/mct.py doctor
```

这只设置当前会话的模块查找路径。也可以通过自行管理的虚拟环境安装同一清单。若本机解释器与本包二进制标签不匹配，安装器会明确报错；需要另行准备对应平台的 Brotli 轮包，或使用 Node.js 的 BDX 路径。

## 已做的验证

本次在 CPython 3.12.14、Windows AMD64 上，使用 `--no-index --require-hashes --target` 将三包安装到包外独立验证目录。随后在 `-I -S` 模式中仅显式加入该目录，检查模块实际来源，完成 Brotli 字节往返和 openpyxl 内存 XLSX 写入/读取。详细结果见 [offline-validation.json](offline-validation.json)。这验证离线依赖可用，不代表 Minecraft 游戏运行、版本兼容或性能测试。
