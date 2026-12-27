# -*- coding: utf-8 -*-
"""中英对照词表本体。一行一条：中文||English。

用 \\n 表示换行、\\| 表示竖线；以 # 开头的行是注释。
改文案时只改这里，T() 会按需解析。
"""

RAW = """
# ===== 界面：控件文案 =====
(空=自动)||(blank = auto)
CSV→图片||CSV to image
CSV（纯数据）||CSV (data only)
Excel（含图表）||Excel (with chart)
PNG 图片||PNG image
PNG 文件名与源文件一致||PNG file name matches the source file
RRUFF 数据源：拉曼 / 红外 / XRD / 成分…||RRUFF data sources: Raman / IR / XRD / chemistry
k 值：||k value:
① 待鉴定的未知光谱||1. Unknown spectrum to identify
① 数据包（来源 www.rruff.net/zipped_data_files）||1. Data packages (source www.rruff.net/zipped_data_files)
① 选择文件：.jws 转数据/图表，.csv 转图片（可多选或整个文件夹）||1. Choose files: .jws to data/chart, .csv to image (multi-select or a whole folder)
② 参考库来源（勾选参与检索的数据包）||2. Reference library (tick the packages to search)
② 按矿物名 / RRUFF 编号检索（需先下载任一数据包）||2. Search by mineral name / RRUFF ID (download a package first)
② 输出位置||2. Output location
③ 候选矿物（按可信度排序）||3. Candidate minerals (ranked by confidence)
③ 表头与列名||3. Header and column names
④ 运行日志||4. Run log
下一个||Next
下载并与实测谱配对||Download and pair with the measured spectrum
下载选中数据包并建索引||Download selected packages and index them
下载选中谱线||Download selected spectra
不知道样品是什么？选中一条光谱，工具拿它的峰去参考库里比对，||Not sure what the sample is? Select a spectrum and the tool matches its peaks against the reference library,
二维成像热图（所选点位）…||2D imaging heat map (selected points)…
交互式相减 A−k·B（拖动找平）…||Interactive subtraction A−k·B (drag to flatten)…
从数据库配对（在线检索选择）…||Pair from database (search online and choose)…
作为峰位归属参考||Use as peak-assignment reference
使用说明||Guide
使用说明书||User guide
使用说明（完整手册）…||Guide (full manual)…
保存上限||Save limit
保存为 PNG||Save as PNG
保存到源文件所在目录（推荐）||Save next to the source file (recommended)
保存预览为 PNG||Save preview as PNG
候选个数：||Candidates:
先各自按最大值归一化再相减（推荐，便于找平）||Normalize each to its maximum before subtracting (recommended)
光谱处理（默认仅用于出图与峰识别）||Spectrum processing (applies to plots and peak finding by default)
光谱比对（参考谱文件）…||Compare with a reference file…
光谱相减（A−B）||Subtract spectra (A−B)
光谱预览||Spectrum preview
关于||About
关闭||Close
内置常见矿物特征峰表（用于峰位归属参考，可离网使用）。||Built-in characteristic-peak table of common minerals (offline peak assignment).
写入表头行||Write a header row
分析工具||Analysis
列数：||Columns:
刷新||Refresh
取消||Cancel
同时应用到导出的数据（CSV/Excel）||Also apply to exported data (CSV/Excel)
图幅（PNG 输出像素）||Figure size (PNG pixels)
图例位置：||Legend position:
图例位置：%s||Legend position: %s
绘图区右侧留白（推荐）||Right of the plot (recommended)
绘图区右侧留白（不压谱线，推荐）||Right of the plot (never covers the spectra; recommended)
绘图区上方||Above the plot
绘图区下方||Below the plot
图内自由位置（可拖动）||Free position inside the plot (draggable)
不显示图例||Hide the legend
（也可以在图上直接按住图例拖到想要的位置）||(You can also drag the legend anywhere on the chart)
按住拖动图例，松手即定位。||Hold and drag the legend; release to drop it.
图例已挪到图内 %.0f%% × %.0f%%（导出和下次预览都用这个位置）。||Legend moved inside the plot to %.0f%% x %.0f%% (used for the export and the next preview).
几条谱线就列几条图例；选“图内自由位置”后可以在叠加图预览窗口里拖着放，位置会记住||Every spectrum gets a legend entry; pick "free position inside the plot" and drag it in the overlay preview - the position is remembered
…还有 %d 条||...and %d more
…还有 %d 条没列（把图例位置改到右侧留白，或把图放大）||...and %d more not shown (move the legend to the right-hand gutter, or enlarge the figure)
图表设置||Chart settings
在线检索数据库（ROD / RRUFF 数据）…||Search online databases (ROD / RRUFF)…
坐标轴范围（留空 = 自动）||Axis range (blank = auto)
字号：||Font size:
对前列候选读原始谱精算（更准，稍慢）||Re-score top candidates from raw spectra (more accurate, slower)
导入本地 zip…||Import a local zip…
导出 CSV||Export CSV
导出为 TXT…||Export as TXT…
导出候选 CSV||Export candidates to CSV
导出分析报告（选中文件）…||Export analysis report (selected files)…
导出并与实测谱配对||Export and pair with the measured spectrum
导出说明书||Export guide
导出说明书为 TXT…||Export the guide as TXT…
导出选中到参考谱库||Export selected to the reference library
导出选中到本地库||Export selected to the local library
尖峰去除（宇宙射线 / 坏点）||Spike removal (cosmic rays / dead pixels)
峰位检索（参考峰表）…||Peak-position search (reference peak table)…
峰列表||Peak list
峰拟合||Peak fitting
峰拟合（选中文件）||Peak fitting (selected files)
峰标签同时显示相对强度(%)||Show relative intensity (%) with peak labels
峰识别与峰拟合||Peak detection and fitting
工具自身的数据（下载的参考谱、RRUFF 数据包、分析结果）统一保存在：||All tool data (downloaded references, RRUFF packages, analysis results) is kept in:
左键点图=补标峰，右键=删掉最近的峰（自动 / 手动都可）||Left-click the plot = add a peak, right-click = delete the nearest peak (auto or manual)
帮助||Help
平均所选光谱||Average selected spectra
应用||Apply
建立 / 更新特征索引||Build / update feature index
开始批处理||Start batch
开始检索||Search
开始转换||Start conversion
强制重建特征索引||Force rebuild the feature index
必须不含：||Must not contain:
必须含元素：||Must contain elements:
手动配对（选参考谱文件 / 文件夹）…||Pair manually (choose reference files / folder)…
打开||Open
打开 CSV 看图||Open a CSV as a chart
打开参考谱库||Open the reference library
打开所在文件夹||Open containing folder
打开数据库文件夹||Open the database folder
打开数据文件夹||Open the data folder
打开本地库文件夹||Open the local library folder
打开说明书所在文件夹||Open the folder containing the guide
打开输出目录||Open the output folder
批处理文件夹…（预处理 + 峰表 + 出图 + 汇总）||Batch a folder… (processing + peak tables + plots + summary)
批处理目录：%s||Batch folder: %s
把本地库加入文件列表||Add the local library to the file list
把目标谱的一段波数区间替换成另一条谱的对应区间。||Replace a wavenumber range of the target spectrum with the matching range of another spectrum.
把选中的 %d 条光谱按“行优先”顺序铺成点阵。||Lay the selected %d spectra out as a grid in row-major order.
拉曼位移校准（实测峰位 → 标准峰位，留空 = 不校准）||Raman shift calibration (measured peak -> standard peak; blank = none)
指定波数(cm-1)：||Wavenumber (cm-1):
按矿物名 / 化学式检索：||Search by mineral name / formula:
按矿物批量抓取（自动下载+导出）||Bulk fetch by mineral (auto download + export)
提示：Ctrl+A 全选后 Ctrl+C 可复制任意段落||Tip: Ctrl+A then Ctrl+C to copy any part
提示：默认数据文件夹就在工具（exe）所在目录；若该目录不可写，会自动改用系统用户目录。||Note: the default data folder is next to the tool (exe); if it is not writable the system user folder is used instead.
撤销手动峰||Undo manual peak
数据包容量上限(MB，0=不限制)：||Package size limit (MB, 0 = unlimited):
数据库||Database
数据文件夹…（位置 / 占用 / 容量上限 / 清理）||Data folder… (location / usage / limit / cleanup)
文件||File
显示纵坐标数值||Show Y-axis values
暂无预览\\n① 添加文件　② 选一条谱　③ 点「预览选中文件」||No preview yet\\n1) Add files  2) Pick a spectrum  3) Click "Preview selected"
更改位置…||Change location…
替换区间(cm-1)：||Replacement range (cm-1):
最佳候选对比图||Best-candidate overlay
最小峰间距(cm-1)：||Minimum peak separation (cm-1):
未知光谱检索（全库鉴定）…||Unknown-spectrum search (whole-library identification)…
本地还没有数据包。请先到【数据库 → RRUFF 数据源…】||No data packages yet. Go to [Database -> RRUFF data sources...]
下载（建议至少下载“fair / excellent”等级，谱质更好）。||to download one (prefer the "fair / excellent" grades for better spectra).
来源谱：||Source spectrum:
查找：||Find:
标注峰位||Annotate peaks
标题||Title
检索||Search
检索类型：||Search type:
检索：||Search:
横坐标列名：||X-axis column name:
横坐标刻度间隔：||X-axis tick interval:
浏览…||Browse…
添加文件||Add files
添加文件…||Add files…
添加文件夹||Add folder
添加文件夹…||Add folder…
清理已下载数据包…||Clean up downloaded packages…
清理数据包…||Clean up packages…
清空||Clear
清空列表||Clear list
清空手动峰||Clear manual peaks
清空手动峰标注||Clear manual peak annotations
清空视图||Clear view
瀑布图（所选光谱）||Waterfall (selected spectra)
点左侧章节跳转||Click a chapter on the left to jump
热图指标：||Heat-map metric:
生成热图||Build heat map
用候选做配对报告||Pair report with the candidate
用左侧选中的光谱||Use the spectrum selected on the left
用本地数据库比对（选中文件）||Compare with the local database (selected files)
目标谱：||Target spectrum:
相似度矩阵（所选文件）||Similarity matrix (selected files)
矿物信息与拉曼峰归属库…||Mineral info and Raman peak-assignment library…
确定||OK
移除选中||Remove selected
章节目录||Contents
纵坐标列名：||Y-axis column name:
网格线||Grid lines
聚类树状图||Cluster dendrogram
聚类分析 + 主成分（所选文件）…||Cluster analysis + PCA (selected files)…
自动识别光谱列名（波长 / 吸光度 / CD 等）||Auto-detect spectral column names (wavelength / absorbance / CD ...)
自动配对（在线检索并下载）…||Auto-pair (search online and download)…
自动配对（本地数据库）||Auto-pair (local database)
至||to
行数：||Rows:
设置||Settings
谱段替换 / 拼接…||Range replacement / stitching…
起始刻度：||Start tick:
跳过已存在的 CSV（不覆盖）||Skip existing CSV files (no overwrite)
输出位置：||Output location:
源文件夹下的 _转换结果||_converted subfolder in the source folder
分析结果文件夹||Analysis results folder
源文件夹下（与源文件混放）||Source folder (mixed with source files)
数据来源：ROD（Raman Open Database，RRUFF 拉曼数据）。||Source: ROD (Raman Open Database, RRUFF Raman data).
下载后统一存到工具的数据文件夹（参考谱库），可离线使用。||Downloads are stored in the tool's data folder (Reference library) for offline use.
输出内容：||What to output:
输出文件夹：||Output folder:
过渡宽度(cm-1)：||Transition width (cm-1):
退出||Exit
选择光谱文件（.jws / .csv / .spc / .jdx / .txt / .xlsx）||Choose spectrum files (.jws / .csv / .spc / .jdx / .txt / .xlsx)
选择参考峰位表（CSV：名称,峰位1,峰位2,…）||Choose a reference peak table (CSV: name,peak1,peak2,...)
选择参考谱所在文件夹||Choose the folder containing reference spectra
选择参考谱文件（可多选，支持 RRUFF 导出的 .txt / .csv）||Choose reference files (multi-select; RRUFF .txt / .csv supported)
选择参考谱文件（可多选；取消则改为选文件夹）||Choose reference files (multi-select; cancel to pick a folder instead)
选择文件…||Choose a file…
选择文件夹（会递归查找 .jws / .csv / .spc / .jdx）||Choose a folder (searched recursively for .jws / .csv / .spc / .jdx)
选择新的数据文件夹（建议放在本工具目录内）||Choose the new data folder (inside the tool folder is recommended)
选择自己下载的 RRUFF 数据包 zip||Choose an RRUFF package zip you downloaded
选择要批处理的文件夹（会递归查找光谱文件）||Choose the folder to batch (searched recursively for spectra)
选择要查看的 CSV 文件||Choose the CSV file to view
选择要转成图片的 CSV 文件（可多选）||Choose the CSV files to turn into images (multi-select)
选择要鉴定的光谱文件||Choose the spectrum file to identify
选择输出文件夹||Choose the output folder
配对比较（手动 / 自动）||Pairing (manual / auto)
重建索引||Rebuild index
预览||Preview
预览选中文件||Preview selected files
高级设置…||Advanced settings…
高级设置…（处理 / 校准 / 坐标轴 / 峰 / 图幅）||Advanced settings… (processing / calibration / axes / peaks / size)
（如 Zr Si，空格分隔；不知道就留空）||(e.g. Zr Si, space separated; leave blank if unknown)
（边缘线性过渡，避免出现台阶）||(linear edge transition to avoid steps)

# ===== 界面：下拉与列表项 =====
全部||All
分析结果文件夹||Results folder in the data folder
基线校正：||Baseline:
导数：||Derivative:
平滑方式：||Smoothing:
归一化：||Normalization:
成分||Chemistry
拉曼||Raman
拟合峰形：||Peak shape:
源文件夹下的 _转换结果||_转换结果 under the source folder
红外||IR

# ===== 界面：文件类型 =====
CSV 文件||CSV files
CSV/文本||CSV / text
ZIP 压缩包||ZIP archive
光谱文件||Spectrum files
所有文件||All files
文本文件||Text files
谱文件||Spectrum files

# ===== 界面：提示框 =====
A − k·B 需要选中 2 条光谱（按选中顺序，A 在前）。||A - k·B needs 2 spectra selected (in selection order, A first).
与参考谱没有重叠的波数区间，无法配对。||No overlapping wavenumber range with the reference; cannot pair.
与本地数据库谱线没有重叠波数区间，无法比对。||No overlapping wavenumber range with the local database spectra; cannot compare.
两条光谱没有重叠区间，无法相减。||The two spectra do not overlap; cannot subtract.
二维成像需要选中多个点位的扫描光谱（按文件顺序排布）。||2D imaging needs several point spectra (laid out in file order).
参考谱与待测谱没有重叠的波数区间，无法比对。||The reference and the measured spectrum do not overlap; cannot compare.
完成||Done
容量上限必须是数字（MB，0 = 不限制）。||The size limit must be a number (MB, 0 = unlimited).
导出 PNG 需要 Pillow（pip install pillow）。||Exporting PNG requires Pillow (pip install pillow).
导出失败||Export failed
导出完成||Export finished
当前没有可导出的预览图，请先选择文件或打开 CSV。||There is no preview to export; select a file or open a CSV first.
成功 %d 个，跳过 %d 个，失败 %d 个。\\n详见日志。||Succeeded %d, skipped %d, failed %d.\\nSee the log for details.
完成：成功 %d 个，跳过 %d 个，失败 %d 个||Done: succeeded %d, skipped %d, failed %d
下载参考谱：--db-get 编号[,编号...]||Download references: --db-get ID[,ID...]
完成：成功 %d / %d，保存在 %s||Done: succeeded %d / %d, saved to %s
最佳配对：%s||Best match: %s
报告图已保存：%s||Report figure saved: %s
现在可以鉴定未知光谱了：--identify 你的谱.csv||You can now identify an unknown spectrum: --identify your.csv
清理全部数据包：--cleanup ；只释放指定空间：--cleanup 500（MB）||Clear all packages: --cleanup ; free a specific amount: --cleanup 500 (MB)
所选光谱没有共同的波数区间，无法聚类。||The selected spectra share no common wavenumber range; cannot cluster.
所选光谱没有共同的重叠区间，无法平均。||The selected spectra share no common range; cannot average.
批处理||Batch
批处理中断，详见日志。||Batch interrupted; see the log.
报告已生成||Report generated
提示||Notice
数据库中没有找到“%s”。||"%s" was not found in the database.
文件里没有可用的光谱||No usable spectrum in the file
无法访问数据库：%s||Cannot access the database: %s
无法读取 CSV||Cannot read the CSV
未设置输出目录||No output folder set
未识别到峰，无法检索。可降低“峰灵敏阈值”。||No peaks found, cannot search. Try lowering the peak sensitivity threshold.
未选择输出内容||No output type selected
本地数据库为空||The local database is empty
检索失败||Search failed
没有可用的参考谱。||No usable reference spectra.
没有文件||No files
没能下载到参考谱。||Could not download reference spectra.
清理失败||Cleanup failed
瀑布图需要选中至少 2 条光谱。||The waterfall needs at least 2 spectra.
生成失败||Generation failed
生成报告失败||Report generation failed
目前没有已下载的数据包。||No data packages downloaded yet.
目录不存在：%s||Folder does not exist: %s
缺少组件||Missing component
聚类失败||Clustering failed
说明书已保存到：\\n%s||Guide saved to:\\n%s
请先在主界面左侧选中 1 条光谱，||Select 1 spectrum on the left first,
请先在左侧选中至少 2 条光谱（可 Ctrl / Shift 多选）。||Select at least 2 spectra on the left (Ctrl / Shift for multi-select).
请先在左侧选择 1 个待比对文件。||Select 1 file to compare on the left first.
请先在左侧选择 1 个待识别文件。||Select 1 file to search on the left first.
请先在左侧选择 1 个待配对的实测谱。||Select 1 measured spectrum to pair on the left first.
请先在左侧选择文件。||Select a file on the left first.
请先在左侧选择要写入报告的光谱文件。||Select the spectra to include in the report on the left first.
请先添加要转换的 .jws 文件或文件夹。||Add the .jws files or a folder to convert first.
请先选择 2 个文件（第一个作为 A，第二个作为 B）。||Select 2 files first (the first is A, the second is B).
请先选择至少 2 个文件。||Select at least 2 files first.
读取失败||Read failed
谱段替换需要选中至少 2 条光谱（第 1 条为目标谱）。||Range replacement needs at least 2 spectra (the first is the target).
转换完成！成功 %d 个，跳过 %d 个。||Conversion finished. Succeeded %d, skipped %d.
还没有可打开的输出目录。||No output folder to open yet.
重叠区间采样点太少。||Too few points in the overlapping range.
重叠区间采样点太少，无法平均。||Too few points in the overlapping range; cannot average.
阈值必须是数字。||The threshold must be a number.

# ===== 界面：运行日志 =====
   %-22s 最相似：%s（r=%.4f）||   %-22s most similar: %s (r=%.4f)
   %-26s 相关系数 %.4f  谱角 %.2f°||   %-26s corr %.4f  angle %.2f°
   %-30s F1 %5.1f%% (命中%d/%d 参考%d)  r=%.4f  谱角 %.2f°||   %-30s F1 %5.1f%% (hit %d/%d ref %d)  r=%.4f  angle %.2f°
   %-34s 峰数 %-4d 主峰 %s||   %-34s peaks %-4d main %s
   %-34s 相关系数 %.4f  谱角 %.2f°||   %-34s corr %.4f  angle %.2f°
   %8.1f  中心 %7.2f  FWHM %6.2f  面积 %9.1f  R2 %.3f||   %8.1f  center %7.2f  FWHM %6.2f  area %9.1f  R2 %.3f
   %d. %-24s 匹配 %.0f%% (%d/%d)||   %d. %-24s match %.0f%% (%d/%d)
   下载 %s → %s||   download %s -> %s
   下载失败 %s：%s||   download failed %s: %s
   下载的参考谱/数据包与分析结果都只写到这里；数据包超上限或磁盘不足会提醒。||   Downloaded references, packages and analysis results are written here only; you will be warned if the limit or disk space is exceeded.
   主成分散点：%s||   PCA scatter: %s
   分组表：%s||   group table: %s
   峰位匹配：%d/%d 已在容差 %.1f cm-1 内||   peak match: %d/%d within %.1f cm-1
   已把旧的“光谱数据库”内容迁移进数据文件夹：%d 项。||   Migrated the old "光谱数据库" content into the data folder: %d item(s).
   报告 → %s||   report -> %s
   报告图 → %s||   report figure -> %s
   报告图生成失败：%s||   report figure failed: %s
   数值表：%s||   value table: %s
   新手建议先读一遍：菜单【帮助】→【使用说明（完整手册）】。||   New users: please read [Help] -> [Guide (full manual)] first.
   树状图：%s||   dendrogram: %s
   汇总统计：%s||   summary stats: %s
   热图：%s||   heat map: %s
   相似度矩阵 / 平均 / 相减 / 谱段替换 / A−k·B / 瀑布图 / 聚类 / 二维成像。||   similarity matrix / average / subtract / range replacement / A−k·B / waterfall / clustering / 2D imaging.
   簇%d（%d 条）：%s%s||   cluster %d (%d spectra): %s%s
   输出到：%s（%s）||   output to: %s (%s)
   迭代多项式与滚动球基线）、矿物信息与峰归属库、数据文件夹与容量上限。||   iterative & rolling-ball baselines), mineral info and peak assignment, data folder and size limit.
CSV → PNG 失败：%s（%s）||CSV -> PNG failed: %s (%s)
CSV → PNG：%s（%d 列）||CSV -> PNG: %s (%d columns)
CSV 转图片完成，共 %d 个。||CSV to image finished, %d file(s).
RRUFF 按矿物抓取 "%s"：命中 %d 条，导出 %d 条到 %s||RRUFF bulk fetch "%s": %d hit, exported %d to %s
① 可读：.jws / .csv / .spc / .jdx / .txt / .xlsx；可出 Excel(图表) / PNG / CSV / 峰列表 / 峰拟合 / JCAMP-DX。||1. Reads .jws / .csv / .spc / .jdx / .txt / .xlsx; outputs Excel (chart) / PNG / CSV / peak list / peak fit / JCAMP-DX.
② 漏标的峰：在右侧图上左键点击即可手动补标（蓝色方块）；标错的峰（含自动峰）对准它右键即可删掉。||2. Missed peaks: left-click the plot to add one (blue square); to drop a wrong peak, including automatic ones, right-click on it.
③ 菜单“分析工具”：未知光谱检索（全库鉴定）/ 峰拟合 / 比对 / 峰位检索 /||3. "Analysis" menu: unknown-spectrum search (whole library) / peak fitting / compare / peak-position search /
④ 菜单“文件”：文件夹批处理、导出分析报告；菜单“设置”：高级设置（含尖峰去除、||4. "File" menu: batch folder, export analysis report; "Settings" menu: advanced settings (spike removal,
⑤ 数据文件夹：%s||5. Data folder: %s
⑥ 说明书：%s||6. Guide: %s
下载失败 %s：%s||Download failed %s: %s
与本地数据库（%d 条）比对 → %s||Compared with the local database (%d spectra) -> %s
二维成像：%d 个点位（%d×%d），%s 范围 %.4g ~ %.4g||2D imaging: %d points (%dx%d), %s range %.4g ~ %.4g
二维成像：%d 个点位（无有效数值）||2D imaging: %d points (no valid values)
交互相减已保存（k=%.2f）→ %s||Interactive subtraction saved (k=%.2f) -> %s
从文件夹添加了 %d 个光谱文件。||Added %d spectrum file(s) from the folder.
候选参考谱已导出：%s||Candidate reference exported: %s
光谱比对：%s 与 %d 个参考谱 → %s||Compare: %s vs %d reference spectra -> %s
全部完成：成功 %d 个，跳过 %d 个，失败 %d 个。||All done: succeeded %d, skipped %d, failed %d.
分析报告已生成（%d 条光谱）：%s||Analysis report generated (%d spectra): %s
导出失败 %s：%s||Export failed %s: %s
峰位检索（用 %d 个峰，容差 5 cm-1）→ %s||Peak-position search (%d peaks, tolerance 5 cm-1) -> %s
峰拟合失败：%s（%s）||Peak fitting failed: %s (%s)
峰拟合（%s，%d 个峰）→ %s||Peak fitting (%s, %d peaks) -> %s
已下载数据库谱线：%s||Downloaded database spectra: %s
已下载：%s||Downloaded: %s
已从本地数据库加入 %d 个文件到列表。||Added %d file(s) from the local database to the list.
已保存预览图片：%s||Preview image saved: %s
已在预览中打开 CSV：%s||Opened the CSV in the preview: %s
已导入 RRUFF 数据包：%s（索引 %d 条）||Imported the RRUFF package: %s (%d indexed)
已把「%s」设为峰位归属参考；峰列表/报告会多一列“归属”。||Set "%s" as the peak-assignment reference; the peak list / report gains an "assignment" column.
已添加 %d 个文件。||Added %d file(s).
已清理 %d 个数据包，释放 %.1f MB。||Removed %d package(s), freed %.1f MB.
已清空「%s」：删除 %d 项。||Cleared "%s": %d item(s) deleted.
已清空该文件的手动标注。||Cleared the manual annotations of this file.
已移除手动峰，剩余 %d 个。||Manual peak removed, %d left.
已删除手动峰：%.2f（剩余 %d 个）||Manual peak deleted: %.2f (%d left)
已删除自动峰：%.2f（该文件共隐藏 %d 个）||Automatic peak deleted: %.2f (%d hidden for this file)
已恢复 %d 个被删除的自动峰。||Restored %d deleted automatic peaks.
当前文件没有被删除的自动峰||No deleted automatic peaks for the current file.
图上没有可删除的标注峰||There is no annotated peak to delete on the chart.
附近没有峰，请点在峰上再右键||No peak nearby - click on a peak first, then right-click.
删除峰标注请只选择 1 个文件||Select exactly 1 file to delete peak annotations.
显示峰位数值||Show peak values
显示峰位数值（取消勾选只留虚线与标记）||Show peak values (untick to keep only the dashed lines and markers)
横坐标取各条谱波数范围的交集%s||X axis uses the intersection of every spectrum's wavenumber range %s
恢复自动峰||Restore auto peaks
恢复被删的自动峰||Restore deleted automatic peaks
平均完成（%d 条，%d 点）→ %s||Average done (%d spectra, %d points) -> %s
手动标注峰：%.2f（共 %d 个）||Manual peak: %.2f (%d total)
打开图片失败：%s||Cannot open the image: %s
批处理完成：共 %d 个，成功 %d，跳过 %d，失败 %d||Batch finished: %d total, %d succeeded, %d skipped, %d failed
批处理开始：%s||Batch started: %s
搬移失败 %s：%s||Move failed %s: %s
数据包容量上限已设为 %s MB。||Package size limit set to %s MB.
数据文件夹已切换到：%s||Data folder switched to: %s
未安装 Pillow（或缺少 ImageTk），无法在窗口内预览：%s||Pillow (or ImageTk) is missing; cannot preview in the window: %s
未知光谱检索结果：%s||Unknown-spectrum search result: %s
未知光谱检索（%s）：比对 %d 条，最佳候选 %s||Unknown-spectrum search (%s): compared %d, best candidate %s
检索到 %d 条，下载前 %d 条用于配对 …||Found %d records, downloading the top %d for pairing ...
正在检索数据库：%s …||Searching the database: %s ...
正在聚类分析（%d 条光谱，重采样 300 点）…||Clustering (%d spectra, resampled to 300 points)...
清理失败 %s：%s||Cleanup failed %s: %s
瀑布图：%s||Waterfall: %s
叠加图：%s||Overlay: %s
叠加图（%d 条）||Overlay (%d spectra)
多数据图叠加（%d 条）||Multi-dataset overlay (%d spectra)
ERR 叠加图 -> %s||ERR overlay -> %s
叠加图至少需要 2 条光谱，已跳过。||The overlay needs at least 2 spectra; skipped.
多数据图叠加（所选光谱）…||Multi-dataset overlay (selected spectra)…
多数据图叠加||Multi-dataset overlay
多数据图叠加需要选中至少 2 条光谱。||The overlay needs at least 2 spectra.
把选中的 %d 条光谱上下错开排列，每条一种颜色。||Stack the %d selected spectra one above another, one colour per dataset.
各条归一化到最大值 = 1（便于比较谱型）||Normalize each curve to max = 1 (easier to compare shapes)
谱线偏移：||Stack offset:
1.0 = 相邻谱线刚好不压线，越大越分开||1.0 = neighbouring curves just touch; larger means more separation
峰位合并容差(cm-1)：||Peak merging tolerance (cm-1):
留空 = 用“最小峰间距”；此距离内的峰算同一个||Blank = use "minimum peak separation"; peaks within this distance count as one
峰位跨谱合并：邻近的峰只画一条虚线、只标一个平均值||Merge peaks across spectra: nearby peaks share one dashed line and one averaged value
谱线偏移必须是数字。||The stack offset must be a number.
峰位合并容差必须是数字。||The peak merging tolerance must be a number.
多数据图叠加（堆叠排布）||Multi-dataset overlay (stacked)
堆叠偏移（瀑布图 / 叠加图）：||Stack offset (waterfall / overlay):
0.2 ~ 2.0，1.0 = 谱线刚好不压线||0.2 ~ 2.0; 1.0 = curves just touch
生成失败：%s||Render failed: %s
峰位虚线引到横坐标轴（自动峰 + 手动峰）||Draw a dashed line from each peak down to the x axis (auto + manual peaks)
多数据图叠加（堆叠排布 · 预览）||Multi-dataset overlay (stacked · preview)
各条归一化到最大值 = 1||Normalize each curve to max = 1
峰位跨谱合并（一峰一线一值）||Merge peaks across spectra (one peak, one line, one value)
刷新预览||Refresh preview
重新检测||Re-detect
导出 PNG||Export PNG
自动检测||Auto-detected
已手动添加峰位 %.1f。||Manually added peak at %.1f.
附近已有标注（%.1f），没有重复添加。||There is already a mark at %.1f; nothing else added.
请先勾选“峰位跨谱合并”，再手动增减峰位。||Tick "Merge peaks across spectra" before adding or removing peaks.
当前没有可删除的标注。||There is no mark to remove.
附近没有标注峰位，请点在虚线上再右键。||No mark nearby; right-click right on a dashed line.
已删除峰位标注 %.1f。||Removed the peak mark at %.1f.
已恢复为自动检测的峰位。||Restored the auto-detected peaks.
当前标注 %d 个峰位。||Currently %d peak(s) marked.
左键点图＝加一个峰位，右键＝删掉最近的一条||Left-click the plot = add a peak; right-click = remove the nearest one
未开启跨谱合并，不能手动增减||Merging is off, so peaks cannot be added or removed by hand
叠加图：%s（标注 %d 个峰位）||Overlay: %s (%d peaks marked)
预览需要 Pillow（pip install pillow）。||The preview needs Pillow (pip install pillow).
(留空 = 最小峰间距)||(blank = minimum peak separation)
不到 1 分钟||under a minute
约 %.0f 分钟||about %.0f min
约 %d 小时||about %d h
约 %d 小时 %d 分钟||about %d h %d min
剩余 %s||%s left
取消下载||Cancel download
状态||Status
类型||Type
数据包||Package
大小||Size
预计耗时||Estimated time
索引条数||Indexed rows
已下载||Downloaded
未下载||Not downloaded
　（预计耗时按上次实测速率 %.2f MB/s 估算）||  (estimated at the last measured %.2f MB/s)
正在下载 %s||Downloading %s
正在连接 %s …||Connecting to %s ...
正在连接数据库 …||Connecting to the database ...
正在导入 …||Importing ...
正在建立索引 %d/%d …||Building the index %d/%d ...
正在检索 …  这一步要连 solsa.crystallography.net||Searching ... this step contacts solsa.crystallography.net
正在检索数据库：%s …（在后台进行，界面不会卡住）||Searching the database: %s ... (runs in the background; the window stays responsive)
正在下载 %d/%d：%s||Downloading %d/%d: %s
正在下载候选谱线 %d/%d：%s||Downloading candidate spectra %d/%d: %s
检索到 %d 条，下载了 %d 条用于配对。||Found %d entries; downloaded %d of them for pairing.
下载已取消。||Download cancelled.
已取消。已下载的部分会保留，下次接着下。||Cancelled. What was already downloaded is kept and the next run continues from there.
在线检索 / 下载已取消。||Online search / download cancelled.
下载失败，没有取到任何谱线。||Download failed; no spectrum was retrieved.
正在准备批量抓取 …||Preparing the bulk fetch ...
批量抓取 "%s"：需下载 %d 个包，共约 %.0f MB||Bulk fetch of "%s": %d package(s) to download, about %.0f MB in total
正在下载 %s（第 %d/%d 个包，%s）||Downloading %s (package %d/%d, %s)
按矿物抓取已取消。||Bulk fetch by mineral cancelled.
抓取失败：%s||Bulk fetch failed: %s
并发连接数：||Parallel connections:
（1~%d，越大越快）||(1~%d; higher is faster)
代理：||Proxy:
（留空 = 自动用系统代理；none = 强制直连）||(blank = use the Windows system proxy automatically; "none" = force a direct connection)
直连||direct
直连（不用代理）||direct (no proxy)
　并发 %d 路 · %s||  %d connections · %s
代理 %s||proxy %s
服务器多次限流（HTTP %s），请把并发连接数调小些再试。||  The server throttled us repeatedly (HTTP %s); lower the number of parallel connections and retry.
并发连接数要在 1 ~ %d 之间。||Parallel connections must be between 1 and %d.
下载并发连接数：%d（可用 --dl-conns 1~%d 调整）||Download concurrency: %d (change it with --dl-conns 1~%d)
下载代理：%s||Download proxy: %s
（检测到 Windows 系统代理：%s，已自动使用）||(Windows system proxy detected: %s - used automatically)
提示：跨境高丢包链路下并发数几乎决定速度；有代理 / VPN 时走代理通常更快。||Tip: on a long, lossy international link the number of parallel connections almost determines the speed; if you have a proxy or VPN, going through it is usually much faster.
（%d 条失败，详见日志）||(%d failed; see the log)
没有可配对的实测谱，已下载的谱线存在本地库。||No measured spectrum to pair with; the downloaded spectra are in the local library.
这个包比较大||This package is large
%s 已经下载过了，要重新下载吗？||%s has already been downloaded. Download it again?
确认覆盖||Confirm overwrite
数据包 %s 下载完成，索引 %d 条||Package %s downloaded; %d rows indexed
服务器不支持断点续传（HTTP %s）||The server does not support resuming (HTTP %s)
连接提前中断（本段还差 %d 字节）||The connection dropped early (%d bytes still missing for this part)
下载失败（重试 %d 次仍未完成）：%s||Download failed (still incomplete after %d retries): %s
合并下载分片失败：%s||Merging the download parts failed: %s
下载不完整：应为 %d 字节，实际收到 %d 字节（已保留分片，可重试续传）||Incomplete download: expected %d bytes, got %d (parts kept; the next run resumes)
下载的压缩包打不开（传输中损坏），已删除，请重新下载。||The downloaded archive cannot be opened (damaged in transit); it has been deleted, please download again.
响应过大（超过 %d MB），已放弃||Response too large (over %d MB); aborted
网络请求失败（重试 %d 次）：%s||Network request failed (after %d retries): %s
该站点启用了人机验证（HTTP 403），程序拿不到真实文件：%s。请用浏览器打开该页面下载文件，再用「导入结构文件」把它加入本地结构库。||The site is behind a human-verification check (HTTP 403), so the real file cannot be fetched: %s. Open the page in a browser, download the file, then add it to the local structure library via "Import structure file".
结构导入模块缺失（structure_import.py 没找到）。||The structure import module is missing (structure_import.py not found).
已重建结构索引：%d 个文件。||Structure index rebuilt: %d file(s).
索引重建失败：结构目录不可写。||Rebuilding the index failed: the structure folder is not writable.
本地结构库还是空的。||The local structure library is still empty.
在浏览器里从 Mindat / RRUFF 下载 CIF，再用 --structure-import <文件或目录> 导入。||Download a CIF from Mindat / RRUFF in your browser, then import it with --structure-import <file-or-folder>.
本地结构库：%d 个文件，共 %s||Local structure library: %d file(s), %s
导入失败：%s||Import failed: %s
已导入 %d 个结构文件（跳过 %d 个非 CIF）。||Imported %d structure file(s); skipped %d non-CIF file(s).
    jws2csv.py --structure-import 文件/目录   把 CIF 结构文件收进本地结构库||    jws2csv.py --structure-import FILE/FOLDER   add CIF structure files to the local library
    jws2csv.py --structure-list          看本地结构库（文件 / 矿物 / 空间群）||    jws2csv.py --structure-list          list the local structure library (file / mineral / space group)
结构数据库模块缺失（structure_db.py 没找到）。||The structure database module is missing (structure_db.py not found).
没有检索到结果（也可能是网络不通）。||No results found (the network may also be unreachable).
检索到 %d 条结构：||Found %d structure(s):
下载某一条：--struct-fetch <源:编号>，例如：--struct-fetch %s:%s||Download one of them with --struct-fetch <source:id>, for example --struct-fetch %s:%s
下载失败：%s||Download failed: %s
已保存结构文件：%s||Structure file saved: %s
    jws2csv.py --struct-search 石英      在线检索结构库（COD / AMCSD / RRUFF）||    jws2csv.py --struct-search QUARTZ   search online structure databases (COD / AMCSD / RRUFF)
    jws2csv.py --struct-fetch cod:9005251   下载并入库一条结构||    jws2csv.py --struct-fetch cod:9005251   download one structure into the library
结构视图不可用||Structure view unavailable
缺少 structurelib.py，无法显示三维结构。||structurelib.py is missing, so the 3D structure cannot be shown.
缺少 Pillow 组件，无法显示三维结构。||Pillow is missing, so the 3D structure cannot be shown.
已从本地结构库找到「%s」的结构：%s||Found the structure for "%s" in the local library: %s
本地结构库里没有「%s」的 CIF。||The local structure library has no CIF for "%s".
还没有选择结构文件。||No structure file has been chosen yet.
晶体结构||Crystal structure
可以选择一个 CIF 文件来显示。||You can pick a CIF file to display.
选择结构文件||Choose a structure file
结构文件||Structure files
打不开结构文件||Cannot open the structure file
晶体结构 · %s||Crystal structure · %s
键长 %.3f Å||Bond length %.3f A
已选 %d/2 个原子||%d/2 atoms selected
已选 0/2 个原子||0/2 atoms selected
结构渲染失败：%s||Structure rendering failed: %s
导出当前视角||Export current view
已导出当前视角：%s||Current view exported: %s
导出三视图||Export three views
已导出三视图：%s||Three views exported: %s
沿 a 轴||Along a
沿 b 轴||Along b
沿 c 轴||Along c
矿物/文件：%s||Mineral / file: %s
空间群：%s||Space group: %s
IT 号：%s||IT number: %s
IT 号||IT number
晶胞：a=%.4f b=%.4f c=%.4f Å||Cell: a=%.4f b=%.4f c=%.4f A
晶胞角：α=%.2f β=%.2f γ=%.2f°||Cell angles: alpha=%.2f beta=%.2f gamma=%.2f deg
体积：%.2f Å³||Volume: %.2f A3
原子 %d 个，键 %d 条（晶胞内）||%d atoms, %d bonds (inside the cell)
化学计量：||Composition: 
化学计量||Composition
配位数：||Coordination: 
无序位点 %d 处（画的是占位度最高的物种）||%d disordered site(s); the dominant species is drawn
%s  ·  %d 原子||%s · %d atoms
左键拖动旋转 · 滚轮缩放 · 中键或 Shift+左键平移||Drag to rotate, wheel to zoom, middle button or Shift+drag to pan
左键点两个原子：量键长||Click two atoms to measure a bond length
载入结构…||Load structure...
复位视角||Reset view
晶胞框||Cell box

晶胞参数||Cell parameters
对称性||Symmetry
规模||Size
键长||Bond lengths
配位||Coordination
键角||Bond angles
手动输入||Manual entry
手动输入数据||Enter data manually
每行一个点：x, y（逗号或空格分隔）||One point per line: x, y (comma or space separated)
用这批数据||Use this data
至少要有两个点。||At least two points are required.
数据（可直接粘贴 CSV）||Data (paste CSV directly)
输出||Output
用文本框数据||Use the text box
数据太少||Not enough data
至少要有表头和一行数据。||Needs a header and at least one row.
已用文本框里的 %d 行数据||Using %d rows from the text box
CSV 转 LaTeX / Markdown / HTML / CSV，三线表与数值对齐||CSV to LaTeX / Markdown / HTML / CSV with three-line style and numeric alignment
三元图||Ternary plot
峰棒图||Stem plot
镜像谱||Mirrored spectra
需要三列数据||Three columns required
三元图需要 CSV 的前三列分别作为三个端元。||A ternary plot needs the first three CSV columns as the three end members.
科学图表…||Scientific charts...
折线/散点/柱状/箱线/热图/三元/极坐标/衍射/峰棒/镜像||Line/scatter/bar/box/heatmap/ternary/polar/diffraction/stem/mirror
分子结构图…||Molecule figure...
SMILES 或 MOL → 2D 结构式 / 3D 球棍，导出 SVG、PNG||SMILES or MOL to 2D/3D drawing, export SVG or PNG
分子结构图||Molecule figure
输入 SMILES||Enter SMILES
2D 结构式||2D structure
3D 球棍||3D ball-and-stick
输入 SMILES 后点「生成」||Enter a SMILES and press Generate
分子图已导出：%s||Molecule figure exported: %s
生成失败||Generation failed
还没有图||No figure yet
先点「生成」。||Press Generate first.
显示元素||Elements
沿 %s 轴||Along %s axis
已选 %d 个原子||%d atom(s) selected
导出三视图…||Export three views...
已导出三视图：%s||Three views exported: %s
选择导出目录||Choose an output folder
选择 CIF 结构文件||Choose a CIF structure file
结构文件||Structure files
打开 CIF…||Open CIF...
已载入 %s||Loaded %s
CrystalWalk 三维||CrystalWalk 3D
CrystalWalk（MIT 上游代码）· 内嵌 WebView2 渲染，鼠标左键旋转、滚轮缩放||CrystalWalk (upstream MIT) rendered by embedded WebView2; drag to rotate, wheel to zoom
CrystalWalk 已嵌入工具窗口||CrystalWalk embedded in the tool window
关闭||Close
三线表||Three-line table
数值列对齐||Numeric column alignment
编号||ID
提示：直接用当前谱，或点「CSV 文件…」选一个两列的 CSV；画好点右下角导出。||Tip: use the current spectrum, or open a two-column CSV; export from the lower right.
提示：打开 CSV 后点「生成」即可；三线表用于论文，数值列对齐用于带单位的表格。||Tip: open a CSV and press Generate; the three-line style suits papers, numeric alignment suits tables with units.
CrystalWalk 三维…||CrystalWalk 3D...
内嵌上游 CrystalWalk（MIT）的 WebGL 界面，不跳浏览器||Embedded upstream CrystalWalk (MIT) WebGL view, no external browser
已打开 CrystalWalk 窗口（内嵌 WebView2）||CrystalWalk window opened (embedded WebView2)
不可用||Unavailable
缺少 assets/crystalwalk。||assets/crystalwalk is missing.
打开失败||Failed to open
列表与文献工坊…||Lists and bibliography...
图注清单 / BibTeX / 数据自检||Figure registry / BibTeX / data self-check
列表与文献工坊||Lists and bibliography
图注清单||Figure registry
图注||Caption
登记||Add
登记失败||Cannot add
保存图注清单||Save figure list
图注清单已保存：%s||Figure list saved: %s
生成 BibTeX||Generate BibTeX
保存 .bib||Save .bib
BibTeX 已保存：%s||BibTeX saved: %s
数据自检||Data self-check
选 CSV 自检…||Pick a CSV to check...
自检失败||Check failed
少于两行||Fewer than two rows
导出交互式 3D…||Export interactive 3D...
把当前 CIF 导出成单文件 3D 网页（可拖拽旋转，离线可用）||Export the current CIF as a single self-contained 3D page (offline)
导出交互式 3D||Export interactive 3D
图表工坊…||Chart studio...
折线/散点/柱状/箱线/热图/极坐标/衍射四联图，可存 SVG、PNG||Line/scatter/bar/box/heatmap/polar/diffraction; export SVG or PNG
表格工坊…||Table studio...
CSV → LaTeX / Markdown / HTML / CSV，含多级表头与括号不确定度||CSV to LaTeX / Markdown / HTML / CSV
图表工坊||Chart studio
表格工坊||Table studio
数据源||Source
当前谱||Current spectrum
CSV 文件…||CSV file...
图型||Chart type
折线图||Line
散点图||Scatter
柱状图||Bar
箱线图||Box
热图||Heatmap
极坐标||Polar
衍射四联图||Diffraction
绘制||Draw
选好数据源和图型，点「绘制」||Pick a source and a chart type, then Draw
图已生成（可直接导出）||Figure ready (export available)
已生成：%s||Generated: %s
还没有图||No figure yet
先点「绘制」。||Click Draw first.
读不了 CSV||Cannot read CSV
前两列要是数值。||The first two columns must be numeric.
没有数据||No data
先打开并分析一个谱，或选 CSV 文件。||Open a spectrum first, or choose a CSV.
格式||Format
有效数字||Significant digits
生成||Generate
保存…||Save...
先打开一个 CSV||Open a CSV first
已读入 %d 行 × %d 列||Loaded %d rows x %d columns
已生成 %s，%d 字符||Generated %s, %d characters
保存表格||Save table
表格已保存：%s||Table saved: %s
绘制失败||Drawing failed
生成失败||Generation failed
立体||Stereo
楔形||Wedge
虚线||Hash
无||None
从 SMILES 生成||From SMILES
粘贴 SMILES（本地 RDKit 解析，不联网）||Paste SMILES (parsed locally by RDKit, no network)
解析失败||Parse failed
专业编辑器（Ketcher）…||Pro editor (Ketcher)...
Ketcher（Apache-2.0）：立体化学、R 基团、反应式；画完导出 MOL 导回||Ketcher (Apache-2.0): stereochemistry, R-groups, reactions; export MOL and import back
Ketcher 不可用||Ketcher unavailable
缺少 assets/ketcher 构建产物。||assets/ketcher build is missing.
已打开 Ketcher：%s||Ketcher opened: %s
打开失败||Failed to open
专业编辑器（Kekule）…||Pro editor (Kekule)...
成熟开源编辑器：立体化学/模板/反应式，画完导出 MOL 再导回||Mature open-source editor: stereochemistry, templates, reactions; export MOL and import back
专业编辑器不可用||Pro editor unavailable
缺少 sketcher.py。||sketcher.py is missing.
缺少 assets/kekule.min.js。||assets/kekule.min.js is missing.
保存编辑器页面||Save editor page
分子编辑器||Molecule editor
专业编辑器已生成：%s||Pro editor written: %s
生成失败||Generation failed
导出 3D HTML…||Export 3D HTML...
导出交互式 3D||Export interactive 3D
已导出 3D HTML：%s||3D HTML written: %s

欢迎使用||Welcome
晶体数据处理工具||Crystal Data Toolkit
光谱 / 衍射 / 结构，一个窗口里做完||Spectra, diffraction and structures in one place
看图：晶体结构||View a crystal structure
读取 CIF 后，可切换球棍、多面体或空间填充模型，查看晶胞参数、键长和键角。||Open a CIF; switch ball/polyhedron/space-fill; cell parameters and bond geometry are annotated on the figure.
画图：分子结构||Draw a molecule
点选画原子、拖拽连键、环模板一键插入；也可以贴 SMILES 直接生成。||Click to place atoms, drag to move, insert ring templates, or paste a SMILES.
出图：绘图工作台||Compose a figure
左边管对象、中间看画布、右边改属性，导出 SVG / PNG。||Objects on the left, canvas in the middle, properties on the right; export SVG/PNG.
以后不再显示||Do not show again
开始使用||Get started
打开||Open
欢迎页…||Welcome screen...
绘图工作台…||Drawing workbench...
三分栏：左对象 / 中画布 / 右属性，可导出 SVG/PNG||Three panes: objects, canvas, properties; export SVG/PNG
绘图工作台||Drawing workbench
工作台不可用||Workbench unavailable
命令面板||Command palette
深色模式||Dark mode
命令面板…（Ctrl+K）||Command palette... (Ctrl+K)
结构预览||Structure preview
图形预览||Figure preview
光谱预览||Spectrum preview
更多：Ctrl+K 命令面板 · 菜单【数据库】在线检索 CIF||More: Ctrl+K command palette · Database menu for online CIF search
更多：Ctrl+K 命令面板 · 菜单【分析工具】出图与批量||More: Ctrl+K command palette · Analysis menu for plotting and batch
加结构…||Add structure...
加分子…||Add molecule...
删除对象||Remove object
主题||Theme
绘图对象||Objects
属性||Properties
标题||Title
尺寸||Size
样式||Style
深色背景||Dark background
（先加一个对象）||(add an object first)
%d 个对象||%d object(s)
从 SMILES 加分子||Add molecule from SMILES
输入 SMILES（留空则新建空白分子）||Enter SMILES (leave empty for a blank molecule)
分子生成失败||Molecule generation failed
切换深色/浅色||Toggle dark/light
命令执行失败：%s||Command failed: %s
渲染失败：%s||Render failed: %s
已导出：%s||Exported: %s
编辑晶体结构…||Edit crystal structure...
增删原子、改元素、改坐标、超胞、导出 CIF||Add/remove atoms, change element or coordinates, supercell, export CIF
画分子…||Draw molecule...
2D 分子编辑器：点选画原子、拖拽移动、连键、环模板||2D molecule sketcher: click to add atoms, drag, bond, ring templates
分子编辑器||Molecule editor
键级||Bond order
画原子||Draw atom
连键||Bond
移动||Move
删除||Delete
整理||Clean up
撤销||Undo
重做||Redo
导出分子图||Export molecule figure
导出 MOL||Export MOL
分子已导出：%s（%d 原子，%s，MW %.2f）||Molecule written: %s (%d atoms, %s, MW %.2f)
分子导出失败：%s||Molecule export failed: %s
表格已导出：%s（%s，%d 行）||Table written: %s (%s, %d rows)
制表失败：%s||Table export failed: %s
热图已导出：%s（%d×%d）||Heatmap written: %s (%dx%d)
热图失败：%s||Heatmap failed: %s
表格是空的：%s||The table file is empty: %s
热图数据太少：%s||Too few rows for a heatmap: %s
热图矩阵为空||The heatmap matrix is empty
审计侧车已写入：%s||Audit sidecar written: %s
写审计侧车失败：%s||Failed to write the audit sidecar: %s
没有 audit.py，无法重放。||audit.py is missing; cannot replay.
读不了侧车：%s||Cannot read the sidecar: %s
重放：%s||Replay: %s
重放失败：原命令返回 %s||Replay failed: the original command returned %s
重放结果逐位相同（%d 个输出文件）||Replay is bit-identical (%d output files)
重放结果有差异：||Replay differs:
报告已生成：%s（%s 模板）||Report written: %s (%s template)
生成报告失败：%s||Failed to build the report: %s
静电（Madelung）能量：每原子 %.3f eV，总计 %.2f eV||Electrostatic (Madelung) energy: %.3f eV per atom, %.2f eV total
  Madelung 常数（按最近邻 %.3f Å、单位电荷）：%.4f||  Madelung constant (r_nn %.3f A, unit charges): %.4f
  电荷：%s||  Charges: %s
  缺电量的元素（已跳过）：%s||  Elements without a charge (skipped): %s
静电能量没算成：%s||Electrostatic energy failed: %s
  提示：可以用 --charges Si=4,Al=3,Mg=2,O=-2 显式指定氧化态||  Hint: pass --charges Si=4,Al=3,Mg=2,O=-2 to set oxidation states explicitly
结构文件：%s   ·   双击查看三维结构||Structure file: %s   ·   double-click to view in 3D
键价和||Bond valence
磁矩箭头||Magnetic arrows
显示元素||Show elements
周期性排列||Periodic repeat
应用||Apply
（看单胞在整体晶体里的环境）||(see one cell in the context of the crystal)
图上显示：||Show on image:
打开 CIF 文件…||Open CIF file...
选择结构文件（CIF）||Choose a structure file (CIF)
先选文件再看三维结构（记住上次打开的位置）||Pick the file first, then view the 3D structure (remembers the last folder)
导出三视图…||Export three views...
导出当前视角…||Export current view...
晶体结构视图（CIF）…||Crystal structure view (CIF)...
结构视图…||Structure view...
查看结构…||View structure...
三视图 · %s||Three views · %s
晶体结构参数||Crystal structure parameters
项目||Item
数值||Value
空间群||Space group
晶胞 a/b/c (Å)||Cell a/b/c (A)
晶胞角 (°)||Cell angles (deg)
体积 (Å³)||Volume (A3)
原子数||Atoms
配位 · %s||Coordination · %s
晶体结构：%s||Crystal structure: %s
! 结构出图失败：%s||  ! structure rendering failed: %s
模拟粉末衍射 · %s||Simulated powder diffraction · %s
模拟粉末衍射（相对强度）||Simulated powder diffraction (relative intensity)
模拟 XRD 主峰（相对强度，非精修）||Main simulated XRD peaks (relative intensity, not a refinement)
晶面 (hkl)||Plane (hkl)
面间距 d (Å)||d-spacing (A)
衍射角 2θ (°)||2θ (deg)
相对强度||Relative intensity
模拟衍射：Cu Kα %.4f Å，2θ 5–80°||Simulated diffraction: Cu Ka %.4f A, 2θ 5-80 deg
! 模拟衍射失败：%s||  ! simulated diffraction failed: %s
结构库检索||Structure database search
关键词（矿物名或化学式）||Keyword (mineral name or formula)
输入关键词后回车检索；结果来自在线数据库。||Type a keyword and press Enter; results come from online databases.
来源||Source
编号||ID
名称||Name
化学式||Formula
检索到 %d 条；双击或点「下载并查看」打开。||Found %d record(s); double-click or press "Download and view".
请输入关键词。||Please type a keyword.
正在检索：%s …||Searching: %s ...
先选中一条结果。||Select a result first.
正在下载 %s:%s …||Downloading %s:%s ...
下载并查看||Download and view
结构引擎缺失（structurelib.py 没找到）。||The structure engine is missing (structurelib.py not found).
形貌：需要同时给出 --structure <cif> 与 --bdf <bdf>。||Morphology: both --structure <cif> and --bdf <bdf> are required.
晶体形貌 · %s||Crystal morphology · %s
形貌构造失败：%s||Building the morphology failed: %s
形貌图已保存：%s（%d 个面，体积 %.2f Å³）||Morphology image saved: %s (%d faces, volume %.2f A3)
读不了体数据：%s||Cannot read the volume data: %s
体数据：%s（%d×%d×%d，单位 %s）||Volume: %s (%d x %d x %d, unit %s)
切片参数看不懂：%s（要写成 c,20 这种）||Cannot parse the slice argument: %s (expected something like c,20)
切片失败：%s||Slicing failed: %s
切片图已保存：%s||Slice image saved: %s
切片 ⊥%s 轴 · 第 %d 层||Slice perpendicular to %s, layer %d
等值面失败：%s||Isosurface failed: %s
等值面 level=%.4g||Isosurface level=%.4g
等值面已保存：%s（%d 个三角形，level=%.4g）||Isosurface saved: %s (%d triangles, level=%.4g)
模拟衍射：%s（%d 条反射，2θ %.0f–%.0f°）||Simulated diffraction: %s (%d reflections, 2theta %.0f-%.0f deg)
衍射图已保存：%s||Diffraction image saved: %s
XRD 比对需要同时给出 --structure <cif> 与 --xrd-measured <实测谱>。||XRD matching needs both --structure <cif> and --xrd-measured <pattern>.
XRD 比对失败：%s||XRD matching failed: %s
比对结果：r=%.3f，峰位命中 %d/%d，零点偏移 %.2f°，缩放 %.4f，平均偏差 %s°||Result: r=%.3f, peaks matched %d/%d, zero shift %.2f deg, scale %.4f, mean |d2theta| %s deg
判定：%s（相关系数与峰位命中同时看，单一指标容易骗人）||Verdict: %s (read the correlation together with the peak match; one number alone misleads)
可信匹配||consistent
部分匹配||partial match
不匹配||no match
XRD 峰位比对 · %s||XRD peak matching · %s
比对图已保存：%s||Comparison image saved: %s
出比对图失败：%s||Rendering the comparison image failed: %s
实测 XRD 比对（v2.7 新增）||Matching a measured pattern (new in v2.7)
文件名||File name
  · 回答一个问题：手上这套 CIF 和这张实测谱对不对得上||  - answers one question: does this CIF agree with this measured pattern?
  · 在零点偏移（±1°）与晶格缩放（±0.5%）上搜索，给相关系数 r 与峰位命中率两个指标||  - searches zero shift and lattice scale, reporting both r and the peak match rate
  · 判读：r ≥ 0.80 且命中 ≥ 80% 判“可信匹配”，否则“部分匹配 / 不匹配”||  - verdict: r >= 0.80 and matched >= 80% -> consistent, otherwise partial / no match
  · 出图：上带实测曲线、下带模拟棒图、底部标命中||  - figure: measured curve on top, simulated sticks below, hits marked
  · 这是交叉验证，不是精修：不输出晶格参数与原子位置||  - cross-checking, not refinement: no lattice parameters or atomic positions
  (%2d %2d %2d)  模拟 %6.2f°  实测缺失||  (%2d %2d %2d)  simulated %6.2f deg, no observed peak
  (%2d %2d %2d)  模拟 %6.2f°  实测 %6.2f°  Δ=%+.2f°||  (%2d %2d %2d)  simulated %6.2f deg, observed %6.2f deg, delta %+.2f deg
打不开结构文件：%s||Cannot open the structure file: %s
结构：%s（%s，%d 原子，%d 键，体积 %.2f Å³）||Structure: %s (%s, %d atoms, %d bonds, volume %.2f A3)
结构图已保存：%s||Structure image saved: %s
    jws2csv.py --structure 结构.cif      渲染三维结构图（PNG）||    jws2csv.py --structure FILE.cif      render a 3D structure image (PNG)
    jws2csv.py --structure 结构.cif --bdf 面.bdf --morph-png 形貌.png   晶体形貌||    jws2csv.py --structure FILE.cif --bdf FACES.bdf --morph-png OUT.png   crystal morphology
结构库在线检索（COD / AMCSD / RRUFF）…||Online structure search (COD / AMCSD / RRUFF)...
在线检索…||Online search...
导出设置||Export settings
标题：||Title: 
图例：||Legend: 
右侧||Right
上方||Top
下方||Bottom
图内||Inside
隐藏||Hidden
显示信息行||Show info line
分辨率：||Resolution: 
图例文字：||Legend text: 
例如 O=氧；Si=硅（留空用默认）||e.g. O=oxygen; Si=silicon (blank for default)
样式：||Style: 
球棍||Ball and stick
配位多面体||Polyhedra
空间填充||Space-filling
线框||Wireframe
光谱数据不完整：应为 %d 点，实际收到 %d 点（可稍后重试）||Incomplete spectrum data: expected %d points, got %d (try again later)
%s 约 %s，按实测速率预计要 %s。\\n\\n下载在后台进行，窗口不会卡住，随时可以点【取消】；中断后已下载的部分会保留，下次接着下，不会从头再来。\\n\\n现在开始下载吗？||%s is about %s; at the measured rate that takes roughly %s.\\n\\nThe download runs in the background so the window stays responsive, and you can press "Cancel" at any time. Whatever has already been downloaded is kept, so the next run continues from there instead of starting over.\\n\\nStart the download now?
== 批量配对汇总 ==\\n||== Batch pairing summary ==\\n
== 批量未知谱鉴定汇总 ==\\n||== Batch identification summary ==\\n
批量配对汇总||Batch pairing summary
批量未知谱鉴定汇总||Batch identification summary
参考谱集：%s||Reference set: %s
参考谱集：%s\\n||Reference set: %s\\n
实测谱||Measured spectra
实测谱：%d 条\\n||Measured spectra: %d\\n
实测谱：%d 条；峰位匹配容差 %.0f cm-1\\n||Measured spectra: %d; peak matching tolerance %.0f cm-1\\n
参与检索条目数：%d||Reference records searched: %d
综合分 = 0.5×F1 + 0.5×强峰命中率（与「未知谱鉴定」同一口径）；这些只是辅助指标，最终是哪个物相请自行核对峰位与谱型。||Score = 0.5 x F1 + 0.5 x strong-peak hit rate (the same scoring as "Unknown spectrum search"); these are advisory metrics only - check the peaks and the profile yourself before deciding the phase.
峰位匹配容差||Peak matching tolerance
排序||Ordering
按综合分升序（最可疑的在前）||Ascending composite score (most doubtful first)
按最佳候选综合分升序（最可疑的在前）||Ascending best-candidate composite score (most doubtful first)
逐条配对结果||Per-spectrum pairing result
逐条鉴定结果||Per-spectrum identification result
（按综合分升序排列：最可疑的排在最前面）\\n||(sorted by ascending composite score: the most doubtful come first)\\n
（按最佳候选的综合分升序排列：最可疑的排在最前面）\\n||(sorted by ascending best-candidate composite score: the most doubtful come first)\\n
匹配良好，可作同一物相（参考判读）||Good match; can be treated as the same phase (advisory only)
部分匹配，建议核对峰位对照（参考判读）||Partial match; check the peak table (advisory only)
匹配很差，很可能不是同一物相（参考判读）||Poor match; probably not the same phase (advisory only)
没有可比对的参考谱||No reference spectrum to compare against
与参考谱没有可比对的峰（波数区间不重叠或参考谱没有峰）||No comparable peaks with the reference (wavenumber ranges do not overlap, or the reference has no peaks)
这条光谱没有识别到峰||No peaks detected in this spectrum
没有找到候选||No candidate found
参考判读||Advisory reading
最佳参考谱||Best reference
最佳候选||Best candidate
强峰总数||Strong peaks total
命中峰数||Matched peaks
实测峰数||Measured peaks
参考峰数||Reference peaks
平均偏差(cm-1)||Mean deviation (cm-1)
谱角(度)||Spectral angle (deg)
领先第二名(分)||Lead over runner-up (pts)
数据点数||Data points
识别峰数||Peaks detected
F1 为峰位匹配 F1（容差 %.0f cm-1，命中<2 记 0）。||F1 is the peak-matching F1 (tolerance %.0f cm-1; fewer than 2 matches scores 0).
这些只是辅助指标，最终是哪个物相请自行核对峰位与谱型。||These are advisory metrics only; please check the peaks and the profile yourself before deciding the phase.
这些只是辅助指标，最终是哪个物相请自行核对峰位与谱型。\\n||These are advisory metrics only; please check the peaks and the profile yourself before deciding the phase.\\n
批量配对（文件夹 × 参考谱）||Batch pairing (folder x reference spectra)
批量鉴定（文件夹逐条鉴定）||Batch identification (identify a whole folder)
批量配对（文件夹 × 参考谱）…||Batch pairing (folder x reference spectra)...
批量鉴定（文件夹逐条鉴定）…||Batch identification (identify a whole folder)...
把一整个文件夹的实测谱逐条与参考谱打分，汇总成一张表；||Scores every measured spectrum in a folder against the reference set and summarises them in one table;
表里只有辅助指标，最后是哪个物相由你自己判断。||The table holds advisory metrics only; you decide which phase it really is.
把一整个文件夹的谱逐条在全库里检索，汇总成一张表；||Searches every spectrum in a folder against the whole library and summarises them in one table;
每条给出最佳候选与参考判读，最终判断由你自己做。||Each row gives the best candidate and an advisory reading; the final call is yours.
实测谱文件夹：||Measured-spectra folder:
选择放实测谱的文件夹||Choose the folder holding the measured spectra
浏览…||Browse...
（留空 = 用主界面左侧选中的光谱）||(blank = use the spectra selected in the main window)
参考谱：||Reference spectra:
本地参考谱库||Local reference library
本地参考谱库（%d 条）||Local reference library (%d)
指定文件夹 / 文件：||Specified folder / file:
选择参考谱文件夹||Choose the reference folder
开始批量处理||Run batch
打开汇总表 CSV||Open summary CSV
打开汇总报告 HTML||Open summary report (HTML)
选好文件夹后点【开始批量处理】。||Pick a folder, then press "Run batch".
结果（按综合分升序，最可疑的在前）||Results (ascending composite score, most doubtful first)
主界面选中||main-window selection
批量结果||batch result
正在处理 %d/%d：%s||Processing %d/%d: %s
正在批量配对：%d 条实测谱 × %d 条参考谱…||Batch pairing: %d measured spectra x %d reference spectra...
正在批量鉴定：%d 条谱 × %d 个数据包…||Batch identification: %d spectra x %d data packages...
没有读到实测谱：请选一个文件夹，或先在主界面左侧选中光谱。||No spectra loaded: choose a folder, or select spectra in the main window first.
请先指定参考谱文件夹或文件。||Specify the reference folder or file first.
文件不存在：%s||File not found: %s
批量处理失败：%s||Batch run failed: %s
批量配对完成：%d 条实测谱 × %d 条参考谱，其中 %d 条匹配很差（<35 分）||Batch pairing done: %d measured spectra x %d references, %d of them matched poorly (< 35)
完成：%d 条；其中 %d 条匹配很差（<35 分），已排在最前。汇总表：%s||Done: %d spectra; %d matched poorly (< 35) and are listed first. Summary: %s
批量鉴定完成：%d 条谱，比对 %d 条参考记录，其中 %d 条没有可靠匹配（<35 分）||Batch identification done: %d spectra, %d reference records compared, %d without a reliable match (< 35)
完成：%d 条；其中 %d 条没有可靠匹配（<35 分），已排在最前。汇总表：%s||Done: %d spectra; %d without a reliable match (< 35) and listed first. Summary: %s
还没有可用于检索的特征索引：请先在【未知光谱检索】窗口里建立索引。||No feature index is available yet: build one in the "Unknown spectrum search" window first.
批量配对：%d 条实测谱 × %d 条参考谱（%s）||Batch pairing: %d measured spectra x %d reference spectra (%s)
批量配对结果（按综合分升序，最可疑的排在最前）：||Batch pairing result (ascending composite score, most doubtful first):
批量鉴定：%d 条未知谱；检索范围 %s；已建索引的数据包 %d 个：%s||Batch identification: %d unknown spectra; search scope %s; %d packages indexed: %s
批量鉴定结果（按最佳候选综合分升序，最可疑的排在最前）：||Batch identification result (ascending best-candidate score, most doubtful first):
汇总表：%s||Summary table: %s
汇总报告：%s||Summary report: %s
没有找到参考谱：用 --pair-ref 指定参考谱文件或文件夹，||No reference spectra found: use --pair-ref to point at a file or folder,
或先用 --db-get 把参考谱下载到本地库。||or download references into the local library with --db-get first.
参考谱一条也读不出来（需要两列文本 / CSV）：%s||Not one reference spectrum could be read (two-column text / CSV required): %s
没有读到待配对的实测谱：%s||No measured spectra to pair were loaded: %s
HTML 汇总生成失败：%s||Generating the HTML summary failed: %s
特征索引：%s -> %d 条||Feature index: %s -> %d entries
相似度矩阵（%d×%d）→ %s||Similarity matrix (%dx%d) -> %s
相减完成：A=%s  B=%s（%d 点）→ %s||Subtraction done: A=%s  B=%s (%d points) -> %s
聚类完成：%d 条光谱 → %d 个簇（自动分割阈值 %.3f）||Clustering done: %d spectra -> %d clusters (auto cut %.3f)
该位置已有自动峰（%.1f），无需重复标注。||An automatic peak already exists there (%.1f); no need to annotate.
说明书中没有找到“%s”。||"%s" was not found in the guide.
说明书已导出：%s||Guide exported: %s
读取失败：%s（%s）||Read failed: %s (%s)
谱段替换完成（替换 %d 点）→ %s||Range replacement done (%d points) -> %s
配对完成（%s）：最佳 %s，峰位匹配 F1 %.0f%%（命中 %d/%d 实测峰，参考 %d 峰），相关系数 %.4f||Pairing done (%s): best %s, peak-match F1 %.0f%% (hit %d/%d measured peaks, %d reference peaks), corr %.4f

# ===== 界面：状态提示 =====
%d 个文件 / %.1f MB||%d file(s) / %.1f MB
%s   |   %d 列数据  ·  %d 点||%s   |   %d data columns  ·  %d points
%s（%d 点，%d 个峰）||%s (%d points, %d peaks)
k = %.2f   区间 %.1f ~ %.1f cm-1   剩余最大强度 %.4g||k = %.2f   range %.1f ~ %.1f cm-1   residual max %.4g
下载 %s %.1f MB||Downloading %s %.1f MB
下载中 %.1f%s MB||Downloading %.1f%s MB
下载失败，无法配对。||Download failed; cannot pair.
下载完成，正在建立索引（谱线较多时需一会儿）…||Download finished, building the index (may take a while for many spectra)...
两条光谱没有重叠波数区间。||The two spectra share no overlapping wavenumber range.
候选导出失败，无法配对。||Cannot export the candidate; pairing aborted.
候选清单已保存：%s||Candidate list saved: %s
共 %d 条结果。按住 Ctrl 多选后点“下载选中谱线”。||%d results. Ctrl-click to multi-select, then "Download selected spectra".
合计 %d 个文件，占用 %.1f MB%s||%d file(s) in total, %.1f MB%s
完成，已保存热图与数值表。||Done; heat map and value table saved.
完成：%s 共 %d 条，现在可以检索了。||Done: %s with %d entries; you can search now.
对比图已保存：%s||Overlay saved: %s
对比图生成失败：%s||Overlay failed: %s
导入成功：%s（索引 %d 条）。||Imported: %s (%d indexed).
导出候选失败：%s||Exporting candidates failed: %s
导出失败：%s||Export failed: %s
尚未选择文件||No file selected
已下载 %d 条到：%s||Downloaded %d to: %s
已保存：%s||Saved: %s
已加入 %d 个文件到左侧列表，可绘图 / 比对 / 平均 / 相减。||Added %d file(s) to the list; you can plot / compare / average / subtract.
已取消。可在上方选择数据包手动下载。||Cancelled. You can tick packages above and download manually.
已在右侧预览（尚未保存）。||Shown in the preview (not saved yet).
已完成与 %d 条数据库谱线的配对，详见主界面日志与右侧叠加图。||Paired with %d database spectra; see the main log and the overlay on the right.
已导出 %d 条到本地库：%s||Exported %d to the local library: %s
已导出到参考谱库：%s（可在【分析工具 → 配对比较】里继续比对）||Exported to the reference library: %s (continue in [Analysis -> Pairing])
已按矿物批量抓取 "%s"：命中 %d 条，导出 %d 条到本地库。||Bulk fetch "%s": %d hit, exported %d to the local library.
已用 %d 条 RRUFF 参考谱完成配对，见主界面日志与报告图。||Paired using %d RRUFF references; see the main log and the report figure.
建立索引失败（%s）：%s||Index building failed (%s): %s
建立索引失败：%s||Index building failed: %s
所有数据包中都没有找到 "%s"。||"%s" was not found in any package.
所选的包还没有特征索引，正在先建立…||The selected package has no feature index yet; building it first...
手动标注请只选择 1 个文件||Select exactly 1 file for manual annotation
指定波数必须是数字。||The wavenumber must be a number.
数据包 %d 个 / %.1f MB　上限 %s%s||%d package(s) / %.1f MB　limit %s%s
数据包占用 %.1f MB / %d 个文件%s||Packages use %.1f MB / %d file(s)%s
无法读取：%s||Cannot read: %s
最佳候选没有读到原始谱（可能未精算），先勾选“精算”重跑一次。||No raw spectrum loaded for the best candidate (probably not re-scored); tick "re-score" and run again.
本地数据库还是空的，请先下载谱线。||The local database is still empty; download some spectra first.
检索到 %d 条。||Found %d records.
检索失败：%s||Search failed: %s
检索失败：%s（请检查网络）||Search failed: %s (check your network)
检索完成：共比对 %d 条参考记录，列出 %d 个候选。||Search finished: compared %d references, listing %d candidates.
正在下载 %s …||Downloading %s ...
正在下载 %s … %.1f%s MB||Downloading %s ... %.1f%s MB
正在下载 %s 并配对 …||Downloading %s and pairing ...
正在下载 12 MB 数据包 …||Downloading the 12 MB package ...
正在为 %s 建立特征索引（每条谱都要解析一次）…||Building the feature index for %s (every spectrum is parsed once)...
正在导入并建立索引 …||Importing and building the index ...
正在导出 %d 条 …||Exporting %d ...
正在导出 %s …||Exporting %s ...
正在建立索引 %s …||Building the index for %s ...
正在批处理，请稍候…（详细进度见主界面日志）||Batching, please wait... (see the main log for details)
正在检索 …||Searching ...
正在检索…||Searching...
没有导出成功，无法配对。||Nothing was exported; cannot pair.
特征索引建立失败或不完整，无法检索。||The feature index is missing or incomplete; cannot search.
目标谱与来源谱不能相同。||The target and source spectra must differ.
索引失败：%s||Indexing failed: %s
索引完成：%d 条。||Indexed: %d entries.
索引已就绪，可以开始检索。||Index ready; you can search now.
结论：||Conclusion:
行数 / 列数必须是整数。||Rows / columns must be integers.
该区间内没有数据点，请检查波数范围。||No data points in that range; check the wavenumber range.
请先关闭本窗口，在主界面左侧选择 1 个实测谱。||Please close this window and select 1 measured spectrum on the left.
请先勾选至少一个数据包。||Tick at least one data package first.
请先在主界面左侧选中 1 条未知光谱，或点【选择文件…】。||Select 1 unknown spectrum on the left, or click [Choose a file...].
请先在候选表里选中一条。||Select a row in the candidate table first.
请先在列表中选中条目。||Select an item in the list first.
请先在检索结果里选中条目。||Select an item in the results first.
请先在检索结果里选中条目（可 Ctrl/Shift 多选）。||Select items in the results first (Ctrl/Shift for multi-select).
请先选中一个数据包。||Select a data package first.
请填写有效的替换区间（起、止波数）。||Enter a valid replacement range (start and end wavenumber).
请至少勾选一种输出内容。||Tick at least one output type.
请输入检索词，例如 quartz / SiO2 / 石英||Enter a search term, e.g. quartz / SiO2 / 石英
请输入矿物名（如 Zircon / Quartz）或 RRUFF 编号（如 R050034）。||Enter a mineral name (e.g. Zircon / Quartz) or an RRUFF ID (e.g. R050034).
请输入矿物名，例如 Zircon / Quartz。||Enter a mineral name, e.g. Zircon / Quartz.
还没有可用的候选。||No candidates available yet.
还没有检索结果。||No search results yet.
需要 %d 个点位，当前只有 %d 条光谱。||%d points are needed but only %d spectra are available.

# ===== 命令行输出 =====
      特征峰：%s||      characteristic peaks: %s
   %-10s %5d 个文件  %9.2f MB   %s||   %-10s %5d file(s)  %9.2f MB   %s
   合计：%d 个文件，%.2f MB||   total: %d file(s), %.2f MB
   完成：%d 条特征 -> %s||   done: %d features -> %s
  ! 出图失败 %s：%s||  ! plot failed %s: %s
  ! 跳过 %s：%s||  ! skipped %s: %s
  %2d. %-32s F1 %5.1f%% (命中%d/%d 参考%d)  r=%.4f  谱角 %.2f°||  %2d. %-32s F1 %5.1f%% (hit %d/%d ref %d)  r=%.4f  angle %.2f°
  %2d. %-40s 相关系数 %.4f  谱角 %.2f°||  %2d. %-40s corr %.4f  angle %.2f°
  主峰位示例：||  example main peak positions:
  实测峰位    参考峰位    偏差     匹配||  measured    reference   dev       match
  容量上限：%.0f MB%s||  size limit: %.0f MB%s
  容量上限：不限制||  size limit: unlimited
  所在磁盘可用：%.1f GB / 共 %.1f GB||  disk free: %.1f GB / %.1f GB total
  数据包：%d 个文件，占用 %.1f MB||  packages: %d file(s), %.1f MB
  簇%d（%d 条）：%s%s||  cluster %d (%d spectra): %s%s
ERR 瀑布图 -> %s||ERR waterfall -> %s
OK  %s  ->  %s  (%d 条曲线, %d 点)||OK  %s  ->  %s  (%d curves, %d points)
OK  %s  ->  %s  (%d 通道, %d 点, %.3f ~ %.3f)||OK  %s  ->  %s  (%d channels, %d points, %.3f ~ %.3f)
RRUFF 数据包（来源 www.rruff.net/zipped_data_files）：||RRUFF data packages (source www.rruff.net/zipped_data_files):
与本地数据库比对（库内 %d 条）：||Compared with the local database (%d spectra):
与本地数据库没有可比较的重叠区间。||No comparable overlap with the local database.
主成分散点：%s||PCA scatter: %s
二维成像完成：%d 个点位，%s 范围 %.4g ~ %.4g||2D imaging done: %d points, %s range %.4g ~ %.4g
二维成像网格无效：--map 行,列（例如 --map 5,5）。||Invalid imaging grid: --map rows,cols (e.g. --map 5,5).
二维成像需要 %d×%d = %d 个点位，当前只读到 %d 条。||2D imaging needs %dx%d = %d points but only %d spectra were read.
候选清单：%s||Candidate list: %s
元素筛选：必须含 [%s]；必须不含 [%s]||Element filter: must contain [%s]; must not contain [%s]
共 %d 条结果（数据来源：ROD / RRUFF 拉曼库）：||%d results (source: ROD / RRUFF Raman library):
共比对 %d 条参考记录，以下按可信度排序：||Compared %d reference records; ranked by confidence below:
内置矿物表里没有「%s」。可用 --mineral-search <名称> 查找。||"%s" is not in the built-in mineral table. Use --mineral-search <name>.
内置矿物表里没有匹配（检索方式：%s）：%s||No match in the built-in mineral table (mode: %s): %s
内置表共 %d 种常见矿物，可用 --mineral-search 名称 模糊查找。||The built-in table has %d common minerals; use --mineral-search <name>.
分组表：%s||Group table: %s
可下载更大的数据包后重试（每个约 1~2 分钟）：||Download a larger package and retry (each takes about 1-2 minutes):
命中 %d 条，已导出 %d 条（同类优先 Processed）到本地库：%s||%d hits, exported %d (Processed preferred) to the local library: %s
完成：%d 条，保存在 %s||Done: %d entries saved to %s
完成：共 %d 个文件，成功 %d，跳过 %d，失败 %d||Done: %d file(s) total, %d succeeded, %d skipped, %d failed
容量上限必须是数字（单位 MB，0 表示不限制）。||The size limit must be a number in MB (0 = unlimited).
对比图：  %s||Overlay:  %s
导入失败：%s → %s||Import failed: %s -> %s
导入成功：%s → %s（索引 %d 条）||Imported: %s -> %s (%d indexed)
导入自己的包：--import-pkg 路径.zip||Import your own package: --import-pkg path.zip
导出到本地库：--rruff-export Zircon||Export to the local library: --rruff-export Zircon
导出说明书失败：%s||Exporting the guide failed: %s
已下载的数据包里没有找到 "%s"。||"%s" was not found in the downloaded packages.
已删除 %d 个数据包，释放 %.1f MB。||Removed %d package(s), freed %.1f MB.
批处理失败：%s||Batch failed: %s
报告已保存：%s||Report saved: %s
报告已生成（%d 条光谱）：%s||Report generated (%d spectra): %s
按%s检索 "%s"：命中 %d 种矿物||Search %s "%s": %d minerals found
按矿物批量抓取 "%s"：命中 %d 条，导出 %d 条到 %s||Bulk fetch "%s": %d hit, exported %d to %s
按矿物检索：  --rruff-search Zircon（也可直接输 RRUFF 编号，如 R050034）||Search by mineral:  --rruff-search Zircon (or enter an RRUFF ID such as R050034)
数值表：%s||Value table: %s
数据包 key||Package key
数据包目录：%s||Package folder: %s
数据库中没有找到：%s||Not found in the database: %s
数据文件夹已设置为：%s||Data folder set to: %s
数据文件夹：%s||Data folder: %s
文件夹不存在：%s||Folder does not exist: %s
未找到 "%s"。请先用 --rruff-get 下载数据包（或 --rruff-list 查看）。||"%s" was not found. Use --rruff-get to download a package (or --rruff-list to see the list).
未知光谱：%s（%d 点，%d 个峰）||Unknown spectrum: %s (%d points, %d peaks)
未知数据包：%s||Unknown package: %s
未知的数据包 key：%s（用 --rruff-list 查看可选值）||Unknown package key: %s (use --rruff-list for valid values)
本地数据包里没有 "%s" 的记录，或尚未下载数据包。||No "%s" records in the local packages, or no package downloaded yet.
本地数据库为空，请先用 --db-get 下载参考谱。||The local database is empty; use --db-get to download references first.
本地数据库：%s（%d 条）||Local database: %s (%d spectra)
本地还没有 RRUFF 数据包，先下载最小的（未评级·非定向，12 MB）…||No RRUFF package yet; downloading the smallest one (unrated/unoriented, 12 MB)...
本地还没有数据包。请先 --rruff-get（或 --import-pkg）下载。||No packages yet. Use --rruff-get (or --import-pkg) first.
查看占用/清理：--cache-limit ；--cleanup 500||Usage / cleanup: --cache-limit ; --cleanup 500
树状图：%s||Dendrogram: %s
检索 "%s" -> %d 条||Search "%s" -> %d records
检索范围：%s；已建索引的数据包 %d 个：%s||Search scope: %s; %d indexed package(s): %s
正在下载 %s（%s）…||Downloading %s (%s)...
正在为 %s（%s）建立特征索引…||Building the feature index for %s (%s)...
正在建立索引 …||Building the index ...
汇总统计：%s||Summary stats: %s
没有可清理的数据包。||No packages to clean up.
没有找到任何光谱文件（支持 .jws / .csv / .spc / .jdx / .txt / .xlsx）||No spectrum files found (supported: .jws / .csv / .spc / .jdx / .txt / .xlsx)
没有读到光谱：%s||No spectrum read: %s
瀑布图至少需要 2 条光谱，已跳过。||The waterfall needs at least 2 spectra; skipped.
热图：%s||Heat map: %s
生成报告失败：%s||Report generation failed: %s
索引完成：%d 条||Indexed: %d entries
结　论：%s||Conclusion: %s
聚类至少需要 2 条光谱（请给出文件或文件夹）。||Clustering needs at least 2 spectra (give files or a folder).
说明||Description
请先：--rruff-get <数据包key> 然后 --identify-index（为已下载包建索引）||First: --rruff-get <package key>, then --identify-index (to index downloaded packages)
读取待比对文件失败：%s||Failed to read the file to compare: %s
读取待配对文件失败：%s||Failed to read the file to pair: %s
输出内容：  %s||Output:  %s
输出目录：  %s||Output folder:  %s
还没有可用于检索的特征索引。||No feature index available for searching yet.
配对排名（本地库 %d 条，按峰位匹配 F1 优先）：||Pairing ranking (local library, %d spectra, by peak-match F1):
（下载的参考谱、RRUFF 数据包、分析结果都保存在此目录）||(downloaded references, RRUFF packages and analysis results are all kept here)
（已超限，建议清理）||(over limit; cleanup recommended)

# ===== 错误消息 =====
JCAMP-DX 文件里没有可用的数据点||No usable data points in the JCAMP-DX file
SPC 声明了 X 数组但数据段不足||SPC declares an X array but the data block is too short
SPC 大端格式（fversn=0x4C）暂不支持||Big-endian SPC (fversn=0x4C) is not supported yet
SPC 子文件 X 数组不完整||Incomplete X array in the SPC subfile
SPC 数据段长度不足（16 位）||SPC data block too short (16-bit)
SPC 数据段长度不足（32 位）||SPC data block too short (32-bit)
SPC 数据段长度不足（浮点）||SPC data block too short (float)
SPC 文件过小或已损坏||SPC file is too small or corrupted
SPC 未声明数据点数，无法解析||SPC does not declare the number of points; cannot parse
SPC 缺少子文件头，文件可能被截断||Missing SPC subfile header; the file may be truncated
不是有效的 OLE2/复合文档，可能不是 .jws 文件||Not a valid OLE2 compound document; this may not be a .jws file
参考谱数据不足：%s||Not enough reference data: %s
导入成功但建立索引失败：%s||Imported but indexing failed: %s
导出 Excel 需要 openpyxl 组件；请改用 CSV，或先安装 openpyxl||Exporting Excel needs openpyxl; use CSV instead or install openpyxl
导出 PNG 需要 Pillow 组件（pip install pillow）||Exporting PNG needs Pillow (pip install pillow)
导出报告图需要 Pillow 组件（pip install pillow）||Exporting the report figure needs Pillow (pip install pillow)
尚未下载数据包：%s||Package not downloaded yet: %s
数据库返回内容无法解析（可能网络被拦截）||Cannot parse the database response (the network may be blocked)
数据点太少，无法导出 JCAMP-DX||Too few data points to export JCAMP-DX
文件不存在：%s||File does not exist: %s
文件里没有找到可用的数值数据||No usable numeric data in the file
文件里没有找到可用的数值数据（需第一列为数字）||No usable numeric data in the file (the first column must be numeric)
暂不支持该 SPC 版本（fversn=0x%02X，仅支持新版 0x4B）||Unsupported SPC version (fversn=0x%02X; only 0x4B is supported)
未取得有效光谱数据：%s||No valid spectral data: %s
未找到 Root Entry，文件结构异常||Root Entry not found; the file structure is abnormal
未知的 RRUFF 数据包：%s||Unknown RRUFF package: %s
没有可绘制的数据||No data to plot
没有读到任何光谱数据||No spectral data was read
没有读到任何光谱，无法生成报告||No spectra were read; cannot generate the report
没有读到数据||No data was read
没有配对结果可绘制||No pairing result to plot
缺少 DataInfo 流，无法确定横坐标轴||Missing the DataInfo stream; cannot determine the X axis
缺少 Y-Data 流，文件里没有光谱数据||Missing the Y-Data stream; no spectral data in the file
至少需要 2 条光谱才能聚类||At least 2 spectra are needed for clustering
读取 Excel 需要 openpyxl 组件（pip install openpyxl）||Reading Excel needs openpyxl (pip install openpyxl)
这条光谱没有识别到峰，无法检索（可调低峰灵敏阈值后重试）||No peaks were found in this spectrum; cannot search (try lowering the peak sensitivity threshold)

# ===== 导出文件：表头与图注 =====
== 未知光谱检索：%s ==\\n||== Unknown-spectrum search: %s ==\\n
== 配对排名（%s，共 %d 条参考谱；按峰位匹配 F1 优先排序）==\\n||== Pairing ranking (%s, %d reference spectra; ranked by peak-match F1) ==\\n
== 配对排名（本地库 %d 条；按峰位匹配 F1 优先排序）==\\n||== Pairing ranking (local library, %d spectra; ranked by peak-match F1) ==\\n
二维成像 · %s||2D imaging · %s
参与检索条目数：%d\\n||Records searched: %d\\n
实测峰位,参考峰位,偏差(cm-1),是否匹配\\n||measured,reference,deviation(cm-1),matched\\n
层次聚类树状图||Hierarchical clustering dendrogram
峰位,拟合中心,拟合峰高,拟合半高宽FWHM,峰面积,峰形,混合系数,拟合R2,来源\\n||position,center,height,FWHM,area,shape,eta,R2,source\\n
排名,候选,匹配率(%),匹配峰数,参考峰数\\n||rank,candidate,match rate(%),matched peaks,reference peaks\\n
排名,参考谱,峰位匹配F1(%),命中峰数,实测峰数,参考峰数,相关系数,谱角(度)\\n||rank,reference,peak-match F1(%),hits,measured peaks,reference peaks,corr,angle(deg)\\n
排名,参考谱,相关系数,谱角(度),重叠下限,重叠上限\\n||rank,reference,corr,angle(deg),overlap min,overlap max\\n
排名,数据库谱线,相关系数,谱角(度)\\n||rank,database spectrum,corr,angle(deg)\\n
文件,数据点数,识别峰数,主峰位(cm-1),主峰强度,主峰相对强度(%),主峰半高宽FWHM\\n||file,points,peaks,main position(cm-1),main intensity,main rel. intensity(%),main FWHM\\n
文件,簇号,PC1,PC2,PC3\\n||file,cluster,PC1,PC2,PC3\\n
瀑布图（%d 条）||Waterfall (%d spectra)
瀑布图（%d 条，归一化后纵向错开）||Waterfall (%d spectra, normalized and offset)
相似度(相关系数),||similarity (corr),
第%d行,||row %d,
结论：%s\\n||Conclusion: %s\\n
行\\列,||row\\col,
评分说明：综合分 = 0.5×F1 + 0.5×强峰命中率；||Scoring: score = 0.5×F1 + 0.5×strong-peak hit rate;
通道,峰位,强度,相对强度(%),半高宽FWHM,峰突出度,来源\\n||channel,position,intensity,rel. intensity(%),FWHM,prominence,source\\n
通道,峰位,拟合中心,拟合峰高,拟合半高宽FWHM,峰面积,峰形,混合系数,拟合R2,来源\\n||channel,position,center,height,FWHM,area,shape,eta,R2,source\\n

# ===== 其它界面文案 =====
 | 通道%d|| | channel %d
%.1f cm-1 附近峰强度||intensity of the peak near %.1f cm-1
%d 个文件||%d file(s)
%d 通道  ·  %d 点  ·  %.3f ~ %.3f  ·  强度 %.3f ~ %.3f||%d channels  ·  %d points  ·  %.3f ~ %.3f  ·  intensity %.3f ~ %.3f
%d 阶导数||derivative order %d
%s · 峰表||%s · peak table
%s（参考 %.1f cm-1）||%s (reference %.1f cm-1)
%s（未命名样品）||%s (unnamed sample)
(%d/%d) – 已存在，跳过：%s||(%d/%d) - already exists, skipped: %s
(%d/%d) ✔ %s  →  %s   [CSV→PNG, %d 列]||(%d/%d) OK %s  ->  %s   [CSV->PNG, %d columns]
(%d/%d) ✔ %s  →  %s   [输出 %s, %d 通道, %d 点, %.3f~%.3f]||(%d/%d) OK %s  ->  %s   [output %s, %d channels, %d points, %.3f~%.3f]
,归属||,assignment
16 位定点||16-bit fixed point
1=不平滑||1 = no smoothing
32 位定点||32-bit fixed point
3~7 即可||3-7 is fine
<div class="note">图片缺失：%s</div>||<div class="note">Missing image: %s</div>
<div class="note">（无数据）</div>||<div class="note">(no data)</div>
<h2>说明</h2><ul>||<h2>Notes</h2><ul>
F1 为峰位匹配 F1（容差 %.0f cm-1，命中<2 记 0）；||F1 is the peak-position match F1 (tolerance %.0f cm-1; 0 if fewer than 2 hits);
JASCO 光谱(*.jws)||JASCO spectra (*.jws)
晶体数据处理工具 · 转换 / 分析 / 鉴定||Crystal Data Toolkit · Convert / Analyze / Identify
RRUFF 全量拉曼库 · 下载 / 按矿物检索||RRUFF full Raman library · download / search by mineral
RRUFF 数据包已占用 %.0f MB，超过设定的上限 %.0f MB。\\n||RRUFF packages use %.0f MB, over the %.0f MB limit.\\n
RRUFF 配对（%d 条）||RRUFF pairing (%d)
RRUFF编号||RRUFF ID
SPC 光谱(*.spc)||SPC spectra (*.spc)
XRD 峰位列表（DIF）||XRD peak list (DIF)
XRD 粉末衍射（XY 处理后）||XRD powder diffraction (processed XY)
excellent · 定向||excellent · oriented
excellent · 非定向||excellent · unoriented
fair · 定向||fair · oriented
fair · 非定向||fair · unoriented
poor · 非定向||poor · unoriented
── RRUFF 样品记录（来源数据包：%s）──||-- RRUFF sample record (from package: %s) --
　⚠ 已超过容量上限 %.0f MB，建议清理||  ! Over the %.0f MB limit; cleanup recommended
　磁盘可用 %.1f GB||  disk free %.1f GB
　磁盘可用 %.1f GB / 共 %.1f GB||  disk free %.1f GB / %.1f GB total
一阶导数||first derivative
下载与分析结果都不会写到别的位置；数据包超过上限时会有提醒。||Downloads and analysis results are written nowhere else; you will be warned when the limit is exceeded.
下载候选谱线后与实测谱自动配对（可修改）：||Download candidate spectra and pair them with the measured spectrum automatically (editable):
下载后统一存到工具的数据文件夹（参考谱库），可离线使用。||Everything is stored in the tool data folder (reference library) for offline use.
下载（建议至少下载“fair / excellent”等级，谱质更好）。||Download (at least the "fair / excellent" grades for better quality).
不限制||unlimited
两点校准才需填||only needed for two-point calibration
中文名||Chinese name
英文名||English name
主峰FWHM||main peak FWHM
主峰位 (cm-1)||main peak (cm-1)
主峰位(cm-1)||main peak (cm-1)
主峰半高宽 FWHM||main peak FWHM
主峰半高全宽（FWHM）||main peak FWHM
主峰半高宽FWHM||main peak FWHM
主峰强度||main peak intensity
主成分散点（PC1-PC2）||PCA scatter (PC1-PC2)
也可直接用 Word / WPS 打开。||You can also open it with Word / WPS.
二维成像 · 点阵扫描热图||2D imaging · grid-scan heat map
二维成像完成：%d 个点位（无有效数值）||2D imaging done: %d points (no valid values)
二阶导数||second derivative
交互式相减 · A − k·B||Interactive subtraction · A - k·B
交互相减：A − k·B||Interactive subtraction: A - k·B
产地||Locality
仪器||Instrument
伪Voigt||pseudo-Voigt
位移校准:%s||shift calibration: %s
低分辨率 LR||low resolution LR
例 520.6 → 520.7||e.g. 520.6 -> 520.7
偏差||Deviation
偶然概率||Chance probability
元素||Elements
元素组成：%s||Elements: %s
元素（空格分隔，全部含）||Elements (space separated, all required)
光谱分析报告||Spectral analysis report
光谱图 · %s||Spectrum · %s
光谱条数||Spectra
光谱转换||Spectrum conversion
晶体数据处理工具 · 使用说明书||Crystal Data Toolkit · User Guide
晶体数据处理工具 · Crystal Data Toolkit||Crystal Data Toolkit
（JASCO .jws 光谱转换 · 拉曼峰分析 · 矿物鉴定）||(JASCO .jws conversion · Raman peak analysis · mineral identification)
读入：.jws / .csv / .spc / .jdx / .txt / .xlsx||Reads: .jws / .csv / .spc / .jdx / .txt / .xlsx
输出：Excel（含图表）/ PNG / CSV / 峰列表 / 峰拟合 / JCAMP-DX||Writes: Excel (with chart) / PNG / CSV / peak table / peak fit / JCAMP-DX
预处理：尖峰去除 · 基线校正 · 平滑 · 导数 · 归一化 · 位移校准||Preprocessing: despike · baseline · smoothing · derivative · normalize · shift calibration
分析：未知谱检索 · 峰拟合 · 峰位检索 · 相似度矩阵 · 谱运算 · 瀑布图 · 聚类 · 二维成像 · 报告||Analysis: unknown-spectrum search · peak fitting · peak-position search · similarity matrix · spectrum arithmetic · waterfall · clustering · 2D imaging · reports
数据库：ROD 在线检索 · RRUFF 拉曼 / 红外 / XRD / 化学成分数据包||Databases: ROD online search · RRUFF Raman / IR / XRD / chemistry packages
矿物：内置特征峰归属库 + RRUFF 真实样品记录||Minerals: built-in characteristic-peak library + real RRUFF sample records
版本：%s||Version: %s
其他||Other
分析：  未知光谱检索（全库鉴定）、峰拟合(高斯/洛伦兹/伪Voigt)、\\n||Analysis:  unknown-spectrum search (whole library), peak fitting (Gaussian/Lorentzian/pseudo-Voigt),\\n
化学名称||Chemical name
化学式包含||Formula contains
化学式：%s||Formula: %s
化学成分（电子探针）||Chemistry (electron microprobe)
匹配||Matched
半高宽FWHM||FWHM
单侧||one-sided
占强度范围，越小越灵敏||of the intensity range; smaller is more sensitive
参考 ||Reference 
参考峰位||Reference peak
参考谱||Reference spectrum
叠加显示前 %d 个文件||Overlay the first %d files
另有「未命名样品 %s」（分数 %.0f）更接近，其峰位 %s；||Another unnamed sample %s (score %.0f) is even closer, with peaks %s;
可下载更大 / 质量更高的数据包后再检索以提高把握。||Download a larger / better package and search again to gain confidence.
可作价态/物相线索，但该记录没有矿物名，无法据此定名。||It can serve as a phase/valence clue, but the record has no mineral name so it cannot name your mineral.
可信候选：%s（%s，库内 %d 条同名谱；领先第二名 %.0f 分）。||Reliable candidate: %s (%s, %d spectra of this mineral in the library; leads the runner-up by %.0f points).
可先用 --rruff-get 或 --import-pkg 准备数据。||Use --rruff-get or --import-pkg to prepare the data first.
可在“设置 → 数据文件夹…”中清理不再需要的数据包，或调高上限。||Clean up unneeded packages in "Settings -> Data folder..." or raise the limit.
可用“数据库 → RRUFF 数据源”下载后自动补全）||download it from "Database -> RRUFF data sources" to complete the index)
可能的候选：%s（%s），置信度一般。||Possible candidate: %s (%s), moderate confidence.
同一矿物只列最佳一条（库内同名谱数为该矿物在库中的条数）。\\n||Only the best entry per mineral is listed (the "library spectra" column counts that mineral in the library).\\n
名称 / 化学式||Name / formula
命中||Hits
命中 %d 种矿物。\\n%s||%d minerals found.\\n%s
命中/参考||Hits / reference
命中/参考峰数||Hits / reference peaks
在线检索数据库 · ROD（RRUFF 拉曼数据的官方开放库）||Search online databases · ROD (the open Raman database of RRUFF)
基线校正:||Baseline:
基线窗口(cm-1)：||Baseline window (cm-1):
处理参数：||Processing parameters:
多项式2阶||polynomial, order 2
多项式（2阶）||polynomial (order 2)
如 Zircon / 锆石，留空 = 不归属||e.g. Zircon, blank = no assignment
实测 ||Measured 
实测/参考||Measured / reference
实测化学式||Measured formula
实测峰位,参考峰位,偏差(cm-1),是否匹配||measured position,reference position,deviation (cm-1),matched
实测峰位||Measured peak
实测：%s        最佳匹配：%s        F1 %.0f%%    r=%.4f    谱角 %.1f°||Measured: %s        best match: %s        F1 %.0f%%    r=%.4f    angle %.1f°
宽：||Width:
对应标准值：||Standard value:
将删除以下已下载数据包（含索引），共 %.0f MB：\\n%s\\n\\n||The following downloaded packages (including indexes) will be deleted, %.0f MB in total:\\n%s\\n\\n
将在 ROD 数据库（RRUFF 拉曼数据）检索以下关键词，\\n||The following keywords will be searched in ROD (RRUFF Raman data),\\n
尖峰去除(窗口%d, 阈值%.1f)||spike removal (window %d, threshold %.1f)
尖峰窗口(点)：||Spike window (points):
尖峰阈值(噪声倍数)：||Spike threshold (x noise):
峰位(cm-1)||Position (cm-1)
峰位、FWHM 由本工具自动识别，请在发表前人工核对。||Positions and FWHMs are detected automatically; please verify manually before publication.
峰位归属参考：%s||Peak-assignment reference: %s
峰位归属矿物：||Assign peaks to mineral:
峰灵敏阈值(%)：||Peak sensitivity threshold (%):
峰识别阈值 %.1f%% 强度范围，最小峰间距 %.1f cm-1||peak threshold %.1f%% of the intensity range, minimum separation %.1f cm-1
（无数据）||(no data)
图片缺失：%s||missing image: %s
峰位(cm-1),强度,相对强度(%),半高宽FWHM,峰突出度,来源||position (cm-1),intensity,relative intensity (%),FWHM,prominence,source
已下载的数据包里没有 "%s"。\\n\\n可依次下载以下数据包并自动重试：\\n%s||"%s" is not in the downloaded packages.\\n\\nThe following packages can be downloaded in order and retried automatically:\\n%s
已下载，未建索引||downloaded, not indexed
已下载，索引 %d 条||downloaded, %d entries indexed
已生成自包含 HTML 报告（图片已内嵌）：\\n%s\\n\\n||Self-contained HTML report generated (images embedded):\\n%s\\n\\n
平均偏差||Mean deviation
平均强度(%d条)||mean intensity (%d)
平滑:%s 窗口%d点||smoothing: %s, window %d points
平滑窗口(点)：||Smoothing window (points):
库内同名谱数||Library spectra
库内谱数||Library spectra
库里没有命名的矿物峰位接近（%s）||No named mineral has similar peak positions in the library (%s)
库里没有找到任何峰位接近的参考谱：可能该矿物不在已下载的数据包里，||No reference spectrum with similar peaks was found: the mineral may not be in the downloaded packages,
建议先清理旧数据包（设置 → 数据文件夹… → 清空），||Cleaning up old packages first is recommended (Settings -> Data folder... -> Clear),
建议再用配对报告核对峰位对照表。||Verify the peak comparison table with a pairing report.
强峰命中||Strong-peak hits
强峰命中 = 未知谱最强 %d 个峰里命中几个。||Strong-peak hits = how many of the %d strongest peaks of the unknown spectrum were found.
强度||Intensity
强度差||Intensity difference
归一化:||Normalization:
归一化强度||Normalized intensity
归属||Assignment
归属文本参考内置矿物特征峰表（容差 8 cm-1），仅供参考。||Assignments refer to the built-in characteristic-peak table (tolerance 8 cm-1) for reference only.
总强度||Total intensity
总览||Overview
成功 %d 个，跳过 %d 个。\\n汇总统计：%s||Succeeded %d, skipped %d.\\nSummary: %s
或把数据文件夹改到空间更大的分区。||Or move the data folder to a partition with more space.
或激光波长/谱区与库中不同，或这不是拉曼谱。||or the laser wavelength / spectral range differs from the library, or this is not a Raman spectrum.
或点“选择文件…”直接指定。||or click "Choose a file..." to pick one directly.
或这不是拉曼谱（峰位单位/谱区不同）。||or this is not a Raman spectrum (different units or range).
手动||manual
手动配对||Manual pairing
手动配对（数据库 %d 条）||Manual pairing (database %d)
批量||bulk
报告为单个 HTML 文件，图片已内嵌；可用浏览器“打印 → 另存为 PDF”，||The report is a single HTML file with embedded images; in a browser use "Print -> Save as PDF",
拉曼光谱配对对比报告||Raman pairing comparison report
指定波数附近的峰强度||intensity of the peak near a given wavenumber
按可信度给出候选矿物。||and lists candidate minerals by confidence.
排名||Rank
数据包||Packages
数据库：ROD 在线检索、RRUFF 拉曼/红外/XRD/化学成分数据包、\\n||Database: ROD online search, RRUFF Raman/IR/XRD/chemistry packages,\\n
数据文件夹||Data folder
数据文件夹 · 位置 / 占用 / 清理||Data folder · location / usage / cleanup
数据点数||Points
数据链接||Data link
文件夹批处理||Batch a folder
文本(*.txt)||Text (*.txt)
方式||Mode
无||None
是否匹配||Matched
是否把现有数据一并移动到新位置？\\n（数据包较大时可能要一会儿）||Move the existing data to the new location?\\n(May take a while for large packages)
是否搬移已有数据||Move existing data
是否现在下载最小的数据包（未评级·非定向，12 MB）？||Download the smallest package now (unrated/unoriented, 12 MB)?
晶系||Crystal system
晶系：%s||Crystal system: %s
晶胞参数 / 晶系||Cell parameters / crystal system
最佳配对峰位对照（容差 %.1f cm-1）：%s||Best peak comparison (tolerance %.1f cm-1): %s
最佳配对峰位对照（容差 5 cm-1）：%s||Best peak comparison (tolerance 5 cm-1): %s
最大值=1||max = 1
最小-最大||min-max
未下载||not downloaded
未命名||unnamed
未建索引||not indexed
未归属||unassigned
未找到，是否下载更大的数据包？||Not found. Download a larger package?
未知||unknown
未知光谱 vs 最佳候选||Unknown spectrum vs best candidate
未知光谱 vs 最佳候选 %s||Unknown spectrum vs best candidate %s
未知光谱 × %s||Unknown spectrum x %s
未知光谱检索 · 全库鉴定||Unknown-spectrum search · whole-library identification
未评级 · 定向||unrated · oriented
未评级 · 非定向||unrated · unoriented
本地参考谱库（已导出的 CSV）不受影响。\\n确定继续吗？||The local reference library (exported CSVs) is not affected.\\nContinue?
本地数据库为空。\\n请先用“数据库 → 在线检索数据库…”下载参考谱线。||The local database is empty.\\nUse "Database -> Search online databases..." to download reference spectra.
本地数据库还没有参考谱线。\\n是否现在在线检索并下载？||There are no reference spectra yet.\\nSearch and download them now?
本地还没有 RRUFF 数据包。\\n||No RRUFF packages yet.\\n
样品描述||Sample description
样品：%s   |   ||Sample: %s   |   
横坐标最大值：||X max:
横坐标最小值：||X min:
纵坐标最大值：||Y max:
纵坐标最小值：||Y min:
没有可靠匹配（有名字的最高分 %.0f）。可能该矿物不在已下载数据包里，||No reliable match (best named score %.0f). The mineral may not be in the downloaded packages,
波长||Wavelength
波长(nm)||Wavelength (nm)
注意前几名分数很接近（仅领先 %.0f 分），||Note that the top scores are very close (only %.0f points apart);
洛伦兹||Lorentzian
清理数据包||Clean up packages
滚动最小值||rolling minimum
滚动最小值 / 滚动球用||for rolling minimum / rolling ball
滚动球||rolling ball
瀑布图 / 叠加图偏移：||Waterfall / overlay offset:
特征拉曼峰（cm-1）：||Characteristic Raman peaks (cm-1):
现在打开查看吗？\\n（浏览器里可“打印 → 另存为 PDF”）||Open it now?\\n(In a browser you can "Print -> Save as PDF")
理想化学式||Ideal formula
生成时间||Generated
用法：选中一行看详情，再点“作为峰位归属参考”。||How to use: select a row for details, then click "Use as peak-assignment reference".
命中 %d 种矿物。\\n%s||%d minerals matched.\\n%s
\\n\\n（正在查找 RRUFF 本地样品记录…）||\\n\\n(looking up the local RRUFF sample record ...)
\\n\\n（本地数据包里暂无该矿物的样品记录；可用“数据库 → RRUFF 数据源”下载后自动补全）||\\n\\n(no sample record for this mineral in the local packages; download one from "Database -> RRUFF data sources" to complete it automatically)
已生成自包含 HTML 报告（图片已内嵌）：\\n%s\\n\\n现在打开查看吗？\\n（浏览器里可“打印 → 另存为 PDF”）||Self-contained HTML report generated (images embedded):\\n%s\\n\\nOpen it now?\\n(in the browser you can use "Print -> Save as PDF")
由 晶体数据处理工具 生成 · 共 %d 条光谱||Generated by Crystal Data Toolkit · %d spectra
晶体数据处理工具||Crystal Data Toolkit
相关系数||Correlation
相对强度(%)||Rel. intensity (%)
矿物||Mineral
矿物信息与拉曼峰归属||Mineral info and Raman peak assignment
矿物名||Mineral
确定要清空「%s」吗？\\n%s\\n\\n此操作不可撤销。||Clear "%s"?\\n%s\\n\\nThis cannot be undone.
确认清理||Confirm cleanup
磁盘剩余空间不足：本次约需 %.0f MB，可用仅 %.0f MB。\\n||Not enough disk space: about %.0f MB is needed but only %.0f MB is free.\\n
移动平均||moving average
突出度||Prominence
第%d行||row %d
第1对 实测/标准：||Pair 1  measured / standard:
第2对 实测：||Pair 2  measured:
第一次使用请先【建立 / 更新特征索引】。||On first use, click [Build / update feature index] first.
第一步：下载一个数据包（自动建索引）。第二步：按矿物名或 RRUFF 编号检索。||Step 1: download a package (indexed automatically). Step 2: search by mineral name or RRUFF ID.
第三步：导出到本地库，即可绘图 / 配对比较。||Step 3: export to the local library to plot / pair-compare.
簇%d（%d 条）||cluster %d (%d)
簇：||Clusters:
精算||re-scored
索引||indexed
索引 %d 条||%d indexed
索引条数||Index entries
红外、XRD、化学成分包同样适用。||The IR, XRD and chemistry packages work the same way.
红外光谱 IR（RAW）||IR spectra (RAW)
线性||linear
线性（端点连线）||linear (endpoints joined)
综合分||Score
聚类分析||Cluster analysis
聚类距离（1 − 相关系数）||cluster distance (1 - correlation)
能力参考 RRUFF 项目所列工具（RamanCrystalHunter、RamanLab 等）||Feature set inspired by RRUFF-listed tools (RamanCrystalHunter, RamanLab, ...)
自动||auto
自动分割阈值 %.3f||auto cut %.3f
自动分割阈值（1 − 相关系数，留空 = 自动）：||Auto cut (1 - correlation; blank = auto):
自动配对 · 在线检索||Auto-pair · online search
自动配对（在线，新下载 %d 条）||Auto-pair (online, %d newly downloaded)
自动配对（本地库 %d 条）||Auto-pair (local library, %d)
评分方式||Scored by
识别峰数||Peaks found
说明书结束。祝实验顺利！||End of the guide. Good luck with your experiments!
请至少勾选一种输出：Excel / PNG / CSV / 峰列表。||Tick at least one output: Excel / PNG / CSV / peak list.
请选择输出文件夹，或勾选“保存到源文件所在目录”。||Choose an output folder or tick "Save next to the source file".
读入：.jws / .csv / .spc / .jdx / .txt / .xlsx\\n||Reads: .jws / .csv / .spc / .jdx / .txt / .xlsx\\n
谱段替换 / 拼接||Range replacement / stitching
谱段替换预览（替换 %d 点）||Range replacement preview (%d points replaced)
谱角||Spectral angle
越小越激进，建议 8~15||smaller is more aggressive; 8-15 recommended
输出：Excel(含图表) / PNG / CSV / 峰列表 / 峰拟合 / JCAMP-DX\\n\\n||Outputs: Excel (chart) / PNG / CSV / peak list / peak fit / JCAMP-DX\\n\\n
这种情况也可能是库中没有对应矿物，请结合峰位人工判断。||This can also happen when the mineral is not in the library; please judge from the peak positions.
迭代多项式||iterative polynomial
迭代多项式用||for iterative polynomial
迭代多项式（推荐）||iterative polynomial (recommended)
迭代次数：||Iterations:
迭代阶数：||Order:
选择好未知光谱后，点【开始检索】。||After choosing the unknown spectrum, click [Search].
通道%d||channel %d
配对||Pairing
配对排名（共 %d 条参考谱，按峰位匹配 F1 排序）||Pairing ranking (%d reference spectra, by peak-match F1)
配对：%s  ↔  %s   (r=%.3f)||Pairing: %s  <->  %s   (r=%.3f)
鉴定状态||Identification status
需要先下载数据包||Download a package first
预处理：尖峰去除、基线(线性/多项式/迭代多项式/滚动最小值/滚动球)、\\n||Preprocessing: spike removal, baseline (linear/polynomial/iterative/rolling minimum/rolling ball),\\n
高斯||Gaussian
高级设置 · 处理 / 校准 / 坐标轴 / 峰 / 图幅||Advanced settings · processing / calibration / axes / peaks / size
高：||Height:
（含 %d 个子谱，取第 1 个）||(%d sub-spectra; using the first)
（尚未选择）||(nothing selected)
（无）||(none)
（未命名样品）||(unnamed sample)
（说明书版本：%s）||(guide version: %s)
语言 / Language||Language
中文||Chinese
界面语言已切换为 %s||UI language switched to %s
名称||name
化学式||formula
元素||element
参考谱库||Reference library
RRUFF数据包||RRUFF packages
分析结果||Analysis results
三斜晶系||triclinic
三方晶系||trigonal
六方晶系||hexagonal
单斜/正交||monoclinic/orthorhombic
单斜晶系||monoclinic
四方晶系||tetragonal
正交晶系||orthorhombic
立方晶系||cubic
下载并建索引：--rruff-get 数据包key||Download and index: --rruff-get package-key
使用说明书 · 晶体数据处理工具||User Guide · Crystal Data Toolkit

# ===== 矿物特征峰归属文本 =====
晶格振动||lattice vibration
外部振动||external mode
外部振动/晶格模式||external mode / lattice mode
Zr-O 振动||Zr-O vibration
Zr-O 伸缩||Zr-O stretching
Zr-O 伸缩（特征强峰）||Zr-O stretching (strong characteristic peak)
Si-O 伸缩||Si-O stretching
Si-O 伸缩（特征峰）||Si-O stretching (characteristic peak)
Si-O 弯曲||Si-O bending
Si-O 反对称伸缩||Si-O antisymmetric stretching
ν1(SiO4) 对称伸缩||nu1(SiO4) symmetric stretching
ν1(SiO4) 对称伸缩（双峰）||nu1(SiO4) symmetric stretching (doublet)
ν2(SiO4) 弯曲振动||nu2(SiO4) bending
ν3(SiO4) 反对称伸缩（最强峰）||nu3(SiO4) antisymmetric stretching (strongest)
ν1(CO3) 对称伸缩（最强峰）||nu1(CO3) symmetric stretching (strongest)
ν1(CO3)（最强峰）||nu1(CO3) (strongest)
ν3(CO3) 反对称伸缩||nu3(CO3) antisymmetric stretching
ν4(CO3) 弯曲||nu4(CO3) bending
ν1(SO4) 对称伸缩（最强峰）||nu1(SO4) symmetric stretching (strongest)
ν1(SO4)（最强峰）||nu1(SO4) (strongest)
ν2(SO4) 弯曲||nu2(SO4) bending
ν3(SO4) 反对称伸缩||nu3(SO4) antisymmetric stretching
ν1(PO4) 对称伸缩（最强峰）||nu1(PO4) symmetric stretching (strongest)
ν3(PO4) 反对称伸缩||nu3(PO4) antisymmetric stretching
ν1 A1 Si-O 对称伸缩（最强峰）||nu1 A1 Si-O symmetric stretching (strongest)
OH 伸缩||OH stretching
内层 OH 伸缩||inner OH stretching
表面 OH 伸缩||surface OH stretching
Al-OH 弯曲||Al-OH bending
Al-OH（宽）||Al-OH (broad)
Fe-OH 弯曲||Fe-OH bending
Al-O 振动||Al-O vibration
S-S 伸缩||S-S stretching
Ca-F 伸缩||Ca-F stretching
双磁子散射（宽峰）||two-magnon scattering (broad)
D 带（缺陷诱导）||D band (defect induced)
G 带（sp2 骨架）||G band (sp2 network)
2D 带（二阶）||2D band (second order)
sp3 C-C 伸缩（特征单峰）||sp3 C-C stretching (single characteristic peak)
E2g Mo-S 面内伸缩（最强峰）||E2g Mo-S in-plane stretching (strongest)
A1g Mo-S 面外伸缩||A1g Mo-S out-of-plane stretching
TO/LO Zn-S 伸缩||TO/LO Zn-S stretching
Ag S-S 伸缩（最强峰）||Ag S-S stretching (strongest)
Eg S-S 伸缩||Eg S-S stretching
Eg Ti-O 伸缩||Eg Ti-O stretching
Eg Ti-O 伸缩（很强）||Eg Ti-O stretching (very strong)
A1g Ti-O 伸缩（最强峰）||A1g Ti-O stretching (strongest)
B2g Ti-O 伸缩（弱）||B2g Ti-O stretching (weak)
A1g Al-O（最强）||A1g Al-O (strongest)
A1g Sn-O（最强）||A1g Sn-O (strongest)
B1g 晶格振动（弱）||B1g lattice vibration (weak)
Eu 晶格||Eu lattice
T2g（特征）||T2g (characteristic)
A1g（最强）||A1g (strongest)
用法：||Usage:
    双击“启动晶体数据处理工具.bat”或直接运行（不带参数）= 打开图形界面||    Double-click "启动晶体数据处理工具.bat" or run with no arguments = open the GUI
    jws2csv.py 文件/文件夹 [--xlsx --png --csv --peaks]    批量转换||    jws2csv.py FILE/FOLDER [--xlsx --png --csv --peaks]    batch convert
    jws2csv.py --identify 文件           未知光谱全库鉴定||    jws2csv.py --identify FILE        identify an unknown spectrum
    jws2csv.py --pair 文件               与本地库自动配对||    jws2csv.py --pair FILE            auto-pair against the local library
    jws2csv.py --pair-batch 文件夹       批量配对（找对不上的）||    jws2csv.py --pair-batch FOLDER    batch pairing (spot the mismatches)
    jws2csv.py --identify-batch 文件夹   批量鉴定（逐条给最佳候选）||    jws2csv.py --identify-batch FOLDER  batch identification (best candidate each)
    jws2csv.py --rruff-list              查看 RRUFF 数据包||    jws2csv.py --rruff-list           list RRUFF data packages
    jws2csv.py --mineral-search 名称     查内置矿物特征峰表||    jws2csv.py --mineral-search NAME  query the built-in mineral table
    jws2csv.py --manual [路径]           打印 / 导出说明书||    jws2csv.py --manual [PATH]        print / export the guide
    jws2csv.py --lang en|zh              切换界面语言||    jws2csv.py --lang en|zh           switch the UI language
    更多参数见说明书第 16 章（命令行速查）||    See chapter 16 of the guide for all options
已选 %d / 共 %d 个||%d of %d selected
共 %d 个文件||%d file(s)
还没有添加文件||No files yet
分析报告||Report
设置…||Settings...
图表设置 ▾||Chart settings ▾
图表设置 ▴||Chart settings ▴
非对称最小二乘（保峰）||Asymmetric least squares (peak-preserving)
SNIP（XRD 削峰背景）||SNIP (XRD peak-clipping background)
保存为 SVG||Save as SVG
svdkit 模块缺失||svgkit module missing
svgkit 模块缺失||svgkit module missing
先在右边预览一条谱||Preview a spectrum on the right first
光谱图||spectrum
已保存 SVG：%s（%d 条曲线，%.0f×%.0f mm）||SVG saved: %s (%d curves, %.0f x %.0f mm)
导出 SVG||Export SVG
尺寸模板||Size preset
色盲友好配色||Colour-blind-safe palette
对数 Y 轴||Log Y axis
断轴（从…到…，留空则不断）||Broken axis (from ... to ..., leave empty for none)
断轴的两个端点要填数字||Both ends of the broken axis must be numbers
红外换算：||Infrared correction:
键价和计算失败：%s||Bond valence calculation failed: %s
键价和（BVS）：Σ exp((R0−d)/0.37)||Bond valence sum (BVS): sum exp((R0-d)/0.37)
元素||Element
均值||Mean
最小||Min
最大||Max
  偏离最近整数超过 0.35 的原子：%d 个（可能混占位或 CIF 有问题）||  Atoms deviating more than 0.35 from the nearest integer: %d (mixed occupancy or a suspect CIF)
  缺 R0 参数（未参与计算）：%s||  No R0 parameter (excluded): %s
  非氧阴离子（未参与计算）：%s||  Non-oxygen anions (excluded): %s
不做||None
ATR 校正（穿透深度）||ATR correction (penetration depth)
Kubelka–Munk（漫反射）||Kubelka-Munk (diffuse reflectance)
拼版导出||Panel grid export
拼版导出（A/B/C）…||Panel grid (A/B/C)...
把选中的几张谱排成多面板，一张 SVG 出稿||Arrange the selected spectra as panels in one SVG
请先选中 2 个以上文件||Select at least two files first
拼版||panels
拼版已保存：%s（%d 张，%d 列）||Panel grid saved: %s (%d panels, %d columns)
图注（会另存为同名的 .caption.txt）||Caption (saved next to the SVG as .caption.txt)
保存…||Save...
已保存 SVG：%s（%d 条曲线，%.0f×%.0f mm，%s）||SVG saved: %s (%d curves, %.0f x %.0f mm, %s)
用标准样峰形：U=%.5f V=%.5f W=%.5f（R²=%.4f）||Using the standard-sample profile: U=%.5f V=%.5f W=%.5f (R2=%.4f)
标准样峰形不可用，回退到固定 0.12°：%s||Standard-sample profile unavailable, falling back to a fixed 0.12 deg: %s
分峰与不确定度||Peak decomposition & uncertainty
分峰与不确定度…||Peak decomposition & uncertainty...
标定曲线：%s   %d 点||Calibration: %s   %d points
  响应 = %.4f ± %.4f + (%.4f ± %.4f) × 浓度||  Response = %.4f ± %.4f + (%.4f ± %.4f) x concentration
  R² = %.5f   残差标准差 s = %.4f   LOD = %.3f   LOQ = %.3f||  R2 = %.5f   residual s = %.4f   LOD = %.3f   LOQ = %.3f
  响应 %.4f → 浓度 %.4f ± %.4f||  Response %.4f -> concentration %.4f ± %.4f
读标定曲线失败：%s||Reading the calibration failed: %s
--quant-y 要给数字||--quant-y needs a number
    jws2csv.py --calcurve 标定.csv --quant-y 1.23   标定曲线与定量反推||    jws2csv.py --calcurve CAL.csv --quant-y 1.23   calibration and inverse prediction
XRD 模块缺失（xrdlib.py 没找到）。||The XRD module is missing (xrdlib.py not found).
读峰表失败：%s||Reading the peak table failed: %s
峰表至少要有 2 行（2θ, 半高宽）||The peak table needs at least 2 rows (2theta, FWHM)
峰表至少要有 2 行（2θ, 半高全宽）||The peak table needs at least 2 rows (2theta, FWHM)
仪器展宽标定（%d 个标准峰）：U=%.5f V=%.5f W=%.5f  R²=%.5f||Instrument broadening (%d standard peaks): U=%.5f V=%.5f W=%.5f  R2=%.5f
标准样标定失败：%s||Calibrating against the standard failed: %s
  2θ        观测FWHM   仪器     校正后   表观D(nm)||  2theta   FWHM obs   inst    corrected   D_app(nm)
  （逐峰的 D 含应变贡献，所以随角度变小；晶粒尺寸以 W–H 结果为准）||  (per-peak D includes strain, so it drops with angle; take the W-H size as the answer)
Williamson–Hall：尺寸 %.1f nm   微应变 %.5f   R² = %.4f||Williamson-Hall: size %.1f nm   strain %.5f   R2 = %.4f
W–H 拟合失败：%s||W-H fitting failed: %s
    jws2csv.py --xrd-peaks 峰表.csv [--xrd-instrument 标准样.csv]   晶粒尺寸与应变||    jws2csv.py --xrd-peaks PEAKS.csv [--xrd-instrument STD.csv]   crystallite size and strain
原位序列要给一个跟踪峰位：--series-peak 26.6||In-situ series needs a tracked peak: --series-peak 26.6
找序列文件失败：%s||Finding the series files failed: %s
目录里没有谱文件：%s||No spectra in that folder: %s
一个谱也没读进来||Not a single spectrum could be read
原位序列：%d 帧   跟踪峰 %.2f° ±%.2f°||In-situ series: %d frames   tracking %.2f° ±%.2f°
序列||Series
峰位||Centre
半高宽||FWHM
半高全宽||FWHM
  峰位从 %.3f 变到 %.3f（Δ=%.3f°）||  Centre moved from %.3f to %.3f (delta %.3f°)
  半高宽从 %.3f 变到 %.3f||  FWHM went from %.3f to %.3f
  半高全宽从 %.3f 变到 %.3f||  FWHM went from %.3f to %.3f
跟踪表已保存：%s||Tracking table saved: %s
写跟踪表失败：%s||Writing the tracking table failed: %s
    jws2csv.py --xrd-series 目录 --series-peak 26.6   原位序列：峰位/半宽随温度||    jws2csv.py --xrd-series FOLDER --series-peak 26.6   in-situ centre/FWHM versus temperature
    jws2csv.py --xrd-series 目录 --series-peak 26.6   原位序列：峰位/半高全宽随温度||    jws2csv.py --xrd-series FOLDER --series-peak 26.6   in-situ centre/FWHM versus temperature
定量表里没有有效行（需要：相名, 强度, RIR[, 强度误差]）||No valid rows in the QPA table (need: phase, intensity, RIR[, intensity error])
RIR 定量失败：%s||RIR quantification failed: %s
RIR 定量相分析（%d 相）||RIR quantitative phase analysis (%d phases)
相||Phase
质量分数||Fraction
误差||Error
  合计 %.2f%%||  Total %.2f%%
读谱失败：%s||Reading the pattern failed: %s
结晶度计算失败：%s||Crystallinity calculation failed: %s
结晶度：%.1f%%   晶相面积 %.1f   非晶面积 %.1f   晶峰 %d 个||Crystallinity: %.1f%%   crystalline area %.1f   amorphous area %.1f   peaks %d
    jws2csv.py --xrd-qpa 定量表.csv    RIR 相含量；--xrd-crystallinity 谱.csv   结晶度||    jws2csv.py --xrd-qpa QPA.csv    RIR phase fractions; --xrd-crystallinity PATTERN.csv   crystallinity
定量（标定曲线）…||Quantification (calibration)...
用一组已知浓度的标准样建曲线，再反推未知样的浓度||Build a curve from standards of known concentration, then invert an unknown
框选谱段，拟合成多个峰，每个参数带 ±||Select a range, fit several peaks, every parameter gets a ±
先在右侧预览一条谱，再来分峰。||Preview a spectrum on the right first, then decompose peaks.
区间||Range
峰数上限||Max peaks
共享半高宽||Shared FWHM
共享半高全宽||Shared FWHM
点“开始拟合”||Click Start fitting
开始拟合||Start fitting
保存结果 CSV…||Save result CSV...
关闭||Close
区间或峰数填得不对||The range or peak count is not valid
拟合中…（重叠峰要重启十几次，约几秒）||Fitting... (overlapped peaks restart a dozen times, a few seconds)
拟合失败：%s||Fitting failed: %s
先跑一次拟合再保存||Run a fit before saving
已保存：%s||Saved: %s
保存失败：%s||Saving failed: %s
误差来自由拟合协方差估的标准差（±1σ）。||Errors are standard deviations from the fit covariance (±1 sigma).
区间 %.2f ~ %.2f   %d 个峰   R² = %.4f   自由度 %d||Range %.2f - %.2f   %d peaks   R2 = %.4f   dof %d
背景 %.3f ± %.3f||Background %.3f ± %.3f
R² = %.4f   %d 个峰||R2 = %.4f   %d peaks
分峰：%s||Peak fit: %s
拟合||Fit
峰%d||Peak %d
    jws2csv.py --fit-peaks 谱.csv --fit-range 600,700   多峰拟合（带误差）||    jws2csv.py --fit-peaks FILE.csv --fit-range 600,700   multi-peak fit with error bars
多峰拟合失败：%s||Multi-peak fitting failed: %s
多峰拟合：%s  区间 %.1f–%.1f  %d 个峰  R²=%.4f  自由度 %d||Multi-peak fit: %s  range %.1f-%.1f  %d peaks  R2=%.4f  dof %d
拟合区间不合法（左端要小于右端）||Invalid fit range (left must be smaller than right)
拟合区间里数据点太少（少于 8 个），请扩大区间||Too few points in the fit range (fewer than 8); widen it
这一段里没有找到峰，试试降低“峰阈值”或换个区间||No peaks found in this range; lower the peak threshold or pick another range
读不了这个文件：%s||Cannot read this file: %s
谱算法模块缺失（speclib.py 没找到）。||The spectrum algorithm module is missing (speclib.py not found).
分峰结果已保存：%s||Fit result saved: %s
写 CSV 失败：%s||Writing the CSV failed: %s
适应窗口||Fit to window
滚轮缩放 · Shift+滚轮纵轴 · 中键拖动平移 · Ctrl+0 复位||Wheel to zoom · Shift+wheel for Y · middle-drag to pan · Ctrl+0 to reset
刻度 %s||Ticks %s
网格||Grid
标注峰位||Peak marks
纵轴数值||Y ticks
峰位数值||Peak values
图例：右侧||Legend: right
图例：上方||Legend: top
图例：下方||Legend: bottom
图例：图内||Legend: inside
图例：隐藏||Legend: hidden
筛选：||Filter: 
清空||Clear
预览||Preview
在资源管理器中显示||Show in Explorer
复制路径||Copy path
从列表移除||Remove from list
最近打开||Recent files
（还没有打开过文件）||(no files opened yet)
清除记录||Clear list
文件不存在：%s||File not found: %s
拖入 %d 项，新增 %d 个文件。||Dropped %d item(s); %d new file(s) added.
运行日志 ▾||Run log ▾
运行日志 ▸||Run log ▸
衍射模拟与比对||Diffraction simulation and matching
文件||Files
检索||Search
结构||Structure
分析||Analysis
在线检索谱库（ROD / RRUFF）…||Online spectrum search (ROD / RRUFF)...
按矿物名或编号在线找参考谱，可批量下载||Find reference spectra by mineral or ID; batch download
未知谱全库鉴定…||Identify an unknown spectrum...
拿实测峰位在整个参考库里比对，给候选矿物||Match peak positions against the whole library
结构库在线检索（COD / AMCSD / RRUFF）…||Online structure search (COD / AMCSD / RRUFF)...
按矿物名或化学式找 CIF，下载后直接看三维||Find a CIF by mineral or formula and view it in 3D
RRUFF 数据源（拉曼 / 红外 / XRD / 成分）…||RRUFF data sources (Raman / IR / XRD / chemistry)...
管理本地 RRUFF 数据包，离线检索||Manage local RRUFF packages and search offline
晶体结构视图（CIF）…||Crystal structure view (CIF)...
旋转缩放、量键长、导出三视图||Rotate, zoom, measure bonds, export three views
衍射模拟与比对（XRD）…||Diffraction simulation and matching (XRD)...
由结构算模拟谱，或与实测谱做峰位比对||Simulate a pattern from the structure or match a measured one
重建结构库索引||Rebuild structure index
导入过旧版？按磁盘上的 CIF 重新登记矿物名||Imported with an older build? Re-register mineral names from disk
峰拟合（选中文件）||Peak fitting (selected)
高斯 / 洛伦兹 / 伪 Voigt，含 R²||Gaussian / Lorentzian / pseudo-Voigt with R²
配对比较（手动 / 自动）…||Pairing (manual / auto)...
实测谱 ↔ 标准谱，峰位匹配 F1||Measured vs reference, peak-match F1
聚类分析 + 主成分…||Clustering + PCA...
看一组谱分成几类||See how a group of spectra clusters
二维成像热图…||2D mapping...
按点位画强度/峰位分布||Map intensity or peak position over the grid
多数据图叠加…||Overlay spectra...
多条谱叠在一起比||Compare several spectra on one chart
瀑布图||Waterfall
纵向错开看有哪些峰||Offset vertically to see which peaks exist
批处理文件夹…||Batch a folder...
整目录预处理 + 峰表 + 出图 + 汇总||Preprocess, peak tables, charts and a summary for a whole folder
导出分析报告…||Export report...
自包含 HTML，可打印||Self-contained HTML, printable
结构库索引已重建：%d 个文件。||Structure index rebuilt: %d file(s).
重建索引失败：%s||Rebuilding the index failed: %s
缺少 structure_import.py。||structure_import.py is missing.
晶体数据处理工具 · 光谱 / 衍射 / 结构||Crystal Data Toolkit · spectra / diffraction / structures
晶体数据处理工具 · Crystal Data Toolkit||Crystal Data Toolkit
衍射比对…||Diffraction…
在线检索…||Online search...
衍射模拟与比对（XRD）…||Diffraction simulation and matching (XRD)...
选结构文件；要比对再选实测谱（两列文本/CSV）。||Pick a structure file; add a measured pattern (two columns) to compare.
结构文件（CIF）：||Structure file (CIF):
实测谱（可选）：||Measured pattern (optional):
浏览…||Browse...
结构文件||Structure file
实测谱||Measured pattern
先选一个结构文件。||Choose a structure file first.
模拟失败：%s||Simulation failed: %s
保存模拟衍射图||Save simulated pattern
出图失败：%s||Rendering failed: %s
模拟衍射：%s（%d 条反射）→ %s\n||Simulated: %s (%d reflections) -> %s\n
模拟完成：最强峰 2θ = %.2f°||Done: strongest peak 2theta = %.2f deg
比对需要同时选结构文件与实测谱。||Matching needs both a structure file and a measured pattern.
比对失败：%s||Matching failed: %s
r=%.3f · 命中 %d/%d · 零点 %.2f° · 判定：%s||r=%.3f, matched %d/%d, zero shift %.2f deg, verdict: %s
保存比对图||Save comparison image
比对图：%s\n||Comparison image: %s\n
出比对图失败：%s\n||Rendering the comparison image failed: %s\n
模拟衍射并出图||Simulate and save
与实测比对||Match against measured
"""
