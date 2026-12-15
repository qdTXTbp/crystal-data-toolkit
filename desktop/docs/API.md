# HTTP 接口契约

> 前端 `webui/` 与后端 `server/` 之间的唯一约定。改接口先改这份文档。
> 实现：`server/routes_files.py` · `server/routes_plot.py` · `server/routes_analysis.py`

## 通用约定

| 项 | 规则 |
|---|---|
| 基址 | `http://127.0.0.1:<随机端口>/`，端口由 `server.app.serve(0)` 分配 |
| 编码 | 请求体 JSON（UTF-8）；响应 `application/json` 或 `image/png` |
| 错误 | 4xx + `{"error": "<ExceptionType>: <message>"}`，前端只展示 message |
| 缓存 | 图片 `Cache-Control: public, max-age=0, must-revalidate`（`no-store` 会导致 WebView2 偶发不绘制） |
| 状态 | 进程内单用户状态（`server/core.py:STATE`），服务重启即清空 |

## 状态

```json
{"files": [{"path": "F:\\csv\\a.csv", "name": "a.csv", "kind": "CSV", "size": 12345}],
 "active": "F:\\csv\\a.csv", "theme": "light", "version": "4.1"}
```

---

## 文件

### GET /api/state
返回上面的状态对象。

### POST /api/add
```json
{"paths": ["F:\\csv\\a.csv"]}
```
返回 `{files, active, added}`。路径必须真实存在；重复加入不计数；首个文件自动设为 active。

### POST /api/active
```json
{"path": "F:\\csv\\a.csv"}
```
返回 `{active}`。不在列表里的路径被忽略（不报错）。

### POST /api/remove
```json
{"path": "F:\\csv\\a.csv"}
```
返回 `{files, active}`。移除的若是当前文件，active 顺延到列表第一个；列表空了则为 null。

### GET /api/table?rows=
返回当前文件前 N 行原始数据（默认 200，上限 2000），给底部「工作表」用：

```json
{"header": ["shift", "val"], "rows": [["0.0", "100.0"], ["5.0", "101.0"]],
 "shown": 2, "limit": 200}
```

### POST /api/clear
清空列表与 active，返回 `{files: [], active: null}`。

---

## 出图

### GET /api/preview?w=&h=&mode=
| 参数 | 默认 | 说明 |
|---|---|---|
| `w` / `h` | 1000 / 640 | 目标像素；服务端按 2 倍渲染再交给浏览器缩放 |
| `mode` | `spectrum` | `spectrum` = 带标题的预览；`figure` = 出版版式（无网格、图例外置、显示 y 刻度） |
| `xmin` / `xmax` | 空 | 视图区间，用于缩放/平移；空表示全谱 |
| `meta` | `0` | `1` 时返回 JSON 而不是 PNG |
| `smooth` | 1 | 平滑窗口（点数，1 = 不平滑，上限 101） |
| `baseline` | none | none / poly / linear / ball |
| `normalize` | none | none / max / area |
| `despike` | 0 | 1 = 去尖峰 |
| `palette` | okabe | 配色：`okabe`（色盲友好）/ `morandi`（莫兰迪）/ `npg`（Nature 系）/ `tableau` / `mono`（单色系） |
| `preset` | 双栏 | 版式：`单栏` 83×62mm / `双栏` 171×120mm / `全页` 171×210mm / `方形` 120×120mm / `幻灯片` 254×142.9mm |
| `tickin` | 0 | 1 = 刻度朝内（期刊常见）；0 = 朝外 |
| `minor` | 0 | 1 = 显示次刻度（主刻度之间 4 个） |
| `frame` | 0 | 1 = 四边闭合框（补上顶边与右边） |

默认返回 PNG 字节。`meta=1` 返回：

```json
{"png": "<base64>",
 "geom": {"xmin": 150.0, "xmax": 1269.0, "ml": 210, "pw": 1580,
          "mt": 180, "ph": 736, "width": 2000, "height": 1280}}
```

`geom` 是**渲染图内部**的像素坐标（图是 2 倍渲染的，width/height 是 2 倍尺寸）。
前端用它把鼠标位置换算成波数：`x = xmin + (px - ml) / pw * (xmax - xmin)`。

无 active 文件时 400。

### GET /api/structure?w=&h=
渲染 `工具数据/晶体结构/` 下第一个 CIF 的三维球棍图，返回 PNG。
缺少 `structurelib` 或无 CIF 时 400。

---

## 分析

### GET /api/peaks?thresh=&dist=
| 参数 | 默认 | 说明 |
|---|---|---|
| `thresh` | 7 | 峰高阈值（相对最高峰的百分比） |
| `dist` | 12 | 最小峰间距（cm⁻¹） |
| `lo` / `hi` | 空 | 只返回该区间内的峰（画布拖选时用） |
| `smooth` `baseline` `normalize` `despike` | 1 / none / none / 0 | 预处理参数，见下 |

