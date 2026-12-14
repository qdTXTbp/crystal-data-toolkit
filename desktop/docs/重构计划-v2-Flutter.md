# 重构计划 v2 · Flutter 前端

> **决策变更**：UI 层从「原生 HTML/CSS/JS」改为 **Flutter（Dart，Windows 桌面）**。
> 后端（core/ + server/ + 测试）**完全不变**，HTTP 契约照旧。
> v1 已完成的部分继续有效：core 拆包、server 拆分、72 个测试、docs/API.md。

---

## 0. 为什么改，改了什么

| 项 | v1（已完成） | v2（本计划） |
|---|---|---|
| 计算层 | `core/` 9 模块 3,405 行 | **不变** |
| 接口层 | `server/` 7 文件，11 个路由 | **不变**（Flutter 复用同一套 HTTP） |
| 界面 | `webui/` 原生 HTML+JS，715 行 | `flutter_ui/`（Dart），webui 降级为过渡/回退 |
| 测试 | 72 个 | 继续 72 个；Flutter 侧另加 widget 测试 |

**关键判断**：Flutter 不直连 Python，仍然走本机 HTTP。
这意味着后端一行不用改，接口契约（docs/API.md）直接复用——这是 v1 把界面与计算拆开带来的红利。

---

## 1. 环境前置条件（实测，2026-12）

| 项 | 状态 | 影响 |
|---|---|---|
| Flutter SDK | **未安装** | 必须先装，约 1 GB 下载 |
| Dart | 未安装（随 SDK） | 同上 |
| VS 2022 BuildTools + MSVC 14.44 | **已装** | Flutter Windows 桌面正需要它 |
| 磁盘 | C: 46.1 GB 可用 / F: 41.6 GB 可用 | 够（SDK+构建产物约 3–4 GB） |
| storage.googleapis.com | **不通**（HTTP 000） | 官方直连下载会失败 |
| storage.flutter-io.cn（官方 CN 镜像） | **通**（200） | 用它下 SDK |
| pub.dev | 通（200） | 需要第三方包时才用 |

**必须设置**（否则 flutter 首次运行会卡在下载）：

```
FLUTTER_STORAGE_BASE_URL=https://storage.flutter-io.cn
PUB_HOSTED_URL=https://pub.flutter-io.cn
```

---

## 2. 目标架构 v2

```
┌─────────────────────────────┐
│ flutter_ui/  (Dart)         │  三栏 + 峰表 + 手势，零第三方包
│ Win32 窗口，Material 3      │
└──────────────┬──────────────┘
               │ HTTP / JSON / PNG        ← 与 webui 完全相同的一套
┌──────────────▼──────────────┐
│ server/  (薄接口层)          │  路由 + 参数白名单
└──────────────┬──────────────┘
               │
┌──────────────▼──────────────┐
│ core/  (纯计算)              │  读取 / 峰 / 拟合 / 渲染 / i18n / 设置
└─────────────────────────────┘

过渡期并存：app_tk.py（旧 Tk 界面）、webui（浏览器回退）
```

**硬约束**

1. `core/` 不含 tkinter（已有测试盯着）。
2. 前端不写业务逻辑，数值全部来自 HTTP。
3. Flutter 侧**默认零第三方包**（只用 dart:io HttpClient）；要引包必须单独说明理由并记录。
4. 界面语言仍走 `core/i18n.py` 的词表（Flutter 侧只读接口返回的文本，不自己造文案）。

---

## 2.5 UI 规格来源：crystal-ui-v5.html（唯一视觉基准）

**是，仍然以 F:\NEW\tool test\ui-demos\crystal-ui-v5.html 为模板。**
但它是**规格**，不是依赖：Flutter 不复用它的 HTML/CSS/JS，而是照着它的结构与交互重新实现。

保留 v5 的好处是验收标准明确——每个阶段都拿同一个 1500×940 视口截图对照，不靠嘴描述。

