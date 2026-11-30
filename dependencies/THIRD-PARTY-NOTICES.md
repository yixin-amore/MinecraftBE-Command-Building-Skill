# 随附轮包的许可与来源

现有 wheel 保持原始字节，版本与 SHA-256 记录在 [wheel-manifest.json](wheel-manifest.json)。本轮发布准备从 PyPI 下载这些固定版本轮包；[保留的 pip 下载日志](download.log)可核对轮包名称及下载、保存操作，但不含具体文件 URL 或索引 URL。PyPI 来源按本轮发布准备记录登记，原始下载 URL 未独立记录。项目地址和许可声明按各轮包内的 METADATA 保留，不把项目主页冒充轮包下载来源。

|项目|版本|METADATA 声明|保留的许可与署名|
|---|---|---|---|
|Brotli|1.1.0|MIT|[LICENSE](notices/Brotli-1.1.0.dist-info/LICENSE)、[METADATA](notices/Brotli-1.1.0.dist-info/METADATA)、[WHEEL](notices/Brotli-1.1.0.dist-info/WHEEL)|
|et_xmlfile|2.0.0|MIT；轮包还随附 Python 派生代码许可|[LICENCE.rst](notices/et_xmlfile-2.0.0.dist-info/LICENCE.rst)、[LICENCE.python](notices/et_xmlfile-2.0.0.dist-info/LICENCE.python)、[AUTHORS.txt](notices/et_xmlfile-2.0.0.dist-info/AUTHORS.txt)、[METADATA](notices/et_xmlfile-2.0.0.dist-info/METADATA)、[WHEEL](notices/et_xmlfile-2.0.0.dist-info/WHEEL)|
|openpyxl|3.1.5|MIT|[LICENCE.rst](notices/openpyxl-3.1.5.dist-info/LICENCE.rst)、[METADATA](notices/openpyxl-3.1.5.dist-info/METADATA)、[WHEEL](notices/openpyxl-3.1.5.dist-info/WHEEL)|

许可、署名、METADATA 和 WHEEL 从各原 wheel 逐字节提取，原文件名与内容 SHA-256 也写入轮包清单。原 wheel 内的许可文件同样保持不变。随同复制这些依赖时保留适用的版权、许可和第三方声明全文；上表只用于导航，不取代完整许可文本。

项目主页（来自轮包元数据）：[Brotli](https://github.com/google/brotli)、[et_xmlfile](https://foss.heptapod.net/openpyxl/et_xmlfile)、[openpyxl](https://openpyxl.readthedocs.io)。