```json
{"peaks": [{"x": 420.2, "y": 1088.61, "rel": 1.0,
            "base": 268.4, "fwhm": 23.7, "prominence": 820.2}],
 "window": null}
```

`base` 基线、`prominence` 净峰高、`fwhm` 半高宽，都由 `analyze_peaks` 算。
传了预处理参数时，峰是**在预处理后的曲线上**找的。

### GET /api/fit?lo=&hi=&n=&png=

多峰拟合。`lo`/`hi` 为空时拟全谱；`n` 是峰数上限（1–8，默认 4）。

```json
{"range": [380.0, 470.0], "r2": 0.9964, "dof": 124,
 "background": {"c0": 216.267, "c0_err": 16.524},
 "peaks": [{"center": 420.89, "center_err": 0.08,
            "height": 872.45, "height_err": 19.11,
            "fwhm": 39.5, "fwhm_err": 0.5,
            "area": 36684.76, "area_err": 927.02}],
 "png": "<base64，仅 png=1 时返回>"}
```

`band=1` 时把拟合曲线自身的 ±1σ 画成浅蓝置信带；`share=1` 时所有峰共用同一个半高宽。

`png=1` 时附一张叠图：实测 + 拟合 + 每个分峰，供画布直接显示。
拟合用的是**未预处理**的原始曲线（`processed=False`），与导出报告一致。

### GET /api/chart?type=&bins=&title=

图型切换，返回 SVG 字符串（由 charts.py 生成，浏览器直接显示）：

| type | 数据 | 说明 |
|---|---|---|
| `stem` | 峰列表 | 峰棒图（竖线 + 圆点），XRD 峰位标准画法 |
| `scatter` | 抽稀到 ≤1500 点 | 散点 |
| `bar` | 前 8 个峰 | 峰强柱状图 |
| `box` | 按 x 分段（`bins`，默认 5） | 分段箱线 |
| `waterfall` | 全部曲线 | 瀑布堆叠，**需要 ≥2 条曲线** |
| `mirror` | 前两条曲线 | 镜像谱，**需要 ≥2 条曲线** |

```json
{"type": "stem", "svg": "<svg xmlns=...>"}
```

曲线不足 2 条时 `waterfall`/`mirror` 返回 400 并说明原因。

### GET /api/cif · POST /api/cif · GET /api/xrd

**CIF 状态**：GET /api/cif 返回当前结构文件（默认取 工具数据/晶体结构 里第一个）；
POST /api/cif {"path": "..."} 切换，**先解析一次**再落状态（解析失败不改，避免"导入成功但渲染空白"）。

**XRD 模拟**：GET /api/xrd?lo=5&hi=90&fwhm=0.12

    {"cif": "印度石....cif", "range": [5.0, 60.0], "fwhm": 0.12, "count": 444,
     "reflections": [{"tt": 28.336, "i": 100.0, "hkl": "202"}]}

i 是相对强度（0–100，已归一化），hkl 是密勒指数。fmt=png 时返回峰棒图 PNG。

### GET /api/xrd/compare?tol=&fmt=

实测谱（当前文件）与 CIF 模拟谱的峰位比对。tol 是峰位容差（度，默认 0.3）。

返回：

    {"cif": "印度石....cif", "file": "_xrd_demo.csv",
     "r": 0.2701, "hit": 12, "total": 30, "shift": -0.2, "scale": 1.004,
     "mean_delta": 0.0673, "verdict": "poor",
     "matches": [{"h": 2, "k": 0, "l": -2, "pred": 28.25, "obs": 28.32, "delta": 0.07}]}

r 是形状相关系数，hit/total 是峰位命中，verdict 是 good/partial/poor 的综合判定。
fmt=png 返回比对图（上：实测曲线；下：模拟棒图 + 命中标记）。

**性能**：首次约 30 s（偏移 × 缩放的网格搜索在纯 Python 里跑），之后按
(CIF, 实测文件, 区间, 容差) 缓存，再取 JSON 或 PNG 都是 0.06 s。匹配前会把
相对强度 < 1% 的弱反射和实测点各抽稀一次。

### 批处理：/api/batch/start | status | cancel

POST /api/batch/start {"paths": [...], "formats": ["csv","png"], "out": "可选"}

一次只跑一个批次（进程内状态）。JWS 走工具自带转换器，CSV/TXT 走通用导出（PNG + CSV）。
返回首个快照；之后 GET /api/batch/status 轮询：

    {"running": true, "total": 2, "done": 1, "failed": 0, "current": "_b2.csv",
     "out": "F:\csv\工具数据\批量输出", "elapsed": 3.2,
     "log": ["开始：2 个文件 → ...", "完成 _b1.csv"],
     "results": [{"path": "...", "out": "...", "ok": true, "skipped": false}]}