| v5 里的东西 | Flutter 对应实现 | 备注 |
|---|---|---|
| 顶栏 44px（logo / 路径 / 添加 / 主题） | `Row` + `IconButton` | 固定高 44 |
| 三页签（文件/结构/绘图） | 自定义 `Row` + 下划线高亮 | 不用 TabBar，样式难对齐 v5 |
| 三栏 232 / 自适应 / 300 | `Row[ SizedBox(232), Expanded, SizedBox(300) ]` | 与 v5 同宽 |
| 底部峰表 168px，只跨中栏 | `Column[ Expanded(画布), SizedBox(168, 峰表) ]` 放在中栏内 | v5 的 grid 语义 |
| 项目树（目录分组 + 折叠 + × 移除） | `ListView` + 自绘分组行 | |
| 画布 + 虚线选框 | `Stack[ Image, Positioned(CustomPaint 框) ]` | 选框要压在图上 |
| 检查器分区（预处理/找峰/拟合/选中峰/选区） | `SingleChildScrollView(Column)` | 顺序照 v5 |
| 峰表 / 工作表双页签 | `Row` 切换 + `DataTable` | |
| 状态栏 22px | `Container(height:22)` | 左状态点、右版本号 |
| 浅/深色 CSS 变量 | `ThemeData` + `ColorScheme` | 同一套色值：#eef1f6 / #1c2430 / #1a5fb4 |
| Ctrl+K 命令面板 | `showDialog` + 过滤 `ListView` | |
| 滚轮缩放 / Shift 平移 / 左键拖选 | `Listener(onPointerSignal)` + `GestureDetector` | 换算仍用后端返回的 geom |
| Microsoft YaHei UI 字体 | `TextStyle(fontFamily: 'Microsoft YaHei UI')` | Windows 自带 |

**与 v5 的唯一实质差异**：v5 里图型是浏览器直接渲染 SVG；Flutter 侧要不要引 `flutter_svg` 还没定（见第 4 节取舍表）。
如果不想引包，就由后端把 charts.py 的 SVG 转成 PNG 再给 Flutter——多一次转换，但保持零依赖。

**验收方式**：每个阶段的截图与 v5 同视口并排比对，差异逐条记录在进度表里。

---

## 3. 阶段

### P0 · 工具链与骨架（**已完成**）

**实测结论（2026-12-04）**

| 项 | 结果 |
|---|---|
| SDK | Flutter 3.50.1 / Dart 3.14.0，解压在 F:\toolchains\flutter（3.3 GB） |
| 下载 | storage.flutter-io.cn，1.74 GB，17 MB/s |
| doctor | Flutter √ / Visual Studio √（MSVC 14.44）/ Android ✗ / Chrome ✗（与本项目无关） |
| 工程 | flutter_ui/（lib/api.dart + theme.dart + main.dart，窗口平台目录由 flutter create 生成） |
| 构建 | flutter build windows --debug → 26 s 首次、后续约 8 s |
| 运行 | 已连本机 8770 接口取到真数据（文件、光谱 PNG、峰表） |

**踩到的坑（务必保留结论）**

1. **本机缩放 250%**。runner 的 manifest 默认 PerMonitorV2：请求 1280×760 逻辑尺寸会被放大成
   3200×1900 物理，系统把窗口裁到屏幕大小，而 Flutter 仍按 3200 宽渲染 —— 右侧检查器、底部峰表、
   状态栏整块消失。改为 `unaware` 后 dpr=1.00，逻辑像素=物理像素，布局 1:1。
   （同一个原因也让之前的 WebView2 截图"缺半边"——不是渲染 bug，是 DPI。）
2. **Dart 字符串不能跨行**。用工具写文件时 \n 若被写成真实换行，analyze 会报 unterminated_string_literal。
3. **MSVC 代码页 936**。main.cpp 里写中文注释会触发 C4819（被当成错误），需要文件带 UTF-8 BOM。
4. 模板自带 test/widget_test.dart 引用 MyApp，删掉。

| 交付 | 验收 |
|---|---|
| Flutter SDK 3.50.x 解压到 F:\toolchains\flutter，`flutter doctor` 通过 Windows 桌面 | 能 `flutter devices` 看到 Windows |
| `flutter_ui/` 由 `flutter create` 生成平台目录 | `flutter analyze` 零 error |
| 最小可跑：起 server → 窗口拉 `/api/state` 显示文件数 | 窗口能开、数字正确 |

