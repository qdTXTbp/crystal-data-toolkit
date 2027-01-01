# HTTP 接口契约

## 5.3.0 候选版

5.2.3 的桌面路由与命令编号继续有效。桌面操作补充见[操作与参考库](操作与参考库-v5.3.0.md)。

### 官方参考资料与本机库

`POST /api/desktop/references` 的 `online` 和 `preview` 在桌面端可额外传 `interactive=true`。仍需明确的 `confirm=true`。原有调用不传该可选项时，沿用原响应。仅当已登记的公开接口要求验证时才返回 `gate`。其中 `ticket` 是一次性本机操作号，绑定当前资料库、来源、操作和适配器构造的原始目标，10 分钟内有效。用户在隔离的官方会话中操作。仅接收原目标的 GET 数据。登录页面、跳转地址、账户表单、凭据和会话值不传入检索与收藏。

| 操作 | 边界 |
|---|---|
| `action=resume` | 校对 `source, operation, ticket`。取消传 `cancel=true`。确认后将不超过 8 MiB 的原响应编码为 `data`，或先用 `reserve=true` 申请暂存，传输结束后提交 `size`。响应交原适配器重新核对。需要额外请求时停止，建议改用明确编号。不会用已认证响应填充公共检索缓存。 |
| `action=website` | 仅适用于已登记的 10 个部分授权或订阅来源。用户在官网选择可导出文件并再次确认后，传 `source, host, name, confirm=true`。只支持 CIF、CSV、RIS，返回临时文件位置及操作号。用 `resume` 的 `operation=website` 完成，预览期间以 `save` 选择位置。关闭后以 `website, discard=true, source, handle` 释放内容。不能由此转发用户地址、指定任意本地路径或读取账户页面。 |
| `action=rruff` | RRUFF 仍走独立的官网适配器。样品记录和附件列表来自同一会话的公开字段快照，选择时检查视图、导航代次、快照编号、记录编号与原文件名。 |

`POST /api/desktop/references` 增加 `action=rruff` 与下列 `op`。仅限已认证的桌面会话。客户端不能指定抓取 URL、输出路径或索引文件。`action=feed` 的 `scope=rruff, includeFiles=true` 返回本库已下载文件和旧包内的条目。省略 `includeFiles` 保留旧版语义。

| 操作 | 输入与返回 |
|---|---|
| `plan` | 本地校对 `query, dataset, alias?, advanced?`。数据集为 `samples / amcsd / ima / cells / references / packs`。显示 `term` 及官网域名，多义矿名需选定别名。 |
| `search, page, fetch` | 联网需 `confirm=true`。检索再次核对 `term`，分页或取件需本次 `session` 和返回的 `id`。结果中的 `access` 区分直接列表、确实无结果、官网表单、失效直达入口、验证和网络问题。限流不得换通道规避，证书和数据错误直接报告。 |
| `offer, finish` | 仅内置浏览器处理。`offer` 核对官网来源与当前记录，为单个传输发放临时文件名。来自原生列表的 ODR 选择传 `officialFile, officialKind` 核对官网编号和下载路径。有样品身份时额外传 `selectedRecord`，按完整后缀约束文件名和原件。`finish` 核实大小、内容及关联字段。浏览器验证信息不进入索引。 |
| `rows, table, columns, sheet` | 以 `handle` 获取原始测点、表格筛选与工作表。IMA 选列另存使用已核对的文件摘要、列索引和筛选条件，返回 `source_sha256` 和派生文件 `sha256`。不把派生表登记为官网原件。 |
| `members, member, segments, segment` | 通过父句柄分页或选择条目，重新核对父件的内容。子记录使用独立句柄。ZIP 和合并文本的记录范围不混用。 |
| `save, saveMany, retry` | 单件用 `name, handle, sha256`。多件用 `items`，一次 1–32 件。需本机选择文件或目录。逐项检查 `registered`，文件已写入但登记失败时保留原件，用原句柄重试。 |
| `list, quick, open, locate, remove, discard` | 本机浏览按库隔离。`quick` 供检索页显示前 200 条，`more` 表示还有记录。`open` 接收本机索引键或旧包的版本化条目标识，禁止二次模糊匹配。移动文件后通过系统对话框重新定位。`remove` 需要 `key, sha256`，只移除当前关联。`discard` 释放会话或附件临时资源。 |

索引文件为当前数据库的同名 `.rruff.sqlite3`，独立于主库和既有整包索引。读取不写入。旧格式首次写入前生成经核验的备份。样品编号 `record` 与结构号 `amcsd` 可同时存在。光谱 `details.points` 仅供显示，`details.count` 是原始点数。`details.comparison` 只在明确、相容的对照条件下生成，波长匹配键按 Å 表示，原始实验字段保留。

结构预览的 `details.cell` 是数值晶胞，`cellRaw` 保留原始数值与括号不确定度。`issues` 和 `readerNotes` 显示空间群、占位或未解析位点提示。只有 `source_site` 明确对应可见原始行时，才在三维与表行之间定位。源位点编号从 1 开始，展开原子索引从 0 开始。周期像先按 `source_index` 回到展开原子，测距仍使用周期像的实际坐标。

AMC、DIF 或精修反射数据为文本预览时，`details.labelledRows` 可带原表头和最多 100 行原值。缺少可确认的表头或分隔时不推断字段、单位和 hkl 次序。下载和导出原件均使用通过核验的文件字节。

### 操作与版本

- `POST /api/desktop/spectroscopy/workspace` 的 `archive` 可带稳定的 `submission_id`。`request_id` 仍标识每次任务。回执丢失时，同一完整提交用新的任务号和原提交号重试，重复内容返回既有归档，来源或参数不符时拒绝复用。
- `POST /api/desktop/documents` 的表格视图可带 `display`，包含 `order, first, pinned, widths`。排序和列宽不替换数据行，不把筛选文本写入共享布局。
- `POST /api/desktop/workflows` 允许模板附带 `execution_order`，必须与通过依赖校验的节点编号序列一致。未设置时沿用原排序规则。
- `POST /api/desktop/figures/proof` 的绘图配置可含 `placements`。对象限本结果的 `legend`、`peak:<峰编号>` 和 `text:<序号>`。位置为两个 0–1 的版面比例值，每页不超过 128 个。预览返回的对象范围用于命中测试，不参与光谱拟合。

## 5.2.3 的导入、检索和接入

桌面请求使用本机认证。只允许工作台为当前操作确认的原件路径和导出位置。接口返回的选项 ID、原件列名、样品 ID 和版本 ID 不能按界面译文替换。

### 导入建议与三维投影

`POST /api/desktop/documents/inspect` 传 `path` 和 `mode="identify"`，返回文件名、字节数、`sha256` 和 `advice`。建议中 `kind` 是类型，`reason` 是依据，`options` 和 `charts` 列出可选项，`header` 是表头判断。分隔文本另外给出有限行预览。识别阶段不写入项目，调用方应允许纠正列、量纲、通道和建议图形。不同技术的数据应拆分，重新选取或内容变化后应重新核对。

新交互三维相机使用 `perspective=true`。恢复相机时显式的 `false` 和旧记录缺省的正交投影都要保留。沿轴观察和正交配位 A/B 对照另行处理，测量用三维坐标。详见[晶体视图](晶体视图-5.2.3.md)。

### 参考库

`POST /api/desktop/references` 的请求体用 `action` 区分操作。[来源标识与用途](参考库与学习-5.2.3.md)以当前版本的 `catalog` 为准。选择来源与返回官网入口不触发远程检索。

| action | 主要输入 | 返回与限制 |
|---|---|---|
| `catalog` | 无 | `sources`、`mineralCount`、`topics`、`lessonCount`。各来源附带模式、站点、访问提示和收藏卡 |
| `feed` | `scope`、`query`、`offset`、`limit`、`filters`、`group` | `items` 和下一页偏移 `next`。本机范围有 discover、learn、sources、mineral、gem、peak、cif、rruff、saved。每页 1–30 条，默认 14 条。收藏与 RRUFF 不支持额外筛选 |
| `mark` | `key`、布尔 `saved`，添加时附上原卡 `item` | 核对卡片键后保存或移除快照，每库最多 2,000 条 |
| `export` | 由桌面选择位置 | 收藏包 `crystal.reading.v1`，返回路径、字节数及摘要。无收藏时拒绝 |
| `reader` | `source`、可选 `query` | 返回 `url`。客户端核对域名后打开，不把任意网址当检索词 |
| `online` | `source`、`query`、`limit`、`confirm=true`，可选布尔 `refresh` | 单库首批结果，不能翻页。联合检索由客户端分库执行。返回 `checkedAt`、`cached`、`stale`、`transport` 和卡片，空结果有别于失败 |
| `preview` | `source`、`id`、`confirm=true`、可选 `refresh`，光学记录须保留 `catalogDigest` | 返回 `handle`、`details` 和 `choices`，每项含格式、字节数、摘要及派生标志。预览在内存中最多 5 条、有效期 900 秒 |
| `save` | `handle`、`source`、`id`、`format`、`sha256` 和桌面选址 | 核对同一库、记录、格式和预览内容后本机另存。过期或摘要不符须重新核对。导入是独立操作 |

以下请求只读取本机矿物卡。

```json
{"action":"feed","scope":"mineral","query":"石英","offset":0,"limit":6}
```

用户确认来源后才可使用 `online` 或 `preview`。查询缓存按库、来源、检索词和条数隔离。复用时重新计算收藏状态。短时网络故障允许沿用带时间的旧摘要，认证异常或服务器返回空结果不能沿用。预览刷新失败不能换成旧文件。查询和预览都不接收任意远程 URL。

### 可选资源与 MCP

`POST /api/desktop/setup` 的 `install` 使用 `keys`、`confirm=true`。如选 RRUFF 在线获取，须另传 `online=true`。本机 ZIP 以 `local` 中的包标识映射到用户选择的文件。使用 `status` 查看阶段及可用的 `received`、`total`、`rate_bps`、`eta_seconds`、`streams`、`resumed`。未知总长或剩余时间请显示未定。取消和重建分别用 `cancel`、`repair_index`。修复索引须明确提供 `key` 和 `confirm=true`。

[MCP](MCP接入-5.2.3.md) 使用本地 stdio，仅读取公开资料用 `--mcp-readonly`，完整操作用 `--mcp`。后者在工作台完成配对后可操作主窗和专业子窗。不能把本机服务的身份凭据放入 AI 配置。公开目录含 434 个命令与局部操作、22 个方法和 88 条登记路由。目录可见性与调用授权分别检查。

## 5.2.3 的科研制图与本机计算

本节均为本机 `POST /api/desktop/` 请求。沿用桌面服务身份校验。下文的 `project` 是样品项目 ID，`asset` 是该项目中已导入的原件或派生数据 ID。请求不能用文件路径替代 ID。参数、列名和布尔值以字段定义为准，界面翻译不改变保存的键。普通 CSV 导入、旧项目、既有精修结果交换、资料包、插件和更新路径继续使用原接口。

### 从原件到已复核结果

1. 对 `research` 提交 `action: "fields"` 和 `project, asset, operation`。返回 `title, hint, columns, fields, manual, source, sha256`。照片工具还返回定向后的图像，布局点坐标以原图像素为准。仅在列名唯一匹配时预填对应列。
2. 对同一路径提交 `action: "preview"` 和 `options`。例如在“钻石磷光.csv”中使用下方请求，将两个占位 ID 替换成导入结果。表格回传前 200 行，`count` 给出总行数。计算和交付始终读取完整数据。返回的 `options` 已补默认值并按原单位校验，另含 `inputs, summary, warnings, figure, headers, rows, review_sha256`。部分图件带 `interaction` 用于按真实图幅定位切片或周期邻位。
3. 人工核对后向 `project/analyze` 传同一对象、方法、预览返回的 `options` 和 `review_sha256`，不传 `action`。修订已有分析时带 `parent`。服务重算后比对摘要，参数、输入或输出变化时拒绝保存，不复用上次的复核结论。读取、恢复和报告导出校验已存结果的身份。摘要用于一致性检查，不代表实验条件可靠或鉴定结论成立。
4. 对 `figures/proof` 按既有顺序使用 `preview → choose → save`，出版图使用 `kind: "publication"` 与 `results: [结果ID]`。用 `revision` 和系统选择器返回的单次 `ticket` 交付。取消确认调用 `discard`，不得传入任意输出路径。输入失效、重名或交付失败时保留原文件。原始数据、已归档结果与外部文件分别保留。

```json
{
  "action": "preview",
  "project": "<项目 ID>",
  "asset": "<表格 ID>",
  "operation": "phosphorescence",
  "options": {"group": "体色", "category": "磷光", "normalize": "percent"}
}
```

| 原件种类 | 方法 ID |
| --- | --- |
| 结构 `structure` | `adp_table`、`adp_ellipsoids`、`coordination_ivton`、`tilt_modes` |
| 观察照片 `gem` | `habit_sketch`、`micro_insets` |
| 数据表 `table`，宝石与显微 | `element_screen`、`phosphorescence`、`pearl_images`、`lab_pairs` |
| 数据表，物性与体数据 | `eos_fit`、`strain_tensor`、`reciprocal_volume`、`spectral_volume` |
| 数据表，谱学 | `emission_cie`、`libs_pca`、`mossbauer` |
| 数据表，地学与年代学 | `sample_map`、`kriging`、`tas`、`tw_concordia`、`luhf_isochron` |

22 个方法对应[科研制图清单](科研制图验收-v5.2.3.md)的 25 条任务。同一方法的不同配置单独验收。照片关联按样品编号、测点及影像类别核对，重复或缺失时不按行号猜测。多个来源必须属于同一项目。参考谱的波长和体数据必须一致。瞬态界面预览不写入原件或复核参数。

### 体数据的取消与提交

`reciprocal_volume` 和 `spectral_volume` 可先向 `research` 提交 `action: "reserve"`，传 `project, asset, operation, intent`。计算预览取 `preview`、归档取 `archive`。出版预览和文件交付分别取 `proof`、`export`，这两种还要附上 `result`。返回的单次 `run_id` 只能用于该样品、原件、方法、阶段和选定结果。90 秒限制只作用于尚未认领的编号。服务重启后旧编号失效。未使用此扩展的原调用方式继续有效。

执行时将 `run_id` 放在相应请求顶层，不能放入 `options`。取消时向 `research` 提交 `action: "cancel"` 和原 `project, asset, operation, run_id`。未启动的预约可直接撤销。计算中的 `cancelling` 只表示收到请求，需等待原请求结束。进入数据库提交或文件交付后返回 `finishing`，实际状态以原请求为准。已结束的编号返回 `finished`，不据此推断保存成功。取消后重试重新预约，导出也需重新选择位置。掩码值 0 保留，1 排除，同一体素各波长的掩码必须一致。切片误点排除位置时恢复上一次有效选择和对应预览。

### 可选组件与多物相精修

- `components` 的 `id` 为 `gsas`。先取 `status`。修改操作 `install, link, unlink, rollback, remove` 需要在展示来源、许可和范围后传 `confirmed: true`。关联或移除使用检测清单的 `candidate` ID。自检使用 `check`。用 `job` 携带组件任务 ID 查询 `progress` 或请求 `cancel`。仅能移除受管理的环境，解除外部程序关联不删除它。禁止调用者传下载地址、程序路径和脚本。
- `crystallography/gsas/run` 只接受 `project, asset, options`。使用一个实测 XRD 原件及同项目 1–8 份互异的结构 CIF。核对 `source_sha256, phases, phase_sha256, wavelength, channel, weights, instrument, instrument_confirmed, confirmed`。按需要传 `sigma_channel, excluded_ranges, background_terms, cycles, stages`。阶段按 `background, scale, cell, zero` 的相对顺序选取，单步 1–20 个循环、背景 1–12 项。进程隔离、限制、权重及不适用条件详见 [GSAS-II 精修](GSAS精修-5.2.3.md)。
- `jobs` 按 `project, asset` 执行 `list`，最近 20 项。对指定 `id` 使用 `status, cancel, retry, review, discard, archive`。重试产生新编号并保留 `retry_of`。结果先进入待复核状态。归档需要 `review` 返回的 `review_sha256`，同一任务和摘要重复归档不新增记录。输入变化会拒绝旧结果，程序意外退出后检测中断，严禁迟到结果写入另一样品。标度因子不代表物相质量分数。

### 模板、批量与恢复

- `workflows`、`workflows/groups` 的版本 3 节点按独立 ID 定位，每个节点保留自己的父节点和参数。旧模板兼容映射，报告可指定 `node_id` 区分重复方法。支持模板的 11 种方法见 [工作流说明](工作流节点-5.2.3.md)。
- 发射色度、穆斯堡尔双峰、U–Pb 和 Lu–Hf 等方法的测量及校正规则需按原件确认。工作流返回 `research_review` 时，核对条件、列和原件，再传 `research_confirmation: {confirmed: true, token: …}`。批处理 `project/batch` 使用预检的 `review_sha256` 和 `condition_reviews`，后者是要求确认的原件 ID 到各自 `condition_review.sha256` 的映射。顺序、来源、模板或条件变化后重新预检。
- 项目新增 `local_research_jobs` 表。旧库迁移前创建独立备份。恢复只还原样品、可核对的结果与流程记录，不能据此获得执行旧机程序的权限。见[迁移与回退](迁移与回退-5.2.3.md)。

## 5.2.2 的兼容变化

- `/api/desktop/figures/proof` 的预览区分实际图轴与原始信号轴。表格可返回 `table_layout` 说明实际字号和版面调整，保存仍须按项目、图类、版本完成选址和核对。建议文件名来自已核对的预览；未命中时仅给出通用名。报告的 `figure` 包含可绘制的光谱统计、线宽与晶胞精修图。
- `sites` 的归档数据字段与机读表格保持独立列，视觉排版识别连续的三个分数坐标列，统一绘制跨列表头。列别名不可用于替换原单位。光谱图 `appearance.peakLabels` 可选择峰位标注。旧项目未提供该字段时保留原行为。
- 三元成分表接受三个不同组分及可选第四列「分组」。组分非负且行和为有限正数，至少三行，严格拒绝无效行。快速选择文件时的 `chart_hint` 是界面提示，制图前仍须验证全部记录。结构视图与测量绑定当前 CIF 和视图标识，来源变更后须重新载入。

> Flutter 科研工作台与兼容页面共用本机服务。桌面入口见 `server/routes_desktop.py`，通用文件和绘图入口见 `server/routes_files.py`、`server/routes_plot.py` 与 `server/routes_analysis.py`。
> 打包程序通过 `X-Crystal-Desktop` 传递当前会话的临时授权。未授权的请求返回 403。请勿将凭据写入日志、示例或报告。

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
{"files": [{"path": "D:\\光谱示例\\a.csv", "name": "a.csv", "kind": "CSV", "size": 12345}],
 "active": "D:\\光谱示例\\a.csv", "theme": "light", "version": "5.0.1"}
```

---

## 文件

### GET /api/state
返回上面的状态对象。

### POST /api/add
```json
{"paths": ["D:\\光谱示例\\a.csv"]}
```
返回 `{files, active, added}`。路径必须真实存在；重复加入不计数；首个文件自动设为 active。

### POST /api/active
```json
{"path": "D:\\光谱示例\\a.csv"}
```
返回 `{active}`。不在列表里的路径被忽略（不报错）。

### POST /api/remove
```json
{"path": "D:\\光谱示例\\a.csv"}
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
     "out": "D:\\光谱示例\\工具数据\\批量输出", "elapsed": 3.2,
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

### XRD 差值逐点数据

新生成的 difference 结果以相同的完整 2θ 网格保存两条处理曲线和差值。实测与模拟分别按各自区间最大值归一到 100，随后对齐、插值到共同范围、应用所选背景策略与模拟强度比例。1:1 表示不再额外缩放。data.normalization.measured_max 记录原始实测最大值。

