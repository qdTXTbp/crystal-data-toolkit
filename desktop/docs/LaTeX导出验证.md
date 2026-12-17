# 科研报告与分页三线表的 LaTeX 验证

2026-12-17，Windows 本机，Tectonic 0.17.0+20260731，使用 XeTeX 和 ctexart。仅使用合成实验和测试数据库，未使用研究原件。

## 研究人员的使用方法

- 工作流在「连接排版与报告」选 LaTeX。导出后解压完整报告，保留同级 figures 目录。进入含 report.tex 的目录，在安装 ctexart、graphicx、array、booktabs 和 longtable 的环境中用 XeLaTeX 编译两次。核对目录、图号、方法参数与原件摘要。
- 单份分析出版包中，tables.tex 可独立编译，无需配图。包含本次结果表和可用的统计表。每页重复表头，超出 8 列时每组至多 6 个原始列，另带原行号。按行号横向核对同一条记录。
- table.tex、statistics.tex 保留为论文用片段。插入主文档前加载中文支持、booktabs 和 graphicx。长表请优先使用 tables.tex 中的 longtable 环境，不要把整张长表缩放到单页。论文中的数字按出版设置显示，原始精度请核对 CSV 和工作簿。
- 仅编译自己确认过的源文件，禁用 shell escape。桌面工作台只写出源文件，不运行 TeX 或自动获取字体。建议先用独立目录试编译。

## 定向复现

在 desktop 下用 PowerShell 运行。第二条命令要求系统可找到 Tectonic 且已缓存 ctexart 和所需字体。脚本使用只读缓存模式、禁用已知危险功能并在临时目录运行，不下载依赖。若缓存位于其他目录，可在当前测试进程用 TECTONIC_CACHE_DIR 指定。

~~~powershell
python3.15 -B -m unittest discover -s tests -p test_tex_export.py
python3.15 -B tests/verify_tex_export.py
~~~

本机初次缺少格式资源，使用 Tectonic 的官方默认 v33 包及对应索引在独立测试目录准备依赖。合成对照文件在修改前有 24 条缺字符号提示、1 条水平越界提示。修改后使用相同表格、单位与长摘要重新编译。全部五个文件再以离线缓存、受限模式编译两遍，检查输出日志及 PDF，另用 Poppler 查看页面。

| 输入 | 来源和检查 | A4 页数 |
|---|---|---:|
| report.tex | 实际工作流导出 ZIP，含目录、两张插图、四张表、来源摘要及图注 | 3 |
| tables.tex | 同一 ZIP 的 0001.zip 出版子包，两条拉曼峰记录 | 1 |
| glyphs.tex | 8 组合成测量、中文、特殊字符、化学式、希腊字母和长编号 | 1 |
| long.tex | 96 行结果，重复表头、表注和统计表 | 3 |
| wide.tex | 17 列按原行关联，拆成 6、6、5 列 | 1 |

本轮未见缺字或越界警告，纸张为 595.28 × 841.89 pt。仅涵盖所列合成数据与该编译环境。大型数据集、极长单元格、期刊类文件及其他 TeX 发行版须独立核对。对单条记录超过一页的文字不保证自动拆行分页。