风险：首次 `flutter run` 还要下载引擎产物（走镜像）；杀毒软件可能拦截。

### P1 · 文件与预览（**交互部分已完成，2026-12-04**）

用合成鼠标事件（SetCursorPos + mouse_event，按客户区坐标换算）实测通过：

| 交互 | 结果 |
|---|---|
| 页签切换 | 绘图页签 → 出版版式（y 轴带刻度），右栏标题跟着变「图形」 |
| 拖选区间 | 状态栏「已选 243.5 – 668.0 cm⁻¹」，峰表从 3 条过滤到 1 条（只留 420.2） |
| 点击选中峰 | 右栏「选中峰」显示 420.2 cm⁻¹ / 半高宽 44.8 / 净峰高 940.1 / 基线 119.3 |
| 滚轮缩放 | 横轴 200–1300 → 400–1100，画布提示变「已缩放」 |

单元测试 test/geom_test.dart 覆盖坐标换算、缩放夹取、平移方向、峰吸附（5 项全过）。

**分峰拟合面板（P2 第一屏，已完成 2026-12-04）**

右栏「分峰拟合」：峰数上限 −/+（1–8）、±1σ 与同宽开关、拟合选区 / 返回光谱按钮、结果表。

实测（合成鼠标点击「拟合选区」，n=5，全谱）：

| 项 | 结果 |
|---|---|
| 拟合叠图 | 画布切换为 实测 + 拟合 + 峰1/2/3，图例在右 |
| 结果表 | R² = 0.9107 · 自由度 787 · 背景 144.8 |
| 峰参数 | 421.1±0.30 / 41.5±1.0 / 940；678.7±0.51 / 34.9±1.8 / 530；991.4±3.76 / 173.5±11.1 / 143 |
| 状态栏 | 「拟合完成 R² = 0.9107」 |

**性能问题的处理（已修，2026-12-04 实测）**

n=5 拟全谱时后端要 5–30 s。原来界面只显示「拟合中…」，会让人以为点空了。现在：

| 改动 | 实测 |
|---|---|
| 拟合中显示转圈（12px CircularProgressIndicator） | 截图可见蓝色弧线 |
| 拟合期间按钮禁用、忽略重复点击 | 「拟合选区」变灰 |
| 状态栏区分「拟合中（全谱较慢）…」与「拟合中…」 | 未选区时显示前者 |
| 新增「全谱」按钮：清缩放/选区/拟合视图 | 一键回到全谱 |

**文件对话框（已完成，走 Python 侧）**

GET /api/pick 由后端用 tkinter 弹系统对话框（在服务线程里自建自销 Tk 实例），
Flutter 只发请求 —— 前端仍然零第三方包。

实测：请求发出后 1 秒内出现「选择光谱文件」对话框，WM_CLOSE 关掉后接口返回 {"paths": []}（取消路径正确）。
另提供 ?dry=1 只回显配置不弹窗，供自动化测试用（tests/test_api.py 已加断言）。

### P3 图型 + 结构预览（**已完成第一屏，2026-12-04**）

**结构页签**：切到「结构」后画布改为 /api/structure 的三维渲染（实测：印度石，图例 O36/Si12/Al6/Mg4/Cs2 + 晶胞参数），不再显示光谱。

**绘图页签 · 图型切换**：右栏 7 个 chip（折线/峰棒/散点/峰强柱/分段箱线/瀑布/镜像）。

Flutter 不能直接渲染 SVG，但又不想引 flutter_svg —— 解决办法是后端加 fmt=png：
用项目自带的 svgpreview.render()（纯 PIL 手写光栅器）把 charts.py 的 SVG 转 PNG，
Flutter 只显示位图。零第三方包的目标保持不变。

实测：点「峰棒」→ 画布出现 3 根竖线 + 圆点的峰位图，标题栏「图型：峰棒」，chip 高亮。
六种图型全部返回 200 image/png（stem 7.4 KB / box 2.3 KB / waterfall 11.1 KB / bar 2.5 KB / scatter 2.5 KB / mirror 11.9 KB）。