POST /api/batch/cancel 置取消标志，当前文件跑完后停（不会硬杀线程）。

### GET /api/report?style=

生成自包含 HTML 分析报告，写到 **工具数据/分析结果/&lt;文件名&gt;_报告_&lt;时间戳&gt;.html**。

    {"path": "...html", "bytes": 28546, "peaks": 2}

报告内容：光谱图（base64 内嵌，与界面预览同一套 render_png）+ 峰表（峰位/峰高/基线/净峰高/半高宽/相对强度）
+ 方法参数 + 页脚。**单文件可转发**，浏览器打开即可，也能直接打印成 PDF。

### GET /api/export?fmt=&save=

导出当前曲线。`fmt` = png / svg / pdf / csv。

- `save=1`：写到 **工具数据/导出/&lt;文件名&gt;_&lt;时间戳&gt;.&lt;fmt&gt;**，返回
  `{"path": "...", "bytes": 40517, "fmt": "png"}`（桌面端默认，省掉保存对话框）
- 不带 `save`：直接回字节，**目前只支持 png**

| 格式 | 实现 |
|---|---|
| png | render_png，1800×1200 |
| svg | svgkit.plot_svg（171×120 mm，可编辑矢量） |
| pdf | render_png → PIL 存 PDF（300 dpi） |
| csv | 第一列横坐标，其余每列一条曲线 |

未知格式返回 400。

### POST /api/theme
```json
{"name": "dark"}
```
返回 `{theme}`，并写入 `工具设置.ini`。非 `dark` 一律按 `light` 处理。

---

## 待补（P1–P5）

| 路由 | 阶段 | 用途 |
|---|---|---|
| `POST /api/preprocess` | P2 | 去尖峰 / 基线 / 平滑 / 归一化 |
| `POST /api/fit` | P2 | 分峰拟合，返回参数与 ±σ |
| `POST /api/identify` | P2 | 矿物鉴定 |
| `POST /api/chart` | P3 | 图型切换（折线/散点/箱线/热图/三元…） |
| `POST /api/export` | P3 | 导出 png/svg/pdf/csv |
| `POST /api/batch` | P5 | 批处理（SSE 或轮询） |

---

## 变更记录

| 日期 | 改动 |
|---|---|
| 2026-12 | 首版：state / add / active / clear / preview / structure / peaks / theme |

### GET /api/structure/figure?w=&h=&ss=
| 参数 | 默认 | 说明 |
|---|---|---|
| `ss` | 2 | 超采样倍数：内部放大 ss 倍再缩回，2 已消除锯齿，4 用于投稿图 |

### GET /api/structure/anim?w=&h=&frames=&cluster=
旋转 GIF（绕竖直轴一圈），产物存 `工具数据/导出/`。

### GET /api/structure/measure?i=&j=&k=&l=
给到 4 个原子时返回 `torsion`（二面角，度）；符号随首尾原子次序翻转。


## 元素表

### GET /api/elements
返回 118 种元素的符号、中文名、周期/族、分类与**预置颜色**。同一张表同时用于：
结构渲染（polyrender）、前端元素周期表（element_table.dart，由 tools_gen_element_table.py 生成）、
以及 /api/preview?palette=%2300aeef,%23facc15 的自定义配色。