出版包增加带 SHA-256 的 difference.csv，依次为 2θ（°）、处理后实测强度、处理后模拟强度及两者之差。table.csv 仍为反射表。旧结果若抽稀后坐标不一致或未保存全部点，图注与报告提示从原比对重新生成，包内省略逐点文件。

### v4.2 开发中 · 工作台与数据表

- GET /api/desktop/project 增加 documents，本机无布局时返回空对象。POST /api/desktop/documents 以 project 读取，附 state 则保存。tabs 每项包含 asset、可空 result、view（source、plot、table）。active 与 pinned 使用 result 或原件 asset 的 ID。另存 left、right、ratio、hideTree、hideInfo。项目外引用和重复标签会被拒绝。
- POST /api/desktop/tables 使用 project、asset 和 action。open 返回普通表的 rows、sha256、sheet 和可空 draft。原始文本按现有导入规则忽略注释和空行。formula 接收矩形字符串数组 rows、布尔 header、表达式 expression，返回不含表头的 values。C1 起算，支持 +、-、*、/、**、abs、sqrt、log、log10、exp、sin、cos 和整列 mean、sd（样本）、sum、min、max、median。无效值阻止整列写入。
- draft 或 save 需附 sha256、rows、header、columns。列定义含 role、unit、可选 formula。draft 只暂存，discard 按来源及哈希丢弃草稿。save 在当前项目新建 UTF-8 CSV，metadata.sheet 含 parent、source_sha256、columns 和 header。单表最多 150001 行、128 列、300 万格、32 MiB CSV。草稿与布局存储在项目库旁的 .drafts 和 .layout 本机 SQLite 文件，不进入原始库备份。需迁移时先保存正式版本。
- 出版请求增加 tiff、eps、docx 开关（查询参数 1/0，模板中布尔值）。开启后分别增加 figure.tiff、figure.eps、table.docx，继承结果和版式，纳入 manifest.json 校验。Word 每表最多 63 列。默认关闭，旧包不额外增加文件。

### v4.2 开发中 · 联动计算与派生图表

- POST /api/desktop/tables 的 columns 支持 live、formula、digits（1–15 位有效数字，仅编辑器显示）、color（0–5）、line（0.5–4）、markers，X 列 axes 包含 xLog、yLog、xReverse、yReverse。未声明 live 的旧公式保持快照。draft 返回按零基列索引字符串组织的 updates、issues，updates 排除表头。无效或循环列清空派生数据并标记待重算，save 重新计算且拒绝保存无效公式。
- POST /api/desktop/project/analyze 的 operation 新增 sheet_plot、sheet_table，asset 必须为已归档派生表。前者要求单 X、多 Y 同单位，误差紧接对应 Y，使用绝对对称误差。图表保留原行顺序，缺失处断线。对数轴要求数据和对应误差下限均为正。结果沿用现有图表包、报告与复算路径。

### v4.2 开发中 · 多子图与独立右轴

- POST /api/desktop/figures 用 project、action（preview 或 export）、width（70–220 mm）、height（70–420 mm）、panels（2–8 个同项目结果）。每项含 result、x、y、w、h，左上角为原点，毫米为单位，宽高至少 60 × 50 mm，允许相接，禁止越界和重叠。按数组顺序编号 A–H。shared=true 时底部预留 14 mm，限同方法、同曲线名称与样式的单面曲线图。支持 mono、dpi（300 或 600）、font（6–12 pt）、family、line、eps、tiff。预览返回 image（Base64 PNG），不登记历史。导出返回 path、bytes、output，归档类型为 panels，各结果关联到同一多子图包。
- 示例请求体 `{"action":"preview","project":"项目ID","width":180,"height":90,"panels":[{"result":"结果ID1","x":0,"y":0,"w":90,"h":90},{"result":"结果ID2","x":90,"y":0,"w":90,"h":90}]}`。包内 layout.json 保存标号、位置、结果及版本，manifest.json 保存 SHA-256，caption.txt 按标号追溯，分图目录含 record.json、table.csv、table.xlsx 和适用时的 difference.csv。个人预设 domain=panels，客户端保存时省略 result，套用时子图数量须相同。
- POST /api/desktop/tables 支持列角色 右Y，X 列 axes 新增 y2Log、y2Reverse 布尔值。sheet_plot 必须有一列 X 和至少一列左侧 Y。同侧单位一致，误差列紧跟目标列，单位为空或与其一致。对数轴逐侧检查数值及误差下界。双轴结果增加 ylabel_right 和 series[].side（left/right），单轴结果沿用旧字段。

### v4.2 开发中 · 图形标注与表格分块

POST /api/desktop/tables 的 X 列可选 marks 数组。坐标按原始数值填写，不先取对数或倒序。最多 12 个对象，kind 与必填参数如下。

| kind | 参数 | 用途 |
| --- | --- | --- |
| text | x、y、label | 主图文字，按 side 指定的 Y 轴解释坐标 |
| line | x | 竖直参考线 |
| band | x、end | 阴影区间 |
| arrow | x、y | 指向左轴坐标的箭头 |
| break | x、end | 隐藏开区间，端点保留 |
| inset | x、end、y、top | 放大左轴曲线，corner 可选 tl、tr、bl、br，默认 tr |

区间严格升序，label 是单行文本，最长 40 字符，仅 text 必填。每张图最多一处 X 断轴和一张放大图。sheet_plot 在生成结果时验证横坐标、可见性、断轴冲突、放大范围和对数定义域。marks 与 mark_range 写入结果，series、表格与 CSV 保留完整记录。断轴只作用于显示。

分块协议仍使用 POST /api/desktop/tables，旧版不带 paged 的整表请求保持兼容。所有请求携带 project 和 asset，open 以外还带 sha256。

1. open 传 paged=true，返回 pageSize（2048）、revision、rows，可能含 draft。各自超过一块时只返回首块、总行数 count 和 ticket。
2. page 以 ticket 和 offset 获取后续行。offset 是从零起算的行偏移，取 pageSize 的整数倍。最后一块可传 release=true 释放缓存。传输票据按库、项目、原件和哈希隔离，闲置 10 分钟后失效。
3. stage 发送变化块的 offset 和 rows，首块返回写入 ticket，后续共用。仅暂存，未完成上传不改变 SQLite 草稿。draft 或 save 使用 revision、count、columns、header、changes（变化块起点数组）及有上传时的 ticket。未变化块取自对应草稿或原表。修改过的行数含表头。空 changes 可直接复用已同步行。
4. draft 返回新 revision。大表公式结果的 computed 包含 keys（零基公式列索引字符串）和按行排列的 rows，不含表头，续传同 page。小表继续用 updates。discard 可带 revision 防止覆盖别的窗口更新。

### v4.2 开发中 · 曲线属性、同步范围与网格制图

- POST /api/desktop/tables 的 columns 新增角色 Z（网格读数）。曲线列支持 dash（solid、dash、dot、dashdot）、opacity（0.1–1）、marker（circle、square、triangle、diamond、cross），markers 控制是否显示。X 列的 ticks 对象可选 x、y、y2，各为 1–24 个原始刻度值，要求严格递增，对数轴要求正值。缺省自动。断轴内的刻度不显示，出版拒绝范围内无可见自定义刻度的设置。
- POST /api/desktop/figures 可选 linked 对象，x 和 y 分别控制共享横轴和左纵轴，键缺省表示独立，值 null 表示总范围，[下限,上限] 表示同步缩放。例 `"linked":{"x":[400,750],"y":null}`。preview 返回 ranges，含各共享轴的 full、view、log；导出 layout.json 留存同样信息。个人预设只保留共享开关。限曲线，横轴断轴不能共享 X 范围。检查刻度方向及对数配置，派生表比对非空单位，其他曲线按轴说明及方法等检查。仍需用户判断实验条件是否可比。
- POST /api/desktop/project/analyze 用 operation=sheet_grid 和派生表 asset。X、Y、Z 各一列，X/Y 必须有限且组合唯一，Z 可留空。options.mode 为 heatmap、contour、surface 或 waterfall，palette 为 viridis、cividis、magma、coolwarm、gray，levels 为 2–24，azimuth 为 −180 至 180，elevation 为 5–85，xReverse 和 yReverse 为布尔值。返回 data.grid_plot 包含升序 x、y、matrix（按 Y 为行，X 为列）、missing、minimum、maximum、labels 和视图参数，缺测为 null。data.rows 按原表顺序保留，原结果可复算及作为 parent 生成新版本。
- X/Y 各至少两个位置，展开不超过 30 万格。热图按相邻坐标中点分格，超过 2 万格的色块在矢量文件内栅格化。曲面最多 5 万个网格单元，等高线与曲面均不跨缺测单元连接。瀑布图按真实 Y 位置排列，最多 256 条。网格轴为线性，与联动曲线的反向、对数和标注分别设置。

### v4.2 论文三线表与多样品来源

POST /api/desktop/tables/paper 只读预览。传 project、asset 和平铺的选项，返回可选字段、表头、前 30 行、行数、来源标签和警告。保存用 POST /api/desktop/project/analyze，operation 为 paper_table，选项放在 options，重新编辑可传 parent 指向上一版本。

sources 为同项目 1–32 个互异结果 ID，首项属于当前资产。按选取顺序追加，校验操作、坐标轴、选中字段单位及归一化等信息，不做单位换算或自动峰匹配。禁止嵌套论文表。labels 可按 ID 指定唯一的样品名（最多 80 字），title 最多 100 字，note 最多 240 字。fields 按序选列，支持 alias 和 decimals（0–12）。mode 为 separate、bracket 或 plusminus，digits 为不确定度有效位数 1 或 2。

出版读取同一结果，含 table.csv、table.tex、table.xlsx（另有原始数值和行来源）、source_rows.csv、sources.json 及清单。最多 63 列时默认附 table.docx，可关闭。图中最多 16 行，每格最多 8 行文字，过宽时仅显示部分列。完整数据请使用表格文件。

### v4.2 文档恢复历史

documents.state 可选 closed 数组，格式同 tabs，按关闭先后排列，最多 32 项。旧布局缺省为空。两数组合并检查项目归属与唯一性，active 和 pinned 只能引用打开的标签。全部关闭允许 active 为 null。布局缓存仅存引用与视图，不存样品内容。

### v4.3 光谱预处理（实验性）

POST /api/desktop/spectroscopy/preview 请求示例
```json
{"project":"p","asset":"a","options":{"channel":0,"spikes":"mark","sigma":8,"step":0,"smooth":"sg","window":7,"compare":"median","baseline":"adaptive","degree":2,"normalize":"max","derivative":0}}
```
仅 raman、ir、uvvis。预览无写库，返回规范化 options、summary、warnings、候选总数 count、前 100 项 candidates 和 base64 PNG image。传同一 options 至 POST /api/desktop/project/analyze，operation=preprocess，重新编辑时传 parent。归档保留全网格 rows、原坐标候选与修复前后值、归一化分母及质量筛查。按点坐标递增计算，界面 series 仅预览，出版图按完整 rows 绘制。允许跨图共 X，不允许预处理多面板共享 Y 或共享图例。

1. channel 从 0 起，spikes 默认 mark，可选 none、repair。检测阈值 sigma 为 1–100 倍，默认 8，连续候选最多 2 点。检测需至少 7 点。仅修复有两侧有效邻点的候选，按实际 X 线性插值。
2. step 为横轴单位的步长，默认 0 保留坐标。正值从最小 X 开始线性插值，不超出原范围，不足整步的尾段舍弃。3–150000 点，不做抗混叠滤波。
3. smooth 可选 none、sg、mean、median、haar，compare 默认 off，或同组另一种方法。前两条处理链共用其它参数，各自拟合背景并归一化。窗口 window 为 3–101 奇数，二次 SG 至少 5 点，三级 Haar 至少 8 点。平滑与 AsLS、SNIP 要求等间距。
4. baseline 为 none、linear、asls、snip、poly、adaptive。后两者 degree 为 1–6。normalize 选 none、max、area、l2。derivative 选 0、1、2。差值 removed 为同网格原谱减扣底后的强度，计算在归一化与求导之前。
5. parent 为预处理结果时可用 operation=peaks 或 fit，沿用通道及主处理谱，禁止导数谱、再次寻峰扣底。拟合前 POST /api/desktop/project/fit-source 可传 processedResult 引用同一项目和样品的预处理结果，或 preparation（拟合版本保留的预处理参数）。复算与模板批处理从原件按 preparation 重建。批次 items 新增 review 字符串数组，保存在新批次结果的 params.provenance 和导出包 batch.json 中，旧记录缺省为空。

### v4.3 拟合初值、参数约束和诊断

原 project/analyze 的 fit 选项增加 share_width、share_eta（默认均 false）和 initial_peaks（默认 []）。例如
```json
{"lo":0,"hi":100,"shape":"pseudo_voigt","max_peaks":2,"share_width":true,"share_eta":false,"initial_peaks":[{"center":22,"height":4,"fwhm":5,"fixed":true},{"center":71,"height":8,"fwhm":5,"fixed":false}]}
```
空列表保持自动寻峰。手动初值按峰位排序，不允许重复峰位，数量不超过 max_peaks（1–8），共享宽度须输入相同初始宽度。fixed 仅固定该峰的中心，固定项不占自由参数，标准误为空。只有伪 Voigt 可共享混合系数。原经典脚本调用未指定 share_eta 时沿用原耦合行为。

data.fit_diagnostics 包含 n、free、rss、parameters 和可用时的 covariance、correlation；矩阵行列与 parameters 同序。parameters 中 value、se、low、high 为估计值、标准误及局部线性正态近似的 95% 区间。高风险拟合可能返回 unavailable。metrics 在可定义时增加 AIC、BIC、AICc。有效诊断随出版包输出 fit-parameters.csv、fit-covariance.csv、fit-correlation.csv 并计入清单哈希。

### 软件更新 · Windows

POST /api/desktop/updates。action=status 只读返回 current（随包 pubspec.yaml 的版本）、auto、last（最近成功检查的 Unix 秒数）、checking、error、available、release 与 task。configure 携带布尔 auto；startup 仅在已启用且首次检查或距上次尝试至少 24 小时时联网；check 主动查询项目 GitHub Releases/latest。版本仅允许 v 主次版本或三段数字，忽略 v 前缀、缺省补零。跳过草稿及预发布。使用 https://docs.github.com/en/rest/releases/releases#get-the-latest-release 所述正式版元数据及附件 digest。未取得可信元数据时不下载。

download 携带 tag（必须与最近检查一致）、kind=setup 或 portable，source=auto（默认）、github 或 cnb。自动模式仅在 GitHub 传输连接失败时从本项目 CNB 镜像重头下载，由同一份 GitHub 元数据核验。仅允许 CrystalDataToolkit-{tag}-windows-setup.exe 与 CrystalDataToolkit-{tag}-windows-portable.zip。忽略外部提供的 URL 和路径。大小上限 2 GiB。task.state 为 idle、downloading、cancelled、downloaded 或 failed，进度为 received / total。cancel 申请停止，folder 仅浏览已验证下载的目录。成功后提供 path 与 sha256。不会从 API 启动安装或覆盖当前安装。

### v4.3 高级峰型与约束

fit 的整体 shape 及每个 initial_peaks 项的可选 shape 均支持 gaussian、lorentzian、pseudo_voigt、voigt、split_gaussian。bounds 为按字段指定的上下界，例如 {"center":[18,22],"height":[1,15],"fwhm":[0.5,7]}。要求含初值且下限严格小于上限，峰高和宽度下限为正。共享宽度取各上下界交集。area_ratio 为正数，表示相对于初始峰位最小分量的全线面积倍数。基准峰不可设置该值，从属分量也不能同时限制峰高。峰位顺序变化后 seed_id 仍表示初始顺序。

高级模式结果 solver=bounded_lm，boundary 列出触边的初始峰序号与参数，触边或秩不足抑制误差与区间。Voigt 返回高斯标准差 sigma、洛伦兹半宽 gamma 和 lorentz_fraction（洛伦兹 FWHM 占两分量 FWHM 之和的比例）。非对称高斯返回左右半宽 left_hwhm、right_hwhm 与 asymmetry。混合峰的形状、整线面积和不确定度随原有峰表及出版包导出。

### v4.3 分区与跨样品联合拟合

POST /api/desktop/spectroscopy/fits 传 project、asset，返回同类单次拟合的本地目录 items，包含项目、结果、版本、通道、区间与样品信息。POST /api/desktop/project/analyze 的 operation=joint_fit。示例 options 为 {"sources":[{"project":"p1","id":"r1"},{"project":"p2","id":"r2"}],"link_center":true,"link_width":true}。首项必须来自当前项目资产，parent 可为该单次拟合或以它为起点的上次联合拟合。

允许 2–6 个区段、每段 10–5000 点、合计最多 15000 点及 64 个自由参数。检查来源输出与原件哈希，同内容同通道的闭区间不得相交。要求强度单位、技术类型及预处理链相符。共享 XRD 参数还要求明确且相同的波长。共享对应峰时初始分量数一致，按各段初始峰位升序配对。对应的固定中心须一致，共享约束须有交集。两项共享开关均关闭时为分区拟合，各段独立优化参数，共用等权残差方差估计。返回 joint_fit 数组，保留各段的测点、输入、拟合、背景、残差、RMSE 与结果来源。出版包增加 segment-1.csv 等逐点文件。

### 光谱统计与面扫描（v4.3 实验性）

POST /api/desktop/project/analyze 沿用 project、asset、operation、options。spectral_stats 的 items 为 2–32 条 {project,id,channel,result?,angle?,exclude?}，首条锚定当前项目，result 指同源同通道的预处理结果。group 可按 project、point、temperature_c、direction、polarization、treatment、all 分组。mode=bands 或 polar 时传 lo、hi、baseline=linear|none、polarity=positive|negative，可附 secondary={lo,hi}。polar 仅拉曼，需至少三个不同实测方向（度），metric=height|area|height_ratio|area_ratio。mode=pca 可设共同 lo、hi，normalize 默认 true，cut 为 0–2 或省略。出版包包含得分、pca-loadings.csv、correlation.csv、cosine.csv、cluster-leaves.csv、cluster-merges.csv。

spectral_map 以 table 为输入。layout=long 时 header 布尔值，columns 为从 1 开始的 X、Y、光谱横坐标、强度列号。wide 固定前两列为 X、Y，其余为光谱坐标数值表头。传 technique=raman|ir|uvvis、space=μm|mm|nm|px、unit 强度单位及同上单窗。metric=position|height|area|width，mode=heatmap|contour|surface，palette=viridis|cividis|magma|gray。最多 150 万读数、10 万测点与 30 万网格单元。

### 自建特征峰库与对照（v4.3 实验性）

POST /api/desktop/spectroscopy/library 支持 action=list（kind、query、offset、include_retired 可选，每页 50 条）、history（id）、save（entry，修订另传 id、version）、retire 和 restore（id、version）。entry 含 kind=raman|ir|uvvis、title、citation、conditions 和 positions（1–100 个不重复的有限数值，拉曼与红外用 cm⁻¹，UV–Vis–NIR 用 nm）。修订时拒绝过期版本。停用不删除旧数据。

POST /api/desktop/project/analyze 的 operation=peak_match，parent 必须为同一原件的 peaks 或 fit，options 包含 library_id、library_version、tolerance（横轴单位，0 < 值 ≤ 50）。在分析范围中最大化一对一命中数，其次最小化总绝对偏差。返回匹配、实测未解释、参考未检出和范围外记录。params.library 固定版本和完整快照，出版包附 peak-reference.json。

### 批次汇总及目录导入（v4.3）

POST /api/desktop/project/batch 的 preview 返回 extensions。桌面端用 /api/pick?kind=dir 选目录，按模板扩展名筛选，非递归，至多 500 份。确认模板列映射及强度单位后每 10 份调用既有 project/import，执行前复用批次兼容性检查。只预选本次接收且兼容的条目。