**导出（已完成，2026-12-04）**

GET /api/export?fmt=png|svg|pdf|csv（save=1 写到 工具数据/导出/，返回路径）。

实测四种格式全部落盘：png 40.5 KB（1800×1200）、svg 14 KB（171×120 mm 矢量）、pdf 105 KB、
csv 16.7 KB；界面上点 PNG 后右栏显示完整路径、状态栏「已导出 PNG」。
接口自测从 46 项涨到 51 项（四种格式落盘 + 未知格式 400）。

### P4 结构 / 衍射（第一屏完成，2026-12-04）

| 能力 | 实现 | 实测 |
|---|---|---|
| CIF 切换 | POST /api/cif（先解析再落状态） | 默认读到印度石 CIF |
| 导入 CIF… | /api/pick?kind=cif → 原生对话框（CIF 过滤器） | 对话框与取消路径已验证 |
| XRD 模拟 | /api/xrd → structurelib.powder_pattern | 5–60° 内 444 条反射，相对强度 0–100，hkl 齐全 |
| 结构页签双视图 | 「XRD 模拟」⇄「看三维」切换 | 点击后画布切到峰棒图 / 三维模型 |

**顺手修的真 bug**：预览 loader 的 future 在 FutureBuilder 挂监听前就抛错，
控制台刷 Unhandled Exception: HTTP 400（服务端没数据时必现）。
改成在 loader 内部 try/catch，把错误存进 _prevErr / _altErr，画布上直接显示原因。

**XRD 比对（已完成，2026-12-04）**

GET /api/xrd/compare 返回 r / hit / total / shift / scale / mean_delta / verdict 与逐条 hkl 对照，
fmt=png 出比对图（上实测曲线、下模拟棒图）。界面上「比对实测谱」按钮，画布切比对图，
右栏显示 r=… 命中 … 零点 … 平均偏差 …。

**实测到一个性能坑**：纯 Python 的网格搜索（偏移 101 档 × 缩放 11 档）首跑 30–60 s。
两步优化：① 匹配前丢掉相对强度 <1% 的弱反射、实测点抽稀到 1500 点（62 s → 30 s）；
② 按 (CIF, 文件, 区间, 容差) 缓存结果（PNG 再取 0.1 s，重复 0.06 s）。
界面上加了转圈 + 按钮禁用，状态栏写明「首次要 30 s 左右，之后有缓存」。

### P5 批处理（已完成，2026-12-04）

POST /api/batch/start → 线程跑，GET /api/batch/status 轮询（前端 0.8 s 一次），
POST /api/batch/cancel 置标志。JWS 走 convert_file，CSV/TXT 走通用导出（PNG+CSV）。

界面：右栏「批处理」区块 —— 开始/取消 + 进度条 + 三行日志。实测点「开始批处理」：
进度条 2/2、日志「批次结束：成功 2，失败 0」、状态栏同步，产物 4 个文件落盘。

**这轮抓到的最严重的 bug**：Dart 的 HttpClient 不发 Content-Length 时自动用 chunked 编码，
而服务端按 Content-Length 读 → 读到 0 字节 → 响应先发、连接提前关闭，客户端报
"Connection closed while receiving data"。**所有 POST（添加文件、切当前文件、主题、CIF、批处理）
此前都是静默失败的**。修法：api.dart 里显式 req.contentLength = payloadBytes.length。

### P5 报告导出（已完成，2026-12-04）

GET /api/report → 自包含 HTML（图片 base64 内嵌），写到 工具数据/分析结果/。

实测：28.5 KB HTML、2 个峰的表格、图与界面预览一致；浏览器打开排版正常（见截图）。
界面上「HTML 报告」按钮，生成后右栏显示完整路径，状态栏「报告已生成（2 个峰）」。

### P6 打包与切换（已完成，2026-12-04）