字段：z / symbol / name / period / group / row(main|f) / fx / category / color(#rrggbb)。

### 拉曼参考峰位证据

`POST /api/desktop/project/reference` 接收 `project`、`result`（拉曼 peaks 或 fit 记录 ID）、`query`（本地矿物名或编号子串）和可选 `tolerance`（默认 3，允许 0.01–50 cm⁻¹）。首次使用可能建立本地 RRUFF 峰索引。

响应含 `window`、`conditions`、`channel`、`warnings`、`tolerance`、`total` 和前 20 条 `candidates`。每条的 `pairs` 按 [实测峰位, 参考峰位] 排列，`unmatched` 为未配对的实测峰，`error` 为绝对偏差之和。只统计采集或拟合区间内有参考峰的条目，允许零命中。按命中数降序、总绝对偏差升序排列。激光波长比较仅作提示，不参与排序。结果依赖当前本地索引，不写入样品记录。

### 批量分析与图表包

`POST /api/desktop/project/batch` 使用 project 和 action。save 接受 result、title 和可选 publication，后者保存 width、dpi、font、line、decimals、mono、reverse、legend，可附加 family、footnote。preview 接受 template，返回 spec 与逐文件兼容性。create 另需 assets 数组。status、step、retry、cancel、export 均使用 job。暂停时停止发送 step，cancel 仅取消 pending 项。export 将当前成功项打包至本地分析结果目录，返回 path、exported、skipped。导出不重新计算，不修改任务状态。

### 导出记录

`POST /api/desktop/project/outputs` 接收 project 和 action。list 返回当前样品导出记录及各自关联的 results。verify 另需 output，可传关联 result 读取已核验图表包中的原始 PNG（image 为 Base64）。status 取 verified、changed 或 missing。文件路径由当前数据目录和归档文件名确定。预览不会登记导出记录。

### 归档原件预览

`POST /api/desktop/project/source` 接收 project、asset 和可选 offset（非负记录偏移）。文本与仪器曲线返回 rows、more、note，每页 50 条，最多显示 128 列，每格预览 512 字符。CIF 返回 cell 和 sites，宝石记录返回 fields。响应包含 project、asset、sha256。

### 工作区归档及导入质检

`POST /api/desktop/project/identity` 传 path，返回已载入文件的 sha256、links 和可选 origin。归档使用 project/import 的单个 paths 条目和 workspace_sha256。导入检查 project/check 可返回 issue。向 project/issues 提交相同的 path、kind、mapping 和预览 sha256，复核后导出 CSV 并返回 path 与 count。

### 出版版式与预览

`GET /api/desktop/project/publication` 使用 id 和 result。preview=1 返回 PNG 预览，否则生成图表包。桌面端和批次模板允许 70–220 mm 整数版宽，保留 85、120、180 mm 快选。family 取 sans 或 serif，font 为点数。footnote 为最多 160 个字符的单行可打印文本，省略沿用批次脚注，显式传空值清除。无脚注或使用默认 sans 时清单可省略相应字段。预览刻度不写入图件。

### 项目分峰区间

`POST /api/desktop/project/fit-source` 接受 project、asset 和从 0 开始的 channel。返回通道索引 channel、横轴 axis、完整升序横坐标 samples 和用于显示的 series。仅对光谱及衍射数据开放，读取不生成结果。计数使用 samples 的闭区间，不能按抽稀后的预览点计数。提交仍调用 project/analyze，operation 为 fit，调整已存版本时传 parent。新拟合省略 distance 时由引擎据区间确定默认峰距。

### XRD 显式差值图

先在已保存的 `compare` 结果上调用 `POST /api/desktop/project/analyze`：传 `project`、`asset`（同一结构记录）、`parent`（比对结果 ID）、`operation: "difference"`，并显式给出 `options.grid`（`measured` 或 `uniform`）、`options.scale_mode`（`none`、`least_squares` 或 `manual`）和 `options.background`（`none` 或 `linear_endpoints`）。`grid=uniform` 另需 `grid_step`（0.005–5°，最多 20,000 点）；`scale_mode=manual` 另需正的 `intensity_scale`（10⁻⁶–10⁶）。三项均无后端默认值，缺项或非法值会拒绝且不新增结果。

计算顺序固定为：对齐到所选网格 → 按策略扣背景（两端点线性背景分别作用于实测与对齐模拟）→ 应用强度比例 → 实测减模拟。响应为新 `difference` 记录，`data.series` 是用于绘图的实测与模拟曲线，`data.residual` 是差值面板，`data.rows` 保留原比对反射表及 hkl 刻线，`data.difference` 记录 grid、grid_step、scale_mode、intensity_scale、background、实际点数与范围、alignment_shift、alignment_scale、source_result 和限制提示。差值是目视比较工具，不是精修、相含量或定量结果。

原 `compare` 记录不改动；`params.provenance.parent` 指向本次直接父结果，`data.difference.source_result` 指向原始 compare。也允许以较早的 difference 为 `parent` 复算/派生，后端沿父链解析到原始 compare，旧结果仍保留。`compare` 的参数现在记录 `alignment_shift` 与 `alignment_scale`，出版图注把 `data.metrics` 一并写入。difference 可照常出版和导出；出版图同时绘制主图、hkl 刻线和差值面板。

### 教学进度与备份

`POST /api/desktop/project/tutorial` 的 kind 可为 raman、xrd、gem。action 默认 create，新建独立示例。start 继续同类最近创建的示例，无记录才新建。step 使用 project 和整数 step（1 核对原件、2 复核结果、3 出版图表）。响应包括 project、result、asset、kind、step、exported。教学项目的 `GET /api/desktop/project?id=...` 也在 tutorial 中返回此对象。exported 表示该结果有单份出版包的导出记录，不代表文件仍存在。备份格式 3 增加 tutorials 表，仍能读取格式 1 和 2。旧版示例保留原记录，不凭项目名推断进度。