action=summary 或 export 接收 project、job，可选 window=[lo,hi]（仅 peaks 和 fit）。汇总行记录状态、失败原因、复核提示、结果引用和哈希。仅全窗覆盖、单一峰位且无提示的已完成项贡献峰位均值和样本标准差。export 输出 batch-summary.csv、batch.json（statistics 与 summary_sha256）及逐份成功包。窗口参数在本次导出中保存，不改原批次。

### 晶胞几何（v4.4 实验性）

POST /api/desktop/crystallography/lattice 接收 hkl、uvw（必填）以及 hkl2、uvw2、wavelength（可选，Å）。各组三指数为三个不全为零的整数。手输模式传 cell=[a,b,c,α,β,γ]（Å、度）和 system（triclinic、monoclinic、orthorhombic、tetragonal、trigonal_hex、trigonal_rhombo、hexagonal、cubic）。单斜默认 b 唯一轴。也可传 project、asset 引用本机 CIF，保留其原晶胞。返回 params、data.lattice 和 data.rows。通过 project/analyze 的 lattice 操作可归档 CIF 计算。

### 晶面切片与原子测量（v4.4 实验性）

POST /api/desktop/crystallography/section 接收 project、asset、options。hkl 三指数必填，reps 三个正整数（各 1–12，超胞最多 60000 原子位置），thickness 为空表示全深度，否则为正厚度 Å，offset 为相对超胞中心沿单位倒易法向的有符号偏移 Å。预览 atoms 各行为序号、标签、元素、原胞平移、占位、投影 X/Y 与法向深度。project/analyze 的 section 可附 selected（按顺序选择 0–4 个当前切片序号，起始为 1）、radius（以 A 为中心 0–12 Å，不含 0）、element（可选邻位元素）。输出表格包含原子、对称操作、平移和超胞分数坐标。出版包附 section-geometry.json。单图 publication 支持 transparent=1 透明 PNG、TIFF、SVG、PDF，预览仍用白底，EPS 除外。

### 本机 CIF 索引与结构差异（v4.4 实验性）

POST /api/desktop/crystallography/index，action=index 时按原件哈希和索引版本每次最多解析 16 份，返回 total、remaining、processed。rebuild=true 仅在重建首批传入。action=search 接收 query（样品或文件名）、formula（忽略空白，区分大小写和元素顺序）、elements（空格分隔的元素，全部包含）、group（空间群符号或编号）、offset、ranges（a/b/c/alpha/beta/gamma/volume 对应 [下限,上限]，可用 null 表示无界）。每页 50 份。比较结果 contrast 的结构行增加原胞参数、相对首图差值和元素变化。

### v4.4 第四批 · 实测 XRD 与多相刻线

POST /api/desktop/project/analyze 传 project、asset（已归档的实测 XRD）、operation=multiphase、options。phases 为 1–6 条 {project,id,weight}，id 指向 CIF，内容相同的相不重复加入。instrument 含 name、wavelength（Å，0.5–3）、zero（°，−2 至 2）、fwhm（°，0.02–5）、eta（0–1）。可选 caglioti 数组提供 U、V、W，角度相关展宽启用后覆盖固定 FWHM。原件有波长记录时校验一致性。仪器模板经 POST /api/desktop/project/presets 以 domain=xrd 读写。

options 可传 channel、lo、hi（2θ，°）、background（none、linear 或 snip）、tolerance（默认 0.15°）、threshold（实测峰高百分数，默认 5）、cutoff（相内刻线百分数，默认 1）及 distance（实测最小峰距，默认 0.1°）。data.multiphase 含公共 x、measured、calculated（含背景）、background、residual、phases、peaks 和 labels。逐相归一与权重叠加仅供定性观察。不得据此推断相含量。

以原多相结果为 parent 并只传 options.labels（不超过 12 个互异的反射号）另存标注，校验原件与源结果。省略 options 为复算，输入和刻线身份一致才继承标注。出版包增加 xrd-profile.csv 和 xrd-observed.csv。另修复 peak_match 复算，params.source_result 指向源峰表，原库版本变化时仍拒绝使用新版本替换。

### 学习中心与实操验证 · 2026-12-17

POST /api/desktop/learning。全部在本机执行。原有 /api/manual、/api/desktop/project/tutorial 保持兼容。

| action | 请求 | 响应与副作用 |
|---|---|---|
| catalog | 无附加参数 | chapters、lessons、progress。题库不预发答案，无教学样品写入 |
| start | lesson（课程键） | 返回 project、asset、original、result、passed、updated 等。按 raman、xrd、gem 建立或续用指定合成项目，数据表与面扫描另建练习原件 |
| verify | lesson、result（已保存结果 ID） | 核对教学项目、输出 SHA-256 和本课目标。返回 ok、feedback，通过后登记 result |
| answer | lesson、answer（从 0 起的整数） | 返回 ok、feedback、passed。须先完成实操并答对才授予通过记录，复习答错保留既有记录 |
| export | 无附加参数 | 保存独立 UTF-8 HTML 到本机数据目录下的学习资料，重名另存，返回 path。离线答题不写数据库 |

备份 schema 5 新增 learning，恢复时核对课程、教学项目类型、原件和结果归属，保留旧格式读取分支。课程与手册源见 workbench/lessons.py、handbook.py，Markdown 和 HTML 由 learning_docs.py 同源生成。

### v4.4 第五批 · 晶胞参数精修

POST /api/desktop/crystallography/refine 只预览，传 project、asset、options，可选 parent。返回 params、data。POST /api/desktop/project/analyze 增加 operation=cell_refine 归档同一方案，复算传 parent 指向已归档精修结果且省略 options。修改方案时传全量 options。

- 普通表格原件传 options.system（沿用 lattice 八种轴设置）、wavelength（Å）、zero（°，默认为 0，范围 ±2°）、fit_zero（默认 false）、header（默认 true）、columns（h、k、l、2θ、可选 u(2θ)，1 起列号，默认 [1,2,3,4]）。2θ 与 u 用度，最多 2000 条记录。示例 {"system":"cubic","wavelength":1.5406,"columns":[1,2,3,4,5],"fit_zero":true}。
- 实测 XRD 需 parent 指向同原件的 multiphase 结果。options 含 system、phase（从 1 起）、reflections（唯一候选反射号列表）、fit_zero。波长、初始零点、实测峰位、hkl 及 CIF 引用均取自原记录，验证源数据摘要和各输入哈希。平顶、多解、非等价指数重合不可用。
- data.rows 存逐条峰位和残差，data.cell_refinement 含 parameters、covariance、condition、iterations、rmse、dof、weighted、reduced_chi2。协方差按 a b c α β γ V 零点排序，固定量不报告标准不确定度。无输入不确定度且等权残差接近机器精度时 covariance=null。出版包含残差图、逐条反射、cell-parameters.csv 和可估计时的 cell-covariance.csv。

### 首次启动与可选数据组件 · 2026-12-17

POST /api/desktop/setup 使用 action 选择操作。

| action | 请求 | 行为 |
|---|---|---|
| preferences | 无 | 返回 language、completed。首次采用已有经典语言偏好或系统语言，不写入文件 |
| save | language=zh 或 en | 本机用户目录 CrystalDataToolkit/welcome.json 原子保存语言和完成标记 |
| catalog | 无 | 返回 path、items、task。状态 missing、ready、partial 反映目标文件存在性，不主动联网 |
| install | keys、confirm=true、online、local | 逐项后台安装，keys 限 guide、samples 和既有 RRUFF 固定清单。local 可传包键到绝对 ZIP 路径的映射，须与官方文件同名。需联网的包要求 online=true |
| status / cancel | 无 | 返回 state、stage、done、failed、remaining，下载时含 received、total。取消在下一个检查点停止，保留已完成项 |
| website | key | 由用户点击，交给默认浏览器打开固定清单中的 RRUFF HTTPS 链接 |

GET /api/pick?kind=rruff 选择 ZIP。安装目标为本机数据根目录下的学习资料和 RRUFF数据包。导入参考包前检查大小、ZIP 条目、CRC 和可索引内容，不执行包内程序。已有文件不覆盖。该检查不证明第三方数据的真实性。更新开关沿用 POST /api/desktop/updates 的 status、configure，不自动下载安装程序。

### v4.4 · 仪器展宽与晶粒尺寸（实验性）

POST `/api/desktop/crystallography/width`。传 `{"action":"standards"}` 列出本机可用校准 items，包含 project、id、版本及条件。预览传 project、asset、operation、options 和可选 parent，返回 params、data、plot（Base64 PNG），不写入结果。POST `/api/desktop/project/analyze` 用同一请求归档。重复计算传原结果 parent 和相同 operation，省略 options。修改后重算应提供完整 options。

- `width_standard` 需要普通表格，至少四个不同角度。options 示例 `{"instrument":"Demo","standard":"S1","shape":"gaussian","wavelength":1.5406,"columns":[1,2],"header":true,"unit":"deg"}`。列号从 1 开始，第一列指定 2θ 度，unit 只控制 FWHM 输入列，可用 deg、rad。shape 支持 gaussian 或 lorentzian。波长用 Å。每表至多 2000 峰。data.line_width 给出 uvw、lo、hi、rmse、usable 与 max_relative_error。
- `crystallite` 样品示例 `{"instrument":"Demo","standard":"S1","mode":"column","shape":"gaussian","wavelength":1.5406,"columns":[1,2,3],"header":true,"unit":"deg","confirmed":true,"margin":0,"k":0.9,"wh_model":"quadratic"}`。第三列为逐峰仪器 FWHM。mode 改为 fixed 时取两列并传 instrument_deg、lo、hi（均为度）。reference 模式取两列并传 reference 对象的 project 和 id，standard 源自所选校准。仪器、峰形、波长须一致。margin 为最小可分辨宽度差（度），实际取其与两倍校准 RMSE 的较大者。confirmed 必须经用户确认。
- 从已归档 XRD fit 进入，以该结果作 parent，省略表格选项。fits 可提供以此结果开头的 1–64 个同原件、同通道、互不重叠的拟合 ID。仅用已收敛、无警告、未固定峰且不共享宽度的纯高斯或洛伦兹峰。可选校准引用或固定宽度。
- data.rows 保留原因及空值。W–H 用等权回归，wh_model 为 linear 或 quadratic。data.line_width.wh 含 power、slope、intercept、slope_se、intercept_se、r2、condition、dof、size_nm 和 strain。少于三峰或病态时 wh 为空，尺寸和应变不可判定时分别返回 null。出版包追加 line-width.json，有回归时追加 williamson-hall.csv。
- 学习接口沿用 `/api/desktop/learning`，新增 width 课程和 broadening 章节。离线向导安装到带 v44-2 后缀的目录和 HTML 文件，保留此前安装内容。

### v4.4 · GSAS-II 本地粉末谱交换（实验性）

POST `/api/desktop/crystallography/gsas`。要求 project、XRD 原件 asset、action 和 options。所有通道号从 0 开始。导出与回读均使用原件全点，原件逆序时按原有曲线解析规则统一升序。只接受 0–180° 内的严格递增 2θ 和非负强度。