| 步骤 | 结果 |
|---|---|
| Flutter Release | flutter build windows --release --dart-define=API_BASE=__AUTO__ |
| 后端打包 | PyInstaller onedir（packaging/server.spec）→ CrystalServer/CrystalServer.exe，约 30 s |
| 组装 | dist_app/晶体数据处理工具/ = crystal_ui.exe + data/ + flutter_windows.dll + CrystalServer/ + start.bat |
| 体积 | 133 MB（Flutter 运行时 + 后端 onedir） |
| 启动 | start.bat：最小化起 CrystalServer --port 8770 → 2 s 后起前端 |

**实测**：双击 start.bat → 两个进程都起来（CrystalServer + 应用窗口），/api/state 正常，
载入 CSV 后曲线与峰表都正确渲染（见 _pkg7.png）。

**踩到的坑**：
1. 前端读子进程 stdout 的 "PORT n" 后取消订阅会关掉管道，子进程跟着退出 —— 改成
   前端自己挑空闲端口传进去 + 轮询 /api/state 确认就绪。
2. 自己拉起失败时不要用探测到的端口，要退回 8770 —— 脚本已经先把服务起在 8770。
3. 中文名 .bat 在我的 MSYS 调用下点不动，加了 ASCII 的 start.bat；Windows 资源管理器双击
   两个都能用。

### 打包版的三处致命缺陷（2026-12-05 修复，用户实测反馈「完全用不了」）

| # | 症状 | 根因 | 修法 |
|---|---|---|---|
| 1 | 添加任何文件都失败/无反应 | PyInstaller spec 里排除了 tkinter，而 /api/pick 用它弹原生对话框 → ModuleNotFoundError | 从 excludes 移除 tkinter，重新打包 |
| 2 | 加进去的 .jws 全部报「文件里没有找到可用的数值数据」 | server/core.py 的 series() 不管什么格式一律走 load_csv_series()，把 OLE2 二进制当文本读 | 按扩展名分派：.jws/.spc/.jdx 走 Spectrum（x_values() / y_data / y_names() / axis_name()），CSV 仍走原路，失败再兜底 |
| 3 | 只能加单个文件，加不了文件夹/数据包/zip | /api/add 只认 os.path.isfile | 目录递归收谱（≤3000）、zip 解到 工具数据/导入包/ 再收（防 zip-slip），界面加「添加文件夹」 |

**实测（用户真实数据）**：L20260917 目录 → 19 个 .jws 全部列出；Si-785 谱渲染出 520.4 cm⁻¹ 峰；
zip（李泽森…Zircon扫描）→ 解出 26 个；堇青石数据包目录 → 4 个。

**教训**：打包之后必须用用户真实的文件跑一遍端到端，不能只验证自己造的 demo —— 上面第 2 条在自己造的 CSV 上永远看不出来。

### 第二轮修复（2026-12-05，用户反馈「CIF 打不开」「全都修复」）

| 症状 | 根因 | 修法 |
|---|---|---|
| 导入 CIF 后结构页仍报 no cif | structure_png 只找 工具数据/晶体结构/ 里的第一个文件，完全忽略 STATE["cif"] | 抽 core.cif_path()：用户导入的优先，没导入才回落默认目录 |
| 每次重开文件全没了 | 打包版每次启动新起后端，STATE 在内存里 | 服务端把 files/active 写到 工具数据/会话.json（增删改时落盘），启动时读回 |
| 前端每次新起后端，和 start.bat 各跑一个 | 只认 __AUTO__ | 启动先探 127.0.0.1:8770，有就复用它，没有才自己拉 |
| 导出/报告写到 CrystalServer/ 里面 | app_dir() 返回 exe 所在目录 | 目录名是 CrystalServer 时上跳一级，工具数据 落在应用旁边 |
| 没有峰表导出 | — | /api/export?fmt=peaks（峰位/峰高/基线/净峰高/半高宽/相对强度） |
| 批处理只能 csv+png、不能跳过 | — | formats 多选（csv/png/xlsx/peaks）+ skip_existing |
| 主题不记 | STATE 默认 light | 启动读 工具设置.ini；前端 boot 后按 /api/state 恢复 |

**实测（打包版，用真实数据）**：目录 19 个 .jws 导入 → 批处理 19/19 成功（csv+xlsx，1.92 s）；
导入堇青石 CIF → /api/structure 200（渲染出含水低堇青石，a=17.079 Cccm）；
峰表 CSV 落盘；关闭进程重开后 19 个文件仍在、深色主题保持。

### 第三轮：对齐原版「分析工具」菜单（2026-12-05）

按用户截图里的原版工具清单逐条补：

| 工具 | 接口 | 实测 |
|---|---|---|
| 平均 / 相减 A−B / 拼接 / 相似度 | /api/ops | 19 条谱全部通过 |
| 聚类分析 + 主成分 | /api/tool?name=cluster | 20 条 → 2 簇（19+1），阈值 0.667，树状图 + 分组 CSV |
| 二维成像热图 | name=map | 19 个点位 4×5 |
| 多谱叠加 | name=overlay | 19 条堆叠 |
| 拼版 A/B/C | name=grid | 3 列网格 |
| 定量（标定曲线） | name=quant | R²=0.99994，LOD/LOQ，反推浓度 |
| 未知鉴定 | name=identify | 27506 条库 → Coesite（X050094） |
| 配对比较 | name=pair | 参考库 21 条 |

**打包版要能鉴定，必须让它找得到 RRUFF 数据包（461 MB）**：在应用的 工具设置.ini 里写
data_dir=F:\csv\工具数据，就复用已有库，不用再复制一份。测试时因为没写这条，
鉴定返回"库 0 条"——这类"数据不在包内"的问题只有拿真数据跑才会暴露。

**再次踩到**：改 server 代码后必须重跑 PyInstaller 才能进包验证，否则打包版还在跑旧接口
（表现为 400「不认识的分析工具」）。

### 第四轮：把「分析工具」补齐到 9/11（2026-12-05）

| 工具 | 接口 | 实测（打包版） |
|---|---|---|
| 批量鉴定 | name=identify_batch | 20 条：Si→Coesite、ZirconL×→Zircon，CSV 落盘 |
| 批量配对 | name=pair_batch | 20 条 × 21 参考，给最佳与次优差距 |
| 峰位检索 | name=peak_search | 参考表 CSV（名称,峰位1,…），5 cm⁻¹ 容差 |
| 矿物信息库 | /api/mineral | 「石英」→ Quartz / SiO2 / 三方晶系 / 464 cm⁻¹ 最强峰 + 全部峰归属 |

**踩到的坑**：数据包里混着 .csv 索引 / .docx，批量接口一读就抛「不是有效的 OLE2」。
两处修：series() 只在文件头是 OLE2 魔数时才回退到 Spectrum（纯文本表读不出就如实报错）；
批量接口用 _loaded(strict=False) 跳过读不了的文件并在结果里记录。

**测试防护**：接口自测会清空会话，跑完自动还原 工具数据/会话.json，否则会冲掉用户上次打开的文件。

### 第五轮：交互式相减 / 谱段替换 / 说明书（2026-12-05）

| 能力 | 接口 | 说明 |
|---|---|---|
| 交互式相减 A−k·B | name=subtract_k&k= | 右栏滑杆 0–2 实时重算，先各自归一化再相减 |
| 谱段替换 | name=replace&lo=&hi= | 用图上拖选的区间，把第 2 条谱插进第 1 条 |
| 说明书 | /api/manual | 28975 字的完整手册，弹窗内可滚动可复制 |

实测：A−1.00·B 出图（负向凹陷就是 B 中被去掉的峰）；replace 400–600 段替换出图。

### 第六轮：高级设置 / 最近打开 / 数据文件夹（2026-12-05）

右栏新增「高级设置」折叠区：
- 开关：网格 / 标题 / Y 刻度
- 数值：峰阈值 %、最小间距、Y 上下限
- 文本：图标题
- 按钮：应用、最近打开（读 settings.recent_files，点选即加入并激活）、数据文件夹（打开资源管理器）

接口：plot_from 白名单扩到 pthr/pdist/ymin/ymax/grid/title/yticks/ttl；
新增 /api/recent 与 /api/openfolder（data/ref/export/active）。