- export 示例 `{"action":"export","project":"…","asset":"…","options":{"confirmed":true,"channel":0,"wavelength":1.5406,"weights":"counts"}}`。仅在确认原始整数计数时使用 counts。独立标准差使用 weights 为 sigma 和不同的 sigma_channel。返回 path、points、output、sha256。结果写到「分析结果」，带来源哈希注释的 .xye 可通过项目导出历史复查。零强度点在目标读取器中权重为零。
- 回读前将单个 Powder CSV 作为普通表格导入同一样品。preview 传 options 的 table（归档表格 ID）、channel、wavelength（Å）、confirmed。返回 params、summary、warnings、plot。POST `/api/desktop/project/analyze` 传 operation 为 gsas_profile 和同样的 options，另带预览返回的 source_sha256 和 table_sha256。可选同样品反射表，详见第十七批。支持 parent 原参重算。归档记录各原件哈希，data.gsas_profile 每点依次为 2θ、实测、权重、计算、背景、Q、实测减计算。Q 按外部导出值保留，并用波长、仪器 Zero 及原件 2θ 作一致性筛查。正权重点计算未加权 RMSE。结果 CSV 和出版包 gsas-profile.csv 提供逐点表。
- 仅支持 PXC 或 PNC 的单 Lam。要求单谱、全网格、波长一致，2θ 和实测强度须与原件一致或与六位有效数字舍入一致。不读取 GPX，不运行脚本，不声明精修收敛。参考 [GSAS-II XYE 读取器](https://gsas-ii.readthedocs.io/en/latest/_modules/GSASII/imports/G2pwd_xye.html) 及 [Powder CSV 导出器](https://gsas-ii.readthedocs.io/en/latest/_modules/GSASII/exports/G2export_csv.html)。

### v4.4 · 显微测量与吸收带

POST `/api/desktop/gemology/microscopy`，project 和 asset 指向已有照片的宝石观察原件。action 为 image 时返回方向校正后的 width、height、原照片 photo_sha256 以及去除元数据的显示用 Base64 JPEG。左上角外边缘为原点，x 向右、y 向下。action 为 preview 时传 options，例 `{"photo_sha256":"…","confirmed":true,"calibration":{"unit":"μm","length":100,"source":"图内标尺，明场","points":[[10,20],[110,20]]},"items":[{"kind":"length","label":"A","points":[[10,30],[50,40]]}]}`。只允许等比例共面测量，单位为 μm、mm 或 nm。length 两点、angle 三点（中点是顶点）、area 为 3–128 个有序顶点，首尾自动闭合，禁止自交。最多 64 个对象。返回 params、data，归档存储方向、尺寸、像素坐标、比例、压缩显示副本和原图哈希。出版包另含 microscopy.json。

POST `/api/desktop/gemology/bands`，传 project、asset、parent、options。parent 为已归档的 UV–Vis–NIR 或红外 absorption 换算结果或其 absorption_bands 结果。例 `{"auto":true,"threshold":5,"distance":20,"baseline":"linear","windows":[{"label":"A","lo":430,"hi":490}]}`。阈值为吸光度极差百分比，间距与边界沿用原横轴单位。自动候选上限 40，手工窗口上限 24。linear 按端点连线扣底，none 取零基线。返回 params、data、plot。出版包新增 absorbance.csv、absorption-windows.json。

两种结果均使用 POST `/api/desktop/project/analyze` 归档。传 project、asset、parent、operation（microscopy 或 absorption_bands）和预览返回的完整 params 作为 options。沿用 parent 原参数复算可省略 options。学习中心新增 micrometer、optical，离线练习包名称更新到 v44-3，保留旧文件。

### v4.4 · CIE 透射色度（实验性）

POST `/api/desktop/gemology/colorimetry` 预览，传 project、UV–Vis–NIR 原件 asset 和 options。示例 `{"channel":0,"unit":"percent","path_mm":1,"observer":"2","illuminant":"D65","range":"full","confirmed":true}`。observer 为字符串 2 或 10，illuminant 为 D65、D50、A。unit 为 percent 或 fraction。path_mm 是本次实测光程，不作为厚度校正系数。range 为 full（360–830 nm，471 点）或 visible（380–780 nm，401 点，明确标记截断估算）。不外推，积分段内间隔超过 5 nm 或透过率超范围时拒绝。confirmed 要求核对参比、单位与非发光条件。

预览返回 params、data、plot。归档通过 POST `/api/desktop/project/analyze`，operation 为 colorimetry，options 使用预览的 params。data.rows 分别给出样品和白点的 X、Y、Z、x、y、L*、a*、b*。零透射的 x、y 返回 null。data.colorimetry 含计算网格、透过率、逐点贡献、白点和光谱轨迹。params.references 与 provenance.reference_library 记录两份 CIE 表名、DOI 和 SHA-256。出版包包含 cie-integration.csv、cie-conditions.json 和 cie-references.md。用户须保留 CIE 数据及其光谱轨迹的署名和 CC BY-SA 4.0 许可信息。

### v4.4 宝石参考库与联合对照

POST `/api/desktop/gemology/references` 支持 list（query、offset、include_retired，每页 50）、history（id）、save（entry，更新须带 id、version）、retire 和 restore（id、version）。entry 必填 title、citation、conditions。ranges 的 ri、biref、density 为两端包含的有限区间，只有 biref 可以为零。可另附多色性、长波荧光、短波荧光、包裹体类别、备注。至少一组区间或一项定性观察。

POST `/api/desktop/gemology/report` 预览，参数示意如下。返回 params、data、plot（PNG Base64）。归档走 `/api/desktop/project/analyze`，operation 为 gem_report，options 使用预览返回的 params。修改已存报告可另传 parent。

```json
{"project":"P","asset":"A","options":{"items":[{"id":"A"},{"id":"B","channel":0}],"mode":"overview","confirmed":false}}
```

同一样品 2–12 份不重复 gem、raman、ir、uvvis 原件，首项与 asset 一致，通道从 0 开始，共不超过 300 万个点。mode 另可为 point、direction、treatment，需两个取值且其他维度相同。按首次出现顺序分 A、B。可选 reference 为 references 返回的 id、version、digest，且至少有一份观察。confirmed 为人工核对适用条件后的布尔值。历史报告按父版本重算。备份 schema 6 增加 gem_library，兼容 1–5。

### v5.0 工作流开发预览

POST `/api/desktop/workflows` 接受 action。list 加 project 返回全库 templates 和本项目 runs。validate 只校验 spec。save 接受 title、spec，同名更新需 base 为最新模板 id，重复保存相同内容复用最新版本。示例使用原始拉曼谱的第一通道。

```json
{"action":"save","title":"线性扣底和寻峰","spec":{"schema":1,"kind":"raman","channel":0,"nodes":[{"op":"quality","from":"source","options":{}},{"op":"preprocess","from":"quality","options":{"baseline":"linear"}},{"op":"peaks","from":"preprocess","options":{"threshold":7}}]}}
```

start 传 project、asset、template。status 传 project、run。step、pause、resume、review、revise 均需额外传当前整数 revision，revise 还需 template。各次请求返回最新任务记录，state.done 按节点索引。step 每次只执行一个未完成节点。质检出现警告后需人工复核并 review。分析失败查 state.error，修正后 step 重试。暂停在节点边界生效。重复或并发写入以修订号校验。新版本的结果保留 provenance.workflow，含 run、template、version、node、revision。

支持 raman、ir、uvvis、xrd、structure、gem。source 隐式存在，quality 必选。每种操作最多一个节点。光谱可选 preprocess 后接 peaks、fit，亦可直接接 quality。XRD 实测只可从 quality 接 peaks、fit。结构可接 cell、simulate。宝石观察接 gem。参数键及范围以 workbench/workflows.py 的 FIELDS、LIMITS、CHOICES 为准。仅在本机交换白名单 JSON，禁止脚本、路径或原件内容混入。备份 schema 7 新增 workflow_templates、workflow_runs，保留 1–6 恢复入口。

### v5.0 多样品工作流和对照包

POST `/api/desktop/workflows/groups`。project 始终为基准样品，group 为当前多样品任务 id，模板需先在 workflows 端点保存。所有操作在本机进行。

| action | 主要字段 | 行为 |
|---|---|---|
| list | project | 返回基准样品下的 groups |
| catalog | template、asset | 返回基准项和同类候选的 items，reason 非空表示不能加入 |
| start | template、asset、items | 原子建立 2–100 项任务，第一项须为基准原件。返回任务、固定模板及所有子项 |
| status | group | 恢复每项的 steps、revision、status、warnings、error、results 和替换历史 replaced |
| step | group、run、revision | 在指定子项执行下一步。待人工复核项或失败项须先处理 |
| review | group、run、revision | 确认质检提示，警告仍保留，后续用 step |
| retry | group、run、revision | 仅重试该项的失败节点 |
| alternatives / replace | group、run、revision，替换另传 asset | 仅对失败项选择同一样品内的兼容原件，保留旧记录，新项从质检开始 |
| summary | group、operation，可选 field、window、confirmed、style | 按当前归档结果预览统计，返回 token、rows、n、mean、sd、completed |
| export | 与 summary 相同，另传 token | 校验最新进度、节点、条件和版式，按编号写入本机新 ZIP |

```json
{"action":"start","project":"P1","asset":"A","template":"T","items":[{"project":"P1","asset":"A"},{"project":"P2","asset":"B"}]}
```

模板、输入、项目归属和版本固定。进度按原件和节点保存，停止发送 step 即暂停，恢复后只跑 pending。组内记录必须从组接口操作。对照时使用选定分析节点，只打包整条工作流已完成的原件。peaks 和 fit 可传 window 闭窗，cell 统计 V_Å³，gem 的 field 选相对密度、双折射实测值、折射率下限或上限。confirmed 仅在指定指标且已人工确认条件时为 true。警告、未覆盖全窗、多峰歧义、缺读数和不可比测法不参与统计。n 按原件计，样本标准差分母 n − 1。style 沿用 publication.template_style。

```json
{"action":"summary","project":"P1","group":"G","operation":"peaks","window":[460,470],"confirmed":true,"style":{"width":85,"dpi":300,"mono":false}}
```

导出包包含 report.html、batch-summary.csv、workflow.json 和逐份编号 ZIP。导出历史挂在基准项目，关联结果限本项目，其他样品的结果引用及校验值见清单。schema 8 新增 workflow_groups，兼容 1–7，恢复时核对成员及换件历史。

### v5.0 工作流输出分支与报告任务

工作流模板 schema 1 兼容保留。schema 2 在原 nodes 外增加唯一 output 分支。顺序固定为分析结果 → layout → report → export。通过原 `POST /api/desktop/workflows` 的 validate、save 或模板 JSON 交换。output 不属于自动计算步骤，修改版式或格式不使上游计算失效。

```json
{"schema":2,"kind":"raman","channel":0,"nodes":[{"op":"quality","from":"source","options":{}},{"op":"peaks","from":"quality","options":{"threshold":7}}],"output":[{"op":"layout","from":"peaks","options":{"width":90,"dpi":300,"mono":false}},{"op":"report","from":"layout","options":{"kind":"experiment","window":[460,470]}},{"op":"export","from":"report","options":{"formats":["html","pdf","docx","tex"]}}]}
```

layout 可接本模板已存在的分析节点，选项沿用 publication.template_style。report.kind 可选 experiment、supplement、comparison。寻峰与拟合可传 window，宝石观察可选 field。formats 必须包括 html，其他格式可选且不能重复。模板不保存路径、确认状态或执行权限。

`POST /api/desktop/workflows/groups` 的 summary、export 和 export_start 接受 project 加 group，或 project 加 single（单原件 run id）。schema 2 的报告设置从已保存模板读取，冲突时拒绝。旧版可在请求中附 operation、style、kind、formats、window 或 field。统计确认 confirmed 每次独立选择，默认 false。

1. summary 返回报告标题 report_title、目录 sections、格式 formats、汇总和 token。确认后再提交 export_start，参数与预览相同并携带 token。原同步 export 仍可用。
2. export_start 返回 job。以 project、job 调 export_status 或 export_cancel。进度字段为 completed、total 和 message。状态包括 queued、running、cancelling、committing、done、failed、cancelled。取消在生成子包、报告和 PDF 分页间检查。committing 后不接受取消。
3. done 的 result 包含 path、output、exported、skipped。在本机登记输出前，先校验任务修订号，出现异常则清理临时文件。每个样品库仅允许一个后台报告任务。任务状态仅在本次服务进程内可查询，已登记输出可从历史核验。
4. ZIP 包含 report.html、可选 report.pdf、report.docx、report.tex 和配套 figures、batch-summary.csv、workflow.json 及编号子包。workflow.json 的 reports 保存各格式 SHA-256。实验记录和论文附表中，每份寻峰结果展示前 32 行，模拟反射展示前 24 行，完整表保留在对应子包。

### v5.0 第四批 · 离线科研助手与可选复核

`POST /api/desktop/assistant` 接收 JSON。复用本机桌面服务认证。所有 action 都不改原件、结果、工作流和模型配置。

| action | 必要字段 | 返回与行为 |
| --- | --- | --- |
| search | query | 1–300 字。在离线手册中查找，返回 terms 和最多三个 hits，含章节入口、相关段落和课程标题 |
| draft | project、asset、query | 根据原件类型起草，返回经 workflows.validate 校验的 spec。默认首通道，schema 1 为分析流程，含排版、报告、导出时为 schema 2。不会自动保存或执行 |
| note | project、result、intent | intent 取 method、caption、report、risk。返回 title、text、warnings、notice、created 和 trace，含结果 ID、版本、原件及输出 SHA-256、关键参数、参数摘要等 |
| preview | note 字段、provider、可选 model 和 include_metrics | 返回 endpoint、model、payload、digest、ticket、provider。仅在本地构造完整正文。digest 是 payload 的 UTF-8 字节 SHA-256 |
| discard | ticket | 取消时丢弃当前票据。无效票据也返回 discarded=true |
| send | 与 preview 相同的来源及选项，另传 ticket、digest、confirmed=true | 先重读归档并重新校验，再核对绑定。返回 note 字段、推荐复核项 checks 与带请求摘要的 review。单次请求，不跟随重定向，不自动重试 |

默认关闭线上复核。provider 取 deepseek 或 ollama。DeepSeek 使用 [官方 Chat Completions](https://api-docs.deepseek.com/) 的 deepseek-flash，确认后才从服务进程环境取 DEEPSEEK_API_KEY，仅用于认证头。Ollama 使用 [本机 Chat 接口](https://docs.ollama.com/api/chat) 的 127.0.0.1:11434，需另填已安装的模型名，不接受任意 URL 或 cloud 标签。本机服务是否转发由其自身决定，使用前请核实 [离线配置](https://docs.ollama.com/faq)。

每次人工确认前展示地址、模型、完整正文及其摘要。正文只有固定指令、候选清单代码及说明、任务类别、原件类型、方法、缺项名和警告数。include_metrics 仅在布尔值为 true 时附加枚举与有限数值白名单，含部分方法参数及可用的 RMSE、R²、峰数、体积等。个人字段、原件、逐点数据、记录标识、自由文本、原始问句和认证信息不进入正文。票据仅在内存中保留五分钟，至多 24 份，绑定数据库、项目、结果、参数和实际请求。响应正文上限 64 KiB，只接收 1–3 个不同的候选代码，以本地文案显示。失败时保留离线草稿。

工作流预处理节点新增可选字段 spikes。none 跳过，mark 仅标记，repair 修复派生谱。省略沿用 mark。

### v5.0 第五批 · 仪器数据与扩展

`POST /api/desktop/extensions` 复用桌面服务认证。清单、示例及约束见 [扩展开发指南](extensions/README.md)。前端可用 `GET /api/pick?kind=extension` 选择本机 JSON，按 UTF-8 读取，最多 256 KiB。

| action | 参数 | 行为 |
|---|---|---|
| catalog | 无 | 返回 native 曲线解析器、installed 本机注册信息与 examples 教学清单 |
| inspect | source 清单字符串 | 校验协议 1、字段、ID、语义版本、权限与配置。返回可供核对的摘要和版本，不安装、不运行模块 |
| install | source、digest，更新时另加 previous | digest 为规范 JSON 的 SHA-256。更新时 previous 必须等于已安装摘要，仅允许更高版本。每次安装后均关闭 |
| set | id、digest、enabled，启用时另加 confirmed=true | 只修改本机同一版本的开关，禁用不影响已归档结果 |
| run | project、asset、id、digest、可选 channel | 核对当前启用的版本、类型和原件，运行后返回 result ID。曲线通道从 0 开始。解析器输入为整张仪器表文本 |
| materialize | project、result | 解析与算法返回新的 asset ID，格式导出返回 path 和 output。图形和参考库走现有出版入口 |

规范 JSON 使用 UTF-8、键名排序、紧凑分隔符、保留非 ASCII 字符。权限只允许 parser 的 table.read 或其他类别的 series.read。扩展库保存在本机项目数据库旁的独立 .extensions.sqlite3 文件。样品库备份保留分析结果和来源，不包含可执行模块或启用开关。归档 operation 为 extension，params 记录 ID、名称、版本、清单摘要、有效配置和通道，WebAssembly 只留模块长度及哈希。派生资产 metadata.derivation 关联源资产、结果及摘要，后续分析保留该来源。导出前重新核对原件、结果与文件哈希。

工作台内置曲线读取器共用横轴、通道、有限值和采样点数检查。原 project/import 现支持 .xlsx 单表数值曲线，首行为列名，第一列 X，其余 1–32 个 Y 通道，3–150000 个采样点。遇到公式、缺值、重复通道名、单位冲突或多工作表需处理后重试。经典工具继续保留原有 Excel 读取方式。

### v5.0 第六批 · 项目保护与迁移

POST /api/desktop/project/protection，JSON 的 action 决定操作。所有恢复都在数据目录的“恢复副本”下新建独立子目录。成功后由用户核对并切换，当前库不会被覆盖。

- catalog 返回 automatic、retention、folder、compressed、points、drafts、recent 和 unreadable。recent 有值时含 id、name、draft。automatic 操作需传布尔 enabled。
- tick 在启动和运行每 10 分钟时调用，可返回 skipped。snapshot 手动创建全库恢复点。新增和复用的块大小按压缩前字节统计。recover 需传恢复点 id，返回 path、counts、unavailable、copy。
- preview 必须显式给 project，单项目传 ID，全库传 null。返回 review、projects、counts、files、unavailable。export 要求同一 project、review 和 confirmed=true，缺失或变更的导出件须确认 allow_missing=true 才能略过。内容变化时需重新预览。输出位于“项目包”目录。
- GET /api/pick?kind=project 选择 .crystalproject。import 传 path，返回值同 recover。学习验收通过 /api/desktop/learning 核对独立副本和原始散列。

项目包沿用 schema 8 归档，protection.json 版本 1 校验清单、布局、草稿、个人预设和登记的输出文件。旧 .crystalbackup 仍使用原接口。选中一个项目时可能包含关联项目的全部样品及相关共享参考资料。只有全库带个人预设。项目包和本地快照均未加密。

### v5.0 第七批 · 百万点大谱图与区间统计（实验性）

POST /api/desktop/project/check 与 /project/import 继续使用原参数。满足条件的大谱图质检返回 large=true，样品元数据保存 large、quality、range、channels 和 points。支持严格单调的规则数值文本，150001–1000000 点，最多 32 MiB，2–8 列，首行可为表头。支持逗号、分号、制表符或空白分列。无引号、注释、额外误差列和备注映射，缺值策略为 reject。常规输入继续使用旧解析器。

POST /api/desktop/spectroscopy/window 使用 project、asset 和 action。原始文件每次按 SHA-256 核对，通道编号 channel 从 0 开始。
- preview 可选 lo、hi、budget（默认 2048，范围 64–4096）。返回 sha256、axis、channels、channel、label、total、low、high、lo、hi、count、x、y、step 和 stats。lo、hi 返回区间内实测首尾坐标。step 为 1 时逐点，否则按分段保留极值和首末点。stats 内 minimum、maximum、peak_x、mean 和 area 始终按整个选区计算。peak_x 取最大强度对应的最小 X，area 为按 X 升序的有符号梯形积分，不扣底，不向边界插值。区间须在原谱内且至少含两点。
- export 和 derive 必须提交预览的 sha256、channel、lo、hi。两者都使用 spectrum_window 保存区间统计、原件散列与参数。可通过 project/analyze 及 parent 复算。export 按升序分块写出选区全部实测点，返回 record、points、path、output，关联导出历史。derive 限 3–150000 点，返回 record 和新 asset 标识，保留测量条件以及 metadata.derivation 中的来源文件、区间、通道、结果及散列。
- 原有分析与扩展的点数上限保持。大谱图可派生选区后再做预处理、寻峰和拟合。单点超半高的峰给出复核提示。单谱拟合在只出现背景截距和斜率高度相关时以横轴均值为原点复核。若消除高相关，fit_diagnostics.background_note 记录说明，相关矩阵和协方差仍为原坐标。

### v5.0 第八批 · 晶胞视角、投影与示例工程

POST /api/desktop/crystallography/view 对 project、asset 指向的 CIF 做只读预览。options 省略 items 时查看单晶胞。提供 items 时需 2–6 项，每项含 project 和 id，首项必须对应当前原件。返回 params 和 data，不生成结果记录。正式保存仍用 POST /api/desktop/project/analyze，operation 为 crystal_view（单份）或 contrast（结构对照）。再次保存可传 parent 保留旧版。

- direction 接受 001 等三位数字字符串、空格分隔的三个带符号整数或三元素整数数组。各项绝对值 ≤999，不得全为零。观察者在直接晶格方向 +[uvw]，向上为 c 轴在视平面的投影，平行时取 b 轴。palette 为 accessible、element 或 mono。
- camera 的 yaw、pitch、roll 分别绕视图固定轴 Y、X、Z 按序旋转，范围 −180° 至 180°，默认零。zoom 在 0.1–4 之间，默认 1。仅接受有限数值。多图共享倍率。切换起始晶向会重建各晶胞的直接晶格参考系。
- data.projection.panels 中的 corners 和 atoms 始终基于起始晶向，以晶胞中心为原点。camera 记录后续转角。显示和出版时只应用一次旋转，按深度从远至近绘制。span 为已经计入缩放的正方形视野边长（Å）。旧记录缺省 camera 时使用原有投影。
- 出版包增加 projected-sites.csv，列出图号、原投影序号、元素、视图 X、Y、深度和中心是否在视野内。序号从各图 atoms[0] 对应的 1 开始，含视野外的点。正深度指向观察者，屏幕 X 向右、Y 向上。校验值见 manifest.json。
- 首次设置组件键 example。仅在用户选中并确认后离线生成，使用新的独立教学库，项目包恢复自检通过后才放入“学习资料”。项目保护 catalog 发现当前版本本地合成工程时返回 example 路径。客户端以 import 操作将它导入独立副本，不切换或改写现有库。

### v5.0 第九批 · 主图文字与峰号

`POST /api/desktop/tables` 的 X 列 `marks` 支持下列对象，与旧标注合计不超过 12 个。写入草稿和保存派生表时检查字段，执行 `sheet_plot` 时按数据检查范围。

```json
{"kind":"text","x":532.0,"y":71.5,"label":"T = 71.5%","side":"right","anchor":"right","size":9,"color":0}
```

- 必填 x、y 为绝对值不超过 1e300 的有限数，使用原始单位。label 为 1–40 个可打印 Unicode 字符，不能全为空白。文字按字面绘制。
- side 取 left（默认）或 right，后者须有右轴曲线。y 限于对应侧所有可见数据点的最小与最大读数之间，不把误差棒计入范围。x 在整图范围内且不得落入断轴开区间。对数轴值必须为正。
- anchor 取 left、center（默认）或 right。size 为 6–18 的整数字号，默认 9 pt。color 为 0–5 的整数，默认 0，沿用曲线色板。黑白出版时统一用深灰。靠边时只移动文字绘制位置，存档坐标不变。
- 出版的寻峰与拟合曲线图保留原 peak_id，按最终图框宽高和字形分行避让。过密时图面省略部分编号，结果行及表格顺序不变。

### v5.0 第九批 · 离线算法说明

`POST /api/desktop/setup` 的 catalog 增加 `methods`，network 为 false。确认安装可传 `{"action":"install","keys":["methods"],"confirm":true}`，通过 status 查看任务。按当前版本生成 `学习资料/科研算法说明-v50-9.html`。文件仅含内置说明和合成示例，不读取样品或发送网络请求。已有目标文件时拒绝覆盖。原 guide、samples、example 和参考库组件独立选择。

### v5.0 第十批 · 大谱图同步对照、实测定位和文档恢复

`POST /api/desktop/spectroscopy/window` 继续兼容单通道。范围及通道均针对同一已归档大谱原件。支持单个 X 和最多 7 个强度通道。通道顺序沿用导入映射。

- `preview`、`probe`、`export`、`derive` 可加 `compare`，为从 0 开始的对照通道编号列表。主通道 `channel` 始终排首位，所选编号不能重复。省略或空数组沿用单通道。
- `preview` 保留原顶层字段。选对照后增加 comparisons，按 compare 顺序逐项返回 channel、label、x、y、step、stats。budget 为每条曲线的显示点数上限。各曲线保留自己的分段极值，不能按预览数组下标配对读数。统计和 CSV 使用同一区间的全部实测点。
- `probe` 只读。须提供 sha256、channel、lo、hi、target。可选 shift 为 −1、0 或 1，默认 0。在闭区间内找最近的实测点，等距时取较小 X，再按横轴升序偏移一个点。定位或步进越界会拒绝。返回 sha256、x、sample、hasLower、hasHigher、values。sample 从 1 开始，按原采集顺序编号，不含表头和空行。values 的每项含 channel、label、column（原始列，从 1 开始）和 y。
- 多通道保存的 spectrum_window 结果每通道一行，含通道序号和原始列号，两者从 1 开始。params.compare 及派生 metadata.derivation.compare 从 0 开始。CSV 按原映射通道号写固定表头 Intensity_CHn，先主通道再对照，避免将仪器文本当作电子表格公式。单通道继续写 Intensity。派生分析曲线仍限区间内 3–150,000 个实测点。
- `POST /api/desktop/documents` 的 tabs 和 closed 项新增可选 spectrum，含 sha256、channel、lo、hi，可加 compare 和 target。保存时校验原件、范围及通道，拒绝附带采样数组。读取时忽略过期谱图视图，保留其他布局和文档。恢复后再请求原件读数。缩放历史仅保存在当前图窗。

示例为已预览主通道 2 和对照通道 1 后定位某个 X，需要替换实际标识和摘要。

```json
{"action":"probe","project":"project-id","asset":"asset-id","sha256":"original-sha256","channel":1,"compare":[0],"lo":400,"hi":600,"target":464.2,"shift":0}
```

### v5.0 第十一批 · 表格编辑位置与跨文件谱图参考

`POST /api/desktop/documents` 的 state 可选 sheetViews。以同一项目的 table 资产 ID 为键，最多 256 项。仅保存位置和显示选项。省略该字段的历史布局仍可打开。

```json
{
  "sheetViews": {
    "table-asset-id": {
      "sha256": "replace-with-source-sha256",
      "revision": "",
      "rows": 100001,
      "cols": 2,
      "r": 100000,
      "c": 1,
      "endR": 99999,
      "endC": 1,
      "firstRow": 99985,
      "firstCol": 0,
      "chart": false
    }
  }
}
```

- sha256 与资产摘要一致。revision 取 `POST /api/desktop/tables` 的分块 open 或 draft 响应，空字符串表示无草稿。草稿版本为 64 位小写十六进制。rows、cols 含表头在内，仍受 150001 行、128 列和 300 万格限制。
- r、c 是固定端，endR、endC 是活动端。均为从 0 开始的整数，可反向选择。firstRow、firstCol 为恢复目标首行、首列，chart 为布尔值。用户在定位框输入的行列号从 1 开始。仅滚动或移动选区不写入草稿，也不改变草稿 revision。
- 保存时校验资产归属、哈希、字段和边界。恢复时若版本或表格尺寸变化，编辑器忽略旧位置。布局与草稿分别存储，项目包和增量恢复点可带回二者。撤销栈仅在当前编辑会话中有效。
- 分屏参考谱复用 `POST /api/desktop/spectroscopy/window` 的 preview 和 probe，仅查询当前项目内固定原件。仅同技术、同横轴的大谱原件页支持跟随。主窗横轴与参考谱实测范围求交后请求，未测部分留白。ΔX 为参考最近实测点 X 减主图定位 X，不用于推断谱峰漂移。关闭跟随可恢复参考文档自己的范围。

### v5.0 第十二批 · 数据表不确定度与派生版本重算

- `POST /api/desktop/tables` 的 columns 项可带 `"uncertainty":{"mode":"bracket","digits":2}`，省略表示关闭。mode 也可为 plusminus，digits 仅限整数 1、2。该列须为 Y、右Y 或 Z，右邻为误差列且误差单位留空或与该列相同。此规则优先于显示用 digits，不替换原始单元格。draft 可以暂存待修正的数值。save 先重算公式，再检查成对列的非空值是否为有效十进制数，误差不得为负。支持科学计数输入，去首尾空白后至多 128 字符，指数至多 4 位，须可转换为有限浮点且非零不能下溢为零。
- sheet_table、sheet_plot 和 sheet_grid 结果按需附 data.sheet_uncertainty，按估计值字段名记录规则，参与输出摘要。三线表预览 `POST /api/desktop/tables/paper` 和归档 paper_table 的 mode 新增 sheet。fields[].uncertainty 表示该列可沿用。只合并明确设置的列，至少选择一个估计值，跨样品要求所用列规则一致。舍入取已校验派生 CSV 的十进制原文，误差缺失显示原读数并警告，误差为零保留原文并标 ± 0。paper_table.raw_rows 在该模式保存所选原文字段，XLSX 原始数值页按文本保留精度。旧模式保持兼容。
- `GET /api/desktop/project?id=…` 新增 sheetRecalculations 数组。target 为待算派生表 ID，asset、result、version 为来源资产、结果和版本，operation 为 sheet_plot、sheet_table 或 sheet_grid，mode 为网格类型或 null。values 表示 CSV 摘要变化，columns 表示表头开关或列定义变化。按祖先链最近同类已存结果生成，网格图按整组显示参数独立匹配。仅归档的表进入判断，不改变历史结果。
- 在 `POST /api/desktop/project/analyze` 使用 target 作 asset、原 operation 和 `"options":{"sheet_reference":"来源结果 ID"}`，不传 parent 或其他选项。服务重查当前项目、分支、来源结果摘要和逐代资产哈希。新版本按新表列设置和完整数据重算，网格图沿用原配置。params.provenance.sheet_reference 包含任务、来源 output_sha256 和从直接父表到来源表的 ancestors。跨资产引用独立于同资产 parent。已有结果、论文表和出版包不自动改写。

### v5.0 第十三批 · 固定出图范围及工作流节点

- `POST /api/desktop/tables` 的 X 列可指定 limits，例如 `{"x":[400,800],"y":[0,1],"y2":[1,100]}`。各轴可独立省略，值为原始单位的递增上下限，最大绝对值 1e300，对数轴须为正。表格编辑器的「固定当前视野」读取主图并反变换至原始单位。仅保存到新派生版本，未固定的临时视野不影响输出。
- 新建 sheet_plot 时生成 data.plot_limits，记录实际主图范围。自动 X 取有效横坐标两端，Y 按左右轴分别计入有效误差端点并在轴坐标上向两端各扩展 5%，常数列单独扩展。断轴内点不参与自动范围。每条曲线范围内至少有一个采样点，断轴两侧都须有点。自定义刻度至少一项可见，标注不得被固定范围隐藏。旧结果没有 plot_limits 时沿用原有自动范围。单图 manifest.json 和 caption.txt 记录范围，拼版共享轴采用最终联动范围。完整结果和表格行不裁剪。
- 工作流 preprocess 节点补充 sigma、compare、degree、step 和 derivative，导数支路禁止作为寻峰或拟合输入。fit 支持 voigt、split_gaussian、background、share_width、share_eta 和 initial_peaks。每个初始峰沿用 center、height、fwhm、fixed、shape、bounds、area_ratio 规则，最多 8 个且受 max_peaks 限制。批量复用前先核对各样品的区间和单位。
- 模板 kind 为 table 时，只接受已存派生表，channel 为 0。quality 可连接 sheet_plot、sheet_table、sheet_grid，sheet_table 可连接 paper_table。网格参数沿用 grid_plots.options，论文表只接受 mode 和 digits，来源 ID 由工作流运行时注入。运行记录 state.sheet_sha256 另存列定义和派生来源摘要。跨项目多样品核对表头预览、单位、列角色、公式和不确定度规则。报告列示读数，不自动计算跨表统计量。工作流图件按派生表实际 X 方向输出，分项清单附 plot_limits 和 xReverse。

### v5.0 第十四批 · 报告拼版、会话恢复、色度与下载

- `POST /api/desktop/documents` 的 state.closed 条目可保存 closedAt，取值为原标签零基序号 0–255，历史条目缺省时恢复到末尾。仅在读取旧布局时逐条跳过失效、跨样品和重复引用。保存仍严格验证，过期的 pinned 不转指其他文档。
- `POST /api/desktop/workflows/groups` 可使用 schema 2 中 layout.options.plate，无固定输出的任务可传 style.plate。沿用多子图毫米版式，panels 含 2–8 个对象。每个对象只含 item、op、x、y、w、h。item 为任务中从 1 开始的原件序号，op 必须为已声明的分析节点，不能是 quality。序号和操作组合不可重复，不接受路径或结果 ID。每个来源必须已完成并可复核。summary 增加 plate 来源数组和 plate_image（Base64 PNG）。导出须使用本次预览 token。四格式报告以图 1 嵌入组合图，0000.zip 保存出版图、坐标及各子图数据，常规编号子包继续保留。
- `POST /api/desktop/updates` 仍沿用原操作。检查失败、系统时钟回拨到 last 之前或距成功检查已满 24 小时时，release 为 null，available 为 false。cancel 可能先返回 task.cancelling，清理后以 task.state 为准。自动模式只对传输异常尝试换源，校验失败不会换源。恢复查询仅重复 status，不会重复提交下载。
- 透射色度保留显式光程、标准光源、观察者和透过率单位。明确的横纵轴单位冲突、原始测量点覆盖不全或间隔超过 5 nm 时拒绝积分。按通道排除导入时补点，原始大谱图走完整分辨率通道。
- 单相衍射、多相叠加及差值图统一按源位点展开后验证占位率，超出同一位置允许的 1 + 10⁻⁶ 或遇到未知占位时停止模拟。单相和差值图也在枚举前检查倒易格及求和规模。原始位点表仍可查阅。

## 2026-12-17 · 第十五批兼容增量

- 宝石联合对照沿用 `POST /api/desktop/gemology/report` 及 `project/analyze` 的 `operation=gem_report`。在原有 options 内可增加 `"windows":[{"kind":"raman","name":"R1","lo":458,"hi":470,"polarity":"positive"}],"bands_confirmed":false`。最多 9 窗，raman、ir 用 cm⁻¹，uvvis 用 nm。positive 表示正峰，negative 表示负谷。缺省不生成新表。bands_confirmed 只允许在已设窗口的分组模式勾选，确认前请人工核对通道、峰归属与实验条件。确认不替代程序检查。
- data.bands 给出每条谱的实测点数、最大采样间距、采样极值、半高宽、峰高、全窗面积、单位与复核说明。data.band_shifts 限同技术、各组单谱的 B − A 位置和宽度差。仪器和纵轴单位须齐全一致，拉曼还要求激光波长，其他技术要求光程。已记录的温度、偏振、积分时间和拉曼功率须一致。缺失条件、未确认、平顶、缺测等风险时保留复核原因，差值为 null。出版包按内容增加 gem-bands.csv、gem-band_shifts.csv。未选窗口的历史报告沿用原结构。
- fit 与工作流 fit 节点的 background 可为 exponential。data.background 返回 origin、amplitude、decay，data.fit_diagnostics.background_note 给出诊断。背景命中边界时 boundary 对应的 seed 为 null。自动补入候选峰时 residual_seed 记录 center、initial_count、bic_gain。联合拟合逐段估计背景。详见[光谱核对](光谱独立验证.md)。
- 仪器展宽表格入口返回 params.column_labels。2θ 峰位列固定为度，峰宽按声明同为度或弧度。表头与含义、单位冲突将被拒绝。复用已经保存的标准样时也检查原表。新增最大相对峰宽偏差指标，详见[展宽核对](XRD展宽验证.md)。
- 智能助手仅从允许字段组装模型请求。发送前重新核对联合拟合等关联结果摘要，失败或无效的发送也消耗本次确认。重试需重新预览。离线学习资料的手册与算法 HTML 使用 v50-15 后缀。

## 2026-12-17 · 第十六批 · 光谱工作流、信噪与恢复

### 吸收分析工作流

`POST /api/desktop/workflows` 继续支持 schema 1 和 2。仅 ir 与 uvvis 类型可从 quality 连接 absorption，再从 absorption 连接 absorption_bands。示例模板可传给 action=validate 或 save 的 spec。

```json
{"schema":1,"kind":"uvvis","channel":0,"nodes":[
  {"op":"quality","from":"source","options":{}},
  {"op":"absorption","from":"quality","options":{"unit":"percent"}},
  {"op":"absorption_bands","from":"absorption","options":{"auto":false,"windows":[{"label":"P1","lo":500,"hi":508}],"baseline":"linear"}}
]}
```

- unit 必填，absorbance 为已换算的 A，fraction 为透过率比例，percent 为百分数。吸光度只取质检后的原通道，禁止连接平滑或导数结果。执行前核对显式表头、记录单位及补值和掩蔽状态。大谱须先派生完整实测区间。批次还检查指定窗口在所有原谱覆盖范围内。
- auto 默认 true，threshold 默认 5%，distance 默认 0，baseline 为 linear 或 none。windows 至多 24 个，不得重复。auto=false 时至少提供一窗。窗口使用 UV 波长 nm 或 IR 波数 cm⁻¹。来源结果编号和摘要由服务填充，不能作为模板输入。重新设窗只重算吸收带，更改输入单位使换算及下游均需重算。
- schema 2 的排版可接上述任一节点。选吸收带输出时，工作流汇总列出吸收窗数及待复核窗口数，报告逐谱列实际参数、来源版本和窗口明细，跨窗不求均值。

### 光谱统计与项目保护

- `/api/desktop/project/analyze` 的 spectral_stats 在 bands、polar 模式可传 `"noise_window":{"lo":20,"hi":27,"minimum":5}`。无峰区须与主窗、对照窗完全分离，至少 8 个实测点，minimum 须为正数。未选此项沿用原筛查流程。data.spectral_stats.noise_rejected 为原始序号，出版附 spectral-noise.csv。已记录测量条件冲突时暂停跨谱强度汇总并拒绝偏振强度图。
- `POST /api/desktop/project/protection` 新增 `{"action":"verify","id":"恢复点编号"}`，按真实恢复流程在本机临时目录验证，成功返回 id、verified、counts 和 unavailable。不会切换库。catalog 中单条摘要不可读时该项含 summary_unreadable=true。增量库不可访问时返回 vault_unreadable=true、live_unreadable、unreadable=true、automatic=false，仍可导入独立项目包。

## 2026-12-17 · 第十七批 · 交换与出版

- `POST /api/desktop/crystallography/gsas` 的 preview 在原 options 内可加 reflections，值为同样品反射表普通 CSV 的归档 ID。与整谱的 Histogram 需一致。回读时使用预览返回参数，含 source_sha256、table_sha256 及可选 reflections_sha256。返回结果 data.gsas_reflections 保存所有反射，data.rows 按外部相号分组，data.metrics 保留正权重点 RMSE 与反射统计。最多 12 相、50000 条常规三指数反射，d 与校正角度使用 0.02° 一致性界限并计入导出舍入。未指定反射表仍可读单谱。参见[交换限制与操作](GSAS交换验证.md)。
- `POST /api/desktop/updates` 新增 `{"action":"verify"}`。只重读本次会话下载的文件，不接收用户路径或摘要，无网络请求。下载写完进入 task.verifying=true 后可取消。verify 和 folder 均先核对大小与 SHA-256。Windows 还会只读检查 Zone.Identifier 中唯一的 ZoneId=3。缺失、无法读取、重复或异常均返回错误，原文件保留，不重写标记，不尝试换源。成功的 task.rechecked 为 Unix 秒。失配会撤销成功状态，保留原有文件，不打开目录。参考[更新验证](更新验证.md)。
- 出版 ZIP 在原 table.tex 和可选 statistics.tex 之外，新增自包含的 tables.tex。与同次结果、有效位数和统计一致，文件摘要纳入 manifest.json。带外部反射表的结果还含 gsas-reflections.csv。工作流 report.tex 继续使用 figures 目录，多页表头重复，长标识符可折行。参见[编译方法](LaTeX导出验证.md)。
- 跨表对照复用 `/api/desktop/tables` 的 open、page 和原件校验。只读会话不写库，不换算单位，不在当前表与参考表之间传播 Y 轴范围。

## 第十八批　兼容扩展

- POST /api/theme 继续接受 theme 或 name。保存失败会返回错误。表格类型转换在 Flutter 中预览并写入草稿，沿用派生 CSV 接口，未更改列角色、单位或原件。
- POST /api/desktop/project/analyze 的预处理 options 在 spikes=repair 时可传 `spike_review={sha256,channel,sigma,repair:[{x,before}]}`。仅允许当前前 100 个候选中的原始点，空列表保留所有点，null 清空人工选择。更改阈值或通道需重新预览，禁止跨样品套用人工位置。
- 同一分析入口的 spectral_stats 支持 `{mode:"methods",channel:0,display:"native",versions:[{id,version,output_sha256},…]}`。同原件同通道 2–4 份预处理结果。归档补 settings_sha256，复算检查。导数阶次需一致，归一化不同仅可用 shape。出版包保留 spectrum-original.csv、各自网格的 preprocess-vN.csv 和 preprocess-methods.json。差值为归一化和求导前同网格原谱减扣底谱。
- POST /api/desktop/workflows 的 cancel 和 resume 传 project、run、revision。组路径 /api/desktop/workflows/groups 传 project、group、members，members 须按原序完整传入每个 {run,revision}。同一事务核验并更新，取消保留已归档结果，恢复后手动继续。
- GET /api/desktop/project/result?id=项目&result=当前&compare=基线 返回 baseline、current、rows。对照同原件版本，校验原件及输出摘要。存档条件和参数没有独立签名。峰表按行号比较，不配准峰位。省略 compare 沿用旧格式。

## 第十九批　峰表复核与经典衍射

工作流允许 peaks → fit。连接后不接受独立的 initial_peaks、threshold 和 distance。POST /api/desktop/workflows 执行 step 到此处返回 state.peak_review，含原件、通道、来源峰表、版本、行、排除原因、选择上限和 token。复核后向同一任务的 step 传当前修订号及 `peak_selection={token,ids:[峰号]}`。空选不运行，无可用候选时明确失败。已保存的 params.reviewed_peaks 记录原峰号、来源与摘要。上游变动后重新复核。

多样品入口 POST /api/desktop/workflows/groups 中 status=review 且 needs_peaks=true 的成员，按当前组、成员及修订号调用 action=peak_candidates 读取复核内容，随后通过 step 提交同样的 peak_selection。每份原件单独确认，不能复用其他成员的选择。

旧 GET /api/xrd 和 /api/xrd/compare 保持响应结构。未编辑的 CIF 按载入时的独立物种位置计算，已编辑的混占视图需先复核或重置。超占位、展开规模超限均拒绝模拟。对照使用所有实测点，缓存键纳入实测和模拟曲线内容。标注拖动、导入原件入口沿用现有接口。

## 第二十批　布局、课程与独立统计

- POST /api/desktop/documents 增加可选布尔字段 state.treeRight，默认 false。true 在宽屏把树放右侧，left 和 right 继续记录树和属性的宽度。晶胞独立窗口走本机父子进程管道，无 HTTP 端点。
- POST /api/desktop/learning 保留已有课程键。新增 identifier、methods 与 review_fit。start 返回的 original 在 methods 指向第一份预处理结果，review_fit 另返回供编辑的 spec。verify 仅对指定教学工程中的已存结果判定，answer 在实操通过后登记进度。
- 工作流 schema 2 允许 output 以 `{"op":"statistics","from":"peaks","options":{"group_by":"temperature_c","window":[8,12]}}` 开头，其后 layout.from=statistics，report.options 保存 kind，末项 export。上游可为 peaks、fit、cell、gem。group_by 支持 project 或 all，光谱与宝石还支持 point、direction、treatment，光谱可选 temperature_c。光谱须给闭窗，宝石须给 field。
- POST /api/desktop/workflows/groups 的 statistics 操作返回 rows、groups、statistics_token。带统计节点的 summary 与 export_start 须传入一致的 confirmed 和 statistics_token。导出另需预览 token。统计确认不能固化到模板中。未接独立统计节点的旧模板沿用原行为。

## 第二十一批　2026-12-17　首页、兼容与更新

- 工作台沿用 GET /api/desktop/projects、GET /api/desktop/project、POST /api/desktop/documents 等接口。直接打开原件后，前端在同一窗口切换工具区。数据目录改变时重建样品页，禁止复用上一目录的项目选择。
- POST /api/desktop/legacy 只返回停用错误，不再创建进程。桌面服务命令行拒绝 --legacy。批转换及旧项目数据格式继续兼容。此变更取代历史文档中的旧窗口入口。
- 更新校验允许同一版本的 v5.0 与 v5.0.0 附件名，同一类型有歧义则拒绝。保留 URL、长度和摘要检查，未开放任意下载地址。

## 第二十二批　2026-12-17　表格纵向偏移

POST /api/desktop/tables 的 columns 可在 Y、右Y 列提供数值 yOffset。省略或零表示无偏移。布尔值、非有限值及其他角色的非零偏移被拒绝。编辑器按列单位输入，在对数转换前平移。对数下界包含误差，偏移后的中心和误差范围必须有效。

sheet_plot 中 data.rows 保留测量数值。非零偏移曲线的 series[].y 已包含一次偏移，series[].yOffset 仅供说明，切勿再次相加。data.display_offsets 依列记录 column（一基）、offset、unit 和 side（left/right）。出图范围和标注都是显示坐标。偏移本身不触发质量告警。出版包的 manifest.json 和多图各 panel 保留同一偏移信息。CSV、论文表和工作流明细使用原始读数。

## 第二十三批 · 更新提示与设置切换

- `POST /api/desktop/updates` 的 startup 会在尝试联网之前持久化检查时间。自动检查写入失败则跳过联网，手动 check 可随时重试。last 保留上次成功时间。重启时若仍在 24 小时窗口且已发现新版，startup 可返回 cached=true、available=true 和仅含 tag 与空 packages 的 release。该提示不可用于下载。status 不返回缓存提示，用户打开下载面板后重新从正式源查询。Windows 无法写入或复核下载来源标记时终止保存。
- `POST /api/desktop/data` 在同目录临时写入、刷新并替换设置文件之后才切换数据根缓存。读取、写入或替换失败时旧缓存与设置文件不变。`POST /api/theme` 接受 theme 和旧键 name，与切换数据目录在同一服务进程中串行读改写，不会使用读取失败后的空设置覆盖原文件。

## 第二十四批 · 列物理量与出版共享轴

表列定义增加可选字符串 `quantity`，去首尾空白后最多 48 个 Unicode 码点，不接受控制、格式、代理与行段分隔字符。缺省或空字符串沿用表头。普通表归档、草稿、恢复和派生结果保留列设置，非轴列上的定义不参与共享轴计算。sheet_plot 的 data.axis_columns 按 x、y、y2 分组，每个元素含 column（从 1 开始）、title、quantity、unit。旧结果可通过行标签和归档参数还原判断，不改写归档。

POST /api/desktop/figures 仍接受 linked.x 和 linked.y，null 表示总范围，数组表示按原单位递增填写的上下限。普通表的 ranges 在 full、view、log 之外增加 quantity、unit、basis，basis 可为 explicit、header、mixed、same_columns。只有同项目、同源表、同派生内容摘要且同列号时，才允许未注明物理量的普通表重复出图并明确标注。未知量保留大小写，不进行隐式单位换算。原始强度的 peaks 和 fit 比较强度单位及处理方式，峰表归一化除数不改变原谱单位。不同输入缺少强度单位时禁止据此共享 Y。

工作流 summary 在有拼版时增加 plate_ranges 和 plate_caption。workflow.json 的 plate.ranges 和 plate.caption、预览以及报告图注使用同一个范围。单张结果图保留归档时的原出图范围。

## 第二十五批 · 工作流画布

`/api/desktop/workflows` 的 validate、save、list 和 status 沿用原操作。schema 1 和 2 均接受可选的 spec.positions。示例为 `{"quality":[184,90],"peaks":[524,170]}`。键为 source、quality 或当前原件类型可用的分析卡片名。包括暂未接入的卡片，其位置不增加可执行节点。每个值为两个整数的列表，分别是画布中卡片左上角的横、纵逻辑像素，闭区间为 0–1200 和 0–800。空对象在响应中省略。缩放比例和平移量不写入模板。

改变坐标后保存会产生模板版本。revise 仅改位置或输出设置时保留已有计算、失败原因、待选峰表、暂停和复核状态。重新连接分析节点仍按依赖判断失效。layout 除主来源外也依赖 plate.panels 中的各 op。单项目包额外收录项目内结果所依赖的历史工作流模板。旧读取器遇到 positions 可能拒绝模板，交换前在自由画布点击「自动排列」可清除此字段。

## 科研工作流与恢复 · 透射色度和批量导出

- `POST /api/desktop/workflows` 支持 uvvis 的 colorimetry 节点，仅接 quality。模板 options 严格包含四个字符串。illuminant 取 A、D50、D65，observer 取 2 或 10，unit 取 fraction 或 percent，range 取 full 或 visible。若同时接吸光度换算，两个节点的透过率单位必须一致。模板不能携带光程、确认状态或参考表替换项。
- 第一次运行该节点的 step 产生 state.color_review，返回原件 SHA-256、通道、四个条件、光程记录、修订号及复核 token。下一次 step 随本次 run 与当前 revision 另传 `color_confirmation={"token":"本项复核标识","confirmed":true,"path_mm":1.2}`。必须先复核波长单位、透过率、参比和发光贡献。光程范围 0.000001–100000 mm，两端可取，已记录时相对容差 0.000001。不同任务不能互用确认，修改色度参数后重新复核。未确认不产生结果。
- `POST /api/desktop/workflows/groups` 各待复核项返回 status=review 和 color_review，逐项调用 step，不能用一般质检 review 替代。报告单列 XYZ、xy、Lab、参比白、光源、观察者、积分范围和光程。380–780 nm 为截断估算。不汇总为均值或自动作宝石鉴定。含色度的拼版不能共享坐标与图例。
- 多样品任务在进程退出后仍可对相同 group 重新预览并 export_start。summary 可选返回 resume_candidates，表示可能复用的编号子包数。导出仍需当前 token 和原有可比条件确认。服务端核对结果归属、参数、版式、子包 SHA-256 与内嵌 record.json，已损坏或不匹配时重新生成。export_status 完成时 result.reused 是实际复用数。旧 job ID 不跨进程恢复。重新制作拼版、汇总及各报告格式，完成或取消后清理本组临时文件。

## 集中验证 · 单相 XRD 对齐

原 `/api/desktop/project/analyze` 的 compare 结果参数新增 simulated_points 与 alignment_points，分别是完整模拟谱点数和最佳对齐时落在实测范围内的模拟点数。原 alignment_shift、alignment_scale 和逐条反射字段保留。旧结果可能没有新增字段，按历史记录读取。重算时使用完整模拟网格，显示曲线的点数不代表计算分辨率。

## 透射光谱输入检查与历史兼容

- 原件导入的 conditions.intensity_unit 为整件原件的可选声明。%T 代表百分透过率，fraction 代表比例，A 代表已测吸光度，%R 代表百分反射率。仅知道镜面反射时可填 specular reflectance。混合通道应保留分列表头，不声明不适用于全部通道的单位。
- absorption 的 options.unit 保持 percent、fraction 或 absorbance，colorimetry 仅接受前两者。直接分析、预览、历史重算、吸收带上游结果、新工作流与批处理在计算前核对通道和原件，旧模板在能取得原始标签时可提前提示。相互矛盾的单位或明确的反射、计数等信号抛出 ValueError。原始文件缺少声明时仍需人工选择，绝不按数值分布推断信号。
- 对可识别的仪器文件复查 JCAMP-DX 轴与信号单位、SPC 类型或标签、JWS 通道类型。对于 spectrum_window 的安全 CSV 表头，按通道顺序回查原谱，复核区间、版本、校验值及 CSV 字节。插件派生信号无可验证实测来源时拒绝转换。保留旧备份与待复核令牌读取，旧记录不自动覆盖，需要重新计算时重新校验。

## 图上选峰与导出失败处理

- POST /api/desktop/project/fit-source 的原调用继续返回 samples 与全谱概览。可选 peakWindow 为两个有限数构成的闭区间 [lo, hi]，要求在当前通道横轴内，包含 10–5,000 点。按与拟合器相同的边界规则定位，返回 axis、channel、peakWindow 与单个 series 元素，其中 label、x 和 y 为未抽稀的所选区间。处理谱沿用实际处理网格，processedResult 复查原始来源和结果摘要。仅预览，不产生计算版本。
- 图中所选初值回到原来的 options.initial_peaks。「分析并保存」或「重算并保存新版本」才调用 project/analyze。固定峰位、分量约束、面积比和共享参数按已有拟合规则执行。
- 现有导出接口的成功应答不变。独占写入或登记失败时按创建文件身份尝试撤回本轮新文件，不删除已被替换的文件。写出失败不回退此前已保存的科研计算。Windows 若目标正在使用或无权删除，清理可能跳过，仍报告原始错误。

## GSAS-II 排除区与逐点数据来源

`gsas_profile` 的预览、归档和重算均接受 `options.excluded_ranges`，例如 `[[30,32],[46,46.5]]`。省略或传空数组表示无排除区。最多 100 个升序不相交的 2θ 闭区间，单位度。端点须为数值，0 < 起点 ≤ 终点 < 180，每段至少命中一个原件点。传 null、部分遮蔽、范围与遮蔽不匹配或排除后没有正权重有效计算谱均拒绝。

- 排除行要求 x、y_calc、y_bkg、Q 同时为 nan。保留原件行号对应的角度、已校验的外部观测和非负权重，`data.gsas_profile` 后四项为 null。预览和归档均保留非空区间参数。
- `metrics.排除点数` 仅在声明排除区时提供。正权重点数与未加权 RMSE 排除上述行及零权重点。
- 有排除区时 `gsas-profile.csv` 追加 `excluded`、`x_source` 和 `included_in_rmse`。标记用 0 或 1，角度来源为 original 或 gsas。空值不补零。无排除区时保持原表头。见[交换验证](GSAS交换验证.md)。

## GSAS 单 BANK 定宽计数

- `GET /api/pick?kind=xrd` 可选普通曲线和 .raw、.gsa、.gsas。原有 `POST /api/desktop/project/import` 用 kind=xrd。仅分隔文本使用列映射。gsas_std 内置解析器限 ASCII 标题、单 BANK、CONST 和可省略的 STD，3–150000 点。起点和步长单位 0.01°，范围限定在 (0,180)°，每点两列贡献数、六列整数计数。末记录可省略空位或填空白、零对。拒绝二进制 RAW。原件按原字节归档。
- `POST /api/desktop/crystallography/gsas` 用 action=export，STD 原件指定 `options.weights="gsas_std"`，channel=0，confirmed=true，wavelength 单位 Å。导出 X、I、√(I/n)。其他原件继续使用 counts 或 sigma。
- 回读按原件 n/I 校验外部权重，零计数权重为零。预览提供 params.instrument.Type 和 Lam。params.weights 为 gsas_std 时，params.contribution_range 给出 n 的范围。归档的 data.gsas_contributions 与 gsas_profile 等长，指标增加 STD 逐点 Rwp (%)。独立 CSV 和出版包均在已有列后追加 std_contributions 和 std_sigma。非 STD 结果不变。见[实测复核](GSAS交换验证.md)。

## Bruker OPUS 光谱选块

`GET /api/pick?kind=spectroscopy` 在样品光谱入口提供通用文件和 OPUS 筛选。数字后缀不会进入 XRD 解析器。

`POST /api/desktop/project/opus` 传 path 和 kind（ir、raman、uvvis）。返回 name、sha256、blocks、warnings，不存档。每块提供 id、label、unit（仪器信号类型）、axis、start、end、points、available、reason，无法给出区间时端点为 null。可用块另含 parameters 和 settings，样品、参考条件分开。一维谱预览检查目录与参数，导入再读取所选强度。序列预览另检查帧边界、时间、坐标与信号。

`POST /api/desktop/project/import` 为每个 OPUS 路径传入对应选择。例如下列 sha256 用预览结果替换。缺少选择、摘要变化、禁用块和非有限值进入逐文件 errors。原件存入 SQLite，metadata.mapping.opus_block 标识目录位置，metadata.opus 保留原名、标签、偏移、原始坐标和参数，结果 params.provenance.inputs 继承 opus。禁止在不同文件间照搬块号。

```json
{"project":"sample-id","kind":"ir","paths":["D:/demo/test.0000"],"opus_selections":{"D:/demo/test.0000":{"sha256":"<preview.sha256>","block":"b9"}}}
```

## JASCO JWS 通道来源

project/import 新存档样品的 metadata.jws 和结果来源 inputs[].jws 包含 points、start、end、step、derived_step、axis_code、axis、signals。每个信号保存零基 channel、原始 code 和可解释时的 signal，未知标签为空串。当前布局只解释前三个通道的类型码，其后 code 为 null。有效步长缺失时按端点和点数计算并标记。原 channels 名称及旧记录保持不变。方法模板和工作流按横轴及按序信号代码核对兼容性。

## 光谱定量与质控（实验性）

`POST /api/desktop/spectroscopy/quantitation` 传 project、asset、options，返回预览数据，不创建结果。asset 须属于 samples。样品必须在同一项目中且属于同一种光谱技术，支持普通谱和大谱。使用项目内原件 ID，不能在请求中传入响应值或模型系数。

```json
{
  "project":"sample-set","asset":"u",
  "options":{
    "analyte":"X","unit":"mg/L","signal":"counts","channel":0,
    "lo":460,"hi":468,"feature":"height","baseline":"linear",
    "tolerance_pct":10,"confirmed":true,
    "samples":[
      {"asset":"b","role":"blank"},
      {"asset":"s1","role":"standard","concentration":1},
      {"asset":"s3","role":"standard","concentration":3},
      {"asset":"s6","role":"standard","concentration":6},
      {"asset":"q","role":"qc","concentration":4},
      {"asset":"u","role":"unknown"}
    ]
  }
}
```

- 选取 3–100 份原件，至少三个不同的非负标准浓度。仅 standard 与 qc 填 concentration。qc 参考浓度为正。重复原谱、已知仪器条件冲突、窗口超界、窗口内或端点涉及修补值均拒绝。confirmed 表示已人工核对单位和条件一致。
- signal 可为 absorbance、percent、fraction、counts、intensity。percent 和 fraction 在计算前转换成吸光度。channel 从零计。baseline 为 linear 或 none。feature 为 height 或 area。tolerance_pct 为回收率相对 100% 的允许偏差，取值大于 0 且不超过 100。
- 响应含 rows、metrics、quantitation、summary、warnings。quantitation.readings 按输入顺序记录原始窗口响应，rows.response 已减空白均值。qc_status 取 pass、missing 或 fail。质控缺失或失败时所有未知样 predicted 为空，超范围仅拦截相应未知样。空值不能解释为零。quantitation.model_sha256 为训练配置与训练原件摘要。
- 保存时向 `POST /api/desktop/project/analyze` 发送相同请求并加 `operation="quantitation"`，服务器从归档重新计算。新建或重拟合时可传 parent 引用同一主原件的定量结果。沿用已存模型须按下文提供完整 options 与本次 review_sha256。使用现有 CSV、JSON、项目分析报告与出版包入口。

## PLS1 多变量定量（实验性）

`POST /api/desktop/spectroscopy/pls` 传 project、asset、options，返回预览和 review_sha256。沿用 project/analyze 保存，operation 为 pls，工作台在请求顶层附 review_sha256。保存时按归档谱重新计算核对。按原参数复算沿用 parent 机制。详见[使用步骤](多变量光谱定量.md)。

- options 包含 analyte、unit、channel、signal、lo、hi、confirmed、tolerance_pct，含义同线性外标。还需给出 points（公共点数 5–4096）、transform（none、snv 或 linear）、scale（布尔值）、components（潜变量 1–12）、folds（分组折数 2–10）、max_rmsep（正的独立测试误差上限）和 samples。
- samples 为 4–100 个项目内原件，字段 asset、group、role。role 取 standard、test、qc、unknown，前三者提供数值 concentration。标准样至少 3 个浓度和 4 个实物组。分组、用途及已知浓度不得冲突，当前原件须入选。
- 可传 options.source_result 引用当前项目和主原件下已保存的 pls 结果。仍须携带完整方法和样品分配。复用原系数、权重、载荷与折外记录，锁定原方法、标准和测试集，保留来源摘要。调整建模设置时省略此字段并传完整新参数。
- data.pls 保存模型配置、model_sha256、model、validation、readings、range、qc_status、test_status、gates 及可选 source。metrics 提供分组等权误差和独立测试偏差。rows 按原始请求顺序返回每条谱的预测与状态，标准样附 fold 和 cv_predicted。未报告数值为 null。

`POST /api/desktop/spectroscopy/drift` 传 project、result。按同项目、同方法、同模型摘要查询 quantitation 或 pls 的质控历史，按保存顺序去除重复质控原件。返回 summary、warnings、model_sha256、history_sha256、rows。delta_pct 是相对同一参考浓度首次可计算回收率的变化，单位为百分点。导出另传 export=true 和预览的 history_sha256，历史变化时需重新打开。返回 path 和 output，登记所有来源结果。

## 仪器目录接收与方法记录（开发版）

以下四个本机接口均使用 POST JSON，前缀为 `/api/desktop/instruments/`。沿用桌面会话授权。工作台关闭监看后不创建后台服务。参见[格式、边界和示例](仪器目录与方法记录.md)。

- `inbox` 发送 project、kind（ir、raman、uvvis）、folder 本地绝对路径与 action。scan 返回 items、warnings、templates。每项含 name、path、size、stamp、sha256、status、reason、auto、text、opus。状态为 writing、ready、archived、unsupported 或 error。服务端独立记录文件身份、大小、时间与内容摘要。至少间隔 2 秒重复扫描，连续 120 秒未扫描需重新建立记录。auto 表示候选，最终仍校验原始轴类型。
- `inbox` 的 import 再传 name、sha256，可选 automatic、instrument、conditions 和 template 版本 ID。文本传 mapping，OPUS 传 block，二者均须手动。成功返回 id、name、kind、reused。首次接收才会启动选择的模板，可返回 run、workflow_status、workflow_error。复核或错误后使用已有工作流继续，模板失败不撤销原件。目录不会写入原件的来源元数据。
- `methods` 发送 project、asset，返回同项目同技术的 items，含 id、title、name、vendor、created、version。
- `method` 发送 project、asset、title、vendor（jasco、bruker、other），可选 model、software、firmware、path 和 reference 历史记录 ID。无 path 时从已有原谱提取字段。预览返回 method、rows、summary、warnings、review_sha256。method.mode 为 embedded、exchange 或 opaque。再次提交相同请求并附 save 为 true 和 review_sha256，服务端重新核对后保存为 instrument_method 结果。通用 analyze 不接受客户端构造的方法记录。
- `method/export` 发送 project、result、format（json 或 original），返回 path 和 output。original 限已附加的原件。记录 JSON 和项目结果查询排除原件附件，provenance.output_sha256 针对数据库完整记录。method.sha256 对应原始附件或所选原谱。不要将公开视图的摘要与整条存储记录混用。

## 厂商定量结果对照（开发版）

POST `/api/desktop/instruments/compare`，各请求均传 project、result 和 action。操作说明见[厂商结果对照](厂商结果对照.md)。

- inspect 传本地已存的 quantitation 或 pls 结果 ID 与 path。返回附件 sha256、columns、建议 mapping、preview 前 5 条、count、samples、unit、analyte 和同技术 methods。系统选择器使用 kind=vendor_results。
- preview 再传 sha256、mapping、vendor（jasco、bruker、other）、software、title、absolute、relative_pct，可选 method 为同项目同技术同厂商的仪器方法 ID。mapping 使用 sample、value、analyte、unit 映射不同列名，可选 sha256、status。已识别的状态与原件摘要不可换列。返回 review_sha256、vendor_comparison、summary、rows、metrics、by_role、warnings。rows.delta 非空才计入配对，source_row 是从 1 起的逻辑数据序号，本地缺项补行无序号。
- save 原样重发 preview 参数并带 review_sha256。复核表、原件、模型与结果摘要后保存 vendor_comparison，父结果为所选定量记录。原件附件使用仪器方法相同的本地内嵌机制。普通响应仅返回公开视图。
- original 传已保存的对照结果 ID，校验结果与原附件摘要后另存副本，返回 path、output。项目报告与出版包不携带附件字节。出版包提供 vendor-comparison.json 和 manifest.comparison。

## 本机仪器档案与状态（实验性）

POST `/api/desktop/instruments/profiles`，仅限已授权的桌面会话，必填 kind（ir、raman、uvvis）与 action。详见[操作说明](仪器档案与状态.md)。档案存于当前 Windows 用户的独立 SQLite 文件，不写入项目库。

| action | 附加请求 | 响应 |
|---|---|---|
| list | 无 | items 当前各档案及最新事件、blocked、visa_available（仅检测库文件） |
| save | profile 包含 label、vendor、model、firmware、software、manufacturer、adapter、resource、permissions、evidence、enabled。修改时加 id、revision | 新建或修订后的档案。旧版本引用和待复核档案拒绝修改 |
| history | id、revision | versions 及 events，按新到旧排列 |
| probe | id、revision、confirmed=true、previous 为上一事件 ID，第一次显式传 null。snapshot 另传 path | 更新后的档案。相同请求重复到达时，旧 previous 无效 |
| acknowledge | id、revision、confirmed=true、event 为待核对事件 ID | 解除并记录人工复核，不发送指令 |

vendor 使用 jasco、bruker 或 other。adapter 为 files、snapshot 或 visa。permissions 是 status、acquire、method、quantify、report 的无重复子集。非空时 evidence 只填非敏感的授权依据编号。仅启用且有 status 登记的 snapshot 和 visa 档案支持单次查询。不得传入驱动路径或设备命令。状态文件使用选择器 kind=instrument_status。

事件含 id、revision、checked、observed、status、message、state、byte、firmware、sha256。reported、stale 是快照导入时的记录，mismatch 表示身份不符。responded 只表示读到了状态字节。VISA 先持久化 pending，再启动独立进程，最长等待 12 秒。timeout、error、mismatch 及中断遗留的 pending 均保留阻止，后者 60 秒后才允许确认。acknowledged 是人工复核事件。设备返回的序列号、文件路径和原始响应均不作为事件字段返回。

`/api/desktop/instruments/inbox` 的 import 可附 profile 对象，含 id 和 revision。后端自行读取已启用档案，核对仪器名并将可移植信息固化至 metadata.instrument_source.profile。不附 profile 时沿用既有手填逻辑。档案的资源地址、权限和依据不随项目导出。

## 多通道参考校正（实验性）

POST `/api/desktop/spectroscopy/beam`，必填 project、action。参见[输入、公式和练习](样品与参考校正.md)。

- preview 提交样品 asset、可选 parent 同原谱历史校正结果 ID 及 options。options 中 channel 为样品通道，reference 和可选 dark 分别传含 asset、channel 的对象。通道从 0 开始。ir、uvvis 使用 mode=fraction 或 absorbance，raman 使用 subtract 且不传 dark。align 为 exact 或 linear，lo、hi 同时给出或同时省略。confirmed 必须为 true，表示已核对量纲与条件。
- 回复 review_sha256、summary、warnings、rows 和 beam_correction。rows[0] 记录 points、invalid、interpolated、min、max。beam_correction 含 sources、examples、实际范围、单位、can_derive 和 parameters_sha256。同一原件多列的来源在 sources 中按角色分别列出，在 provenance.inputs 只保存一份。
- save 原样提交上述输入并附 review_sha256。服务端重读归档原件和条件，核对预览再创建 beam_correction 历史。返回记录及项目结果详情省略完整数组。完整数据在记录 JSON 的 data.beam_points 与逐点 CSV，出版包附带 beam-correction.json 和 beam-points.csv。
- derive 提交 result，返回 asset 和 result。要求全部校正值有效。自动生成单通道 CSV，以 metadata.derivation 记录来源、版本、模式、通道、摘要、对齐和区间。重复请求同一版本复用资产。校正处方调整生成新结果，不重写既有资产。

## SPC 序列和全分辨率交换

- POST `/api/desktop/project/spc` 接受 `path`、`kind`（uvvis、ir 或 raman）。返回 name、sha256、axis、signal、count、history、warnings 和 traces。每条谱记录 index、points、first、last、grid、scans、encoding、exponent、subflags、z、z_unit、plane、w、w_unit。grid 是升序 X 数组的小端双精度字节 SHA-256。
- POST `/api/desktop/project/import` 保留原有 project、kind、paths，增加按 paths 原字符串索引的 spc_selections。每个值为 `{"indices":[4,0],"sha256":"预览返回的原件摘要"}`。索引从 0 起，顺序决定通道。收件箱扫描增加布尔字段 spc，单文件接收传 spc_selection 对象。仅单谱可省略选择。多谱要求同网格 1–32 条无重复子谱。归档 metadata.spc.selected 为选中子谱描述列表，多谱 mapping.spc_indices 保存选谱顺序。
- POST `/api/desktop/project/spc/export` 使用 project、asset，返回 path、output、traces、points、selected 和 warnings。ZIP 进入分析结果目录和导出记录，含全部子谱，见[交换字段说明](SPC序列与子谱.md)。旧多谱无选择记录时 selected 为 null。

## OPUS 序列块扩展

- `POST /api/desktop/project/opus` 的可用序列块新增 series，含 count、declared、store_table、warnings、traces。count 为实际帧数，declared 为头部声明数，store_table 为闭区间列表。每帧含 index、run、srt、ert、points、first、last、grid、csf、encoding、nss、nsr、nsn。SRT 和 ERT 使用秒，run 没有区间表时为 null。grid 按点数和有序端点生成，仅在 OPUS 等距网格内比较。
- 项目导入的 opus_selections 按文件传 `{"block":"b1","sha256":"预览摘要","indices":[3,0]}`。收件箱接收平铺同名字段。序列即使仅有一帧也须显式传 indices，限 1–32 个不重复同网格帧。一维块不得传该字段。保存 mapping.opus_indices 和 metadata.opus.series.selected，保留选择顺序。
- `POST /api/desktop/project/opus/export` 使用 project 和 asset，返回 path、output、traces、points、selected、warnings。ZIP 的 series.json 使用 crystal.opus-series/1，traces.csv 在 SPC 的 11 列后追加 run、srt、ert、csf。trace_index、point_index、selected_channel 从 0 开始，未选的通道留空。run 保持文件原值。所选块所有实存帧均参与导出，其他块不导出。

## SPC 与 OPUS 序列趋势（实验性）

`POST /api/desktop/spectroscopy/trend` 接受项目内已归档的 ir、raman 或 uvvis 原件。

```json
{
  "action": "preview", "project": "<项目 ID>", "asset": "<原件 ID>",
  "options": {
    "scope": "all", "coordinate": "z", "metric": "area_ratio",
    "lo": 1060, "hi": 1140, "baseline": "linear", "polarity": "positive",
    "reference": {"lo": 960, "hi": 1040}
  }
}
```

- scope 为 selected 或 all，前者按归档选帧，后者按全部 SPC 子谱或单个 OPUS 块的实存帧。至少两帧。输出按原件帧序。coordinate 为 frame、z、srt、mid。OPUS 的 z 为结束时间，srt、mid 仅 OPUS 可用，时间单位秒。SPC 的 z 按原件单位。
- metric 为 height、position、width、area、height_ratio 或 area_ratio。后两者必须提供 reference。baseline 可选 linear（默认）或 none，polarity 可选 positive（默认）或 negative。端点均为原件轴单位。
- preview 可附同一原件同类结果 parent。返回 series_trend、summary、metrics、warnings、rows 和 review_sha256。行中 frame、channel、plane 从 1 起，区别于交换包从 0 起的序号。run 为原测次，segment 为绘图连续段，status 为逐帧说明。无结果时保留 null。
- 以相同项目、原件、parent 和参数改 action 为 save，并传回 review_sha256。重算核对输入、参数和输出，至少两个有效点才保存。返回 operation 为 series_trend 的完整记录。
- `{"action":"derive","project":"<项目 ID>","result":"<趋势结果 ID>"}` 复核原件及结果并生成逐帧表，返回 asset 和 result。打开表格再次校验来源与表内容。详见[趋势说明](序列特征窗趋势.md)。

## 工作流中的序列趋势节点

`POST /api/desktop/workflows` 的 schema 1、2 模板可在 ir、uvvis、raman 上添加下列节点。窗口和帧范围沿用趋势接口，趋势独立读取原件，不继承其他节点的预处理或通道。

```json
{"op":"series_trend","from":"quality","options":{"lo":1060,"hi":1140,"reference":{"lo":960,"hi":1040},"scope":"all","coordinate":"z","metric":"area_ratio","polarity":"positive","baseline":"linear"}}
```

- step 首次到达此节点返回 state.trend_review。自动执行等待复核。原件范围、坐标或有效点不足时返回明确原因。多样品使用 `POST /api/desktop/workflows/groups`，成员状态为 review，读取 item.trend_review。
- 取该任务最新 revision，以 action=trend_preview、project、run、revision 请求完整趋势预览，组任务另带 group。响应为趋势数据与顶层 token。复核后以相同 revision 发 step，附 trend_confirmation 为该字符串。暂停恢复、切换模板或进度变化均须重新取预览。保存时重算并核对摘要，结果与进度同时写入。
- 报告可直接选择 series_trend，可用独立子图，禁止共用图例、坐标和跨原件汇总统计。学习接口 lesson=series_flow 返回本地生成的 OPUS 教学原件标识及预置工作流 spec。

## 沿用本项目线性外标（实验性）

继续使用 `POST /api/desktop/spectroscopy/quantitation` 预览。新建和沿用均返回顶层 review_sha256。沿用时在 options 增加 source_result，指向同项目已保存的 quantitation 结果。其余方法字段与原记录一致，confirmed 须重新确认。samples 须保留全部原 standard、blank 和参考浓度，另选至少一份 qc 或 unknown。同模型不得再次使用旧质控，历史未知样不能改为质控。缺少质控时只保存诊断。

将相同 project、asset 和 options 发往 `POST /api/desktop/project/analyze`，另传 operation 为 quantitation 和预览返回的 review_sha256。沿用时必须传预览摘要，普通旧客户端未传摘要的新建仍兼容。asset 仍须包含在本次 samples 内。原主原件未选时客户端使用原标定首个标准样并省略 parent。主原件未变时可传 parent，沿用模式下须等于 source_result。保存事务内再次检查同模型历史质控使用情况。

quantitation.inverse_stats 包含 mean_y、sxx。沿用结果的 quantitation.source 包含 result、version、output_sha256、origin，分别指直接来源、该结果版本、输出摘要及首次标定结果。model_sha256 保持不变。来源追溯跨主原件时依靠 source。现有同一主原件、同一方法的版本比较规则不变。详见[操作与样例](线性外标复用.md)。

### JCAMP-DX 逐块预览、归档与交换

均为本地 POST，路径前缀 `/api/desktop`。示例见[教学文件](JCAMP光谱交换.md)。

- `/project/jcamp` 接收 `path` 和 `kind`（ir、raman、uvvis 或 xrd），返回 `name, sha256, blocks, warnings`。每块含 `id, title, data_type, axis, signal, format, encoding, points, first, last, available, reason, warnings`。编号 b1 起，按数据块原顺序计数，含不可用块。首末坐标为原始方向。结构损坏会拒绝整个容器，单块数据错误或技术不符记录在该块的 reason。
- `/project/import` 可带 `jcamp_selections`，键为原请求中的逐文件路径，值为 `{"block":"b2","sha256":"<预览返回的整份文件摘要>"}`。多谱必选，单谱兼容省略选项的旧调用。选块和文件指纹需同时匹配。复合文件归档映射为 `{"jcamp_block":"b2"}`，单谱保持原来的空映射。新归档的 `metadata.jcamp` 包含选块、总数、原始文件名、坐标、单位与警告。
- `/instruments/inbox` 的 import 操作手动接收时使用单个 `jcamp_selection`，格式同上。自动接收限符合条件且横轴明确的稳定单谱。
- `/project/jcamp/export` 接收 `project, asset`，输出 `path, output, block, points, warnings`，历史类型 `jcamp_block`。ZIP 仅含 `spectrum.jdx`、`points.csv` 和 `block.json`。清单 `crystal.jcamp-block/1` 记录 source、selected、order=native、index_base=0 及两份数据的 sha256。

### 仪器 XYDATA 与 DPT 文本

- `POST /api/desktop/project/check` 沿用 path、kind 和 mapping。对带 XYDATA 标记的测量文本，成功时除原有 quality、rows、sha256、mapping 外还返回 `instrument_text`。按原始行号返回数据。仪器横轴固定为第 1 列。DPT 使用现有文本选列，首个数字行属于数据。
- 项目归档 `metadata.instrument_text` 与预览同形。format 为 XYDATA，separator 为 comma、tab 或 semicolon。origin、data_type、axis、signals 记录原始声明，未声明单位为空字符串。signals 从第 2 列顺排，不随选列重排。marker_line、start_line、end_line 和 fields[].line 均从 1 开始。points、first、last 为缺失处理前的点数和原始端点。fields 按出现顺序保存 label、value、line 及 section（header 或 extended）。warnings 为字符串数组。用户选择通道与原列的对应关系以 quality.channels[].column 为准。
- `POST /api/desktop/project/text/export` 接收 project 和 asset，限 XYDATA 与 DPT 的常规规模曲线。返回 path、output、points、channels 和 warnings。历史类型为 text_signals。包内逐列 `column_N.jdx` 与 `points.csv` 的摘要写入 `signals.json`，schema 为 `crystal.text-signals/1`。仅输出已选信号列。掩蔽行不出现在点表，插值列号列在 interpolated_columns。

### 多样品工作流的整批定量

沿用 `POST /api/desktop/workflows/groups`，传入 project 与 group。限同一项目、同一测量技术、全部成员已完成的拉曼、红外或 UV–Vis–NIR 任务。以下动作不改动逐件工作流结果。

| action | 额外请求参数 | 响应及约束 |
|---|---|---|
| quant_catalog | 无 | models 列出匹配的版本、通道、窗口、组分、单位、回收率容差、模型摘要、范围和 retained 保留项数。saved 按新到旧列出该组已经保存的定量版本。 |
| quant_preview | source_result、confirmed=true、samples | 只读。按任务成员顺序返回 rows、summary、operation、source_result、unit、analyte、model_sha256、qc_status、test_status、gates、warnings 和 review_sha256。 |
| quant_save | 同上，另传 review_sha256 | 复算并核对预览，事务内核对全组和质控历史。返回保存后的 id、version 和本批结果摘要。 |

samples 每项含 asset 和 role，角色限 qc、unknown，必须恰好覆盖本组且两种角色均有。仅 qc 填正数 concentration。PLS1 每项另传 group 实物组名。客户端不能更换模型参数、标准、空白或独立测试集。保留原件与本批合计不超过 100 份。模型参数、角色、输入或任务修订改变后须重新预览。

保存结果沿用 quantitation 或 pls。params.provenance.quant_group 与 data.quant_group 记录 group、template、template_version、spec_sha256、kind、channel、input_stage=original 及 members（asset、run、revision、sha256、results）。params.source_result 指向直接来源。原生通道索引从 0 开始。返回给工作流的 rows 仅列本批成员，未通过条件的未知样 predicted 为 null。

summary 动作在存在整批定量记录时增加 quantitations，与报告 token 绑定。包内 `workflow.json` 增加对应明细、子包摘要及 quantitation_csv_sha256，`workflow-quantitation.csv` 按存档顺序列示。报告导出和中断恢复使用同一版预览。未保存整批定量时沿用既有报告结构。

### 归档交换方法重建线性外标与单独交换报告模板

- POST `/api/desktop/instruments/linear` 仅接收 `{project,result}`。只读复查项目内仪器方法的输出摘要、关联谱、附件和全部字段。返回 [crystal.linear/1](仪器外标重建.md) 参数、零基 channel、asset、method_result、version、title、filename、vendor、model、software、firmware、sha256 与 output_sha256。文件通道从 1 起。
- POST `/api/desktop/spectroscopy/quantitation` 预览时 options 在原有字段基础上加 method_result，使用方法原件作锚点。与 source_result 互斥。沿用现有保存接口并传 review_sha256，调整样品可用同一重建方法的上版定量结果为 parent。方法设置、端点范围与空白策略不符时拒绝，必须有独立 QC。
- data.quantitation.reconstruction 在方法快照上增加 delta_low、delta_high、worst_delta、status（pass 或 fail）。status 只判曲线，qc_status 判质控。任一失败均抑制未知预测并禁止沿用。后续只传 source_result，保留原核对结果与来源链，不更改普通模型摘要算法。
- POST `/api/desktop/workflows/report-template` 只接收 `{action:"export",spec}` 或 `{action:"preview",spec,text}`。支持 [crystal.report/1](报告模板交换.md) JSON 与公开 CSV、TSV、XML 表，最多 64 KiB UTF-8。返回 text（规范 JSON）、sha256（text 的 UTF-8 摘要）、kind、channel、summary、removed_footnote、output。服务仅返回规范输出节点，调用方显式应用并另存工作流版本。无文件写入、样品传输或执行授权。

### 采集回执与本机能力清单

POST `/api/desktop/instruments/inbox` 的 scan 与 import 支持相同的 profile（id、revision）和 require_receipt 布尔开关，默认 false。若目录内存在同名光谱文件加 .acq.json 回执，开关关闭仍须核对。详见 [crystal.acquisition/1](采集回执与仪器能力.md)。回执关联使用桌面会话，不允许提供任意附件路径。

- scan 的 items 可带 acquisition，含 run、started、observed、status、sha256（原始回执字节）、可选 method_sha256 和唯一匹配时的 method_result、method_title、method_output_sha256。光谱尚未出现时可展示同名回执，不能导入。状态 running 等待，timeout、failed、cancelled 报错。
- import 带回执时须提交 receipt_sha256 和既有 sha256。要求原件与回执共同稳定。保存 metadata.instrument_source.acquisition 和校验用回执文本。项目概览与结果输入不返回回执原文。恢复时核对原件、回执字节及方法链接，不依赖本机档案或采集目录。
- POST `/api/desktop/instruments/profiles` 使用 `{action:"capabilities",kind:"uvvis"}`，kind 亦可为 ir 或 raman。返回本机当前版本 items，每条包括档案身份、permissions、enabled、blocked、can_receive、can_query、can_control 和 counts（files、receipts、methods、comparisons、rebuild_pass、rebuild_fail、reports、batches、queries）。无许可证明编号、设备地址、路径及样品清单。can_control 固定为 false。

### 通道交换、跨样品论文表、对照堆叠和助手草稿

- POST `/api/desktop/project/jws/export` 接收 project、asset。核对归档代码、点数与坐标，以原始方向生成每通道 JDX、points.csv 与 signals.json。清单格式 crystal.jws-signals/1，顶层通道号及 CSV 点号从 1 开始，原始 source.jws 维持零基。未知代码在交换文件中以问号标记。返回 path、output、points、channels 和 warnings。
- POST `/api/desktop/paper/sources` 传当前 project 和首个来源 result，按同操作搜索其他项目。query 检索项目名或文件名，offset 从 0 开始，每页 50 条。include 只查列出的最多 32 个结果 ID。返回 items、more。目录仅供选择，合并时再核对轴、单位、列与版本。
- POST `/api/desktop/tables/paper` 预览和 project/analyze 的 paper_table 参数可选 source_projects，键为外部结果 ID，值为所属项目 ID。首项限本项目。跨项目与定量来源逐项存 project、sample 和输出摘要。公开三线表可配对 predicted 与 uncertainty，明确为反算标准误。组分或单位不同拒绝。模型不同警告并逐项列示。归档项目包的关联项目范围随来源扩展。
- contrast 的 options.stack 可设 step 与 order。step 必填非零，绝对值小于 10¹⁰⁰。order 为完整一基顺序，含排除项。每个面板跳过排除项后按次序从 0 起乘步长。显示量另存 display_offsets，未改动原始统计。
- POST `/api/desktop/assistant` 的 draft 可传零基 channel 或在提示中用一基通道编号，两者不符时停止。响应含 spec 与 source（原件编号及摘要，光谱另有 channel 和 label）。先寻峰再拟合时 fit.from=peaks，寻峰参数只放在 peaks。本地仪器方法、PLS1 与厂商结果对照草稿核对附件或来源模型，外发仍须逐次确认。

### XLSX 普通工作表与 GSAS-II 精修交换 CIF

以下路径沿用 POST /api/desktop/。原数值曲线入口仍要求单一工作表。普通表格走独立选择流程。

- project/xlsx 接收 path，返回 name、sha256 和 items。每项含 sheet、从 1 开始的数据表 index 和 state（visible、hidden、veryHidden）。仅列出数据工作表，未验证单元格。
- project/import 在 kind=table 时对每个 XLSX 指定 xlsx_selections。键为 paths 中的原始路径，值为同一文件的 sha256 与 sheets 数组。每本选 1–32 张，单个原件 ≤32 MiB，文件大小乘所选表数 ≤128 MiB，工作簿展开 ≤96 MiB。原件不变，每张表分别返回 added 或 errors，名称、摘要或选择列表不符则整本拒绝。每张表最多 150001 行、128 列、300 万格，内容总计 ≤32 MiB。公式、错误、合并单元格及空表不作为普通表导入。原件包含全部未选中内容。
- 每表 metadata.xlsx 存 original_name、sheet、index、count、state、rows、columns，mapping.xlsx_sheet 指向原表名。表格、面扫、晶胞精修、线宽处理和解析扩展只读取所选表。扩展收到 CSV 文本，最多 4 MiB。project/source 按原表行号分页。
- project/import 另支持 kind=gsas_cif 和 UTF-8 .cif。metadata.blocks 每项含 block、phases、wavelength、quantitative。导入仅建立索引。单波长常规核结构限定 8 MiB、最多 12 相与 3000 个位点。普通结构仍用 structure。
- crystallography/gsas 的 preview 和 project/analyze 的 gsas_profile 共享原 options。可额外传 refinement（同项目精修资产 ID）、refinement_sha256、refinement_block、mass_unit 和人工确认 same_refinement=true。mass_unit 取 fraction、percent 或仅无定量单相可用的 none。保留原 Powder CSV 核验。相号独立，反射表按相名精确关联。质量分数与不确定度同倍率转换，合计与 100% 的偏差最多 0.1 个百分点，波长差最多 0.00005 Å。
- 预览返回 gsas_phases、前 100 行 gsas_sites、gsas_site_count。归档的 data 保留完整两表，params.provenance.inputs 包含交换 CIF。出版包另含 gsas-phases.csv、gsas-sites.csv。仅复核外部结果，缺失标准不确定度留空，不读 GPX 或执行脚本。

### CIF 独立位点与占位节点

structure 工作流允许节点 {"op":"sites","from":"quality","options":{}}，可与 cell 和 simulate 并列。复用单件 sites 结果版本，不做对称展开。支持将 sites 作为 layout 输入。多样品 summary 逐件给出独立位点数、默认占位、未知占位和不适用占位的行数。统计节点不支持跨结构汇总占位。三种报告每份最多列 32 个位点，完整表在各编号子包。助手可起草上述步骤。

### 离线练习资料、OPUS 文件历史与原谱质检

- POST /api/desktop/setup 的 catalog 新增 study_path。离线项有新版可用时为 state=missing、upgrade=true，已就绪时提供 path。samples.examples_count 表示附带的示例文件数。仅发送 {"action":"open_study"} 可打开本机已有的学习资料目录，不接受外部路径。安装使用原 install 与 confirm 机制，不覆盖同名目标。
- POST /api/desktop/project/opus 有可读日志块时返回 history。新导入保存在 metadata.opus.history。POST /api/desktop/project/opus/history 用 project 和 asset 从本机已归档原件重读，返回 sha256 及 history，未发现匹配块时为 null。scope 固定 file。block_count 为匹配块数，blocks 记录 id、bytes、sha256、encoding 和 skipped，steps 仅有 block、entry、operation 和 parameters。limited 表示达到上限或无法解码。顺序为文件目录顺序，不能据此推断当前谱块的处理顺序。
- 原谱质检保留仪器警告，按原件顺序去重。新工作流的 quality 警告按既有机制等待复核，文件夹批处理写入 provenance.review。至少七点的拉曼、红外和 UV–Vis–NIR 同步筛查孤立尖峰，显示总数与前五处坐标，不修复。旧任务的已存检查点不重写。

### CIF 独立位点对照

POST `/api/desktop/project/analyze` 使用 project、asset、operation=contrast，options.items 为 2–6 个 {project,id}，首项对应当前原件。可在人工核对轴、原点、设置与标签后传布尔 compare_sites=true。默认关闭。POST `/api/desktop/crystallography/view` 的多结构预览接受相同 options，旋转和保存时保留确认。

data.rows 增加相对图 1 的匹配数、未匹配数、位移 RMS 与最大值。data.site_differences 含图号、标签、两边的元素与显式占位、状态、整数平移、Δx/y/z、位移 (Å)、Δ占位。Δ 为对照图加平移后减首图。标签需唯一，元素须显式给出，等距方向与未知量返回 null。按空间群声明和操作集合筛查冲突，不自动转换设置或搜索对称等价点。最多 50,000 条明细，单点最多 4,096 个候选，全组最多 300,000 个。出版包附 site-differences.csv。

### 本工具 PLS1 模型记录的跨项目重建

GET `/api/pick?kind=pls_model` 返回单选 JSON 的 paths。POST `/api/desktop/spectroscopy/pls/reconstruct` 提交 project、asset 和 transfer（出版包 pls-model.json 的原始字节转标准 Base64，解码后最多 8 MiB）。只在本地匹配原件，返回 {params,model_sha256,result,version,sha256}。sha256 对应附件原始字节。params 仅含固定方法与本地 standard 和 test。此时没有保存或认证模型。

保持上述参数，补充新的 qc、可选 unknown 和 confirmed=true。把 transfer 一并放在 options 中，先 POST `/api/desktop/spectroscopy/pls` 预览。再以相同 options 和顶层 review_sha256 调用 `/api/desktop/project/analyze`，operation=pls。禁止与 source_result、parent 或工作流直接混用。保存后可再从当前项目复用。重算会对比参考浓度、特征、折外和独立测试预测、模型与评价指标。data.pls.reconstruction 记录来源结果、版本、训练摘要及附件摘要。附件内容不写入参数或结果，需另存原件。

## v5.0 · 目录恢复、最近文件与参考包修复

- GET `/api/desktop/data` 返回 path、override、available 和 can_change。目录异常时增加 code 和 reason，GET `/api/state` 同时返回 data_issue、空 files 和空 active。code 可为 settings、missing、invalid、unwritable。已配置的数据目录失效时保留设置，避免静默改用空库。
- 恢复原目录后再次 GET 检查。当 can_change 为 true 时，POST `/api/desktop/data` 传 path，需为已存在且可写的绝对目录。设置保存成功后重载会话。环境变量固定路径时不能由界面切换。
- GET `/api/recent` 返回 items 和 revision。按数据根目录分开保存至多 15 个直接选取的本地文件，项目内部物化副本和解压目录不入列。POST `/api/add` 可传 remember=false。通过最近列表打开时，传一个元素的 paths 数组及 recent_revision。目录、列表、路径或文件状态变化时拒绝并提示刷新。
- POST `/api/desktop/setup` 的 catalog 中，repairable=true 表示已知本地参考包仅缺索引。发送 `{"action":"repair_index","key":"组件键","confirm":true}`，用原 status 与 cancel 查看或取消。仅接受这三项字段，不联网、不替换已存在的目标。

## v5.0 · JASCO 原始采样网格与历史读数

- 旧式 JWS 含 X-Data 时 metadata.jws 增加 grid=X-Data、x_sha256，step 为 null，derived_step=false。按逐点坐标读取。未知源轴与信号在 jws 内留空，交换时写为 ?。同一码 14 在拉曼位移轴表示强度，在波长轴表示荧光。用户选择的分析类型与原件提供的轴标签分别保存。
- SPECMAN / SPECIRM R2.0.0 的受支持单谱 JWS、JRS 增加 container、version、instrument。仅接受可核对的固定布局、技术类别、数据长度、信号和坐标。保留原始方向的导出沿用 POST `/api/desktop/project/jws/export`。格式范围见[JASCO 二代验证](JASCO二代实测验证.md)。
- GET `/api/desktop/project` 对需复核的旧 JWS 返回 review_jws=true。POST `/api/desktop/project/jws/reread` 传 project、asset、sha256 和布尔 confirm=true。返回 asset（新读数标识）、source（原记录标识）和 sha256。metadata.jws_reading 保留 method=jasco_reread、source、source_sha256、version=1、previous。重复请求复用相同版本，不改写旧版证据、结果与历史输出。

## v5.0.1 · 大谱图后台任务

下列入口均为本机 POST，请求沿用原有字段。默认使用同步模式。选择 `background: true` 后，调用方应同时接受原业务响应和任务响应。

- `/api/desktop/project/check` 另带 `project`。文件读取和大小检查在提交前完成，符合大谱图条件的文本交由后台解析。
- `/api/desktop/project/import` 在批次中存在可能达到大谱图阈值的文本曲线时按文件顺序执行。使用预检映射时仍传 `checked_path` 与 `sha256`，以免用旧映射导入后来改过的文件。
- `/api/desktop/spectroscopy/window` 接受 `preview`、`probe`、`derive`、`export`，保留 `project`、`asset`、`sha256` 与原窗口选项。保存派生文件或导出前核对原件和任务输出。
- 任务响应包含 `job`、`state`、`message`。三个入口统一向 `/api/desktop/spectroscopy/window` 提交 `{"action":"job_status","job":"任务标识","project":"项目标识"}`。窗口操作另传原 `asset`，检查和导入不传。取消时将 action 改为 `job_cancel` 并继续查看终态。
- `running` 包含等待与计算，`cancelling` 正在清理，`committing` 正在保存。终态为 `done`、`failed` 或 `cancelled`。完成时 `result` 为原业务响应。批量中止可能返回带 `cancelled: true` 的部分结果。已经提交的记录保留，保存期间取消只影响后续文件。不要在轮询中断时自动重提导入。
- 最多同时登记 6 个进行中的任务，计算进程串行复用，排队与单次计算各限 120 秒，空闲 60 秒后退出。记录总数最多 24 条，结束后最多保留 5 分钟。按数据库路径、数据目录、项目和原件隔离。存在活动任务时禁止切换数据目录。

## v5.0.1 · 标定、图例和出版

- `/api/desktop/spectroscopy/pls` 沿用同项目已存 PLS1 模型时，选项带 `source_result`。向 `/api/desktop/project/analyze` 保存时原样传回预览的 `review_sha256`。如传 `parent`，须与来源相同。原主记录未选入本批时归到原标定首份标准样。使用已归档的标准、独立测试和验证设置。
- 线性外标和 PLS1 按项目与模型摘要检查质控历史，预览与保存均核对。未指定来源且原样复算同一组测量可复用原记录。新预测不能把历史质控改名后重新使用。PLS1 还核对原始测量来源、实物组、用途、浓度及所选网格响应，来源变化须重新预览。
- 表格 `columns[i].legendName` 仅适用于 Y、右 Y。首尾去空白，空字符串恢复默认，最多 16 个可打印 Unicode 码点，首字符不能为下划线。显示名随图保存，保留原列名、单位、偏移量与数值。
- 新结果中经过抽稀的曲线保留 `series[].native_points`。数据库与出版记录中的 `native.x`、`native.y` 保存完整计算网格，工作台即时响应省略 `native`。出版时校验长度，优先使用完整网格。旧吸光度结果可从全点表重绘。对于可确认只存预览点的历史结果给出重算警告，不推测缺失的坐标。
- `joint_fit` 的 `metrics` 增列「收敛」「终止原因」。旧记录已有终止信息时，在显示或出版阶段补充，不回写历史原件和结果。

## v5.0.3 · 当前晶体与保存位置

- `GET /api/structure/geometry` 返回当前编辑模型的 `source_path`、`view_id`、原子、胞内键、多面体及晶胞。八个 `cell_corners` 与原子共享笛卡尔质心，顺序为 000、001、010、011、100、101、110、111。原点至 4、2、1 分别是 a、b、c。源化学式和累计扩胞倍率在 `summary.source_formula` 和 `summary.repeats`。原空间群用于标注来源。
- `GET /api/structure/pick?index=0&view=…` 和 `GET /api/structure/measure?i=0&j=1&k=2&view=…` 接受可选的当前模型标识。若坐标或位点序列已变化则拒绝。内部使用从 0 开始的原子索引，界面编号从 1 开始。距离单位 Å，角度单位 °，以 j 为顶点。第四点 l 可求二面角。退化角显示未定义。
- Windows 客户端在本机请求中发送 `X-Crystal-Export: choose`。明确的文件导出按 `server/export_prompt.py` 在处理前调用系统保存对话框，客户端不注入目标路径。取消时 HTTP 409 返回 `{"cancelled":"export"}`，不运行写出函数。普通输出在目标目录临时生成后以不覆盖方式发布。目录重名时保留旧文件并增加版本后缀，普通多文件批次使用独立的子目录。
- 报告和大谱图的后台任务只在开始时选择位置。成功回执中的 `path` 或 `saved` 是选定文件，批处理的 `out` 是本批目录。已登记的项目输出仍在库内保存可核验的原副本。外部另存失败不删除已提交的项目记录。预览、纯文本响应和自动归档不弹窗。不发送该请求头的旧客户端沿用原行为。

## v5.1.0 · 多窗口和光谱范围

### 原件与曲线

- 在支持文件校验的接口传入 `expected`，值为本次打开的原件路径。服务端对照当前文件，切换后拒绝旧请求。多谱的 `paths` 按选择顺序用竖线分隔后进行 URL 编码。显式列表不接受空项、重复路径和不支持的光谱，也不会追加未勾选项。多文件批处理仍使用 JSON 路径数组。
- `GET /api/peaks`、`GET /api/fit` 和相应预览、导出使用闭区间 `lo/hi` 或 `xmin/xmax`。上下限须同时出现且有限递增。两组并存时必须一致。寻峰阈值 `thresh`（兼容 `pthr`）单位为百分比，`dist`（兼容 `pdist`）按横轴单位表示。示例 `/api/peaks?lo=400&hi=600&thresh=7&dist=12`。寻峰至少需 3 点，快速拟合至少需 8 点。清空范围才使用全谱。
- 返回的 `xlabel`、`x_unit`、`window`、`thresh`、`dist` 供核对。未知单位为空字符串，全谱时 `window` 为 null。拟合另给出 `points`、`range`、`n`、`share`。XRD 未匹配的偏差保持空值。
- `GET /api/desktop/project/catalog` 的结构条目带有 `sha256`。用于多相对照提交前复核参考 CIF。原有 `GET /api/structure/geometry` 的 `view_id` 标识当前坐标和位点序列，独立三维窗口只从打开时的几何快照计算有序点测量。

### 导出历史

`POST /api/desktop/project/outputs` 保留 `list` 和 `verify`。请求 `{"action":"verify","project":"…","output":"…"}` 可选传 `result`。内部归档维持原有摘要校验，另返回 `external_status`。

| 状态 | 含义 |
|---|---|
| present | 本次另存的普通文件仍在，标识、大小及修改时间一致 |
| changed | 文件标识或属性已改变 |
| missing | 另存目标在原位置找不到 |
| unavailable | 暂时不能读取文件状态 |
| unknown | 没有本次会话记录，包括重启或记录淘汰 |

外部副本只核对文件属性。服务进程在内存中按数据目录与输出编号保留最多 2048 条记录，外部路径不写入项目及备份。三维当前视角 PNG 使用原生另存对话框直接保存，不生成项目出版记录。

### Windows 独立编辑器

同一桌面程序的 `--research-window-v1` 是内部入口。启动参数不含样品数据和服务凭据。通过父子进程管道传递以 `RESEARCH1 ` 开头的 UTF-8 单行 JSON。主窗口处理请求编号、允许的操作、结果归属与版本核对，代发归档和出版请求。正常退出先确认草稿，再逐个检查 `freeze/frozen`，处理失败时发 `resume`。编辑器返回 `finished` 后只更新仍匹配的上下文。协议未对外开放端口。

## v5.2.0 · 样品工作台

沿用本机服务、调用凭据和项目库。一个请求只以显式选定的项目、原件和版本为输入。切换标签、勾选批量清单、固定对照、显隐图层彼此独立。下表中的路径均相对于 `/api/desktop/`，方法为 POST。

| 路径 | 主要输入 | 结果与限制 |
| --- | --- | --- |
| `documents/inspect` | `path`、`mode=text` 或 `table` | 只读检查分隔文本，返回 SHA-256、字节数、编码、物理行和解析样本。工作表模式另含行列数、空值、非有限值、列统计与前五条列数异常。使用专用入口核对 XLSX、仪器谱块、照片和 CIF |
| `project/import` | 原有 `project,paths,kind`，可选 `reviewed_files`、`table_selections` | 每批 1–500 个文件。前者按完整路径映射预览过的原件摘要，变更时该件失败。后者只用于普通表格，必须覆盖每个分隔文本文件。逐件检查错误，不以部分完成代表整批成功 |
| `spectroscopy/workspace` | `action,project,asset,request_id` 等 | [完整请求、返回值和例子](光谱工作区接口.md)。按原件、通道、父版本、物理量、区间和方法核验请求与输出。应用在前端更新草稿，归档时以复核摘要重算并校验。原始文件保持不变 |
| `project/reference` | `action=browse` 或 `match`，`project,query` | 浏览传拉曼 `source,range` 或归档预处理 `result`。匹配只接受已归档的找峰或拟合版本 `result`，`tolerance` 为 0.01–50 cm⁻¹，默认 3。核对双方实际交集，报告剔除项、激光条件、来源和限制。不输出自动鉴定 |
| `figures/proof` | `kind,project,action`，依步骤补充版本、版式和回执 | 冻结结果、核对范围和输出、由本机用户选址并明确确认。与工作流报告的衔接见下文 |

### 分隔文本的列定义

`table_selections` 以每份文件的路径为键。值含 `sha256`、布尔值 `header`、数组 `columns`，每列只能含 `role` 和 `unit`。列角色为普通、X、Y、右Y、Z、误差、标签、分组或备注，至多一个公共 X，单位最多 48 字符，未知单位留空。最多 150001 行、128 列、300 万格，仍需通过工作表完整性校验。源文本预览行号对应物理行，表头选择和列声明属于导入说明，不改写文件。缺失项不当作零。

### 确认图表与报告

1. 对 `publication`、`panels`、`report` 请求 `action=preview`。单图取 `results` 中唯一版本，多子图由 `options.panels` 逐项指定结果，报告列清要包含的版本。服务端读取项目冻结数据和参数，返回 `revision`、清单及按类型提供的预览。工作流 `workflow` 从 `workflows/groups` 的报告预览取 `delivery_review`，无需向图表接口再次请求预览。
2. 用同一 `project,kind,revision` 发 `choose`，在本机系统对话框选择保存位置。返回外部路径、一次性 `ticket`、有效秒数。保存路径不能由请求体指定。令牌只在当前服务内存有效，绑定数据目录、库、项目、类型、修订号与目标父目录，最长 600 秒，最多保留 64 个。
3. 用户核对清单与位置后，随原参数和 `revision,ticket` 发 `save`，或以 `discard` 放弃。内容变化、票据复用或路径失效须重新预览或选择。同步输出返回字节数和 SHA-256，工作流报告返回后台任务，须等待完成后才显示成功。
4. 登记输出时核验内部文件与外部副本。登记或事务失败会尝试撤回本次写入。外部文件若已被替换、修改或占用，不强行删除，提示操作者复核。导出历史可在有足够来源字段时回到同一样品的光谱选区。历史文件无法核实时显示不可定位原因。

### 快速文件与桌面投放

`GET /api/curve/summary` 只读取，不调用保存对话框。请求参数同对应 `/api/export` 或图表操作，返回来源、选区、各通道点数及 `confirmation`。保存随同一组参数回传该值，内容或参数变化会拒绝。旧调用仍可按原有约定执行。边界需成对、有限、递增，若同时给出 `lo,hi` 与 `xmin,xmax` 必须相同。表图共享横轴时先核对网格，导出时不以显示抽稀代替原始点。

Windows 消息 `WM_DROPFILES` 转入工作台的 `dropFiles` 事件，仅传本机路径和数量。工作台先展示清单再确认目标及数据类型。取消时不归档，不通过 HTTP 接收外部拖放命令。主窗口与独立工具继续沿用内部管道，窗口间不共享用户的另存授权。

### 晶体、工作流与任务历史

- `POST /api/desktop/crystallography/workspace` 按 `project,asset,sha256` 打开结构。测量须带当前 `options,view_id,picks`。所选位点编号从零开始。组合改变时不得在新超胞上套用旧的视图标识。[几何参数、归档与历史说明](晶体工作区-v5.2.0.md)列出各字段、显示坐标距离与二面角约定。
- `POST /api/desktop/project/batch` 添加 `plan` 和 `submit`。预检后显示确切文件集合、方法、单位、范围和空间，再提交。逐件步骤、重试、取消和摘要见[批量接口](批量与任务中心-v5.2.0.md)。任务中心同时列出批次和工作流，两类标识不可通用。
- `POST /api/desktop/workflows` 以 `method_catalog` 查可复用方法。用 `draft_method` 预填工作流时指定目标项目、`asset,asset_sha256`，另选 `template` 或 `result` 其中一项。直接引用同一原件结果时还核验 `result_sha256,version`。返回草稿不会写入模板或启动任务。运行前用 `preflight` 核对目标和 `spec`，模板保存和运行仍是显式操作。
- 同一路径的 `inspect_runs` 按项目和 `runs` 数组装载一至两次不同的运行记录。失败项用 `retry` 重新核对失败节点、任务版本和原件身份。用 `revise` 换模板须保持类型、通道和来源条件一致。只有节点或计算依赖真正改变时，才丢弃受影响的完成状态，既有项目结果仍可查。
- `POST /api/desktop/project/outputs` 以 `action=list` 查项目输出，以 `action=verify`、`output` 和可选 `result` 复核。内部文件身份与 `external_status` 分开返回。带范围的 CSV 或 SVG 只有在内部文件摘要和来源有效时才允许定位，不能从文件名推测原件或分析版本。

测例包括 `tests/test_crystal_workspace.py`、`tests/test_workflow_recipes.py`、`tests/test_batch_plans.py`、`tests/test_workflow_delivery.py` 与 `flutter_ui/test/selection_history_test.dart`。用于成品核对的 [HTTP 试验](../tests/verify_v52_candidate.py)使用同一组隔离教学文件，并在重启本地服务后再次复核来源。