实测：带 grid=0&title=0&pthr=15&pdist=20&ymin=100&ymax=300&ttl=Test 的预览返回 200；
/api/recent 返回最近列表；/api/openfolder 打开了 工具数据\导出。

**测试会话保护**：接口自测会 clear 会话，用 atexit 在进程退出时还原 会话.json
（早先写在测试末尾会被后续请求的 save_session 覆盖掉，验证过：跑完 44 个文件仍在）。

### 第七轮：命令面板（2026-12-05）

Ctrl+K 打开，输入即过滤，回车执行第一条，Esc 关闭。33 条命令覆盖：
添加文件/文件夹、标定曲线、未知鉴定、批量鉴定、配对/批量配对、峰位检索、
聚类/热图/叠加/拼版、平均/相减/拼接/相似度、谱段替换、峰拟合、
导出 PNG/SVG/PDF/CSV/峰表、HTML 报告、开始批处理、矿物库、说明书、
最近打开、数据文件夹、切主题、切三个页签。

实测（CRYSTAL_TEST_PALETTE=1 启动即开）：弹窗正常、列表完整、44 个文件在侧栏。

### 第八轮：结构点选与键长/键角测量（2026-12-05）

结构页换成可交互画布：
- /api/structure?meta=1 返回 PNG + 每个原子的屏幕坐标与半径（氢原子滤掉，太难点）
- 点原子 → 黄圈高亮；点第二个 → 键长（Å）；点第三个 → 键角（°）
- 距离/角度用模型里的笛卡尔坐标算，与旋转缩放无关

实测（印度石）：点两个原子 → 右栏显示「Si#21 – Mg#0  3.507 Å」。

### 第九轮：环境自检 + 断连提示（2026-12-05）

用户几次报「完全用不了」，但排查全靠远程猜。现在应用自己能说清楚：

- GET /api/health 返回：版本、是否打包、数据目录、是否可写、参考谱库条数、
  RRUFF 包数、结构库 CIF 数、当前文件、文件总数、导出/报告目录、主题
- 顶栏「?」或命令面板「环境自检」打开对话框（实测见 _health.png）
- 启动连不上后端时，顶部出现红条，写明地址并提示看 _server_spawn.log，带「重试」

---

## 验收记录（2026-12-05）

| 项目 | 结果 |
|---|---|
| Python 测试（tests/test_*.py） | **72 个文件，0 失败** |
| 接口自测（tests/test_api.py） | **84 项断言全通过** |
| 打包版冒烟（tools_smoke.py） | **29 项全通过** |
| flutter analyze | 0 error（2 条 material 弃用提示） |
| flutter test | 5/5（几何单测） |
| 打包产物 | dist_app/晶体数据处理工具，141 MB，30 个接口 |

冒烟覆盖：服务启动 → 健康检查 → 加文件夹（19 条 .jws）→ 预览 → 找峰（520.4）
→ 分峰拟合（R²=0.9967）→ 导出 png/svg/pdf/csv/峰表 → HTML 报告 →
平均/相减/拼接/相似度 → 叠加/拼版/聚类/热图 → 鉴定（Coesite）→ 矿物库 →
批处理（3/3）→ CIF 载入 → 结构渲染（128 原子）→ 键长（3.269 Å）→ XRD 模拟。

## 与原版的差距（已知、明确不做的）

| 项 | 为什么不做 |
|---|---|
| 语言切换 | 使用场景是中文科研报告，中英混排反而碍事；Python 侧翻译表仍在，需要时再开 |
| 结构库在线检索（COD/AMSD/RRUFF） | 需要联网接口；本地已有 461 MB RRUFF 数据 |
| 原子增删 / 结构编辑 | 原版也没有此能力；做了就是另一个产品方向 |
| Shift 平移手感 | 逻辑已实现并有单测，但"手感"只能人工确认 |

**仍需人工确认的**：Shift 拖动平移的手感、深色主题下的对比度、你自己数据的批量产线。

- 三栏布局：左文件树（232）／中预览（自适应）／右检查器（300）／底峰表（180）；
- `Image.network` 拉 `/api/preview`，窗口 resize 时按像素重新请求；
- 峰表 `DataTable`，点击行高亮；
- 手势：滚轮缩放（`Listener` + `PointerScrollEvent`）、拖动平移、左键框选；
- 页签：文件／结构／绘图，右侧内容跟随。

### P2 · 分析（约 1.5 周）

预处理面板（平滑/基线/归一化/去尖峰）、找峰参数、分峰拟合（±σ、R²、置信带）、选中峰详情。
接口已有：`/api/peaks`、`/api/fit`。

### P3 · 绘图与导出（约 1.5 周）

- 图型：stem/scatter/bar/box/waterfall/mirror（接口已有，返回 SVG）；
- **SVG 是本阶段唯一的第三方包问题**：要么引 `flutter_svg`，要么让后端加 SVG→PNG 转换（用现有 PIL/SVG 管线）；
- 导出：`/api/export?fmt=png|svg|csv`（后端未做，需要新增）。

### P4 · 结构与衍射（约 1.5 周）

结构页签：`/api/structure` 出 PNG；CIF 导入（文件选择走 Python 侧或引 file_selector）；XRD 模拟与比对。

### P5 · 批量与报告（约 1 周）

批处理队列、进度、日志；报告导出。

### P6 · 打包与切换（约 1 周）

- `PyInstaller` 出 server 可执行 + Flutter 出 app.exe；
- 一个 launcher 起两个进程（server 先起，拿端口再传 `--dart-define`）；
- 下线顺序：先撤 webui（P1 完成后），Tk 保留到 P5 结束。

**合计约 7–8 周**（单人；不含 SDK 下载等待）。

---

## 4. Flutter 特有的取舍（需要提前定）

| 问题 | 选项 | 建议 |
|---|---|---|
| 桌面还是 Web | Desktop（Win32）/ Web（又变回浏览器） | **Desktop**，Web 等于绕回 v1 还多一层构建 |
| 第三方包 | 零包 / file_selector / flutter_svg | 零包起步；仅当 SVG 与文件选择真拦路时逐个引，且记录理由 |
| 文件对话框 | Python 侧弹（复用 Tk filedialog，无新依赖）/ Flutter 插件 | **Python 侧**，进程间通过 HTTP 传路径 |
| 图片传输 | 每次请求 PNG（现状）/ 缓存 / 本地文件 | 先直接请求；大图再加 ETag 缓存 |
| 国际化 | 复用 `core/i18n` 词表 / Flutter 自带 l10n | 复用后端词表，避免两套文案 |

---

## 5. 风险

| 风险 | 影响 | 对策 |
|---|---|---|
| SDK 下载被墙 / 被杀毒拦截 | 起步就卡住 | 走 storage.flutter-io.cn；下载失败可换腾讯镜像 |
| 首次构建时间长（10–20 分钟） | 迭代慢 | 用 `flutter run --profile` 调试热重载 |
| 双运行时打包 | 安装包变大（+40 MB 左右） | P6 统一评估，必要时内嵌 server 为单个进程 |
| 重写期间两条界面并存 | 修 bug 两遍 | 冻结 webui 新功能，只修后端 |
| Flutter 生态与「零依赖」冲突 | 引包即破约束 | 每次引包写进本文件的「取舍」表并说明理由 |

---

## 6. 需要你拍板的三件事

1. **Flutter Desktop 还是 Flutter Web？**（建议 Desktop）
2. **允许引第三方包吗？**（file_selector 选文件、flutter_svg 显示图型 SVG）
3. **webui 什么时候下线？**（建议 Flutter 达到 P1 之后立刻撤，避免三套界面同时维护）

---

## 7. 下一步（批准后立刻做）

1. 用 CN 镜像下 SDK 到 F:\toolchains\flutter，`flutter doctor` 过 Windows 桌面；
2. `flutter create flutter_ui`（生成 windows/ 平台目录），把已写的 `pubspec.yaml` 与 `lib/main.dart` 接上；
3. 起 server + 一个最小窗口拉 `/api/state`，验证打通；
4. 交付：能开窗、能列出文件、能显示一张光谱图。
