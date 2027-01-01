# 晶体学与宝石学工具 · Codex ↔ DeepSeek Harness 交接

## 当前接力 · 5.3.0 正式版

2027-01-01。以 `v5.3.0` 及[正式发行说明](发行说明-v5.3.0.md)为准。发行包由 `rel53pub` 封装，和上一轮的 `rt70kaov` 仅有两份随包说明的版本标识不同。发行附件单列于 `_desktop_build/release-v5.3.0`，不要混用同版本候选摘要。详见[验证与安装](验收记录-v5.3.0.md#正式版核验)。

本机原路径安装已从 5.2.3 升级至 5.3.0。快捷方式和开始菜单直接指向安装程序目录内的主程序。源码工作区启动器使用独立核验记录，请勿与已安装程序的数据目录混用。保留研究数据、外部原件和旧版备份。

## 5.3.0 候选阶段记录

正式封装前的验证目录为 `_desktop_build/candidate-v5.3.0-rt70kaov`，含验证后原生结果和授权官网导出。请以[候选包核验](验收记录-v5.3.0.md#候选包核验)中的实际结果、摘要及未验证项为准。此处记录候选阶段，当时未切换现有安装。

同版本的 `69lahkfl` 已有 RRUFF 接续，但缺少订阅官网点选导出入口。`0zhg1wp0` 是用户反馈验证后仍停网页的候选，之前的实窗拉曼归档、拖放取消和导出证据属于它。`aj68_elh` 为更早的候选。不要混用其文件或替换正在使用的安装。

官网已由本人验证。程序数据通道实查堇青石得到 6 条记录，R040081 有 47 条可识别附件。107580 和 107582 原件已获取，隔离库保存、按方向检索、校验和断网重开通过。两份未注明轴单位。验证记录见[原件明细](验收记录-v5.3.0.md#验证后接续与原生资料)。优先只补缺失证据。未经新的许可，不重跑 Computer Use，不动用户窗口、账户或研究库，不下载整包。商业订阅、非登记机构跳转、真实 0000556 CIF、所有附件种类和完整人工操作仍不能据此判定通过。


仅在 `F:\new tool` 仓库的 `desktop` 目录继续。先核对 Git 根，再看工作树。分支基点低于 `v5.2.3`，应以该标签核对文件，保留现有修改、测试数据、已安装程序与旧发行物。5.2.3 的外观、窗口、导航和命令入口冻结，已取消的 UI 重构不在本版范围。

本次涉及操作目标和可撤销预览、专业图表、工作流、参考库与 Windows WebView2。先看[补充手册](操作与参考库-v5.3.0.md)、[接口契约](API.md)和[验收记录](验收记录-v5.3.0.md)。工作树中的官方资料入口必须经真实桌面路径验证。真人挑战留给本人，未取得实物的场景保持待验证，禁止用镜像、示例或本机旧件替代。联调只用公开检索词和隔离的合成样品库。

Python 回归用 `tests/run_isolated.py`，Flutter 使用本机依赖，离线构建用 `packaging/build_windows.py --offline` 先预检。复用一次构建，保留核对日志，避免复制整套程序。回退时保留自选目录的原件和索引备份。候选验证不改变已发布版本或本机快捷方式。

## 5.2.3 发布与安装

源码版本由 Git 标签 `v5.2.3` 标识。发布程序构建自 `270c6c4`，其后仅补发布记录、README 和独立练习包生成器。以[验证报告](验证报告-5.2.3.md)和[重开记录](观察-v5.2.3/制图核验.json)为准。用户电脑的安装版已从 5.2.2 升级至 5.2.3，桌面与开始菜单保留原路径。工作区 Start.exe 也已重新核验。安装版与工作区入口可能使用不同的工具数据目录。

**基线和边界**　先核对 Git 根为 `F:\new tool`，桌面目录固定为 `F:\new tool\desktop`。以 `v5.2.2`（`3d0806c`）核对磁盘文件。此轮开始时本机分支尚在 `cdd937c`。独立比对索引在仓库的 `.git/crystal523-index`。保留真实索引、用户已有变动及 `tests/rst_*` 中的四张个人图片，不能按落后的分支清理工作树。保留旧版、原库与恢复副本。禁止传出样品、凭据、原始日志或本机测试目录。

### 接续工作

- 参阅[升级实施记录](升级实施记录.md)、[接口](API.md)、[验证路径](候选验收-5.2.3.md)和[25 项图表](科研制图验收-v5.2.3.md)。22 个内置方法在 `workbench/research.py` 注册。用 `tests/research_catalog523.py` 检查 53 篇论文及 177 条对照，用 `tests/verify_release523.py --source` 检查编号、输入和出版证据。脚本通过仅说明所列项目通过。
- [样品迁移](迁移与回退-5.2.3.md)涵盖 7 个历史版本。[组件](专业组件-5.2.3.md)与[精修](GSAS精修-5.2.3.md)在本机隔离环境运行，已分别验证精修计算和归档恢复。只有使用候选程序完成真实下载安装才能把“一键安装”记为通过。不要把开发环境中的 GSAS-II 当成用户已安装的组件。
- 已核实发布包的启动、退出、双窗、单文件和多文件拖入、MCP、专业服务重开、安装升级及用户文件摘要。未完成的人工检查、实体设备、真实样品和外部环境验证单独记录。

- [参考库与学习](参考库与学习-5.2.3.md)含 33 个来源。已实测 HEAS 的检索、预览、另存、导入和透视测量。SiO₂ 小样限额 5 MiB。本轮另获一次独立的专业组件验证授权，限额 130 MiB，已在隔离环境使用约 98.5 MiB。该授权不沿用到后续下载或用户安装。刷新和另存需核对选中来源与摘要。
- [本机 MCP](MCP接入-5.2.3.md)可查询或配对操作。资料库、配对状态与真实样品不得交给外部测试。见[验证进度](验证报告-5.2.3.md)。
- 新交互三维模型使用 `Camera3.interactive`，正交出版对照、沿轴视图和已存相机单独保留。回归时核对开图、正交、复位及旋转前后测量值。

### 恢复验收

本机日志在 `flutter_ui/build` 内。此次主回归 `regression-449b787d6c`，兼容 `regression-5b1babe603`，组件与保护复验 `regression-be8a4d8632`。发行包、Flutter 与独立窗口日志在 `qa523-1af76742`，界面及同包重开在 `paperui523-200fn9li`。仅限本地复核，严禁提交本机原始内容。

- `paperui523-b6h3bwqw` 留有 25 个科研制图案例和自动识别练习及 26 份文件，界面与选址模式见各次核对记录。其后修改了备用窗样式、截图空白拦截和网络校验。
- `paperui523-tkcagzan` 是境内 HEAS 公开记录的实际检索、预览、保存、导入和测量回放。目录 `paperui523-2zrws_ts` 为本机参考库复查。默认透视标准视图 `observe52-crystal-igffk12_`、专家视图 `observe52-crystal-dpkl9c2f`。
- 不要把开发服务与模拟选择器的记录写作 windows-exe。原生选址、代理限制、组件离线重放和教学案例是不同验证层级。发布包复核脚本为 `tests/verify_study_reopen523.py`，需显式传入已知清单摘要。

### DeepSeek Harness 接力清单

本轮 25 个只读 Cospan 作业均在 `F:\new tool\desktop`，选择 `deepseek-official/deepseek-flash`，权限为 restricted。可在 DSH NEXT → Cospan → All 按下表定位。请求只含所需的合成数据规则、公开文献条目或可见词条，不要求读取仓库。完成状态是任务返回状态，科学验证另计。

| 短标签 | 作业 ID | 状态 | 纳入前的复核 |
| --- | --- | --- | --- |
| 523-磷光首批 | `dsh-261228044243-2ba4b9` | done | 三组合成频数，另按手算分母核对 |
| 523-分组选区 | `dsh-261228044545-b65e46` | done | 20 条微量元素练习，核对边界与缺测 |
| 523-图表边界 | `dsh-261228044546-b94514` | done | 25 条边界练习，主线校订 11 条后纳入 |
| 523-取样坐标 | `dsh-261228050612-353d76` | done | 24 条分层测点，核对投影与编号 |
| 523-色度配对 | `dsh-261228050612-ebfa6a` | done | 8 条合成颜色记录，按编号核查 |
| 523-TAS合成练习 | `dsh-261228052241-19951d` | done | 16 条合成记录，12 条区内、2 条区界、2 条图外 |
| 523-论文预分 | `dsh-261228054426-3a9a1b` | done | 首轮 4 项中第 3 项不符，弃用这轮草案 |
| 523-分图规则 | `dsh-261228054526-acadec` | done | 修正规则，复核 4 项 |
| 523-外部分类1 | `dsh-261228054603-19901a` | done | 20 条预分类，主线复核 |
| 523-外部分类2 | `dsh-261228054603-4c2d14` | done | 20 条预分类，主线复核 |
| 523-外部分类3 | `dsh-261228054604-17f626` | done | 20 条预分类，主线复核 |
| 523-英译0 | `dsh-261228063219-70cf8f` | done | 界面用语 1–10，复核术语和单位 |
| 523-英译10 | `dsh-261228063350-7a64a5` | done | 界面用语 11–65，复核术语和单位 |
| 523-英译65 | `dsh-261228063351-649c8e` | done | 界面用语 66–120，复核术语和单位 |
| 523-英译120 | `dsh-261228063702-f8c841` | done | 界面用语 121–175，复核术语和单位 |
| 523-英译175 | `dsh-261228063701-b94915` | done | 界面用语 176–230，复核术语和单位 |
| 523-英译230 | `dsh-261228063822-66b2ed` | done | 界面用语 231–285，复核术语和单位 |
| 523-英译285 | `dsh-261228063823-adc96a` | done | 界面用语 286–340，复核术语和单位 |
| 523-英译340 | `dsh-261228064021-6c01a6` | done | 界面用语 341–395，复核术语和单位 |
| 523-英译395 | `dsh-261228064021-a6ba16` | done | 界面用语 396–423，复核术语和单位 |
| 523-学习卡1 | `dsh-261228075114-3d0cad` | done | 参考库练习卡第 1 批，校订概念与限制 |
| 523-学习卡2 | `dsh-261228075222-0f9ee1` | done | 参考库练习卡第 2 批，校订概念与限制 |
| 523-学习卡3 | `dsh-261228075222-e180d5` | done | 参考库练习卡第 3 批，校订概念与限制 |
| 523-学习卡4 | `dsh-261228075223-658c5a` | done | 参考库练习卡第 4 批，校订概念与限制 |
| 523-境内源边界 | `dsh-261228084624-793bf7` | done | HEAS 检索响应合成边界 16 例 |

64 条原先归为外部依赖的任务逐条复核后，36 条涉及专业计算，15 条需实验或精修记录，13 条侧重排版。423 条翻译草稿按原次序复核，主线调整 44 条表述，另补掩码两条。原列名、原件内容及选项 ID 均保留。不得重复派发已完成批次，也不要将本表当作 25 项验收证据。

## 5.2.2 接力记录

仅在 `F:\new tool` 核对 Git 根后操作，从 desktop 工作。历史工作目录与已发布标签保留。5.2.1 源码基准为 c6fd4d8，实际 main 工作树包含跨版本未提交文件，禁止 reset、clean 和覆盖真实索引。用隔离索引基于 5.2.1 生成发布树，不纳入 tests/rst_* 里的四份用户图片。查阅[本次说明](发行说明-v5.2.2.md)及[论文制图实操](论文制图实操-v5.2.2.md)，不要重做以下部分。

- 结构的投影、遮挡、邻位与导出，中文 SC 字形、术语、工作台导航与图标、报告及论文输出已修改。位点表头为「分数坐标」跨三列，第二层 x、y、z。发布包必须来自新构建，勿复用 Release 目录的旧程序。
- 本轮主窗口与子窗口的科研图件要用实际菜单、输入框和鼠标事件走查，再只读检查保存物。脚本为 `tests/observe522_papers.py`、`tests/observe522_crystal_child.py` 和 `tests/verify_paper_figures522.py`。标准与专家模式共 26 个页面场景复测通过。另有 26 条制图和报告流程共 595 步、独立结构子窗口 5 条流程共 79 步通过。详见[核验记录](观察-v5.2.2/制图核验.json)。最终构建与发布状态以候选包核验记录和远程标签为准。
- 2026-12-27 在 desktop 通过 Cospan 只读交付脱敏标签。前三批为辅助候选，一部分未采用。余批因余额不足未完成。核心复核与集成由 Codex 承担。下表工作区均为 `F:\new tool\desktop`，勿发送真实样品或凭据。

| 标签 | Job ID | 状态 |
|---|---|---|
| 522-测角首批 | dsh-261227012428-3d8323 | done |
| 522-结构1 | dsh-261227012751-d73e4e | done |
| 522-宝石1 | dsh-261227012752-c52772 | done |
| 522-光谱1 | dsh-261227013348-d1076f | error / Insufficient Balance |
| 522-表图1 | dsh-261227013349-23bebc | error / Insufficient Balance |
| 522-引导1 | dsh-261227013402-00526a | error / Insufficient Balance |
| 522-引导3 | dsh-261227013403-aa71dd | error / Insufficient Balance |
| 522-工作流1 | dsh-261227013416-6910e4 | error / Insufficient Balance |
| 522-常规1 | dsh-261227013417-458718 | error / Insufficient Balance |

## 两边通用的接手规则

一次只让一个工具写文件。先等另一端停止任务，使用 Windows PowerShell，执行以下只读核对。

~~~powershell
Set-Location -LiteralPath 'F:\new tool'
if ((git rev-parse --show-toplevel) -ne 'F:/new tool') { throw '源码目录不符，停止写入' }
git branch --show-current
git rev-parse HEAD
git -c core.quotePath=false status --short --untracked-files=all
Set-Location -LiteralPath 'F:\new tool\desktop'
git diff --check
~~~

所有开发、测试均限上述仓库。禁止到 F:\csv 或安装目录操作。保留已有未提交和未跟踪文件，禁止 reset、clean、覆盖式恢复、自动提交、推送、部署。不要访问密钥、个人资料或真实科研数据，不打包上传仓库。使用合成数据。DeepSeek 使用 deepseek-official/deepseek-flash，不改全局配置。以当前工作树和本文件最后一条交接为准，发现冲突先查差异。

目标是完成 desktop/docs/晶体学与宝石学升级计划.md 的 UI、科研、易用性各项。先按需看 docs/升级实施记录.md 末尾和 docs/API.md 对应小节。先补功能，每批仅做相关核对。按最新约定，大版本功能齐备后统一发布，小版本集中回归、修补和微调。节约额度，避免扫描全仓、重复已完成任务或读取整段日志。

## 2026-12-15 Codex → DSH

分支 main，HEAD d3f43154a71196033ff6ce6741fdf4ce753fe457。此文件创建前 60 个改动文件已在本机留存快照。快照路径为 F:\new tool\.git\local-handoff\before-dsh-d3f4315.zip，包含相对仓库根的文件和 checkpoint.json 哈希清单，仅供本地核对，未包含完整仓库。不要将快照解压到工作树，不要发送给模型。切回 Codex 时直接继续当前工作树。

已有峰表、拟合、残差、CIF、出版包和宝石观察。工作树已扩展列映射、批次导出、对照、参考谱、归档、输出历史、基线比较、U3 排版及 U2 拟合拖选。U3 通过 3 项后端与 4 项 Flutter 检查，U2 通过 1 项后端与 4 项 Flutter 检查。未做全量回归。不要重写。

### 优先接续 E2 示例步骤导航

本次切换发生在后端初步实现之后，尚未接 Flutter。先读以下文件相关函数。

- workbench/tutorial.py 已有三种合成项目，create 新建，handle 的 start 按 kind 继续最近一次或新建，step 按 project 写入整数 1–3。progress 返回 project、result、asset、kind、step、exported。exported 从关联的 publication 输出记录推导，表示曾导出。旧示例仍能看历史，不能根据项目名称推断教学身份。
- server/routes_desktop.py 已接 POST /api/desktop/project/tutorial 和 GET /api/desktop/project?id=... 的可选 tutorial。workbench/store.py 新增 tutorials 表，workbench/archive.py 备份 schema 3，保留读 1、2。旧测试 test_research_workflow.ResearchWorkflow.test_guides_backup_and_stats 通过，未直接验证新增 start、step、exported 和旧备份迁移。
- flutter_ui/lib/ui/projects.dart 目前 _tutorial 仍直接新建并打开终态。改为默认 action=start，另保留明确的新建入口。按返回的 project 刷新。步骤 1 定位原件和测量条件，2 用 _readResult 复核指定结果，3 打开该结果的出版预览。提供上一步、下一步、退出、继续。切换项目隔离状态，失败可重试。只在用户明确操作后导出。取消不算完成。成功后刷新 exported，不能把其他结果的导出算在当前教学任务上。
- flutter_ui/lib/main.dart 的空白画布和 _commands() 增加三条接手入口与中文检索词。通过 ProjectsDialog 可选参数传 kind。说明拉曼合成双峰 464/608 cm⁻¹，CIF 与实测 XRD 比对教学实际使用人为偏移 +0.08° 的合成谱，宝石相对密度三次模拟读数 2.65、2.64、2.66。避免把示例当真实测量或鉴定结论。
- 先补后端针对性用例，覆盖重开不重复创建、三种项目隔离、非法步骤、备份还原、导出关联。Flutter 用假 API 核对退出继续和取消。补 docs/API.md 和 docs/升级实施记录.md。其余蓝图按实际工作树复核，真实样品、干净机、打印和专业人员验收不能宣称完成。

### 可复用检查命令

从 desktop 目录启动。按本次改动选用，单独指定新增测试文件。临时数据只用仓库内测试目录。

~~~powershell
$env:TEMP=$env:TMP=$env:CRYSTAL_DATA_ROOT=$env:PYTHONPATH=(Resolve-Path tests).Path
python3.15 -B -m unittest test_research_workflow.ResearchWorkflow.test_guides_backup_and_stats
Set-Location flutter_ui
& F:\toolchains\flutter\bin\dart.bat analyze lib/ui/projects.dart
& F:\toolchains\flutter\bin\flutter.bat test --no-pub --reporter expanded test/sample_browser_test.dart
git diff --check
~~~

## 每次换手前追加，保留上文

停止新增功能，等本端启动的写入和测试结束。记录日期、交接方向、HEAD、实际改动文件（含未跟踪）、关键行为或接口、执行过的检查及真实结果、未验证项、失败原因、下一项具体入口。不要只写“已完成”。更新后停止写入，提醒用户可以切换。切回后接手端独立核对上次改动，不整批重做。

## 最新进度 · 2026-12-15 Codex 继续开发，接手时优先看此处

之前列出的 E2 前端接入和进度测试现已完成，勿按旧待办重写。main / d3f4315，仍未提交。后端沿用前述四文件。此轮更新 flutter_ui/lib/main.dart、flutter_ui/lib/ui/projects.dart，增加首页与搜索入口、三步引导、锁定教学结果的预览、退出继续及 E4 术语卡。新增 tests/test_tutorial_progress.py 和 flutter_ui/test/tutorial_test.dart。更新 docs/API.md、docs/升级实施记录.md 和此文件。原快照早于这些改动，以实时源码为准。

已通过 python3.15 -B -m unittest test_tutorial_progress 和 flutter test --no-pub --reporter expanded test/tutorial_test.dart。覆盖三类进度隔离、重开、导出关联、旧备份兼容、Flutter 退出继续和预览取消。主界面原有静态警告尚在。未做全量回归、真实用户、Windows 干净机或打印验收。

接续建议优先 R4。workbench/analysis.py diffraction 已有模拟、峰位对齐和反射表，尚无明确网格、强度比例、背景策略的 XRD 差值。先查看 workbench/publication.py 及 flutter_ui/lib/ui/peak_review.dart，目前残差绘制针对分峰，注意与 hkl 刻线共存。只在明确方法时生成，保留旧结果，禁止把差值解释为精修或定量。下一次交接继续在末尾追加。

## 2026-12-15 · DSH 继续开发（最新，优先看这里）

分支 main，HEAD d3f43154a71196033ff6ce6741fdf4ce753fe457，仍未提交、未推送、未部署。接手时先用只读命令复核根目录与工作树；工作树里的旧改动全部保留，快照早于当前源码，不能拿来覆盖或解压。

本轮先独立复核 E2 已完成状态（未重写）：`test_tutorial_progress` 1 项、`tutorial_test.dart` 1 项及 `peak_review_test.dart` 2 项均通过。然后补齐 R4 的显式 XRD 差值图。按实时源码与实施记录，蓝图中未再发现其他有明确缺失的功能；剩余主要是集中回归、实机/洁净环境、DPI、打印和真实专业验收，不能宣称完成。

### 本轮实际改动

- 既有未跟踪/已改文件的增量修改：workbench/analysis.py（diffraction 写回 alignment_shift/alignment_scale；新增 diffraction_difference）、workbench/store.py（从 compare 派生 difference，允许沿 difference 父链复算）、workbench/app.py（LABELS 增加 difference）、workbench/publication.py（三层主图/hkl/差值面板，图注含 metrics）、flutter_ui/lib/ui/peak_review.dart（hkl 与差值面板共存及动态标签）、flutter_ui/lib/ui/projects.dart（差值入口、方法标签、提示与调用）。
- 新增：tests/test_xrd_difference.py、flutter_ui/test/xrd_difference_test.dart、flutter_ui/lib/ui/xrd_difference_dialog.dart。
- 更新 docs/API.md「XRD 显式差值图」、docs/升级实施记录.md 本轮条目与本文件。

### 行为与接口

- 只有已保存的 `compare` 结果显示「生成 XRD 差值图」；对话框必须明确选择并提交：grid（实测采样网格 `/` 均匀网格 + 0.005–5° grid_step，最多 20,000 点）、scale_mode（none / least_squares / manual + 正 intensity_scale，10⁻⁶–10⁶）、background（none / linear_endpoints）。后端缺项或非法值返回错误，不写入结果。
- 计算顺序：统一网格 → 扣背景 → 应用强度比例 → 实测减模拟。新 `difference` 记录保留旧 `compare` 和更早 `difference`，`provenance.parent` 指向直接父记录、`data.difference.source_result` 指向原始 compare；以 difference 为父复算会沿父链找到 compare。实现可在 store.py 的 `calculate` 分支和 analysis.py 的 `diffraction_difference` 查阅。
- `difference` 保留反射表 hkl 行、实测/对齐模拟曲线、`residual`（标签「差值 · 实测 − 模拟」）和 `difference` 元数据；摘要/警告/界面/图注均禁止把它解释为精修、相含量或定量。出版图 85/300 与 180/600 已验证同时有三层。`compare` 参数会保存零点修正对齐值，图注加入 metrics。

### 已执行检查（真实结果）

- `python3.15 -B -m unittest test_xrd_difference test_tutorial_progress -v`：5 项通过（4 项差值 + 1 项 E2 进度），合成数据，包含缺项/非法选项、网格、三种比例、背景、重开、多层派生、出版两层宽度。
- `flutter test --no-pub --reporter expanded test/xrd_difference_test.dart test/tutorial_test.dart test/peak_review_test.dart`：7 项通过。
- `dart analyze lib/ui/xrd_difference_dialog.dart`：0 error / 0 warning，仅有项目共有的 `package:flutter/material.dart` 弃用 info（Flutter 3.47 建议 material_ui）。

本轮完成功能后做了合成数据集中回归：上述 16 个新增工作台测试模块加 `test_publication` 共 43 项 Python 测试通过（`python3.15 -B -m unittest ...`，约 58.5 s）；另 `test_curve_import` 7 项与 `test_peak_quality` 3 项通过，总计 53 项 Python 测试通过。`flutter test --no-pub` 全套 147 项通过。`dart analyze lib/ui/xrd_difference_dialog.dart lib/ui/peak_review.dart lib/ui/projects.dart` 只报 3 条共有的 material.dart 弃用 info，无 error/warning；`git diff --check` 清洁，测试临时目录无残留。未运行涉及历史外部库/真实样品的旧套件。

### 未验证 / 下一入口

- 不做真实样品、密钥或令牌读取。未做 Windows 实机布局/100–250% 缩放、独立干净机、打印灰度、真实专家复核，也未跑完整历史回归。合成数据功能回归已完成并通过；若继续功能开发，先按 docs/晶体学与宝石学升级计划.md 和 docs/升级实施记录.md 核对是否还有可观测缺口，不要重做 E2/R4。
- 测试临时目录 desktop/tests/.tmp 已清空并移除；正式改动未提交。

## 2026-12-15 · DSH 全功能测试（最新，优先看这里）

分支 main，HEAD d3f43154a71196033ff6ce6741fdf4ce753fe457，仍未提交、未推送、未部署。仅使用合成数据、合成 CIF 与隔离临时目录，未读取密钥、令牌或真实研究数据。

本轮实际结果：

- 新增 `tests/test_desktop_http_e2e.py`（当前源码启动 `server_main.py` + 临时 token + 隔离数据根，3 个 HTTP 端到端场景），覆盖认证、项目、导入质检/问题导出、原始预览、找峰/复算/拟合/基线/拟合源、发布预览与包、导出历史校验、模板批次与导出、备份恢复诊断、教学 XRD/Raman/Gem 进度与导出关联、XRD 显式差值/复算、宝石统计与 UV–Vis 吸光度。
- Python：20 个模块共 **56 项通过**（`test_desktop_http_e2e` + 既有合成数据功能/基础套件，66.641 s）；Flutter：`flutter test --no-pub` **147 项通过**。
- 修正 `packaging/smoke_desktop.py` 的过期“九份附件”断言，改为必要附件集合检查，并加入 `difference` 场景；修正新增测试的 `HTTPError` 资源释放。
- 用当前工作树重建独立本地测试包：`F:/new tool/_desktop_build/全功能测试版-20261215/晶体数据处理工具.exe`。未覆盖旧包，未部署。该测试包引擎冒烟 **51/51 通过**；实际启动入口后确认主窗口与 `CrystalServer` 进程存在、标题正确，随后只结束本次测试启动的进程。旧入口 `_desktop_build/本地验证版-研究工作台` 仍是早于 12-15 改动的旧包。
- `dart analyze lib/ui/xrd_difference_dialog.dart lib/ui/peak_review.dart lib/ui/projects.dart test/xrd_difference_test.dart`：仅 4 条共有 material.dart 弃用 info，0 error/warning；`git diff --check` 无输出。
- 详细覆盖矩阵和未覆盖项见 `docs/全功能测试报告-2026-12-15.md`。仍未做真实专业样品/独立参考复核、干净机断网、DPI 缩放实机、打印灰度与 5+5 用户验收；全部 101 个历史 Python 测试文件未逐一运行（部分依赖旧外部库/真实数据），不能据此宣称计划签署完成。

## 2026-12-15 · 徽章图标与 Logo 接入（最新）

用户提供“蓝白几何莲花徽章”作为本工具图标和 Logo。已保存原始透明底 PNG 到 `desktop/assets/logo.png`（1254×1254）。`desktop/assets/make_icon.py` 已改为以 `logo.png` 为唯一来源生成：`assets/icon.png`（512）、`assets/icon.ico`（16/24/32/48/64/128/256）、`assets/icon_64.b64`、`flutter_ui/assets/logo.png`、`flutter_ui/windows/runner/resources/app_icon.ico`、`webui/assets/icon.png`。

- Flutter 顶栏、欢迎页、加载页改用徽章 Logo（`flutter_ui/assets/logo.png`，已加入 `pubspec.yaml`）；README 头部展示；Web 页顶栏用 `assets/icon.png`；`packaging/server.spec` 为后端引擎 exe 设置同一图标；`assets/embed_icon.py` 修正路径并支持替换已有的 `_APP_ICON_B64`，`desktop/jws2csv.py` 的经典窗口内嵌图标已由新徽章更新（已验证 64px 数据与 `assets/icon_64.b64` 一致）。
- 新增 `flutter_ui/test/branding_test.dart`：资源加载与顶栏/欢迎页展示通过。Flutter 全套测试更新为 **149 项通过**；未重新跑 Python 全套（图标资源变动不触及后端逻辑，`py_compile` 通过）。
- 已重建独立徽章测试包：`F:/new tool/_desktop_build/徽章版-20261215/晶体数据处理工具.exe`。引擎冒烟 **51/51 通过**；主程序与 `CrystalServer.exe` 资源中提取的图标均为徽章；测试包入口可启动，窗口标题为“晶体数据处理工具”。旧包 `_desktop_build/本地验证版-研究工作台`、`_desktop_build/全功能测试版-20261215` 未覆盖，仍是旧图标。
- 仍未完成真实专业样品、洁净机/打印/DPI 和真人用户验收；未提交、未推送、未部署，未读取真实研究数据。

## 2026-12-15 · v4.1 发布（最新，已推送）

用户已明确授权发布、上传源码并把仓库易名为当前工具英文名 `Crystal Data Toolkit`，仓库 slug 统一为 `crystal-data-toolkit`。此前“不提交、不推送”的开发阶段约束已被这次直接授权覆盖。

- GitHub：仓库已原地改名为 `https://github.com/qdTXTbp/crystal-data-toolkit`，旧 v3.0 历史合并保留；`main` 已推送提交 `174742f`（先提交 `60f71a4` 包含全部功能、测试、徽章、打包脚本与 README），标签 `v4.1` 已推送。
- CNB：OpenAPI 不提供改名且根组规则禁止删除旧仓库；已新建活跃仓库 `https://cnb.cool/qdTXTbp/crystal-data-toolkit`，推送相同 main、全部历史标签和 v4.1 标签；旧 `qdTXTbp/raman-spectrum-toolkit` 已归档、描述改为迁移地址，旧仓库本地 git 镜像备份在 `_desktop_build/cnb-old-repo-backup.git`。旧 CNB 仓库若需彻底移除，必须在 CNB 网页端由账号用户手动删除（API 删除返回 412）。
- Release v4.1 在双平台均已创建并上传两件附件：`CrystalDataToolkit-v4.1-windows-setup.exe`（65,311,604 字节，SHA-256 `9079db43643cc7e815541ffefa3883e9969cb0dd62d4f10460d291720655f8c0`）与 `CrystalDataToolkit-v4.1-windows-portable.zip`（91,551,637 字节，SHA-256 `64814456500ba94d31e7d73f55fb0db2f5d8e0ea4c8a0221245b9bba93f72097`）。
  - GitHub：`https://github.com/qdTXTbp/crystal-data-toolkit/releases/tag/v4.1`
  - CNB：`https://cnb.cool/qdTXTbp/crystal-data-toolkit/-/releases`
- 安装包由 `desktop/packaging/installer.iss`（Inno Setup 6）构建，中文向导、默认用户目录安装；已在隔离目录实测静默安装、启动主窗口与卸载清理。绿色包解压后运行 `CrystalDataToolkit/晶体数据处理工具.exe`。两包均未签名，Windows 可能提示未知发布者。
- 两平台 Release 附件 HEAD 均返回 200 且 Content-Length 与本地文件一致；CNB 资产 API 的 SHA-256 与本地完全一致；GitHub 上传状态为 uploaded。发布提交 `174742f` 包含全部代码、测试、品牌与 README，`v4.1` 标签指向该提交；本次发布记录作为其后的纯文档提交追加到 main，不移动 v4.1 标签。

## 2026-12-17 · DSH → Codex 阶段交还（最终接手先读这里）

### 交还时状态

- 仓库根 `F:/new tool`，分支 `main`，HEAD `cdd937c17bff7f941a47bca4ddc9e4c287c572b2`；两个远端 `origin/main` 与 `cnb/main` 在交还前均指向该提交。
- `v4.1` 标签指向发布提交 `174742f`（包含全部代码、测试、品牌、README 与发布文档）；之后 `71cded6` 仅补发布记录，`cdd937c` 仅把旧发布脚本的 User-Agent 改为新仓库名。
- 本次交还按用户要求**不新增提交、不新增推送**。相对 HEAD，工作树仅本文件 `desktop/docs/HANDOFF.md` 有未提交修改；其余源码、测试、发布内容已存在于交还前的提交中。交还后停止写入。
- 远端：`origin https://github.com/qdTXTbp/crystal-data-toolkit.git`，`cnb https://cnb.cool/qdTXTbp/crystal-data-toolkit.git`。GitHub 原地改名（旧 v3.0 历史已合并保留）；CNB 旧 `qdTXTbp/raman-spectrum-toolkit` 已归档并标明迁移，新 `crystal-data-toolkit` 为活跃仓库。

### 本阶段全部改动

1. **保留并入库既有工作台升级**：Codex 之前完成并在工作树中的 U1–U4、R1–R3、R5、R6、E1–E4 功能全部保留，没有重做；包括样品/测点/测次导航、列映射与质检、拟合/基线/残差、CIF/XRD、宝石观察、出版排版、跨样品对照、模板批次、备份恢复、术语卡与教学步骤。
2. **补齐 R4 显式 XRD 差值图**：
   - `workbench/analysis.py` 新增 `diffraction_difference`：必须先给出 grid（measured/uniform + grid_step）、scale_mode（none/least_squares/manual + intensity_scale）、background（none/linear_endpoints）；固定顺序为统一网格 → 背景 → 比例 → 实测减模拟；差值只用于目视比较，不输出精修/定量结论。
   - `workbench/store.py` 支持由 `compare` 派生 `difference`，并沿 difference 父链找到原始 compare 进行复算；旧结果不改。`workbench/app.py` 增加 `difference` 标签；`workbench/publication.py` 支持主图 + hkl 刻线 + 差值三层，图注含 metrics 与 caveat；比对参数记录 `alignment_shift` / `alignment_scale`。
   - Flutter 新增 `flutter_ui/lib/ui/xrd_difference_dialog.dart`，比较结果上提供“生成 XRD 差值图”；`projects.dart`、`peak_review.dart` 接入状态与参数，峰图中 hkl 刻线和差值共存；`main.dart` 等已有修改保留。
3. **全功能测试资产**：新增 `tests/test_xrd_difference.py`、`flutter_ui/test/xrd_difference_test.dart`；新增真实启动源码后端的 `tests/test_desktop_http_e2e.py`（认证、导入/问题、全分析链、发布包、导出历史、批次、备份恢复、三类教学/差值/宝石/吸光度等 HTTP 端到端）。修正 `tests/test_research_workflow.py` 等既有功能套件并入回归。
4. **测试基础设施修正**：`packaging/smoke_desktop.py` 过期“九份附件”计数改为必要附件集合；补入显式差值场景；`check` 辅助函数支持 detail。新增 `tests/test_desktop_http_e2e.py` 的 HTTPError 显式关闭。
5. **徽章品牌**：以用户提供的 1254×1254 透明底“蓝白几何莲花徽章”为唯一来源 `desktop/assets/logo.png`；`desktop/assets/make_icon.py` 改为从 logo 生成 `assets/icon.png`（512）、`icon.ico`（16–256 七档）、`icon_64.b64`、`flutter_ui/assets/logo.png`、Windows Runner `app_icon.ico`、`webui/assets/icon.png`；`embed_icon.py` 修正相对路径并支持更新已有 `_APP_ICON_B64`，经典窗口内嵌图标同步。Flutter 顶栏/欢迎页/加载页、Web 顶栏、README 头部使用该徽章；`packaging/server.spec` 设置 exe 图标。
6. **发布与打包**：README 更新英文名 `Crystal Data Toolkit`、GitHub/CNB Releases 下载与安装说明；新增 `desktop/packaging/installer.iss`（Inno Setup 6，简体中文语言文件 `ChineseSimplified.isl`）、发布脚本 User-Agent 更新；本地产物在 `_desktop_build/release-v4.1/`，含绿色目录 `CrystalDataToolkit/`、安装包和绿色 ZIP。
7. **文档**：更新 `docs/API.md`（XRD 显式差值图等）、`docs/升级实施记录.md`、`docs/全功能测试报告-2026-12-15.md` 与本文件。

### 已执行测试与真实结果

- Python：在 `desktop` 下以合成数据和隔离临时目录运行 20 个模块，**56 项通过**（`Ran 56 tests in 66.641s, OK`）。含 `test_xrd_difference`、`test_tutorial_progress`、`test_desktop_http_e2e`、`test_baseline_comparison`、`test_batch_mapping`、`test_batch_publication`、`test_column_roles`、`test_crystal_views`、`test_fit_source`、`test_import_issues`、`test_output_history`、`test_project_source`、`test_reference`、`test_result_tables`、`test_research_workflow`、`test_spectral_views`、`test_workspace_archive`、`test_publication`、`test_curve_import`、`test_peak_quality`。
- Flutter：`flutter test --no-pub` 最终 **149 项全部通过**（含新增 `branding_test.dart` 2 项与 `xrd_difference_test.dart` 4 项）。
- 打包冒烟：以当前源码重建的 `_desktop_build/徽章版-20261215` 运行 `packaging/smoke_desktop.py`，**51/51 通过**（新增显式 XRD 差值项，包含附件集合检查）。
- 安装包：`CrystalDataToolkit-v4.1-windows-setup.exe` 在隔离目录实测静默安装成功、组件齐全、安装后的窗口与 `CrystalServer` 可启动、卸载后目录清理；未做真实用户的交互式向导验收。
- 静态检查：`git diff --check` 通过；新增/独立界面文件（`xrd_difference_dialog.dart`、`peak_review.dart`、`projects.dart`、`xrd_difference_test.dart` 等）`dart analyze` 仅有 `material.dart` 弃用 info；`main.dart` 保留原有的 5 条 warning（unused/dead code 等，非本阶段引入），未清理。
- 发布校验：GitHub Release 附件为 `uploaded` 且大小一致；CNB Release 为最新且资产的 SHA-256 与本地一致；两平台下载链接 HEAD 返回 200，Content-Length 分别 65,311,604 与 91,551,637 字节。

### 已发布产物

- GitHub：`https://github.com/qdTXTbp/crystal-data-toolkit`；Release `https://github.com/qdTXTbp/crystal-data-toolkit/releases/tag/v4.1`。
- CNB：`https://cnb.cool/qdTXTbp/crystal-data-toolkit`；Release `https://cnb.cool/qdTXTbp/crystal-data-toolkit/-/releases`。
- 两平台附件名：`CrystalDataToolkit-v4.1-windows-setup.exe`（SHA-256 `9079db43643cc7e815541ffefa3883e9969cb0dd62d4f10460d291720655f8c0`）与 `CrystalDataToolkit-v4.1-windows-portable.zip`（SHA-256 `64814456500ba94d31e7d73f55fb0db2f5d8e0ea4c8a0221245b9bba93f72097`）。未签名，Windows 可能提示未知发布者。

### 未完成事项与已知问题

- 未做真实专业样品/独立参考值/两位专业人员复核；所有数值回归均来自合成数据或仓库附带的合成教学样例，不能当作真实鉴定准确率或许可验收。
- 未在未装 Python/Flutter 的独立纯净 Windows 机器断网验收；未做 1280×720、1920×1080、4K 与 100%/150%/250% 缩放的实机布局与键盘可达性、纸面打印/灰度辨识、5+5 用户任务验收。
- 未运行全部 101 个历史 Python 测试文件（部分依赖旧版外部库或真实数据）；本轮跑的是 20 个功能/基础模块 56 项，加全套 Flutter 149 项。
- `desktop/flutter_ui/pubspec.yaml` 版本仍是 `0.1.0`，与产品内部 `_MANUAL_VERSION = 4.1` 和发布标签 `v4.1` 不一致；如继续发布，应先决定是否统一版本来源。
- CNB 旧仓库 `qdTXTbp/raman-spectrum-toolkit` 未能通过 API 删除（根组规则 412），已归档并标注迁移；新 CNB 仓库只重建了 v4.1 Release 与全部 Git 标签，v2.6–v3.0 的旧 Release 对象/历史附件仍可从 GitHub 或归档的旧 CNB 仓库查到，旧 CNB 彻底删除需账号用户网页端操作。旧 CNB Git 历史备份在 `_desktop_build/cnb-old-repo-backup.git`。
- `main.dart` 既有 5 条 analyzer warning 未处理；旧测试包 `_desktop_build/本地验证版-研究工作台`、`_desktop_build/全功能测试版-20261215` 及根 `DesktopRelease` 仍是旧图标/旧代码，不要拿它们代替 `徽章版-20261215` 或 Release v4.1 资产。
- 当前工作树未提交的只有这份 HANDOFF 更新；后续若修改源码，请在用户授权范围内提交并推送，不要移动已发布的 `v4.1` 标签，必要时以新版本标签发布。

### 下一步任务（按优先级）

1. 独立复核本文件末尾状态、`git status`、远端 `main`/`v4.1` 与 Release 资产；确认未提交项仅 HANDOFF。
2. 视用户要求从 CNB 网页删除已归档旧仓库；不把 API 412 当作删除成功。
3. 处理版本号不一致与既有 analyzer warnings（若用户要求），再按验收清单补：纯净机断网安装、DPI/缩放实机、打印灰度、真实样品/专业复核、用户任务研究。
4. 若再发版：按 `desktop/packaging` 的现有脚本重建 Flutter/后端，更新 `_desktop_build/release-v4.1` 之外的新版本目录，运行冒烟/安装/卸载与安全测试；创建新标签和新 Release，不覆盖 v4.1 资产。

### 重建要点

- Flutter：`F:/toolchains/flutter/bin/flutter.bat build windows --release --no-pub --dart-define=API_BASE=__AUTO__`（在 `desktop/flutter_ui`）。
- 后端：在 `desktop`：`python3.15 -B -m PyInstaller packaging/server.spec --noconfirm --distpath <新目录> --workpath <新目录>`。
- 发布目录用 `desktop/packaging/publish_desktop.ps1 -Engine <CrystalServer目录> -Output <新目录>`，随后把 `README.md`、`desktop/使用说明.txt`、`desktop/User_Guide.txt` 放入包根；绿色 ZIP 与安装包流程见 `installer.iss` 和 `_desktop_build/release-v4.1`。
- 发布凭证不在仓库内；不要再读取或回显令牌。

## 2026-12-17 · Codex 接回

接手时 HEAD cdd937c，只有本文件有未提交更新。两端 main 与 v4.1 对应提交已核对，GitHub 附件名称、大小和 uploaded 状态一致。CNB Release 接口匿名访问 401，未读取凭证，未复验附件哈希。保留交还记录，未提交、推送、打包、改标签或处理远端仓库。

已修改 workbench/analysis.py、workbench/publication.py、flutter_ui/lib/ui/xrd_difference_dialog.dart、tests/test_xrd_difference.py，修复长谱公共网格保存并新增 difference.csv。flutter_ui/lib/main.dart、lib/ui/desktop_shell.dart、test/branding_test.dart 接入实际空白欢迎页教学入口，flutter_ui/pubspec.yaml 与产品版本对齐。另更新 docs/API.md、升级实施记录.md。工作树为最新状态。

python3.15 -B -m unittest test_xrd_difference 通过 5 项。flutter test --no-pub 指定 xrd_difference_test.dart、branding_test.dart、tutorial_test.dart 通过 8 项。Dart 静态分析无错误，main.dart 原有 5 条警告仍在。尚未做全量回归和打包验证。后续重点核对 15 万点实测网格的保存、重开和绘图性能，及蓝图 R4 独立反射基准。旧抽稀记录需从原比对重新派生才能获得完整逐点文件。

## 2026-12-17 · Codex 连续升级 v4.2 → v5.0 首批

用户已确认连续开发，阶段不等待试用，GSAS-II 和 AI 为可选接入。核心离线可用，外发研究数据逐次确认。仓库仍在 main cdd937c，保留前面所有本地修改，禁止提交、推送和发布。当前未切产品版本。

v4.2 工作树新增 workbench/documents.py、tables.py、word_table.py，Flutter ui/documents.dart、sheet_editor.dart、sheet_plot.dart。接入 projects、publication、routes_desktop、store、server.spec。新增 test_desktop_documents.py 和 documents_test.dart，扩展 tutorial_test.dart、test_batch_publication.py。具体入口和接口见同目录实施记录及 API 末尾。注意未跟踪文件。

专项 Python 6 项通过（test_desktop_documents、test_batch_publication.BatchPublication 的 test_optional_attachments 与 test_rules），Flutter 9 项通过（documents、tutorial、sample_browser、batch_publication）。改动的 6 个 Dart 文件分析只有 material 弃用提示。尚未完整回归、打包、实机和独立基准验收。

下一步继续 v4.2。普通表目前以全表传输和本机草稿为主，公式为快照，联动图只支持单 X 单 Y。优先做分块与增量存储、公式依赖及待重算、有效数字和误差列、图形属性与多子图编辑。随后 v4.3 光谱处理和约束拟合，v4.4 晶体与宝石学，v5.0 工作流、可选助手及扩展、报告，最后集中回归打包。不得将此阶段标为 v5.0 完成。

## 2026-12-17 · v4.2 第二批联动与出版

本次仍在 F:\new tool\desktop 原工作树，未提交或发布。上一条记录中的快照公式和单 Y 限制已更新。workbench/tables.py 新增按依赖重算、循环检测、派生表制图制表。store.py、app.py、publication.py 注册 sheet_plot / sheet_table 和误差棒、对数轴渲染。Flutter 的 sheet_editor、sheet_plot、projects、documents、publication 接入联动公式、有效数字、多 Y、样式及结果预览。接口见 docs/API.md 末尾。

专项核对 test_desktop_documents 6 项及 Flutter documents、tutorial、sample_browser、batch_publication 共 10 项通过。相关 Dart 静态检查只有 material 弃用提示。未跑全量回归。旧公式需主动修改后才联动，草稿仍全表传输，当前只做同单位共轴。下一批优先多子图排版与统一图形定义、双轴和局部放大、分块传输。继续按计划进入 v4.3、v4.4、v5.0，不用等确认，持续追加交接。

## 2026-12-17 · v4.2 第三批多子图与双轴

仍在 F:\new tool\desktop，保留未提交修改，未提交、推送、部署或覆盖发布产物。新增 workbench/figures.py、flutter_ui/lib/ui/figure_panels.dart，修改 publication.py、outputs.py、routes_desktop.py、projects、output_history 和 preset_buttons。已接入多结果拼版、复用版式、导出和历史回查。tables.py、sheet_editor、sheet_plot 增加右Y及两侧独立刻度，单侧单位约束不变。API.md 末尾有请求示例。

Cospan 任务 dsh-261217055237-35f05d，短标签 fig42-rect，工作区 F:\new tool\desktop，deepseek-official/deepseek-flash，restricted 只读，done。仅派发矩形合成规则，返回 8 组 JSON，脚本检查数量、类型、几何真值后纳入 tests/figure_rects.json，8/8 通过。无研究数据或凭据。

最近专项检查 Python test_figure_panels、test_desktop_documents、test_batch_publication.BatchPublication.test_optional_attachments 共 13 项通过；另核对过 test_xrd_difference 的单图出版测试。Flutter figure_panels、documents、batch_publication 共 10 项通过，8 个 Dart 文件静态检查仅有 Material 导入弃用提示。已看双图合成预览，核对 SVG/PDF 宽度、300/600 dpi 像素、跨项目隔离、版本与包哈希、右轴误差和定位。未全量回归、未测试实际打印、复杂结构或长文本在窄版的视觉适配。下一步接续 v4.2 局部放大、断轴、图形标注及分块传输，后续继续 v4.3、v4.4、v5.0，最后统一验证、微调及打包。

## 2026-12-17 · v4.2 第四批图形标注与分块传输

F:\new tool\desktop 原工作树继续，未提交或发布。workbench/plot_marks.py、tables.py、publication.py 与 Flutter plot_marks、sheet_plot、sheet_editor 接入原始坐标参考线、阴影、箭头、左轴局部放大、X 断轴。workbench/sheet_pages.py 与 Flutter sheet_transfer 负责分块读取、差异块上传和公式分块回传，表格草稿以 revision 避免并发覆盖。协议见 API.md 末尾。

DeepSeek 批次 fig42-marks，dsh-261217060234-baf19b，工作区 F:\new tool\desktop，deepseek-official/deepseek-flash，restricted 只读，done。只给合成规则，10/10 组 JSON 经检查后纳入 tests/plot_mark_cases.json。Cospan 提示运行期间新增 workbench/plot_marks.py，该文件由本轮 Codex 同步编写。

Python 专项 test_plot_marks、test_sheet_pages、test_desktop_documents、test_figure_panels 共 17 项通过。Flutter plot_marks、sheet_transfer、documents、figure_panels 共 10 项通过。Dart 静态检查仅 Material 导入弃用信息。另运行 python3.15 -B tests/verify_sheet_wire.py F:\toolchains\flutter\bin\cache\dart-sdk\bin\dart.exe，10 万行真实本机接口联调通过。已查看合成图，未做全量回归及打印实测。

范围限制见升级实施记录。当前每图最多一处 X 断轴和一个放大窗口，标注入口在派生表编辑器。下一步继续 v4.2 轴刻度和线型、跨图共享范围、热图等专业图形及工作台剩余交互，随后推进 v4.3 光谱、v4.4 晶体宝石、v5.0 工作流。保持原开发约束。

## 2026-12-17 · v4.2 第五批专业图形

F:\new tool\desktop 原工作树。workbench/grid_plots.py 与 flutter_ui/lib/ui/grid_plot.dart 新增 sheet_grid，接入 store、app、publication、projects 和打包依赖。旧版 charts.py 热图和瀑布入口保留。tables、plot_marks、sheet_editor、sheet_plot 增加刻度、线型、不透明度和点形状。figures、routes_desktop、figure_panels 支持共享横轴或左轴及同步范围。API.md 末尾说明限制。

DeepSeek 只读 restricted 任务 fig42-grid，ID dsh-261217061507-a64791，工作区 F:\new tool\desktop，deepseek-official/deepseek-flash，done。24 条合成测点逐行核对坐标唯一性、真值与缺失位置后纳入 tests/xyz_grid.json。未发送真实数据。

专项 Python test_grid_plots、test_figure_panels、test_plot_marks、test_desktop_documents 合计 19 项通过，Flutter grid_plot、figure_panels、plot_marks、documents 合计 11 项通过。已检查四图拼版实际输出，Dart 相关文件静态检查只有 Material 弃用提示，git diff --check 通过。未全量回归或打包，未提交推送。下一批优先补 v4.2 论文制表（多样品合并表、括号不确定度与三线表编辑）、工作台剩余交互，再进入 v4.3 预处理与约束拟合。保持 v4.4、v5.0、最终验证及交付完整目标。

## 2026-12-17 · v4.2 第六批论文制表

在 F:\new tool\desktop 的 workbench/paper_tables.py、tablekit.py、flutter_ui/lib/ui/paper_table.dart 及项目、出版、结果追踪和路由完成多来源三线表。API.md 已记录预览、归档、导出及版面限制。可从论文表跳回来源，清单保留原件哈希。合表仅按顺序追加，不判定对应峰。

Cospan fig42-su，dsh-261217062611-8782df，工作区 F:\new tool\desktop，restricted 只读 deepseek-official/deepseek-flash，done。只发合成规则，10/10 个舍入样例核验后纳入 tests/uncertainty_cases.json。任务期间报告的 tablekit.py 改动为 Codex 同步开发所致。

专项 Python 三线表、拼版、附件和文档 19 项通过，tablekit_more 31 项通过，Flutter 三线表、批量出版、拼版、样品浏览及教程 8 项通过。检查单图和拼版，静态分析只有 Material 弃用提示，git diff --check 通过。未全量回归、打包、提交或推送。接续工作台交互与重启恢复，然后推进 v4.3、v4.4、v5.0。

## 2026-12-17 · v4.2 第七批文档交互

workbench/documents.py、Flutter documents、projects 与文档、教程测试已更新。Python 文档 7 项、Flutter 文档和教程 7 项通过，包含 10 文档切换、恢复、拖动、键盘和输入焦点。Dart 分析仅见 Material 弃用提示，git diff --check 通过。尚待真实桌面高 DPI、长时交互、出版物理尺寸及全量回归。接续 v4.3，保留 v4.2 未覆盖项，不宣称正式版验收。

## 2026-12-17 · v4.3 第一批光谱处理

工作区 F:\new tool\desktop。新增 workbench/preprocessing.py、Flutter preprocessing.dart，接入 projects、fit_dialog、documents、batch_dialog、store、analysis、publication、figures、batches、result_tables、app 和 routes_desktop。项目中拉曼、IR 和 UV–Vis 可预览并归档原谱派生的处理链，调整参数生成新版本，主谱可继续寻峰、分峰拟合及保存模板。查看 API.md 末尾了解入口和限制。三面板出图用全网格，原有导入上限仍为 15 万点，拟合窗口上限仍为 5000 点。实验性，未完成专业基准和百万点验收。

Cospan sp43-grid，dsh-261217064136-b39955，工作区 F:\new tool\desktop，restricted 只读 deepseek-official/deepseek-flash，done。只发合成规则。8/8 组线性插值样例经脚本独立核算并以逆序输入实测，纳入 tests/spectral_grids.json。半步线性插值会使高斯拟合峰高改变（本例从 1 到约 0.9923），因此将流程结果与同一网格独立拟合作对照，不能当作原谱精度验收。

Python test_preprocessing、test_fit_source、test_batch_publication、test_figure_panels 共 21 项通过。Flutter preprocessing、fit_dialog、tutorial、batch_publication 共 8 项通过。静态检查所查页面仅 Material 弃用提示，git diff --check 通过。未全量回归、打包、提交或推送。接续 v4.3 约束拟合、统计和批量流程，再推进 v4.4 与 v5.0；保留 v4.2 余项和最后集中验收。

## 2026-12-17 · v4.3 第二批约束与诊断

speclib.py 和 jws2csv.py 保留已有调用，新增可选的初始峰与独立共享 η。桌面 workbench/fit_diagnostics.py、analysis、publication、Flutter fit_dialog、fit_parameters 和 projects 接通人工增删及数值修改峰位、固定峰位、分别共享峰宽或 η、自由参数区间与矩阵、信息准则和出版 CSV。参数详情见 API.md。

本批专项 Python test_preprocessing、test_fit_source、test_paper_tables 共 15 项通过，含合成双峰、强制固定、共享参数、矩阵及出版清单核对。Flutter fit_dialog、preprocessing、tutorial 共 5 项通过，含添加、修改、固定、删除人工峰。Dart 分析仅见 Material 弃用信息，git diff --check 通过。尚未做全量回归、专业基准、打包或发布，无提交、推送。下一步继续 v4.3 面积比、参数边界、混合与非对称峰型、真正 Voigt、联合拟合和统计。不要把当前伪 Voigt 当作真正 Voigt。v4.4、v5.0 以及 v4.2 余项与正式版验收仍在计划内。

## 2026-12-17 · 追加任务 软件自动更新

F:\new tool\desktop。workbench/updates.py 和 windows_release.py、server/routes_desktop.py、Flutter main 与 ui/updates、packaging/server.spec 已接通手动检测、可选启动检查、两种包下载和进度、取消、镜像回退、校验和打开目录。GitHub 是正式版元数据源；单独 GitHub 附件传输本机未完整通过，CNB 同名包及自动回退已经实测成功。当前版本仍取 pubspec.yaml 4.1.0，正式发布时必须同步安装包版本，发布两个同名规则附件且要有 GitHub SHA-256。未运行任何安装包。专项 test_desktop_updates 7 项、Flutter updates、branding、fit_limits、fit_dialog 共 9 项通过。静态检查无新错误，main.dart 旧警告及 Material 弃用提示仍在。未打包发布。

## 2026-12-17 · v4.3 第三批高级分峰

新增 workbench/fit_profiles.py、bounded_fit.py 与 Flutter fit_limits.dart，接入 fit_diagnostics、analysis、result_tables、fit_dialog、fit_parameters、peak_review。已完成 Voigt 卷积、非对称高斯、逐峰独立峰型、初值上下界、面积比、触边抑制和重新编辑。保留传统算法路径。专项 test_bounded_fit、test_preprocessing、test_fit_source 共 14 项通过，含独立数值积分、合成 Voigt 反算及双峰面积约束。Flutter 结果见软件更新记录。Cospan sp43-limits，dsh-261217065839-bd3581，工作区 F:\new tool\desktop，restricted 只读 deepseek-official/deepseek-flash，done。只发合成规则，10/10 个 JSON 边界用例核验后纳入 tests/fit_limits.json，另补零半高宽下限的测试。

未做实测专业基准、全量回归或部署。下一步继续 v4.3 跨样品共享参数、分区联合拟合、光谱统计与面扫描，再做 v4.4、v5.0 和最终验收。保持原工作树、不提交推送。

## 2026-12-17 · v4.3 第四批联合拟合

在 F:\new tool\desktop 的 workbench/joint_fit.py、Flutter joint_fit.dart 和项目、出版、诊断、表格及路由完成分区和跨样品联合拟合。界面从单次拟合进入。联合结果支持编辑、复算、回到来源、分段残差 CSV 与三线表。最后一次 Python test_joint_fit、test_bounded_fit、test_preprocessing、test_fit_source、test_paper_tables、test_desktop_updates 合计 30 项通过。Flutter joint_fit、paper_table、fit_dialog 共 5 项通过。git diff --check 通过。未执行全量测试、封装或正式发布，没有提交或推送。

下一步优先复用已有 comparison、speclib 与 jws2csv 的对照统计能力，继续 v4.3 峰参数变化、积分窗、偏振拉曼、PCA 与扫描数据等项目，之后 v4.4 与 v5.0。保留原开发约束。

## 2026-12-17 · v4.3 第五批光谱统计和面扫描

已接入 workbench/spectral_bands.py、spectral_statistics.py、spectral_map.py 与 Flutter spectral_options.dart、spectral_stats.dart。由样品对照打开光谱统计，普通表格进入光谱面扫描。Python test_spectral_statistics、test_grid_plots、test_baseline_comparison 共 12 项通过，Flutter spectral_statistics、spectral_comparison、grid_plot、tutorial 共 7 项通过。另核对经典聚类路径及 git diff --check。

Cospan 工作区 F:\new tool\desktop，restricted 只读 deepseek-official/deepseek-flash。sp43-map dsh-261217072702-6b3547 done，首版 XY 互换，未采用。续作 sp43-map-fix dsh-261217072750-25f043 done，脚本核对 45/45 行后纳入 tests/synthetic_raman_scan.csv。仅传合成规则。下一步继续 v4.3 自建峰库与批处理，再做 v4.4、v5.0 和集中验收。未提交、部署、打包或发布。

## 2026-12-17 · v4.3 第六批峰库

新增 workbench/peak_library.py 和 Flutter peak_library.dart。已接入 routes_desktop、Projects、archive、publication、projects、documents。样品库升级前自动备份，样品库备份格式扩至 4。Python test_peak_library、test_spectral_statistics、test_tutorial_progress、test_output_history、test_research_workflow 共 16 项通过，Flutter peak_library 与 spectral_statistics 共 4 项通过，定向分析仅 Material 弃用提示。未运行全量回归、真实研究数据验证与打包。无提交、推送或发布。下一步梳理批处理的目录导入、统计和出版链路，继续 v4.4 和 v5.0。

## 2026-12-17 · v4.3 第七批批处理

workbench/batch_summary.py、batches.py、routes_desktop 及 Flutter batch_tools.dart、batch_dialog.dart 已接入目录导入与批次统计。Python test_batch_summary、test_batch_mapping、test_batch_publication 14 项通过，Flutter batch_tools、batch_publication、peak_library 9 项通过。前一批 test_research_workflow 中含 100 份任务注入 5 项失败与恢复验证。git diff --check 通过。未运行 Windows 原生选目录交互、实测基准与全量回归。目录仅当前层。继续 v4.4 晶体学、XRD 和宝石学，后续 v5.0 及最终验收。批处理跨步骤自由编排留给工作流。未提交或推送。

## 2026-12-17 · v4.4 第一批晶胞几何

新增 workbench/lattice.py、Flutter lattice.dart、tests/lattice_cases.json 及对应测试。Cospan xt44-cell dsh-261217075101-1d1fd6，F:\new tool\desktop，restricted 只读 deepseek-official/deepseek-flash，done，合成夹具 8/8 组脚本核对后采用。Python 晶胞几何 4 项通过（含度量张量交叉核对），XRD 差值 5 项通过。Flutter lattice 和 xrd_difference 共 6 项通过。git diff --check 通过。合成用例不可替代独立参考 CIF。继续晶体切片、周期测量与 CIF 检索。无提交、打包或推送。

## 2026-12-17 · v4.4 第二批晶面切片与测量

新增 workbench/crystal_section.py、coordination.py 及 Flutter crystal_section.dart。已接入切片预览、归档、改参、图像和透明背景导出。Python test_crystal_section、test_lattice、test_batch_publication 共 15 项通过，Flutter crystal_section、lattice、batch_publication 共 7 项通过。合成测试覆盖正八面体、立方体、共线与部分占位、透明 PNG/TIFF。git diff --check 通过。仍需独立专业基准、全量回归与 Windows 实机测试。继续 CIF 索引、结构差异、XRD、宝石学和 v5.0。未提交或推送。

## 2026-12-17 · v4.4 第三批本机结构索引和联动对照

workbench/cif_index.py、crystal_views.py、structurelib.py、store.py 与 Flutter cif_index.dart、crystal_sync.dart 已接通。升级前备份改用 .pre-v44-随机串.bak，覆盖缺峰库或索引表的旧库。Python test_cif_index、test_crystal_views、test_peak_library 共 8 项，Flutter cif_index、crystal_section、lattice 共 5 项通过。git 根 F:/new tool，git diff --check 通过。未验证千原子帧率和独立专业基准。下阶段优先 XRD 多相叠加、仪器参数和几何精修，再推进宝石学、v5.0 以及最终集中验收。未提交、推送或部署。

## 2026-12-17 · v4.4 第四批 XRD 多相对照

已接入 workbench/xrd_phases.py、分析与出版注册、仪器预设和 Flutter xrd_phases.dart。XRD 模拟与实测叠加仍为实验性。峰库和多相复算已修正。Cospan 批次 xt44-profile，ID dsh-261217080637-232607，done，cwd F:\new tool\desktop，restricted 只读，deepseek-official/deepseek-flash。8/8 合成输入已审查纳入 tests/xrd_profile_cases.json。后续晶胞最小二乘精修、不确定度和具备仪器条件的晶粒尺寸分析应独立验证，不能用显示权重做定量。

## 2026-12-17 · 学习中心和专业使用资料

唯一源码根 F:/new tool，工作目录 desktop。保护已有未提交修改，未提交、推送、部署、打包或替换旧产物。欢迎页、菜单、Ctrl+K、手册和教学工作台已连通。保留旧教程。Python 新增 learning、lessons、handbook、learning_docs 与备份 schema 5。Flutter 新增 learning_center、learning_experiments、lesson_models、lesson_coach，projects.dart 复用原参数窗。docs/专业使用说明书.md、工具实操课程.md、说明书与实操课程.html、说明书与实操课程.pdf 已生成。修改课程内容后同步调用 learning_docs.markdown()、markdown(True)、html()，再用浏览器按 A4 打印 HTML，关闭默认页眉页脚，核对目录页码。临时打印核对文件位于忽略的 flutter_ui/build/printcheck-71a6。

定向验证合计 Python 12 项通过（test_learning、test_tutorial_progress、test_peak_library、test_xrd_phases，遍历 16 课与备份还原）。Flutter 11 项通过（learning_center、tutorial、xrd_difference、xrd_phases，涵盖 16 项互动、找峰弹窗、取消、答题、窄屏检索、复习和欢迎页）。Dart 定向分析无错误，main.dart 保留 5 条警告。Edge 本机离线检查 33 个条目、48 个选项与跳转，PDF 34 页。未逐课人工操作全部桌面窗口，未做全量回归、独立专业精度、性能、干净机及安装验收。继续 v4.4 XRD 精修、仪器展宽与 GSAS-II，再完善宝石学、v5.0 工作流、报告、助手和插件，最后集中验收。

## 2026-12-17 · v4.4 第五批 晶胞精修

新增 workbench/cell_refinement.py、flutter_ui/lib/ui/cell_refinement.dart、tests/test_cell_refinement.py 及对应界面测试。新方法 cell_refine 已注册，table 原件或 XRD 的 multiphase 父版本可进入。核对了七晶系合成真值和三斜晶胞协方差的有限差分。为避免极小残差下舍入误差造成误报，收敛前完成末次微小修正并更新雅可比。Cospan xt44-hkl / dsh-261217084149-819572 / done / F:\new tool\desktop / restricted 只读 / deepseek-official/deepseek-flash。36/36 输入已纳入 tests/refine_hkl_cases.json。下一批先核对与复用现有 xrdlib 的 Scherrer、Williamson–Hall 和仪器展宽修正，禁止缺条件输出定量结论，再推进 GSAS-II、宝石学和 v5.0。

## 2026-12-17 · 首次设置、语言与可选组件

唯一 Git 根 F:/new tool，当前工作目录 desktop。workbench/first_run.py、server/routes_desktop.py、server/routes_files.py、jws2csv.py、Flutter first_run.dart、desktop_language.dart、desktop_shell.dart、main.dart 已接入。按 Windows 用户保存向导完成状态，启动与手动重开共用 openSetup。默认离线，不自动勾选组件。英文覆盖设置、主导航与经典工具，课程和科研弹窗仍有中文。RRUFF 官方站可能返回验证页，已提供浏览器获取及本地导入。不得绕过站点验证。Cospan ui-first-en / dsh-261217084856-5288e2 / done / F:\new tool\desktop / restricted 只读 / deepseek-official/deepseek-flash。42/42 翻译键已校验并审阅。

定向验证 Python test_first_run、test_cell_refinement、test_xrd_phases、test_lattice、test_learning、test_desktop_updates 共 30 项通过。Flutter first_run、cell_refinement、lattice、xrd_phases、updates、learning_center 共 18 项通过，含首次显示、重启不再弹窗、从设置重开、离线安装及网络确认。Dart 定向分析无错误，main.dart 仍有 5 个既有警告。说明书 HTML、Markdown 和 PDF 已同步，临时渲染在忽略的 flutter_ui/build/printcheck-setup。git diff --check 通过。未做真实 RRUFF 整包安装、完整回归、独立科研基准、Windows 干净机或打包。未提交、推送、部署、覆盖发布产物。继续 v4.4 仪器展宽、GSAS-II 与宝石学，随后 v5.0。

## 2026-12-17 · v4.4 第六批

F:/new tool，工作区 F:/new tool/desktop。新增 workbench/line_width.py、flutter_ui/lib/ui/line_width.dart 及对应测试，沿用 xrdlib.py。表格或 XRD 拟合 → 预览 → 归档 → 复算 → 出版已接入。修复预览缺失 publication 导入，旧命令缺标准样不报告尺寸。学习中心 width 练习及首次设置合成文件已同步。Cospan xt44-width / dsh-261217090421-7e29a1 / done / F:\new tool\desktop / restricted 只读 / deepseek-official/deepseek-flash。10/10 已纳入 tests/width_cases.json。

Python test_line_width、test_cell_refinement、test_xrd_phases、test_first_run、test_learning 合计 26 通过。旧脚本 test_xrd_cli、test_xrdlib 7 + 20 项通过。Flutter line_width、first_run、cell_refinement、xrd_phases、learning_center 共 17 通过。Dart 定向分析仅 6 条 Material 导入弃用提示。HTML 35 条目录和练习通过，PDF 36 页，临时渲染在 flutter_ui/build/printcheck-width。未做整库回归、真实标样验证、干净机或打包。未提交、推送、部署或替换发布产物。下一步独立 GSAS-II 交换适配器，不能从外部 .gpx 反序列化对象。本机未找到可直接调用的 GSAS-II。继续宝石学和平台整合。

## 2026-12-17 · v4.4 第七批与蓝白主题

用户最新要求是统一蓝白主题。唯一 Git 根 F:/new tool，桌面工作区 F:/new tool/desktop。Flutter 继续从 theme.dart 的 Tok 和 buildTheme 取色，弹窗等用 ColorScheme，不要为新功能单设主题。首次设置和学习中心、旧网页入口及离线资料已统一。继续保留有科学含义的配色、告警和深色模式。安装组件向导输出带 v44-2 后缀，已有用户文件不覆盖。说明书 18 章、实操 17 节，GSAS-II 位于第 12 章。PDF 为 36 页 A4，SHA-256 B485557478CD655F76A0BCF7E0021A94490108E76D1392C17B5D12CC30D23375。Flutter 界面检查图位于忽略目录 flutter_ui/build/{welcome-blue,route-blue}.png。

workbench/gsas_exchange.py 与 flutter_ui/lib/ui/gsas_exchange.dart 从粉末 XRD 原件进入，支持 XYE 和 Powder CSV 文件交换，不调用可执行文件，不反序列化 .gpx。真实 GSAS-II 软件与标样尚未联调，正式版前需验证。Cospan xt44-gsas-csv / dsh-261217092143-2737a8 / done / F:\new tool\desktop / restricted 只读 / deepseek-official/deepseek-flash，12/12 样例经校验进入 tests/gsas_synthetic.csv。

定向 Python 31 项通过（第六批五个模块加 test_gsas_exchange、test_output_history），另有命令行及 XRD 核心 27 项、网页 15 项通过。Flutter action_bar、mol_editor、workbench、blue_theme、gsas_exchange、first_run、learning_center、line_width、cell_refinement、xrd_phases 共 47 项通过。Dart 定向分析仅 15 条 Material 弃用信息。HTML 离线跳转与答题、PDF 分页和新内容已核对。既有工作树保留，未提交、推送、部署、打包。下一批先审查已有 gemology 与观察档案，再补显微标尺与测量、吸收窗口、色度标准及跨技术对照，继续 v5.0。全部功能完成后安排整库回归、性能、DPI、外部科学基准和干净机验证。

## 2026-12-17 · v4.4 第八批

源码 F:/new tool/desktop。新增 workbench/microscopy.py、absorption_bands.py 和 Flutter 同名模块。带照片的观察记录和已存吸光度换算结果可直接进入。已更新 API、实施记录和蓝白手册，新增「在显微图上量出真实长度」「从透过谱找出两条吸收带」两节自动核验实操，练习文件在首次设置 v44-3。40 页 PDF SHA-256 B436F835AC51284764FFF4DB4947CF53DE0AC2FEA6A153948D81F005A45F4673，临时渲染在 flutter_ui/build/printcheck-gem。

Cospan xt44-micro / dsh-261217093427-15b44c / done / 9 组和 xt44-band / dsh-261217094030-f4c155 / done / 6 组，均为 F:\new tool\desktop、restricted 只读、deepseek-official/deepseek-flash。定向 Python test_microscopy、test_absorption_bands、test_first_run、test_learning、test_research_workflow 合计 23 项通过。Flutter microscopy、absorption_bands、first_run、learning_center、blue_theme 共 16 项通过。Dart 无定向分析错误，8 条 Material 导入弃用信息。HTML 跳转与练习通过。尚缺真实照片及标尺、仪器光谱和独立专业复核，保留实验性。未整库回归、打包或提交。继续色度计算与标准数据核对、跨技术关联、参考库和平台整合。

## 2026-12-17 · v4.4 第九批

唯一源码 F:/new tool，桌面工作区 F:/new tool/desktop。新增 workbench/colorimetry.py、flutter_ui/lib/ui/colorimetry.dart、tests/test_colorimetry.py 和对应 Flutter 测试。UV–Vis–NIR 原件 → CIE 透射色度。assets/cie 收录五份 CIE 官方 CSV、原样元数据、署名许可及 .gitattributes，保留原始字节以便校验。packaging/server.spec 已含 assets 目录，尚未实际打包核验。neutral 练习与启动可选组件共用中性滤光片.csv。手册 21 章、实操 20 节，42 页 PDF SHA-256 BD57671101BC2CD08244B957B586CB52E4165366EEC37441BC116DF66FDAD3E2，临时渲染 flutter_ui/build/printcheck-cie。

本轮最终定向 Python 28 项通过（第八批测试加 test_colorimetry），Flutter 17 项通过（第八批测试加 colorimetry）。Dart 仅 10 条 Material 导入弃用信息，HTML 41 条目录与答题通过，PDF 核对目录和新增页面。标准白点、Lab 算例和中性样例已核对。未验证实物、真实仪器、全量回归、干净机或发布包。未暂存、提交、推送、部署或覆盖发布产物。继续检查已有 comparison、spectral_statistics、peak_library 和 gemology 模块，补跨技术测点与处理前后关联、宝石参考库和联合对照报告，再推进 v5.0。

## 2026-12-17 · v4.4 第十批

仅在 F:/new tool/desktop 开发。workbench/gem_report.py、gem_library.py、reference_store.py 及 Flutter 对应入口已接通。文档及课程共 22 章、21 课，PDF SHA-256 D5240AF01A72A8AE94B36537699A5A5E4E922D535FA9FE69F9627E9AE9224864。首次设置提供 v44-4。Cospan xt44-gem-ref / dsh-261217095853-faa5d4 / done / F:\new tool\desktop / restricted 只读 / deepseek-official/deepseek-flash，合成区间边界 12/12 采纳，tests/gem_reference_cases.json。

test_gem_report、test_peak_library、test_learning、test_first_run 共 20 项通过，后补样例 test_first_run、test_research_workflow 共 10 项通过。Flutter gem_report、learning_center、blue_theme、first_run 共 16 项通过。未全量回归或验证真实样品。未提交、推送或打包。下一步从 workbench/batches.py、store.calculate 及已有结果版本机制接入 v5.0 可视化工作流，不要重复做峰表、批处理和报告。

## 2026-12-17 · v5.0 第一批

工作区 F:/new tool/desktop，Git 根 F:/new tool。workbench/workflows.py、server/routes_desktop.py、store.py、archive.py 和 flutter_ui/lib/ui/workflows.dart 已接入，备份 schema 7。项目 → 科研工作流。旧状态按原始分支参数判定能否继续使用，同一任务通过 revision 防并发写入。模板可通过剪贴板 JSON 迁移。教学内容 23 章、22 课，首次设置手册 v50-1，合成练习 v44-4。A4 手册共 46 页，SHA-256 D2AFCD4A4BAFF1C79ACF5AEF6065A34C0EF11C073A91407920B0504D64D45F02。临时 PDF 检查在 flutter_ui/build/printcheck-wfc。

Cospan xt50-links / dsh-261217101019-b49caf / done / F:\new tool\desktop / restricted 只读 / deepseek-official/deepseek-flash，采纳 12/12 条合成连线规则，Python 与 Flutter 共用 tests/workflow_edges.json。test_workflows、test_learning、test_first_run、test_gem_report、test_peak_library、test_research_workflow 合计 30 项通过。Flutter workflows、gem_report、learning_center、first_run、blue_theme 共 18 项通过。HTML 45 个入口及交互通过，PDF 检查目录及新增页。Dart 分析仅 Material 导入弃用信息。未全量回归、正式科研验证、干净机验证、打包、暂存、提交、推送或部署。

继续 v5.0 处理多原件、样品对照与统计、排版报告及批量导出。先复用 batches、publication、outputs、comparison 和 spectral_statistics，核对跨原件通道、列映射和单位，避免未确认的自动导出。后续还有可选智能助手、隔离扩展、增量备份及集中验收。

## 2026-12-17 · v5.0 第二批

仅在 F:/new tool/desktop 开发，根目录 F:/new tool。新增 workbench/workflow_groups.py、flutter_ui/lib/ui/workflow_groups.dart、tests/test_workflow_groups.py、tests/workflow_windows.json、flutter_ui/test/workflow_groups_test.dart。入口为样品 → 科研工作流 → 保存模板 → 多样品工作流。server/routes_desktop.py 增加 /api/desktop/workflows/groups，备份 schema 8。任务包含多项目子项，输出历史挂基准项目。现有多样品统计与导出在工作流对话框中调用，尚未作为可自由接线的排版或报告节点。队列按节点暂停，正在执行的计算不强杀，批量导出尚无中途取消。

Cospan xt50-window / dsh-261217102057-896a24 / done / F:\new tool\desktop / restricted 只读 / deepseek-official/deepseek-flash。9/9 条合成窗口用例采纳，寻峰与拟合共用。Python test_workflow_groups、test_workflows、test_batch_summary、test_batch_mapping、test_learning、test_first_run、test_output_history 共 31 项通过，实验条件显示调整后重跑其中 10 项通过。100 份短谱压力样例验证 95+5 换件且成功编号不变。Flutter workflows、workflow_groups、gem_report、learning_center、first_run、blue_theme 共 19 项通过。Dart 定向分析仅见 Material 弃用提示。蓝白手册 24 章、23 课，首次设置 v50-2，HTML 47 个入口核验通过，PDF 48 页 SHA-256 0AF41A5CA0AE20D51BEF1D421D155C638A853F9E0A3263A170A54941D04558C1。未全量回归、实机科研验证、打包、暂存、提交、推送或部署。

后续继续 v5.0 的可复用报告模板、排版与导出节点、导出进度及取消、可选助手与隔离扩展、增量备份及集中验收。复用 publication、outputs、workflows、workflow_groups、word_table 和当前统计入口。保护已有 209 项工作树变更。

## 2026-12-17 · v5.0 第三批

唯一仓库 F:/new tool，开发目录 F:/new tool/desktop。workbench/report_nodes.py、report_jobs.py、workflow_reports.py 和 flutter_ui/lib/ui/report_dialog.dart 已接入单原件与多样品工作流。模板 schema 2 可保存 layout、report、export 分支，schema 1 兼容；SQLite 备份仍为 schema 8。报告导出需人工确认，模板不能保存 confirmed 或文件路径。服务内任务可轮询、取消，终态保留有限记录，重启后请核对本机输出历史。测试样例位于忽略的 flutter_ui/build/wr-report-check。未改变开发依赖或部署环境。

Cospan xt50-formats / dsh-261217103350-80a9ac / done / F:\new tool\desktop / restricted 只读 / deepseek-official/deepseek-flash，tests/workflow_formats.json 采纳 12/12 条合成用例。test_report_nodes、test_workflows、test_workflow_groups、test_output_history、test_learning、test_first_run 共 30 项通过。Flutter report_dialog、workflow_groups、workflows、learning_center、first_run、blue_theme 共 19 项通过。Dart 仅 6 条 Material 导入弃用提示。教学中心 25 章、24 课，离线 HTML 49 个入口验证通过，A4 手册 50 页，首次设置手册 v50-3，PDF SHA-256 17E9095ECB2627EFB6777CCA18F4156535B5B32C2EA133E34E1DAC94A50C684C。已用本机 Word 和 PDF 检查 2 页合成样例；本机 Tectonic 离线基础包缺失，未验证 LaTeX 编译。未全量回归、实样独立复核、干净机测试、打包、暂存、提交或上传。

后续优先实现 v5.0 可选科研助手。先核对现有离线手册、工作流 validate、报告方法与结果来源，再做本地查找与流程草稿、已归档结果解释及建议追溯。接入外部模型时先展示实际发送范围并逐次确认，默认不发送原件、个人信息或凭据，不直接操作科研数据。仍需扩展隔离、增量备份、完整项目包及统一验收。

## 2026-12-17 · v5.0 第四批完成 · 可选科研助手（实验性）

本轮 Git 根 F:/new tool，全部开发及测试在 F:/new tool/desktop。保留原有 216 项变更，未暂存、提交、推送、打包或部署。新增 workbench/assistant.py、assistant_queries.py、assistant_models.py、flutter_ui/lib/ui/research_assistant.dart、tests/test_assistant.py、tests/assistant_queries.json、flutter_ui/test/research_assistant_test.dart。入口为 Ctrl+K → 科研助手，或项目工具条 → 科研助手。API 见 docs/API.md 第四批。流程草稿交给现有工作流编辑器，增加尖峰处理选项。新课程 assist 和安装向导的 v50-4 手册已同步。

Cospan 批次均在 F:\new tool\desktop，restricted 只读，deepseek-official/deepseek-flash，仅提供合成问句规则和术语。xt50-find / dsh-261217104934-bca5e0 / done 生成 12 条，其中 11 条满足字面匹配，保留另 1 条自然同义问法。xt50-find-fix / dsh-261217104958-293462 / done 补 1 条。合计 13 条首次命中目标章节，纳入回归夹具。

Python test_assistant、test_learning、test_workflows、test_first_run 初轮修正后 22 项通过，补充晶体、宝石和色度案例后单跑 test_assistant 8 项通过，合计 23 个不同测试。Flutter research_assistant、workflows、learning_center、blue_theme 13 项通过。Dart 定向分析无错误，main.dart 尚有既有警告及导入提示，Material 弃用提示留待统一升级。模型提供方全程使用模拟响应，未使用实际凭据或发送科研数据。未全量回归、真实样品独立复核或干净机测试。HTML 51 个入口，PDF 52 页（第 1、27、52 页已目检），SHA-256 8C30BE356D67CAC4FDD357C6FC9EE4ADCF35345706AE3A432ECEFD92714EE5D6。

下一批优先 v5.0.3 扩展与插件。先核对已有导入器、可选组件、打包入口与 GSAS-II 适配器，再统一注册信息、版本和权限声明。第三方默认禁用，执行必须隔离进程并限制输入输出，不能将进程分离等同于完整系统沙箱。之后继续项目包交换、增量备份与异常恢复。保留既有工作流和离线功能，不做发布操作。

## 2026-12-17 · v5.0 第五批完成 · 扩展与插件（实验性）

已核对 Git 根 F:/new tool。仅在 F:/new tool/desktop 开发，保留开始时的 223 项工作树变更。无暂存、提交、上传、部署及发布产物替换。新入口为项目 → 扩展管理，API 见 docs/API.md 第五批。workbench/instruments.py、analysis.py 统一分隔文本、光谱文件和单表 XLSX 接口，formula_engine.py 从 tables.py 抽出安全公式计算。extension_contract.py、extensions.py、extension_worker.py 分别提供清单、注册与归档、单次独立运行。Flutter 入口为 ui/extensions.dart 和 projects.dart。工作台已加入五类模板，图形复用出版，分析和解析支持派生曲线，参考库保留来源。备份只保留科研结果，不带本机授权。

本机 .extension-runtime 已按 packaging/extension-runtime.txt 安装锁定版 Wasmtime，未改全局环境。新检出按 docs/extensions/README.md 准备。源码独立进程与 server_main.py --extension-worker 入口均跑通。已核验 PyInstaller 收集模块、DLL 和许可证，未实际打包或执行冻结程序。需在最终打包阶段实测子进程启动、超时、无开发环境和中英文路径。限制包括模块内存、燃料、时限和无宿主导入，进程隔离不等同于完整系统沙箱。保留旧版清单以支持独立环境复算。

Cospan xt50-manifest / dsh-261217110533-c49afd / done / F:\new tool\desktop / restricted 只读 / deepseek-official/deepseek-flash。只发虚构字段规则。12/12 个清单用例通过，含 3 个合法边界和 9 个拒绝案例，保存于 tests/extension_manifests.json。

Python test_extensions、test_desktop_documents、test_curve_import、test_project_source、test_sheet_pages 合计 25 项通过，test_learning、test_assistant、test_first_run、test_batch_mapping 共 22 项通过。末次补充派生追踪后重跑 test_extensions 8 项通过。Flutter extensions、learning_center、blue_theme 合计 10 项通过。Dart 定向分析仅有 Flutter Material 弃用提示。HTML 53 个入口及 78 个选项已验证。首次设置手册 v50-5。PDF 手册 27 章、26 课，共 54 页，目检第 1、28、54 页。SHA-256 E5E32862C29D62CC0AD2E67476C530A06D9F4F88B800A31BCBF8918D5419B4E8。未全量回归、实样基准复核、干净机验证及正式打包。

下一批优先推进项目保护。先复核 workbench/archive.py、documents.py、store.py、outputs.py、数据目录迁移和既有恢复入口，做好增量快照、异常退出恢复及完整项目包。保持样品库备份向后兼容，迁移不自动信任插件。后续继续补齐全计划差距并集中验收。

## 2026-12-17 · v5.0 第六批完成 · 项目保护与迁移

Git 根 F:/new tool，唯一开发目录 F:/new tool/desktop。保留既有未提交改动，未暂存、提交、推送、部署或覆盖发布件。入口为工作台 → 项目保护与迁移。详见 docs/API.md 第六批。后端 workbench/project_package.py、protection.py、archive.py、outputs.py 与 server/routes_desktop.py、routes_files.py。前端 flutter_ui/lib/ui/project_protection.dart、recovery_session.dart、projects.dart 和 main.dart。切换数据目录需先核对独立恢复副本，原库损坏时仍可打开恢复。全库快照默认启用，保留最近 12 个自动点及手动点。备份在本机未加密，需另存异盘。注意关联项目可能带入整组样品，缺失导出件会标注。外部配置、授权和凭据不迁移。

Cospan xt50-output / dsh-261217112255-6db754 / done / F:\new tool\desktop / restricted 只读 / deepseek-official/deepseek-flash。仅发送合成文件名规则。复核纳入 tests/protection_filenames.json 共 16/16，合法 6 项，拒绝 10 项。

定向通过 Python 43 项、Flutter 18 项及 test/recovery_process_probe.dart 原生子进程探针。Dart 定向分析无错误，仍有提示及警告。离线手册 28 章、27 课，56 页 PDF SHA-256 823F8262C3AF71FD1C19B45E3630F3DF327992F25E16C42DE8F7132B09482828。尚未开展全回归、真实研究样品和独立基准、安装版故障恢复、干净机及性能验收。

下一批先核对百万点光谱的分块导入、多级预览和全量计算与导出。注意 analysis.MAX_POINTS、extension_contract 及上传体积边界，保持旧算法和扩展输入限制，禁止把显示抽稀结果当作全量科研数据。

## 2026-12-17 · v5.0 第七批完成 · 百万点大谱图（实验性）

唯一源码根 F:/new tool，工作区 F:/new tool/desktop。保留全部原修改，无暂存、提交、推送、部署或替换发行包。项目 → 导入到样品 → 原始数据。workbench/large_spectrum.py 承担大谱图解析、缓存、窗口统计、分段显示、派生和 CSV。server/routes_desktop.py、workbench/analysis.py、store.py、app.py 接入。Flutter ui/large_spectrum.dart、curve_import.dart 和 projects.dart 提供区间输入、拖动放大、上一区间、全谱、通道、导出与派生。范围与返回值见 docs/API.md 第七批。32 MiB 文件上限，2–8 列纯数值文本，支持至百万点。原有拟合等需选择至多 15 万点派生，具体算法仍有各自限制。原件、数值块及拼合矩阵并非全程流式驻留。

修复 core/peaks.py 平滑平台右缘偏移，并在 workbench/analysis.py 增加单点峰复核。workbench/fit_diagnostics.py、publication.py、ui/fit_parameters.dart 对单谱线性背景坐标原点高相关进行独立说明，保留原始协方差。未更改既有结果。新增 test_large_spectrum.py、large_spectrum_test.dart。Cospan xt50-bounds / dsh-261217114310-325609 / done / F:\new tool\desktop / restricted 只读 / deepseek-official/deepseek-flash。仅传六个虚构点和规则，12/12 个边界样例核算通过，8 合法、4 拒绝，纳入 tests/large_spectrum_bounds.json。

Python 38+9 项、Flutter 8+5 项定向通过。Dart 定向分析仅 Material 导入弃用提示。后端合成百万点一轮 0.360 秒，尚未正式验收。学习指南 v50-7，手册第 3 章已补充，PDF 56 页 A4，复核第 4 页。SHA-256 A2903D3F1E7EBF88918643EA25E5C3E521B3C119F2D609B20B36F6273030BA0A。临时 PDF 校样留在 flutter_ui/build 中。

后续优先逐条核对原升级计划与已实现功能，补足工作台绘图和晶体结构交互等缺口，保持蓝白主题。大谱图还需在固定 Windows 机器做冷启动交互实测、内存峰值、并发取消及更多真实仪器格式验证。独立科学基准、全回归、迁移、干净机和安装包验收仍待集中进行。

## 2026-12-17 · v5.0 第八批完成 · 晶胞视角、示例工程和迁移验证

根 F:/new tool，工作目录 F:/new tool/desktop。开始时 251 项工作树变更，保留用户修改，未暂存、提交、推送或部署。v4.1 仍为 174742fb739e8c6ff7697f7de9d303f58ef6770f。新增 workbench/crystal_camera.py，接入 crystal_views、store、app、publication、server/routes_desktop.py 和 Flutter crystal_sync、projects、publication。camera 为绝对转角，panel 保留未二次旋转的起始坐标。注意旧记录无 camera。单晶胞和 2–6 图对照均可调整、保存新版本并出版，支持有符号方向、裁切提示、透明背景和逐原子坐标表。

Cospan xt50-orbit / dsh-261217115642-bec29b / done / F:\new tool\desktop / restricted 只读 / deepseek-official/deepseek-flash。仅给虚构数值与旋转规则，10/10 向量脚本核算后纳入 tests/orbit_vectors.json，Python 和 Flutter 均使用。

workbench/example_project.py 只创建临时合成库，调用真实工作流、出版、项目包和恢复。首次设置新增 example 可选组件，项目保护可打开为独立副本。固定工程 docs/示例工程/科研工作台-合成示例-v50-8.crystalproject，SHA-256 D725490BB2ED30ABE0139C6DBD523B8D10F9150C3641308F479D945242282341。每次动态生成标识符不同，勿以动态包摘要替换固定包校验值。新增 orbit 合成硅实操，离线手册 v50-8 共 28 章、28 课。57 页 A4 PDF SHA-256 74E3E132B3A16D6FC08B709DC7E60F50C34C9D86156D5F6147D26FAC1B0E83A3，目检第 1、12、41、57 页。

测试与限制详见 docs/验证报告-v5.0.md 和 docs/迁移指南.md。通过 Python 43 项、Flutter 28 项和 tests/verify_v41_migration.py。迁移探针只在 tests 临时目录内生成旧库、旧备份与出版包，校验固定标签，未切换分支。真实旧库、安装版与干净机仍待测。未做全量回归和打包。

后续优先核对科研制图余项。已存在 sheet_plot、plot_marks、figure_panels、grid_plot、spectral_views、晶体视角，避免重做。重点复核图上各对象双击编辑、让交互预览与出版一致、复杂图形标注及工作流末端排版和报告的连接。随后按总体要求推进专业算法说明、独立数据与集中验收，保留蓝白主题。

## 2026-12-17 · v5.0 第九批 · 数据表联动图

继续使用 F:\new tool\desktop。新增主图文字和现有图形标签双击编辑，见 flutter_ui/lib/ui/{sheet_editor,sheet_plot,plot_marks}.dart 和 workbench/{plot_marks,publication}.py。使用原始坐标，右键打开的对话框可将点击位置换算到另一侧 Y 轴，手填值保留。独立文字不随峰顶自动重定位，局部放大图不接受新建文字。峰号绘制移至 plot_marks.peak_labels，降序和反向均保留原编号。

Cospan xt50-text / dsh-261217121540-c97de4 / done / F:\new tool\desktop / restricted 只读 / deepseek-official/deepseek-flash。12/12 合成对象独立检查后纳入 tests/plot_text_cases.json，5 个合法、7 个应拒绝。未提供科研数据或凭据。

定向 Python 15+10、轴样式独立脚本 13、Flutter 11 通过。Dart 分析 3 条 Material 弃用信息。离线指南 v50-9，保持第八批示例工程路径不变。A4 手册 57 页，检查第 6、7 页，PDF SHA-256 5089BCE6B31A75FBA714229EDFC36FA98C8AE62DDE115E2F892ED60E221120E7。未全回归、打包或发布。

### 第九批续 · 科研算法说明已接入

新增 workbench/algorithm_guide.py 为单一内容来源。markdown() 和 html() 分别生成 docs/科研算法说明.md 与 docs/科研算法说明.html。首次运行 setup 的 methods 组件使用同一生成器，不依赖随包携带 docs 文件夹。改动内容需同步生成两份文档，已安装的学习资料不覆盖，按版本换名。合成手算例核对在 tests/test_method_examples.py。

本批合并去重后，Python 37 项（制图 15、学习与向导 11、手算 11），另有 test_axis_style 13 项。Flutter 18 项，Dart 定向分析合计 4 条 Material 弃用提示。Edge 中检查了蓝白算法页面及 4 个搜索情形。详情见 docs/验证报告-v5.0.md。

下一步按 v4.2–v5.0 原验收表核对剩余交互与数据规模要求，重点检查大表、百万点谱图的分析与显示边界、工作台多文档恢复、同步图窗、快捷键与可选扩展。已有单份和多样品工作流的排版报告节点、后台导出取消、结构视角、自动更新、引导、手册与示例工程，先查实际实现和定向用例。功能齐备后再集中回归、固定机性能与独立基准、打包验收。所有改动保留在原工作树，未暂存或提交。

## 2026-12-17 · v5.0 第十批 · 大谱图与文档恢复

唯一源码 F:\new tool，工作目录 F:\new tool\desktop。原始数据页的 LargeSpectrum 和新增 spectrum_comparison.dart 已支持同一原件多通道的同步缩放与实测点定位。服务端 workbench/large_spectrum.py 和 server/routes_desktop.py 接入 probe、compare、CSV、派生和历史重算。升序 X 与原始采集序号不同，注意比较者映射顺序。主通道在前。各通道的屏幕抽稀点不同，禁止按下标配对。单通道历史结构保留。大谱图的常规分析仍通过 3–150,000 点派生曲线进入。

workbench/documents.py、flutter_ui/lib/ui/documents.dart 及 projects.dart 通过原有 .layout 存储各源文档与结果文档的 spectrum 视图，关闭恢复保留。只写视图参数，强度再次从原件读取。原件和结果页隔离，历史区间结果打开原始数据时可从其 params 恢复。过期视图跳过。离线手册 v50-10，57 页 A4，检查第 4、5 页，PDF SHA-256 A00AC8E28AD42055294674E5C3CCEEFAF7B21DEA8022E8105600F5293AC3B7AB。

Cospan xt50-probe / dsh-261217123502-1a65e7 / done / F:\new tool\desktop / restricted 只读 / deepseek-official/deepseek-flash。输入只含自拟数字与定位规则。tests/spectrum_probe_cases.json 12/12 独立核算通过，8 个有效与 4 个越界。

定向核对 Python 18+11、Flutter 13 项、真实本机 HTTP 联调 1 项通过。命令 python3.15 -B tests/verify_spectrum_wire.py F:\toolchains\flutter\bin\flutter.bat，使用临时库、合成数据及短期本机会话，测试完成自动清理。本次百万点双通道从质检至 Flutter 测试首帧 800 ms。单轮不作为固定机正式验收。分析 5 条 Material 弃用提示，未全回归、打包、提交或推送。

下一批继续按原 v5.0 目标查缺，重点关注常规数据表与大表的编辑状态恢复、分屏参考窗和跨文件视图联动，检查真实 UI 入口和快捷键。多图排版已有共享轴和范围同步，本批覆盖同一大谱文档内各通道。专用分析和发布前验收按既有计划继续。

## 2026-12-17 · v5.0 第十一批 · 大表导航、位置恢复及跨文件参考

Git 根 F:/new tool。所有开发和测试均在 F:/new tool/desktop 及其子目录。保留原有修改，未暂存、提交、推送或部署。

- 表格改动在 flutter_ui/lib/ui/sheet_grid.dart、sheet_range.dart、sheet_editor.dart、documents.dart、projects.dart 和 workbench/documents.py。state.sheetViews 最多 256 个位置，使用原件 SHA-256、当前草稿 revision、表格尺寸隔离。无草稿为 revision 空串。新增位置不改变草稿内容哈希。Ctrl+G 定位、范围方向、Ctrl+Home/End、Shift 方向键、F2、Ctrl+C/V/Z/Y/S、拖选和边缘滚动。仅构建可见行列和少量缓冲，仍保留完整内存表。撤销栈不跨会话。
- 分屏在 spectrum_reference.dart 和 projects.dart、documents.dart，复用 large_spectrum.dart 原有绘图器及服务端 preview/probe。主窗驱动参考窗，仅限同一项目的同技术大谱原件视图。参考读数按自身采样网格查找，ΔX 不是峰位漂移。workbench/large_spectrum.py 只缓存最近两份按摘要、技术与映射区分的只读解析结果。
- Cospan xt50-range / dsh-261217124820-3b69b5 / done / F:\new tool\desktop / restricted 只读 / deepseek-official/deepseek-flash。只传合成地址规则，16/16 独立核对通过，8 个合法、8 个应拒绝，存入 tests/sheet_range_cases.json。
- 定向 Python 34 项、Flutter 25 项。另跑 tests/verify_sheet_wire.py（参数顺序为 F:\toolchains\flutter\bin\dart.bat 和 F:\toolchains\flutter\bin\flutter.bat），以及 tests/verify_spectrum_wire.py（只传 flutter.bat）。验证 10 万数据行及多谱读数，细节见 docs/验证报告-v5.0.md。Dart 分析 9 条 Material 导入弃用信息。离线指南 v50-11，57 页 A4，复核第 3、5 页，PDF SHA-256 D562CDFDAE53C30B2B4186ED3D096E948D56A1923F169023BF72F5C6F00513B2。
- 下一步对照原计划检查科研表格的不确定度显示、引用与数据版本关联，以及制图的交互和导出差距。已有 paper_table 括号不确定度和 Y 误差棒，不要重做。继续按功能齐备后再集中测试的顺序，保留实验性标记。尚未完成独立实样、正式性能、干净机与打包验收。

## 2026-12-17 · v5.0 第十二批 · 科研表格不确定度与结果联动

继续使用 Git 根 F:/new tool，工作目录 F:/new tool/desktop。保留原工作树，未提交、推送、打包或部署。

- flutter_ui/lib/ui/sheet_uncertainty.dart、sheet_editor.dart、sheet_grid.dart 和 paper_table.dart 实现列级括号或 ± 预览、拆对保护及三线表「沿用数据表」。workbench/tables.py 保存规则并在重算公式后验证，paper_tables.py 读取经校验的原文，复用 tablekit.format_uncertainty。误差列本身不代表不确定度，须用户确认。旧版本默认分列。原始精度文本在新模式的 source_rows.csv 和 XLSX 原始数值页保留。
- workbench/sheet_revisions.py、store.py、server/routes_desktop.py 和 flutter_ui/lib/ui/{sheet_revisions,projects}.dart 计算保存后的派生表重算建议。只跟踪 sheet_table、sheet_plot 和 sheet_grid，网格图按全部绘图参数区分。GET project 增加 sheetRecalculations。重算通过 options.sheet_reference 校验项目内的祖先、输入和结果摘要。跨表引用写入 provenance.sheet_reference，不复用同一资产的 parent。手动创建新论文表与出版包，历史成果不变。草稿不触发已归档结果重算。
- Cospan 工作区 F:\new tool\desktop，restricted、readonly、deepseek-official/deepseek-flash。xt50-unc / dsh-261217130454-183c24 / done / 14 组合成十进制用例全部采用。xt50-branches / dsh-261217131514-3d5bd8 / done / 8 组来源分支用例全部采用。两个只读作业的工作树提示对应 GPT 同期创建的 sheet_uncertainty.dart 与 sheet_revisions.py。只发送合成规则，结果由脚本独立验算后写入 tests/sheet_uncertainty_cases.json 和 tests/sheet_revision_cases.json。
- Python 定向 43 项，独立脚本 40 项，Flutter 11 项均通过，范围见验证报告。离线指南 v50-12，57 页 A4，核对第 5 页。PDF SHA-256 79C7F985D4FBD5802B60F6CED2DE2A849C56253F85846315302897BAC9E73BC1。
- 下一步继续核对交互制图与出版的一致性，重点检查联动图误差棒、双轴、刻度和标注在缩放、断轴、局部放大中的差别。已有 paper_table、sheet_plot、plot_marks、grid_plots、figure_panels，避免重建。再检查工作流末端图表和报告连接。多进程并发、整机交互、实样、完整回归和打包验收仍待后续，保留实验性边界。

## 2026-12-17 · v5.0 第十三批 · 固定视野、工作流和安装器隔离

唯一源码根 F:/new tool，工作目录 F:/new tool/desktop。用户要求加速，先补功能，再集中回归。已新增 docs/升级进度-v5.0.md，列出 15 个功能方向及 8 类交付物，勿把开发批次数作为验收百分比。

- 制图见 flutter_ui/lib/ui/{sheet_frame,sheet_plot,plot_marks,sheet_editor}.dart 和 workbench/{sheet_limits,plot_marks,tables,publication}.py。X 列 limits 为可选原始范围，data.plot_limits 为已算主图范围。旧结果不补写。临时缩放后点击「固定当前视野」，也可在「行列操作 → 出图范围」直接设置或全部自动。缺失点、断轴、双轴、误差棒和放大图已做针对性核对。
- 工作流见 workbench/{workflows,workflow_groups,workflow_reports,store}.py 与 flutter_ui/lib/ui/{workflows,workflow_peaks,workflow_groups,report_dialog}.dart。拟合节点复用拟合引擎约束及 PeakLimits，预处理新增重采样、比较和导数。已存派生表支持 quality 分支到 sheet_plot、sheet_grid、sheet_table，再从 sheet_table 生成 paper_table。报告导出保留来源引用。数据表工作流不读草稿，多样品不自动合并读数。
- Cospan xt50-segments / dsh-261217132324-af0f12 / done / F:\new tool\desktop / restricted 只读 / deepseek-official/deepseek-flash。仅发送合成规则。12/12 核对通过，采用 tests/sheet_segment_cases.json。
- Python 针对性 80 项、Flutter 22 项通过，见验证报告。指南 v50-13，57 页 A4，已核对第 6、24 页，PDF SHA-256 DD904BB1D1C43D43920C295263EECBBE5C5FDA3E1A82E2970CB333568FD38CA7。
- packaging/installer.iss 取消旧目录硬编码。python3.15 -B packaging/build_windows.py 默认仅预检。实际构建须先统一 flutter_ui/pubspec.yaml 和 jws2csv.py 的版本，在功能与集中回归完成后使用 --build 5.0 生成新的独立候选目录。源版本仍为 4.1.0。未生成实际应用包、提交、发布、部署或覆盖已有产物。测试仅临时合成安装器，未执行。
- 下一步优先完成独立参考资料的来源和数值核验。当前 git ls-files 未发现受跟踪的 CIF。核对现有合成晶胞、36 条反射、20 组峰和 CIE 参考记录，避免重复建设。重点补足七晶系独立 CIF 与测量参考、真实仪器条件和可验证的外部数据。继续核对任意拼版接入报告、工作流末端、安装环境及更新器。实样、固定机性能、完整回归、Windows 10/11 干净机和正式发布验收仍未完成。

## 2026-12-17 · v5.0 第十四批 · 多智能体并行接力

唯一根 F:/new tool，Windows 工作区 F:/new tool/desktop。继续先功能后全回归，不触碰发布目录、旧安装、已发布标签或无关未提交内容。此批未提交、推送或部署。源版本仍为 4.1.0。

- 工作流已接入每份报告 1 张 2–8 子图拼版。workbench/{report_nodes,workflow_groups,workflow_reports}.py、Flutter report_dialog 与 figure_panels 负责来源解析、预览、编号、嵌图和 0000.zip。修复网格子包横轴反向丢失。文档恢复涉及 documents.py、documents.dart、projects.dart，closedAt 仅在关闭记录使用。12 份同名文档组件核对已通过。
- 更新器在 updates.py、windows_release.py、updates.dart。修复缓存过期、断线恢复与 Windows curl 等待响应时取消。安装器入口 packaging/build_windows.py 仍默认仅预检，真实构建待集中回归后再做。增加 x64 CRT、离线资源、证书、敏感文件及同名输出防护。CrystalWalk 仍依赖 WebView2。更新器退出后需重新下载，无断点续传。
- 晶体学在 structurelib.py、workbench/{analysis,xrd_phases}.py。15 份外部 CIF、Gemmi 0.7.5 参考生成器与冻结数值在 tests/crystal_refs。通过 45 条反射和周期测量。异常占位在独立变体、合成输入和跨对称位置上核对。色度在 workbench/colorimetry.py 与 tests/cie_reference，已核对 942 对轨迹坐标和 594 组 Colour 0.4.7 参考值。两项结果均为数值核对，真实混占、宝石透射和仪器基准仍需补充。
- Cospan 任务 xt50-occ / dsh-261217135031-d886cb / done / F:\new tool\desktop / restricted 只读 / deepseek-official/deepseek-flash。仅发合成规则，JSON 10/10 验收，已纳入 tests/cif_occupancy_cases.json。每组分别核对同元素及异元素的共享位点。
- 本批合计 110 项 Python 和 29 项 Flutter 定向测试、136 项结构引擎自检通过。指南 v50-14，57 页 A4，PDF SHA-256 8bc456b71375142a20c82fd654438b4232b3c46b72b664e42958e7c1b1ac5e51。见[验证记录](验证报告-v5.0.md)和[进度清单](升级进度-v5.0.md)。生成晶体参考的临时依赖位于 Git 忽略的 tests/.ref14，独立于运行时，普通回归不需要它。
- 下批按用户要求继续并行。优先检查光谱独立基准与缺陷、出版版式尺寸与实物字体核查、旧版项目迁移和离线恢复环节。继续梳理真实功能缺口。待功能齐备后集中回归和实机性能，统一版本并构建新目录下的绿色包与安装器，不自动发布。

## 2026-12-17 · 第十五批 · 多智能体交接

源码根 F:/new tool，唯一开发目录 F:/new tool/desktop。保护已有改动和 v4.1 标签。未提交、推送、部署或覆盖发行包。源码版本仍为 4.1.0。

- 主线完成 workbench/gem_windows.py、gem_report 相关界面、导出及历史复用。按实测完整通道与归档条件核对同一测点的特征窗。workbench/line_width.py 校验表头含义、单位和归档标准样。参见 [API](API.md)、[XRD 展宽](XRD展宽验证.md)。
- Cospan 在 F:\new tool\desktop，xt50-pair-bands / dsh-261217140514-6ba82a / done / restricted 只读 / deepseek-official/deepseek-flash。只给合成规则，独立脚本逐组核对结构、9 点、基线、方向、唯一极值、梯形积分和差值，8/8 采纳为 tests/gem_band_cases.json。只读任务期间文件变化提示涉及 tests/nist_gauss 的三个公开数据文件，同步负责光谱的智能体确认由其独立下载并核对。
- 并行工作包括光谱拟合与助手来源授权、出版版式与交互性能、旧库与冻结服务。结果和测试分组见[验证报告](验证报告-v5.0.md)。离线手册和算法资料 v50-15，57 页手册 SHA-256 3f371f0f56dd8f98ce7e05297d84a9e574c5e88471a86585c05397ceba650966。
- 开发机冻结服务仅核对后端。自动审批以 blocked by policy 拒绝递归删除这次的临时冻结副本，F:/new tool/_desktop_build/冻结验证 be389417e92745deaf92c6558c6a00b4 仍占约 241 MiB，Git 已忽略。不要作为发行产物使用。真实模型、物理断网、实际打印、固定机交互、真实样品、全量回归、绿色版和安装器仍待核验。
- 下批继续并行核对工作流、表格绘图、光谱统计及备份恢复功能。保持按功能做必要核对、统一回归后再生成候选包的顺序。

## 2026-12-17 · 第十六批 · 四路并行

Windows 源码根 F:/new tool，工作区 F:/new tool/desktop。原改动及 v4.1 标签保留，未暂存、提交、推送或部署。接手前继续核对 Git 路径及工作树，避免在旧目录执行。

- 主线为 workflows、workflow_groups、workflow_reports、absorption_bands 和对应 Flutter 对话框。ir 和 uvvis 可从质检进入吸光度及吸收带工作流，只接受显式输入单位。沿用原吸收窗算法与窗口编辑控件。模板、跨项目执行、按依赖重算、出版及使用边界见 [API](API.md)。
- 并行完成 spectral_noise、spectral_statistics、spectral_bands 的无峰窗筛查，sheet_editor 和 sheet_plot 的活动格定位，protection 的试恢复和损坏降级。复核后补入红外光程冲突检查和助手的筛查方法说明。
- Cospan 在 F:\new tool\desktop，xt50-abs-flow / dsh-261217142242-979a58 / done / restricted 只读 / deepseek-official/deepseek-flash。只发合成规则，核验技术与单位组合、每组 9 点、方向、非负单峰、唯一极值、还原吸光度和面积。6/6 采纳为 tests/absorption_workflow_cases.json。只读期间提示的 spectral_noise.py 是并行光谱智能体新增的文件。
- 97 项 Python、48 项 Flutter 定向检查通过，见[分组记录](验证报告-v5.0.md)。已更新 v50-16 手册与算法资料，PDF 57 页，SHA-256 2dabc21e1d66c079c55f31976a91305a41321c9534e974762338bd07ff24d5df。上批被冻结副本清理审批拒绝的临时目录仍保留。
- 后续先对照[进度表](升级进度-v5.0.md)核查跨表同步视图、报告与外部计算器交换、迁移和自动更新实际入口。真实研究数据须另获授权。实机性能测量、统一全回归、正式版本号、绿色版、安装器及干净机验证仍未完成。

## 2026-12-17 · 第十七批 · 多智能体功能收尾

核实 Git 根 F:/new tool，工作区 F:/new tool/desktop。v4.1 标签保留，清单仍为 4.1.0，未暂存、提交、推送、安装或发布。源码包含此前大量未提交修改。跨工具接手前须先复核。

- Flutter 表格新增 sheet_compare，编辑数据表时从跨表对照进入，同项目两表的 X 缩放、平移、最近点与返回主表已接入。保留各自 Y 和只读的参考快照，不跨项目、不自动换单位。
- GSAS-II 见 workbench/gsas_exchange.py、gsas_reflections.py、同名 Flutter 入口与[验证](GSAS交换验证.md)。整谱可选带同轮反射表。GSAS-II 未检出，合成导出只用于格式与几何核对。更新器已增加落盘、手动离线与打开目录前复验。GitHub 首次未完成后通过 CNB 下载公开 v4.1 绿色 ZIP，已校验并清理测试文件。见[下载记录](更新验证.md)。
- 主线 workbench/tex_report.py、publication.py 和 workflow_reports.py，出版子包增加独立 tables.tex，工作流保留 report.tex 与 figures。测试 tests/verify_tex_export.py 可复查 5 份 XeTeX 编译。本次使用官方 Tectonic v33 资源，临时缓存位于 Git 忽略的 flutter_ui/build/tex-17-559f/runtime，可临时设置进程 TECTONIC_CACHE_DIR。应用和打包不依赖该目录。首启学习资料 v50-17，57 页手册 SHA-256 b360b90163ec3db60fd836c568370dcb835930d49c6e65873726341b09e15526。
- Cospan xt50-tex-glyph / dsh-261217143128-491d5d / done / restricted 只读 / deepseek-official/deepseek-flash / F:\new tool\desktop。仅合成规则。核对 JSON 字段、编号顺序、中文列名唯一性、长度和目标转义字符，8/8 采纳为 tests/tex_glyph_cases.json，已实际编译。
- [本批记录](验证报告-v5.0.md)共 97 个 Python、51 个 Flutter 定向检查。下批按[剩余项](升级进度-v5.0.md)分别审查蓝图与操作入口，若无重大漏项则进入固定机交互性能和集中回归。先确认当前程序、构建目录和性能脚本路径。保留旧产物。不要将开发机结果当作 Windows 10/11 断网干净机验收，真实样品与校准未核对的专业功能继续标记实验性。

## 第十八批交接　2026-12-17

源为 F:\new tool\desktop，Git 根 F:\new tool。保护所有未提交修改和 v4.1 标签。未提交、推送、安装、部署或覆盖发布产物。当前仍是开发版本。优先查看[进度](升级进度-v5.0.md)、[工作台](工作台验收清单.md)、[科研](科研功能验收清单.md)、[平台](平台验收清单.md)与[验证报告](验证报告-v5.0.md)。

本批已接入六种表格转换、主题持久化、第五条课程入口、尖峰逐点确认、同谱方法比较、取消与恢复、版本差异。补 4 份公开混占结构并修正薄层计量与坐标。开发机 Profile 两类速度门槛均通过，完整包及干净机另验。详见[实施记录](升级实施记录.md)与[接口](API.md)。

Cospan 工作区 F:\new tool\desktop，restricted 只读，deepseek-official/deepseek-flash，xt50-perf-gate，dsh-261217144355-c4e9c8，done。仅派发合成性能门槛用例，6/6 复核通过，落在 tests/performance_threshold_cases.json。并发变化提示对应探针自动清理的临时目录，未纳入任何外部补丁。

下一批接工作流导入、审阅峰到拟合和制图交互，准备隔离旧版脚本的测试数据。功能合并后集中回归，统一更新离线手册、版本与候选包。实验室实物、Windows 10/11 干净机和纸面核对仍需独立证据。

## 第十九批交接　2026-12-17

已完成空项目工作流导入到质检、峰表逐样品复核到拟合、联动图拖动标注、经典衍射混占修复及隔离测试入口。详见[验证报告](验证报告-v5.0.md)、[接口](API.md)和三份验收清单。沿用第十八批工作目录和安全约束。第十九批由三个并行分支及主线复核完成，未追加外部数据派发。

当前清点 Python 81 个 unittest 模块、81 个独立脚本，Flutter 78 个测试文件。这里仅完成定向核对。避免直接 unittest discover 导入独立 GUI 脚本。下一轮按功能收尾、集中回归修复、候选包与独立环境验收继续。待补工作流统计独立连接、布局与结构窗口边界、更新手册和课程、版本一致性、Windows 实机、真实仪器及专业复核。不得把软件自测当作独立实验结论。

## 第二十批交接　2026-12-17

Windows 源码为 F:\new tool\desktop。Flutter 5.0.0、经典引擎 5.0、Windows 5.0.0.0 已统一，构建预检通过。v4.1 标签指向 174742fb739e8c6ff7697f7de9d303f58ef6770f。工作树未提交，未推送或部署。已接入侧栏换位、Windows 独立结构窗口、工作流独立统计，相关兼容字段见 API.md。手册源 handbook.py、lessons.py、learning_docs.py，算法说明源 algorithm_guide.py。新版离线手册 28 章、31 课、60 页，PDF SHA-256 e0ee167551b4731cf5498318d64ad6144ce8db9f1c715f73ed7e955e700593ce。

Cospan xt50-quiz20 / dsh-261217150158-b00506 / done / F:\new tool\desktop / restricted 只读 / deepseek-official/deepseek-flash。仅向模型提供合成题目规则，无工程文件和真实样品。3/3 题按字段、数量和正确答案核对后纳入课程。已开始第 21 批，需核对两个隔离 Python 回归进程、Flutter 全量结果与静态检查。构建验证须使用独立候选目录，勿覆盖发布版。

## 第二十一批交接　2026-12-17

主仓库 F:\new tool，开发目录 desktop。已清理旧安装程序、旧版临时验证程序、历史 UI 截图及可再生缓存，均使用回收站。未删除历史数据库、示例、发布说明、Git 备份、回归样例和 v4.1 标签。原 Start.cmd 的通配符入口已停用，后续须通过候选验证生成本地启动记录。当前用户明确要求全部完成后再上传 GitHub 和 CNB，仍有正式验收未完成，不要提前提交、推送或发布。

蓝白科研工作台已设为常驻首页。Ctrl+O 归入当前样品，旧窗口权限已关闭。Flutter 基线 340 项通过，Python 82 模块共 416 项及 54 个非弹窗脚本通过。不要在用户桌面单独运行旧 Tk 测试，run_isolated.py 默认列出并排除 27 个历史模块。未把这些排除项计作通过。见验证报告、升级实施记录和 API。

## 第二十二批交接 · 2026-12-17 本地候选已验证

接手以本节和[验证报告末节](验证报告-v5.0.md)为准。唯一开发目录为 F:\new tool\desktop。v4.1 在原提交上保留，当前未提交修改需保留。已按用户指示暂缓 GitHub 与 CNB 上传，全部验收完成前不要推送或发布。

- 从根目录 Start.cmd 启动。已核对 verified-v5.0.json 指向 candidate-v5.0-a479l4ap。蓝白工作台和新版图标已进包，历史图形脚本仅在隔离桌面复测。勿将旧目录、旧数据库或本机凭据带入交付物。初次使用不自动合并旧数据库。
- 第二十二批包括每列独立的显示偏移、图注和导出记录，项目包校验顺序、Windows 退出保存、安装包与绿色包检查。初次引导与三套合成练习、60 页手册、示例工程已随包提供。中间构建已移入回收站，保留工作台和用户数据。
- 本机汇总为 Flutter 348 项、Python 425 项及独立脚本 81 个通过，含修复后复跑。旧 Tk 脚本仅用 python3.15 -B tests/run_isolated.py --suite compatibility。新建候选后在使用前执行 python3.15 -B packaging/verify_candidate.py <新候选目录> --window --record。不要在已写入研究数据的候选上做清理或复位。
- 下一步按[升级进度](升级进度-v5.0.md)补固定机性能、干净系统迁移与卸载、真实科研数据和纸面输出复核。实验性结论暂不升级。

## 第二十三批交接 · 2026-12-18

最新用户规则优先。每阶段结束清理无用备份与可再生成文件，保留研究数据、唯一副本、版本证据和必要回退材料。源码与 README 可在不拖慢开发的情况下提前同步 GitHub 和 CNB 开发分支。全部检查和测试通过后再集中制作交付包。不要把测试编译视作发布，不要复制本机配置、真实项目或凭据到仓库。

当前 Start.cmd 保持指向第二十二批已验证目录。新规则前已启动的第二十三批中间构建仅用于核对，未改入口。已移除重复引擎、PyInstaller 临时文件、旧面板探针调试缓存与测试缓存，共 560814754 字节，移入回收站。保留 LaTeX 离线资源及测量报告。

启动时更新提示和自动检查节流、数据根与主题原子保存、同名 CIF 切换、三维视口重绘均已修复。见[性能测量](交互性能测量.md)及[验证报告](验证报告-v5.0.md)。下一轮继续补真实安装迁移、前台性能、科研和打印验收，避免重复打包。上传时同步 README 与验证状态，留意独立开发分支和本机主工作树的差别。

### 第二十三批同步回执 · 2026-12-18

GitHub 与 CNB 的 dev/v5.0 已核实指向 53fc25f1ce1463767b9763d962c49ecc513fb0ab，树 9bd384677d09f25904eba46b28ee09ff9a9edade。开发快照含 494 个变更文件，更新了 README，GitHub 回读的 README 对象 d5eeec5bb69ff96d32dadcbfaafde4c26a2f2f21 与本机一致。未推送 main、标签或 Release。GitHub Git 连接不稳定时通过官方 Git 数据 API 逐项校验对象，未改全局配置。

本机仍检出 main，实际索引未改动。该快照通过临时索引生成，主工作树保留原有修改。后续以 git diff dev/v5.0 配合核对该分支树与未跟踪文件，防止把主分支状态误当作尚未同步的内容。不要通过切换、回退或清空当前工作树消除差异。新开发快照必须以远端开发分支已核实的最新提交为父，不强推。4 张 tests/rst_* 下历史临时图保留于本机，不随源码上传。当前回执写于上传后，随下一批合入。

## 第二十四批交接 · 2026-12-18

已接入 X/Y/右 Y 列物理量、共享范围精确输入，以及工作流图注。见 API、验证报告、工作台验收清单和手册第 5 章。旧结果不重写，旧草稿可读。出版范围检查要同时考虑同一数据点的 X 和 Y 坐标。77 项 Python 和 29 项 Flutter 通过。交互 HTML 和 Markdown 已更新，当前 PDF 为第二十二批印刷快照，全部检查完成前不重复打包。源码同步以 dev/v5.0 的实际分支头为准。

### 第二十四批同步回执

GitHub、CNB 的 dev/v5.0 均核实为 cbc0e7b66d9ce44bc0d4f02c3ef3102ab4272b01，README 已更新。临时索引已清理。main、v4.1、原暂存区和四张历史测试图保持原样。后续继续按批次同步开发源码，完成全部检查再构建绿色版、安装包及发布。历史段落中等待全部验收才同步源码的要求已经变更。

## 第二十五批交接 · 2026-12-18

科研工作流可切换「自由画布」。顶部横柄用于移动，正文拖动仍用于连线。模板可保留位置，自动排列可清除自定义位置，帮助旧版交换。仅更改布局保留检查点。已补单项目包恢复旧版结果依赖和前端拼版依赖提示。见平台验收清单、API 和验证报告。56 项 Python、18 项 Flutter 定向核对通过。离线 HTML 和 Markdown 已更新，PDF 仍为较早的印刷快照。下一步继续核对真实仪器流程、平台兼容和长任务恢复。开发版源码按批次同步 dev/v5.0，未构建安装包。

### 第二十五批同步回执

GitHub 与 CNB 的 dev/v5.0 确认均为 331e8f57bc10e223027dc0d84fde955ae75f82c6，README 已核实。main、v4.1 和原暂存区保持原样。已清理本批临时索引、传输副本和初轮测试日志，保留最终核验记录。本回执随下一批源码同步。

## 2026-12-18 科研工作流与恢复阶段

剩余工作合并为三个阶段，详见升级进度。UV–Vis 已支持 CIE 逐件复核和对照报告，禁止从模板携带确认。工作流报告增加进程退出后的编号子包恢复，重新打开任务、确认并预览后再导出。分析结果目录中的 .report-*.partial 和 .index 可能是尚未恢复的进度，请勿按通配符清理。97 项 Python、29 项 Flutter 定向核对通过，详见验证报告。交互手册和 Markdown 已更新，印刷 PDF 在最终冻结时更新。

下一阶段集中验证和修复，先核对尚缺的真实科研、仪器、旧库和整机资源。继续使用 F:\new tool\desktop，勿启动旧 UI。源码用独立索引同步开发分支，不覆盖现有工作树。开发检查通过后再统一构建候选。

## 2026-12-18 集中验证与修复

工作流与恢复源码已同步 GitHub 和 CNB 的 dev/v5.0，提交 d2dc441425d18c3a2e6a8011ae6ecb075b4d5949。随后完成集中回归和 XRD 修复。见验证报告末节及 docs/集中回归记录-v5.0.json。现有测试清单全部有通过记录，含修复后复跑。CLI 无需 NumPy，工作台单相比对不再抽取部分模拟点。更新算法说明的两个版本及首启资源标识。印刷版使用说明书仍待冻结。

继续处理集中验证中的实机与专业验收缺口。实样、真实仪器、GSAS-II 和各项干净机结果不能从自动化测试推断。构建阶段须遵守用户的先检查再构建要求，勿在原有发布路径重复生成安装包。

### 集中回归同步回执

GitHub、CNB 的 dev/v5.0 已核对到 82f9816d7ce053abd6802359b5a411e4f5c2316c，README 一致。main 与 v4.1 不变。临时源码副本与上传中转文件已清理，30 个与原件哈希一致的回归样例副本移入回收站，保留测试记录。四张历史图片未上传未删除。本回执在同步后写入，随下次有实际改动时同步。

## 2026-12-18　集中验证续接 · 实测光谱与干净机工具

从 dev/v5.0 的 82f9816d7ce053abd6802359b5a411e4f5c2316c 继续。工作流与恢复已合并，余下集中验证与修复、构建与交付两个阶段。已完成 8 份 CC0 实谱核验、反射误用防护、单通道单位选择、仪器单位回查、旧任务恢复和离线核验脚本。结果、限制及出处见[验证报告](验证报告-v5.0.md)末节。不要把旧报告解释成通过新单位校验的结果。

- Cospan 标签 xt50-opt27，Job dsh-261217173021-30af4f，工作区 F:\new tool\desktop，deepseek-official/deepseek-flash，restricted、readonly，DONE。只发送合成表头规则，审查纳入 tests/optical_signals.json 的 18 项用例。只读监控提示的三个文件分别来自并行的离线指南和实谱测试、主线单位测试，已核对。
- 22 个 Python 模块去重复后 134 项通过，Flutter 三个文件 14 项通过，Dart 有 3 条 Material 弃用提示。核对单字母 R 通道名与明确单位声明，已修复首次界面复测的误拦截。未重新执行全套测试。手册与课程 HTML 对应首启资源 27，印刷 PDF 待定稿。
- 尚需独立盲样、实际仪器和 GSAS-II 对照、印刷核验、完整工作台性能和冻结前全量回归。候选构建只做过无 --build 的预检。通过检查再生成包，然后按干净机核验.md 在独立 Windows 10/11 环境核验。不要启动旧包或覆盖旧发布。

### 公开实谱与离线核验同步回执

GitHub 和 CNB 的 dev/v5.0 已核对到 80ad59ffbe3f2abd4e11bfeaf15e3e61917141e9，源码树 6aeb85527a081fafa570237878a7d484a18cc88d，README 已更新。main、已发布 v4.1 标签和工作树原暂存区保持不变。4 个测试目录内的 8 个重复样例比对哈希后移入回收站，保留日志。四张历史图片未上传未删除。本回执仅存本地，随下次源码修改同步。下一步延续集中验证，未构建或发布。

## 2026-12-18　图上选峰和中断恢复

基于 dev/v5.0 的 80ad59ffbe3f2abd4e11bfeaf15e3e61917141e9。新增全采样点区间选峰、分通道初值草稿、固定与约束保护。学习资源 28 同步图上添加与撤销练习。补上项目包、输出、恢复中断保护和多文档大表联动核验。详细证据见[验证报告](验证报告-v5.0.md)末节。

- DeepSeek 任务 xt50-fit28，Cospan Job dsh-261217174658-33ef29，F:\new tool\desktop，deepseek-official/deepseek-flash，restricted、readonly，DONE。仅提供虚拟不等距网格规则，16 项 JSON 用例逐点计数通过，纳入 tests/fit_window_cases.json。并行 Flutter 代理创建的 workspace_integrity_test.dart 触发工作树提示，已核对。
- 27 个模块 153 项 Python 测试，6 个文件 11 项 Flutter 测试通过。没有整机断电或实际满盘测试。切勿按文件名批量删除旧库 .partial 或 .restoring-*，可能含未恢复的用户记录。
- 继续集中验证与修复，剩余真实仪器与 GSAS-II、独立盲样、系统剪贴板与实机性能、印刷版手册冻结及全量回归。通过后再进入构建与交付，在独立 Windows 10/11 环境核验安装、升级、离线、卸载保留数据。

### 图上选峰与数据保护同步回执

GitHub 和 CNB 的 dev/v5.0 已核对为 08151256aee2e7b6b40059b87358dcd4b3cf093a。GitHub 树 c7cba74688b744aa0233163a27c24108d44d8535、README 与本地一致。构建依赖预检通过，未生成新包。已移走三个回归目录下共 6 个与示例原件哈希相同的测试副本，保留日志。上传中转文件已清理。主分支、v4.1、真实暂存区不变。四张历史图片未删除或上传。回执本地留存，随下次实质修改同步。

## 2026-12-18　合并集中验证与修复

从 dev/v5.0 的 08151256 接手。科研表格 TSV、新版手册和经典说明、更新来源复验、候选包与独立离线检查均已接入。开发树全量回归 542 项 Python 单测、81 个脚本、390 项 Flutter 通过。3 个初次失败模块已修复复跑，计数与未测项见[验证报告](验证报告-v5.0.md)末节。印刷版已更新到资料版本 29，分 63 页，更新方法见[实施记录](升级实施记录.md)末节。

DeepSeek 任务 xt50-doc29，Cospan Job dsh-261217180637-acc1b4，工作区 F:\new tool\desktop，deepseek-official/deepseek-flash，restricted、readonly，DONE。仅提供虚构链接规则，12 条 JSON 样例均已核对，5 条离线、2 条源码、5 条拒绝，纳入 tests/document_link_cases.json。另补 9 条异常路径。

剩余工作按集中验证与构建交付归并，说明书、回归记录、源码同步和临时文件清理随阶段处理。专业实测与干净机证据尚不齐全，实验性标记保留。避免使用旧版入口、清理未知备份或在已有产物目录覆盖构建。

### 2026-12-18　源码与 Windows 候选包回执

开发分支 dev/v5.0 已在 GitHub、CNB 和本机核对到 d1b97e3352a00af009e93fada7e51621801f2341，树 898bc3e3b7903468174605189f5acbd0e7b5ddfe，GitHub README 58bf9773d5a59401045f494156044639806494c5。main、v4.1 与实际暂存区不变。四张历史图片保留在本机。本回执仅留本地，随下次实质修改同步。未创建远端 Release。

- 本轮另跑 6 个集成脚本。六种列转换、十万行表格草稿与选区、百万点光谱、五份 TeX、旧库升级及恢复、CrystalWalk 全部通过。首帧 1522 ms 是单次 Flutter 测试值。Tectonic 在默认位置缺少格式文件，当前进程将 TECTONIC_CACHE_DIR 指向 desktop 下 flutter_ui/build/tex-17-559f/runtime 后离线通过。不要移走该缓存。
- 本机开发检查通过后统一构建一次。候选目录 F:\new tool\_desktop_build\candidate-v5.0-1hsejk63。绿色 ZIP 106722189 字节，SHA-256 4d23d6ea836662fe8104d4794df94ac07aec98a92ce7612b0fbb8fccd493dfcd。安装器 73101701 字节，SHA-256 e81ab903cdae4f5ecfced5be72d5d65ddc891d2d76a3f3acf6f4f1e59a39e922。清单 SHA-256 a2beac1753e9d16ead9580ecb6d770ee9cd21232a8bd65e0fa846ca86b341c03，脚本 423ff51e80de26c34d832b28258676745d99cddbb7cf7ce306c0700457dff65c，核验指南 37fb9237c537facd0d113ac62298ac818aa8ac7f3ead18f9eae034b3a54de56a。
- verify_candidate.py --window --record 通过。逐文件校验 2979 份，PE 版本及当前蓝白图标、冻结服务、CIE、CIF、XRD、宝石观察、偏移、离线示例和 Wasmtime 通过，两次隔离桌面启动及退出通过。Start.cmd 已指向本候选，CheckOnly 通过。包外核验脚本使用 -RequireInstaller 在开发机通过，见 offline-verification-ec4d15.json。两次服务启动恢复 4 个项目、7 份原件与 13 个结果，七种出版格式通过。未执行安装程序。构建日志中的 WebView CMake 策略、Matplotlib 测试资源及可选 Qt、pycparser 预生成表警告仍留档，见 flutter_ui/build/pack-d1b97e33-376d8cdf.txt、candidate-test-1hsejk63-ae0136.txt。
- 当前阶段清理了 14 个同哈希样例副本、18 个试印文件。经核对，本候选 engine 和 work 内 2517 个重复或中间文件共 248377019 字节移到回收站，未清空。保留两个包、应用目录、报告和日志。清理后再次核对发布清单、启动器目标通过。
- 剩余交付验收优先复用这一候选，按干净机核验.md 在 Windows 10/11 核对离线首次启动、缩放、迁移、升级、卸载与数据保留。独立真实样品、仪器、GSAS-II、系统剪贴板、前台性能与纸面打印仍需复核。未签署正式验收或发布。

## 2026-12-18　候选复验与交付缺口

复用 d1b97e33 和 candidate-v5.0-1hsejk63。两个附件摘要均已重读核对。联测记录、公开可复核的离线回执和工作台测量见[候选包联测](候选包联测-1hsejk63.md)。五轮延迟中位数 624.682 ms，晶胞和球棍旋转分别 99.49、62.97 FPS。121 份源文件、五份谱、合成 CIF、ZIP 和冻结服务摘要复核通过。勿把隔离桌面当作正式包前台实测。

DeepSeek xt50-clip30，Cospan Job dsh-261217183835-94dc94，F:\new tool\desktop，deepseek-official/deepseek-flash，restricted、readonly，DONE。仅传虚构数据规则，8 组合成样例验收后纳入 tests/windows_clipboard_cases.json。10 万行 × 4 列双向 TSV 与 UTF-16LE 核对通过。4 项剪贴板保护和 5 项性能测试通过，两个 Dart 文件分析无问题。

本机拒绝 CreateWindowStationW（WinError 5）。专用 Release 入口对错误窗口站名返回 40，未接触系统剪贴板。原生正向验证及 Excel 仍待测。未使用已有个人虚拟机，未更改系统权限，未重建或安装产品。专用测试工程、两个同哈希样例副本已移入回收站。下步复用原候选，优先独立 Windows 10/11 快照的安装、升级和卸载实测，纸面和专业复核见联测记录。

### 候选联测同步回执

GitHub 与 CNB 的 dev/v5.0 已核对为 ab23f7d2ed214990fe702471036b6a1078887526，GitHub 源码树 261541a74b7ce5ef15406664be78d5bac387d8c5，README 96519e7c2ef312c1e085c2fc3cd14c5ecf413577。13 个文件仅涉及测试、报告和说明。原候选包 2979 份文件复验通过，Start.cmd 仍指向 1hsejk63。未发布，main、v4.1、真实暂存区和四张本地图片均未变更。此回执仅保留本地，随下一次实质修改同步。

## 2026-12-18　GSAS-II 官方程序与排除区

已在本机隔离环境实际运行 [GSAS-II 交换验证](GSAS交换验证.md)，三组合成两相谱与 21 份摘要复核通过。旧候选冻结服务的普通两组通过，排除区组第 429 行被拒。开发源码已修复并联通 Flutter、本地服务和 SQLite，明确排除区、角度来源和 RMSE 用点。定向 Python 26 项、对话框 4 项、服务联测 1 项通过。复跑入口在 tests/verify_gsas_reference.py 和 tests/verify_gsas_wire.py。

DeepSeek xt50-xrd31，Cospan Job dsh-261217185531-8539e5，F:\new tool\desktop，deepseek-official/deepseek-flash，restricted、readonly，DONE。仅给虚构网格与区间规则，12 个无效输入经核对纳入 tests/gsas_invalid_ranges.json。

保留 d1b97e33 的 1hsejk63 原候选，Start.cmd 未切换。不能把当前源码及文档当作旧包的逐文件基线。旧包校验按原快照与离线摘要执行。构建依赖预检通过，隔离运行 20542c6908 的打包检查 12 项、参考交换复测 3 项通过。下轮优先实测样品和独立仪器验证，更新手册的排除区步骤，功能冻结后统一回归再重建。干净机、前台、系统剪贴板、纸面与独立专业验收仍待完成。

### GSAS-II 官方联测同步回执

GitHub 与 CNB 的 dev/v5.0 均已核对到 875acf3b402a8d77b403162507dcbe39ebc223b2，对应源码树 c3ee6cb3fd8ccc9984851e9229859661d30de618，GitHub README 80ed93c6294801eb67b59ec4a70f7cd56172085b。仅纳入本轮 26 份文件。main、v4.1、原暂存区与 4 张本地图片保持不变。未构建、未发布。已移入回收站 4 份同摘要样例、测试下载包和临时环境，保留 flutter_ui/build/gsas-lab-5f6695f4 下复跑所需的 GSASII、ref 和日志，均不进源码。回执本地保留，下次实质修改时带入。

## 2026-12-18　公开实测 PNC、GSAS STD 与手册

[ILL D1A 联测](GSAS交换验证.md)已完成，入口 tests/verify_gsas_neutron.py，参数 --flutter 可走真实对话框、本地 HTTP 和临时 SQLite。核对结果见 tests/gsas_neutron_d1a.json。原件 2679 个采样点、贡献数 1–10，不可省略权重。固定版本直接打开原件少一个末点，使用本工具三列 XYE 往返可保留末点。仅支持单 BANK 定宽计数，.raw 不泛指厂商二进制。科研结论仍需独立基准。已更新首次安装学习资料的文件名，PDF 63 页 189 个链接，第 15 页已复核。

DeepSeek xt50-gsa32，Cospan Job dsh-261217191151-3d993b，F:\new tool\desktop，deepseek-official/deepseek-flash，restricted、readonly，DONE。仅给虚构格式规则。12 个异常 BANK 头均纳入，其中超限点数样例同时越过角度上限，已将步长从 5 改为 0.01 隔离原因。前端协作接入导入与归档，本机复审增加缺失类型拒绝。77 项 Python、16 项 Flutter、两条界面联测通过，详见[验证报告](验证报告-v5.0.md)。

旧候选 1hsejk63 不含两轮 GSAS-II 更新及新版手册，仍不发布。下一步补实测多相、独立仪器和旧项目验收，继续核对干净机、剪贴板、前台和纸面。正式构建前需要当前源码集中回归。

### ILL D1A 实测与手册同步回执

GitHub 和 CNB 的 dev/v5.0 均为 73f71c9114305a43fa05d91c61ea9220d348865b，树 e3208fff9a4e1dd8bba7870fd4a407a604846296。GitHub 首次连接失败，同一提交重试成功，README 459ba33eec3deced6d3df3c028f895e2188a469d。36 份文件，main、v4.1 和实际暂存区未改。四张本地图片仍保留。试印目录和六个重复示例副本移入回收站。复跑路径为 flutter_ui/build/gsas-lab-5f6695f4，可同时作为 --data 和 --gsas-root，解释器位于其 ref/Scripts/python.exe，成功联测日志 d1a-57c2ec.log。该环境和公开原始测量文件均未上传。旧包未重建，未发布。此回执保留本地待下轮同步。

## 2026-12-20 · Codex 接续 OPUS 原件与报告

以[新版进度表](升级进度-v5.0.md)为准。大版本完成功能后先发布，小版本再集中回归、修补和复验。开发中只做必要核对。保留原 15 个方向和附加交付物。开发源码和 README 可同步 GitHub 与 CNB 的 dev/v5.0，保护 main、v4.1、用户暂存区和四张本地 PNG。旧候选不含本轮功能，不作正式包。

- 工作台样品及工作流入口已接 [OPUS 逐文件选谱](OPUS光谱.md)。见 workbench/opus.py、server/routes_desktop.py、flutter_ui/lib/ui/opus_import.dart。样品元数据和结果来源保存选块，样品详情和 HTML 报告可核对扫描设置。3 个公开文件、7 块读回，1 个吸光度点与独立断言吻合。Dart 定向分析 4 条弃用提示。未运行新增合成及界面测试，未全量回归、打包或发版。
- Cospan 工作区 F:\new tool\desktop，deepseek-official/deepseek-flash，restricted、readonly。xt50-opus34，dsh-261219235813-1dc764，done，10 条合成异常全部通过格式、字段和无效条件核对，纳入 tests/opus_invalid.json。此前迁移样例 dsh-261217192859-bec27a 同 ID 回收，done，8 条草稿待迁移阶段评审，未计入通过数。
- 下一步沿用 JWS 和已有光谱处理，补测量条件与单位、处理历史和信号质检，再将峰高与积分同参考浓度、空白和质控绑定到模型版本。保留厂商方法执行与本地重建的区别。仪器联动需按可用接口和实机证据逐项启用。

### OPUS 同步回执与 JWS 新入库

GitHub、CNB dev/v5.0 均已确认 8bbdbf367560745df409474927c1625dc0d949ff，README cfe626e79d56018e6b4a1c3b6edd1b9c6d8cbd91。公开 OPUS 样本在 flutter_ui/build/opus-ref-34bb7。已清理参考 wheel 和复验后未运行的 v4.1 临时 ZIP。

workbench/jws_metadata.py 为新入库检查，原读取器继续服务旧项目。保留原通道名，附信号代码和步长来源，批量与工作流核对顺序。[合成核对](验证报告-v5.0.md)覆盖项目报告、错误点数和交换通道。未验证实机、额外通道类型和完整条件。继续从工作台光谱定量与报告推进，已有 speclib.linear_calibration 和经典工具路由可供复用。

### JWS 同步回执

GitHub 与 CNB 的 dev/v5.0 均为 30062abf38852ac3d242d545be0e45678c554ba2，树 3c5306ad702f4e8000b80db1e39854067e68d770，README a58adbeca363c0811be57c5d1979df6a47256a8b。GitHub 常规连接重置后使用 Git 数据接口复现相同树与提交，校验后快进，远端读取核对通过。main、v4.1、实际暂存区均保留。此回执随下批同步。

## 2026-12-20 · 光谱定量、报告与第 32 课

最新安排为先完成功能开发，再统一测试和微调。按此前发布安排，大版本功能齐备后发布，小版本集中回归与修补。不要逐项循环测试或重建旧候选。

- workbench/quantitation.py 连接现有 speclib 标定与反算、spectral_bands 全谱窗口和条件核对。project/analyze 保存 quantitation，独立预览路由见 API.md。Flutter 入口为样品的「光谱定量」。同项目选择标准、空白、质控及未知样，按结果版本导出。workbench/quantitation_plot.py 提供校准图、残差及附件。该功能仍属实验性。
- 应用内手册源文件是 workbench/handbook.py 和 lessons.py，课程目标核对位于 quantitation_lab.py。已同步离线 Markdown、HTML、65 页 PDF 与 packaging/handbook.json。以后仅在功能和文档齐备时统一更新印刷版。
- DeepSeek xt50-quant36，Cospan dsh-261220001543-c152bc，F:\new tool\desktop，deepseek-official/deepseek-flash，restricted、readonly、done。仅发送虚构规则，8 组标定输入均通过规则审查，收录在 tests/quantitation_cases.json。完整测试留待后续统一执行。此前已核对合成教学链路和出版输出，详见验证报告。
- 下一步继续多变量模型、分组交叉验证、独立测试集和仪器漂移。保留原 15 项和厂商方法兼容、仪器联动等未完工作。不要把实验性校准结果用于正式鉴定。

### 光谱外标与课程同步回执

GitHub 和 CNB 的 dev/v5.0 均为 8a1498b6070f1f48c028d26c6e2c698c8b4d6794，树 c230b8c30c7f99ad5ad5f258e9ff9e2b447fb8f3。GitHub 常规推送超时后通过 Git 数据接口核对 PDF、树和提交摘要，再快进同一分支。手册临时目录已移入回收站，四张本地 PNG 未上传。下批同步本回执。

## 2026-12-20 · PLS1 分组验证、沿用模型与质控漂移

先继续完成功能开发，后续统一测试与微调。现有分支 dev/v5.0，主工作树仍是 main，加独立索引同步指定文件。保留 v4.1、真实暂存区和四张本地 PNG。

- 新入口为项目光谱操作中的 PLS1 多变量定量。workbench/pls.py 负责来源、数据准备、验证及已存模型复用，pls_model.py 实现单响应回归，calibration_drift.py 支持两种定量历史，pls_plot.py 负责报告和附件。Flutter 入口为 projects.dart 和 pls.dart。见[使用说明](多变量光谱定量.md)和 API.md。
- 参数与分组核对、成分秩不足、折外统计、独立测试泄漏、质控历史去重、母模型锁定、原件变动和超范围拒绝列入统一测试清单。本批未执行分析器、数值测试、组件测试、构建或发布，未更新合订 PDF。后续文档收口时将本批专题并入印刷版。
- Cospan xt50-pls37，dsh-261220002817-f29870，F:\new tool\desktop，deepseek-official/deepseek-flash，restricted、readonly、done。仅提供虚构分组规则。8 条分组草稿收录在 tests/pls_groups.json，3 条有效和 5 条无效，待统一测试。
- 接续原方法和仪器联动。优先从可审计的仪器导出目录、可读取的厂商记录和本地统一交换入口入手。按机型与有效授权区分结果查看、原方法执行、本地模型重建及实机采集。不要把本工具的模型 JSON 当作厂商可执行方法。

### PLS1 同步回执

GitHub 和 CNB 的 dev/v5.0 均为 c12b53f9e6ccae77a9a53a6322807bc9a144449d，树 3403dea2a70970efef4217473dcf001c4a5d8b5f，README 920ed517b54b9cdc7d6df83f00ac106b967185b2。已同步 19 份开发文件，main、v4.1 和实际暂存区未改。该回执随下批同步。

## 2026-12-20 · 仪器导出目录与方法记录

- 继续在 F:\new tool\desktop 开发，按最新要求先完成功能，再统一测试和微调。本轮未运行应用、测试、分析器或构建，未替换发布包或合订 PDF。
- 入口见 [仪器目录与方法记录](仪器目录与方法记录.md) 与 API.md。Flutter 的 projects、instrument_inbox、instrument_method 对应 server/routes_desktop.py 的四个接口。workbench/instrument_inbox.py 负责稳定接收与工作流衔接，method_fields.py 和 instrument_methods.py 负责字段、附件及版本比较。原件存于本机项目记录，普通导出隐藏附件内容。desktop/jws2csv.py 修正 SPC 标头解释。请在统一验证阶段覆盖升级实施记录的待测项。
- DeepSeek xt50-method38，Cospan dsh-261220003755-1832c8，F:\new tool\desktop，deepseek-official/deepseek-flash，restricted、readonly、done。只提供合成字段规则。采用两份各 8 项的 CSV 草稿，保存到 docs/示例工程，预期差异见练习文档。
- 后续保留原计划 15 项。接续厂商结果与自建模型的复现实证、原厂授权适配和仪器状态查询。目录监看仅属于文件层联动，不能据此宣称已控制实机、已执行专有方法或完成等效性验证。按机型和授权证据分别开放。

### 仪器目录与方法同步回执

GitHub 和 CNB 的 dev/v5.0 均为 a90a6346c28d1e359401b2cbbe893235225153b1，树 6d390c3b8185507e8e62030c7f2800aa21bd6462，README 196ad3be84e00d3898f6e7800f57f4d5c21d6801。本批 23 份开发文件。main、v4.1 和实际暂存区未改，四张本地图片未上传。此回执随下一批同步。

## 2026-12-20 · 厂商定量结果对照

- 继续在 F:\new tool\desktop 工作。项目中选择已存外标或 PLS1 结果，进入「厂商结果对照」。[操作说明和示例](厂商结果对照.md)及 API.md 已更新。后台 vendor_exchange、vendor_comparison、vendor_plot 分别处理读取、配对和出版，复用仪器附件机制。Flutter 入口 projects.dart 和 vendor_comparison.dart。
- Cospan xt50-compare39，dsh-261220005037-eec980，F:\new tool\desktop，deepseek-official/deepseek-flash，restricted、readonly、done。仅提供第 32 课虚构数据，采用合成 CSV 两条和 XML 五条，保存至 docs/示例工程。预期结果见专题文档。本轮未运行应用、测试、分析器或构建，合订 PDF 与安装包留待功能齐备后更新。
- 继续保留原计划。外部结果交换和差异对照不证明原方法已被执行或等效。后续继续机型与授权能力登记、仪器适配与状态查询，并按实际证据限制实机操作。

### 厂商结果对照同步回执

GitHub 和 CNB 的 dev/v5.0 均为 5125d9e88a77b821d7c4fe665984150d8901c7dd，树 1faafd20b4874624a0198b4086f4687b0364531a，README be706009b6422f13fe4c39dfa983bdac8edf5f3f。已同步 23 份开发文件，保留 main、v4.1、真实暂存区和四张未上传的本地图片。回执随下一批同步。

## 2026-12-20 · 本机仪器档案与状态

- 开发目录保持 F:\new tool\desktop。新增 workbench/instrument_profiles.py、instrument_status.py、visa_status_worker.py 及 Flutter instrument_profiles.dart。Windows 本机档案独立于项目，仪器接收只保存指定修订的描述和历史事件。详见[档案与状态](仪器档案与状态.md)与 API.md。
- Cospan xt50-status40，dsh-261220005852-d76434，F:\new tool\desktop，deepseek-official/deepseek-flash，restricted、readonly、done。仅向 DeepSeek 提供虚构字段，六份状态快照按约定审查后存入 docs/示例工程/仪器状态。仅作离线练习。
- 本批未启动应用、访问设备、运行测试或构建。VISA 身份与状态字节查询仍为实验性，不推断具体机型兼容性。真实设备采集、原厂 SDK 授权执行、许可证和实机独立验证仍未完成。不要在开发环境自动试探硬件。
- 保留原计划 15 个方向。接续可在无厂商驱动环境完成的光谱多通道、样品与参考背景、处理历史互通和报告。按用户要求先完成功能，再集中测试和微调，最终更新合订手册与发布包。

### 本机仪器档案与状态同步回执

GitHub 和 CNB 的 dev/v5.0 均为 2744d7ff565f8d46d8258bcf4c3e50810c5f5f28，树 b04395ce4f24b0409aa64a7719c340a2665af6df，README 090e15b4ad3dacfd36eba700eac36c5d5b7b3ecb。已同步 30 份开发文件，保留 main、v4.1、实际暂存区与四张本地图片。回执随下一批同步。

## 2026-12-20 · 样品与参考校正、派生谱

- 开发目录 F:\new tool\desktop。新增 workbench/beam_correction.py、beam_records.py、beam_plot.py 和 flutter_ui/lib/ui/beam_correction.dart。项目页、API 和版本历史已接入，详见[使用说明](样品与参考校正.md)。本工具的派生来源已贯通，原厂完整处理历史仍有缺口。
- DeepSeek xt50-beam41，Cospan dsh-261220010743-d11003，F:\new tool\desktop，deepseek-official/deepseek-flash，restricted、readonly、done。仅使用虚构计数。两份各 17 行的样例已按合成规则核对并保存至 docs/示例工程。未运行应用、分析器、数值测试、构建或发布。
- 续接原计划中的仪器格式和批量数据处理，优先处理目前拒绝或仅取首条的多子谱、通道与坐标记录。结合公开规范和可用样本划清支持范围，避免将时间、空间或序列坐标误作光谱横轴。其余 15 个方向、厂商授权接口、独立基准及正式交付保留。按照用户顺序先开发，再统一测试与微调。

### 多通道参考校正同步回执

GitHub 和 CNB 的 dev/v5.0 均为 70c3cc9a34748241fd7c39e8c4e4566984f64abe，树 28a73a440e69473e54aed2d7a6c61626f2131fba，README 1534ae7fec4569cf8603e533bb288da020874f33。同步 25 份开发文件，main、v4.1 和真实暂存区未动，四张本地图片未上传。此回执随下批同步。

### 第 42 批 · SPC 选谱与序列交换

- 续接 70c3cc9a。workbench/spc.py 和 spc_export.py 负责解析和交换。项目、仪器目录、快照重开、方法记录、批量、参考校正和报告已接入。导出走统一分析结果目录，避免记录找不到所选目录内的文件。详见 [SPC](SPC序列与子谱.md) 和 [API](API.md)。
- Cospan 任务 dsh-261220011743-a9bd53，标签 xt50-spc42，状态 done，工作区 F:\new tool\desktop，deepseek-official/deepseek-flash，restricted / readonly。只发送虚构数值规则，返回 5 帧共 60 个强度，核对格式和数值后纳入示例。两个并行任务分别承担 Flutter 与流式导出，主线程负责读取、存储、接线、审阅和文档。
- 按用户要求先开发，未运行程序、测试、分析器、构建或实机验证。统一阶段需覆盖单谱兼容、子谱顺序、独立目录边界、异常头、Z/W 单位、浮点及定点、归档重开和 ZIP 复核。后续继续厂商多谱与处理记录、定量及报告、原计划 15 个方向遗留工作。无正式版发布。

### SPC 序列开发分支同步回执

GitHub 与 CNB 的 dev/v5.0 都已同步到 337b5ac39574f0d0ab53be5f808f60597b815a6c，树 fef67be89bd0edf89f02a8c00d69ff198ac147bf，README d1e5a14dab65e0d97f00da387f41a6b7cd8ca0e3。本批 26 份文件，保留 main、v4.1、真实暂存区及四张本地图片。回执随下批同步。

### 第 43 批 · OPUS 时间序列与帧追踪

- 续接 337b5ac3。新增 opus_series.py，复用既有 OPUS 选块和 SPC 通道排序、全帧 ZIP。SRT/ERT 为秒，支持存谱区间、跳采和单个末尾填充字。公开实谱的原始布局和待核对数值来源见 [OPUS](OPUS光谱.md)，未分发外部原件。保留一维路径。
- Cospan 任务 dsh-261220012634-89864a，标签 xt50-opus43，状态 done，工作区 F:\new tool\desktop，deepseek-official/deepseek-flash，restricted / readonly。只传虚构规则，6 帧共 90 个强度与测次核对后用于教学文件。并行完成 Flutter、交换和公开资料核对，主线程完成解析、接线和复核。
- 尚未运行应用、测试、分析器、构建或发布。后续集中核对 95 帧实谱、非单位 CSF、跳采、最后一帧、缺失帧、批量与工作台重开。下一步接入 SPC 与 OPUS 采集序列的特征窗趋势分析，复用现有区间统计、报告和出版体系，保留原计划所有遗留方向与正式交付。

### OPUS 时间序列同步回执

GitHub 与 CNB 的 dev/v5.0 都已同步到 16e0d44a2cfd147872940530f737d740355ade85，树 390c7b38d258ac769ba3705aceee25e2147fe213，README 9950b98082fbe695e365b7f84176a71400acbaed。本批 28 份文件，保留 main、v4.1、实际暂存区和四张本地图片。回执随下批同步。

### 2026-12-20　序列特征窗趋势与逐帧派生表

- 新增 workbench/series_trend.py、series_plot.py 与 Flutter series_trend.dart。项目入口、API、来源、版本、出版、逐帧派生和结果比较已接入。SPC 归档的选帧映射须与总帧数及原件一致。详见[操作与边界](序列特征窗趋势.md)。
- Cospan Job dsh-261220013616-6890ef，短标签 xt50-trend44，done，工作区 F:\new tool\desktop，deepseek-official/deepseek-flash，restricted / readonly。仅提供虚构公式，核对 6 行设计值后保存教学 CSV。并行完成前端和出版接入，主线程完成算法、来源核对与整合。
- 未运行应用、测试、分析器、构建或发布。统一验证时覆盖倒序选择、跳采、重置、跨平面、空值、近零参考、完整导出与派生表回溯。下一步将趋势方法接入工作流与实操课程。保留总计划的 15 项和交付要求。

### 序列特征窗趋势同步回执

GitHub 与 CNB 的 dev/v5.0 均为 4350a55b51c6e27eb583989663563525919555d4，树 8d048e45e46da39c82ff7a316191ff7ac4aefeb7，README ac04cc40a933e667275dac783fbc2915b225d4f8。本批 25 个文件，未修改 main、v4.1、实际暂存区和四张本地图片。

### 2026-12-20　工作流按原件复核趋势与教学

- workbench/workflow_series.py 处理工作流中的范围检查、逐帧预览与版本确认。检查点只保留摘要，确认与运行、模板和修订号关联。单样品、组任务和仪器目录接收都在保存前等待本份复核。报告和前端并行实现，已核对接口字段和调用路径。
- 第 33 课 series_flow 在既有光谱教学项目内使用独立合成红外原件和工作流，核对实存测次、时间、比值及分段。教学项目分类沿用 raman，计算原件类型和模板均是 ir。第 30 章和第 33 课已同步到离线网页及 Markdown，现有 65 页 PDF 保留前一版。
- 未运行测试、分析器、应用、打包或发布。后续统一覆盖模板跨样品、撤销确认、恢复、重试、报告、教学与迁移，包括旧进度和界面切换。保留原计划其余 15 项及正式交付。

### 序列工作流和第 33 课同步回执

GitHub 与 CNB 的 dev/v5.0 均为 d8f2964f14121730a7ed28d9fb32108253956efc，树 425806e5701aa081bf9fb5d507b08ea3bd114d36，README a3b800f17deab42e84f374856b3b5b5df7c214bb。本批 28 个文件，main、v4.1、暂存区和四张本地图片保持原状。下一步优先补齐线性外标已存模型复用、独立质控与结果溯源，复用 PLS1 现有交互和定量报告。功能开发优先，测试与微调后置。

### 2026-12-20　沿用已存线性外标与独立质控

- workbench/linear_model.py 与 quantitation.py 接入已存系数、旧反算统计恢复及逐版来源。source_result 指向同一项目内的直接来源，来源与本批主原件可不同。保存复用结果须传本次预览摘要。锁定标准、空白、方法与容差，按相同模型全部分支防止旧质控复用，写事务内重查。缺质控或失败保留诊断，未知浓度留空。
- 并行完成 Flutter、出版、助手与报告。手工检查接口及来源路径。测试草稿见 tests/test_linear_model.py 和 flutter_ui/test/quantitation_test.dart。未执行应用、测试、分析器、打包或发布。待统一验证模型跨批、历史恢复、并发保存、报告和来源回溯。
- Cospan Job dsh-261220015459-8ccca1，标签 xt50-ols46，done，工作区 F:\new tool\desktop，deepseek-official/deepseek-flash，restricted / readonly。仅传合成公式和虚构数字。核对返回 9 行、6 条谱的全部 54 个强度后拆分为 [6 份练习文件](示例工程/外标复用)。手册和网页已更新，PDF 留待统一排版。

### 线性外标跨批预测同步回执

GitHub 和 CNB 的 dev/v5.0 均已同步至 1743e575042f314f9a003ba1ab1d9be3d0dd870a，树 6fc9db6269d9fbec815574aaeb5211e5217eee31，README 35e10c5e0fcbf996118b86d7b750d3c7e55980dc。本批 33 份文件。main、v4.1、实际暂存区和四张本地图片保持原状。下一步优先扩展 JCAMP-DX 仪器光谱交换，先核对现行读取路径和写出格式，避免标准 XYDATA、压缩编码、LINK 多谱块静默漏点或混谱，继续原四层整合及 15 个方向。

### 2026-12-20 · 第 47 批 JCAMP-DX 选块和单块交换

- 主入口见 [JCAMP 光谱交换](JCAMP光谱交换.md)和 [API](API.md)。workbench/jcamp_codec.py 负责一维数据块和压缩数值，workbench/jcamp.py 负责技术、选块、来源和交换。Flutter 项目和仪器目录共用预览。每次归档一块，复合文件不自动猜选。保留旧映射，缺失的原始单位留空。未覆盖 NTUPLES、峰归属、私有原厂方法。
- Cospan Job dsh-261220020428-daae97，短标签 xt50-jcamp47，done，工作区 F:\new tool\desktop，deepseek-official/deepseek-flash，restricted / readonly。仅使用合成数字，复核 13 个值后采用 SQZ 和 DIF 行，补写 DIFDUP 与不等距紫外块。
- 新增 tests/test_jcamp_exchange.py 与 flutter_ui/test/jcamp_import_test.dart 草稿。按先完成功能的安排，未运行项目测试、分析器、打包、真机互读或完整回归。手册文字和离线 HTML 已同步，PDF 最终重排。

### JCAMP-DX 压缩与选块同步回执

GitHub 和 CNB 的 dev/v5.0 已同步至 fee1f93050c64023d40d6f3f6c4c0719883cfe3d，树 2bd08bd105c1a8bfcc3cb45c528185b254c0a566，README 71f3d16e3fa245ec2a126d4ccdef011df46e1cb0。35 份文件，main、v4.1、原暂存区和本地四张图片未改。接续优先核对带测量头的仪器文本交换，延续四层整合与原计划遗留工作。

### 2026-12-20 · 第 48 批仪器文本与逐列交换

- 入口见[操作与限制](仪器文本与数据点表.md)及 [API](API.md)。core/instrument_text.py 负责谱头、原始行、扩展参数，core/curve_import.py 保留通用选列和缺失处理。workbench/text_exchange.py 按归档列写 ZIP。DPT 使用普通数值表解析。仪器文本不自动接收，不假设单位，不推断厂商方法等效。
- Cospan Job dsh-261220021921-c528b6，标签 xt50-ascii48，done，工作区 F:\new tool\desktop，deepseek-official/deepseek-flash，restricted / readonly。仅提供合成公式，逐行核对返回的 17 行及两个通道共 34 个数值后用于示例。并行完成 Flutter 导入与档案展示、测试草稿。另修复旧 CSV 同名覆盖及多谱错位截断。
- 按用户要求未运行程序测试、分析器、性能测量与构建。tests/test_instrument_text.py、原格式兼容、双语 UI、归档重开及独立实测复核留待统一阶段。PDF 暂不重排。

### XYDATA 与 DPT 数据点表同步回执

GitHub 和 CNB 的 dev/v5.0 已同步至 12028b1e7f374d7db151bc5aee71895f9ec184df，树 4dc5746b80a1b0fe09284b4511bbfbb62c32481a，README a29240ea3f33fe02c8d1c7e01a0c29fca53ecd2f。本批 41 份文件。main、v4.1、实际暂存区和四张本地图片未改。下一步优先梳理工作流能否复用已归档定量方法，将本批独立质控、未知样品、逐版结果和批量报告接入既有流程，避免把逐件分析当成整批质控。继续四层整合和原计划剩余工作。

### 2026-12-20 · 第 49 批工作流整批定量

- 入口为同项目多样品任务完成后的「整批定量与质控」。见[操作与练习](工作流整批定量.md)及 [API](API.md)。workbench/workflow_quantitation.py 复用 quantitation / pls，归档在原生结果中，新增 quant_group 来源而不修改旧库表。组内所有成员必须分配用途。按已存方法读取归档原谱，不将上游处理谱重复送入模型。
- workbench/workflow_quant_report.py 与报告主流程保留全部已存版本、逐件状态、CSV、编号子包、断点续写和输出历史。Flutter 入口为 workflow_groups、workflow_quantitation 和 report_dialog。并行完成界面、报告与测试草稿。
- Cospan Job dsh-261220023308-7a3592，短标签 xt50-qflow49，done，工作区 F:\new tool\desktop，deepseek-official/deepseek-flash，restricted / readonly。仅发送虚构数值公式。核对全部 9 行、45 个强度后拆分为[五份合成练习谱](示例工程/整批定量)。
- 按先完成功能的安排，tests/test_workflow_quantitation.py 与 tests/test_workflow_quant_report.py 只起草，未运行。还需在统一阶段核对并发归档、旧项目恢复、模型复用、失效报告、打印与打包。手册文字和离线 HTML 已更新，PDF 后续统一生成。

### 整批定量与工作流报告同步回执

GitHub 与 CNB 的 dev/v5.0 已同步至 7c4c28d7f90c0e67bd33b551a32d84190568565a，树 a3c2ecb8e04e95ec51ba0cdff235e7c2294635be，README 8bf84909760d50a1c9c4bd76dd7e6ad5aea1df6c。GitHub 整树请求超时后改为分段写树，核对最终树与本机相同再更新分支。本批 33 份文件，main、v4.1、实际暂存区及本地四张图片未改。下一步按四层整合方案和原 15 个方向复查尚缺的实际操作入口，优先处理原方法、厂商报告复用或采集接入缺口。避免重复做已完成的计算和界面。

### 公开方法重建和报告输出分支交换（开发源码）

- 阅读[重建外标](仪器外标重建.md)、[模板交换](报告模板交换.md)和 API 末节。入口位于已存仪器方法和工作流编辑器。workbench/method_reconstruction.py 与 report_exchange.py 复用现有方法、线性外标与输出节点。核对原件、附件、方法参数、曲线端点、独立质控和后续复用链。专有方法与宏只作外部资料，未经验证的控制动作继续禁用。
- Codex 并行完成界面、报告、测试草稿与核心逻辑。Cospan 只读受限工作区 F:\new tool\desktop，deepseek-official/deepseek-flash。xt50-method50 · dsh-261220024601-1e43fd · done，生成 2 份合成方法输入。xt50-report50 · dsh-261220024959-dcd7b3 · done，生成 2 份合成报告表。仅传字段规则。四份按格式和内容核对后纳入示例，尚未在应用运行。
- 同步算法说明生成源与前几批 Markdown 增补，重生成离线 HTML 和手册 Markdown。打包脚本列出 14 份专项说明和 34 份合成附件，目录链接只认可显式纳入的子项。PDF 与回执待功能齐备后统一生成。
- 仅源码复核。tests/test_method_reconstruction.py、tests/test_report_exchange.py 为待执行草稿。未运行测试、分析器或构建。后续检查仪器能力记录与采集交接、真实授权前提、分发资料依赖和剩余功能缺口。待统一阶段复核界面、归档恢复、出版输出、打包与迁移。

### 交换方法与报告模板同步回执

GitHub、CNB 的 dev/v5.0 同步到 c2680ac3542859e4d6a5aa9aac889e130032eed1，树 95d911066382ca032439f53634e02b1b6d976e8b，README e32016d4c3a9ba298e79452d2d458774cdc1ac4b。共 41 文件。主分支、v4.1、实际暂存区和四张本地图片均未改。未运行功能测试或构建。

### 外部采集回执、方法追溯与当前档案能力清单

- 接续 c2680ac。详见[采集回执与仪器能力](采集回执与仪器能力.md)、API 末节。已接入监看目录、样品详情、方法链接、项目恢复、批量及工作流报告、校正派生谱和定量条件检查。本机能力清单汇总当前档案版本的接收、定量重建、结果对照、输出和历史状态读数。未接入未经验证的控制或专有程序执行。
- 并行完成接收 UI、仪器能力清单与测试草稿。Cospan 受限只读工作区 F:\new tool\desktop，deepseek-official/deepseek-flash，xt51-acquisition51 · dsh-261220025748-6b1076 · done。仅提供合成字段与教学 SPC 摘要。四份回执已按字段、数量及内容复核并纳入示例。
- 仅源码核对。tests/test_acquisition_receipts.py 中 13 项草稿未运行。仍需统一验证原文件与回执先后顺序、自动接收、跨版本项目恢复、项目包、报告与工作流、真实机型和授权。当前只处理已获许可的文件交换。功能完成后集中测试与微调，再重新生成 PDF、回执和正式 Windows 交付物。

### 采集回执能力同步回执

GitHub、CNB 的 dev/v5.0 同步到 78f0e6d096895e0c9be7eb29c311a718800c826e，树 07e613d342167d8f200c33c4eea80c1d99a4dc25，README 34c4f247885978236d88f8017dcf0929c6e9f334。33 文件。保留 main、v4.1、实际暂存区和本地四张图片。未运行测试或打包。

### JWS 全通道交换、堆叠对照、跨项目论文表与助手

- 接续 78f0e6d。workbench/jws_exchange.py、paper_sources.py、spectral_views.py、assistant_evidence.py 等已接工作台，接口见 API 末节，用户入口见手册。跨项目结果引用随项目包带入关联项目，历史输出仍只链接本项目结果，外部版本详见来源清单。定量三线表按 analyte 与 unit 检查，反算标准误不等于完整不确定度。
- 源码复核并并行实现。Cospan 受限只读 F:\new tool\desktop，deepseek-official/deepseek-flash，xt52-jws · dsh-261220030814-b6d9c6 · done，返回 2 份合成升降方向教学对照表，按规则核对后用于 tests/test_instrument_signals.py。未传真实数据。助手、堆叠、三线表、JWS 用例待运行，未启动测试或构建。
- 对照原蓝图确认下一轮优先补普通科研表的 XLSX 多工作表选择与可追溯导入（现有单表数值曲线入口保留），以及 GSAS-II 定量结果与结构精修位点/占位版本的本地接入及核对。不可将显示权重解释为质量分数。真实仪器、原厂授权与专业独立复核待补。完成功能后统一回归和整理交付件。

### JWS 与跨项目制表、堆叠和助手同步回执

GitHub 与 CNB 的 dev/v5.0 已同步至 16bc9eb721f21fe60515e39239b55448a5a8a776，树 a71fb5f63a74c394e35a37b52dfed7cad0245e89，README 6e12c882082d6948d61a06e3e1f344b6e2515c58。本批 33 份文件。main、v4.1、实际暂存区和本地四张图片未改。下一步按上节列出的 XLSX 与 GSAS-II 缺口推进。普通表格源码入口见 analysis.inspect、tables.original、server/routes_desktop.py 和 projects.dart，保留旧单工作表数值曲线。

### 2026-12-20 · XLSX 多工作表和 GSAS-II 精修交换

- 以 dev/v5.0 的 16bc9eb7 为基线。桌面工作目录 F:\new tool\desktop。普通表走 excel_tables、project/xlsx、xlsx_import，旧单表曲线保持原路。GSAS-II 用 gsas_pdcif 与 gsas_exchange，反射表与外部相表分开编号。详见 API 和示例工程。源码审阅，未运行应用、测试、分析器或构建。
- Cospan 受限只读任务 xt53-workbook · dsh-261220031854-89f9f0 · done · F:\new tool\desktop · deepseek-official/deepseek-flash。仅提供合成规则，核对两表各六行的编号、数值、方向和备注后生成教学工作簿。未传真实研究数据。
- 后续将 tests/test_excel_tables.py、test_gsas_pdcif.py、test_gsas_exchange.py 和 Flutter 导入流程纳入统一测试。需实测多块交换、原始仪器报告、外部精修协方差与物相定量独立基准。PDF、绿色版及安装器继续留到统一交付。新功能尚未通过回归，保持实验性。

### 2026-12-20 · 多工作表和精修交换同步回执，继续接入 CIF 位点

GitHub 与 CNB 的 dev/v5.0 同步至 a96d1a33ed6862bcea4d615cb833752ff80dec3d，树 8b8ba89dfb072b91973b8976bd9c8cbd6e5ca3bb，README 142fc8101282aa85adb07ee844948cd9552cea75。37 份文件。main、v4.1 和实际暂存区保持原状。

后续源码接入 structure 工作流的 sites 节点、助手草稿、按样品列示的占位统计与完整编号子包，沿用单文件算法。测试草稿在 tests/test_workflow_groups.py。仅源码审阅，未运行测试、构建或微调。

### CIF 位点工作流同步回执

GitHub 与 CNB 的 dev/v5.0 均核对至 076d463ad21e1b93f32fb8cbf869569d49c3a258，树 440aa18475d5403d9fe0f43ef16633ce57893660，README e6d3ef323c7222acda4ce8fce844854b28ec44c0。19 份文件。main、v4.1、实际暂存区和四张本地图片未改。

下一步以原计划 15 个方向及仪器四层整合为边界做功能收尾，优先核对实际可操作路径和交付资料，避免把实机、许可和独立基准等待项重复拆为开发任务。功能齐备后统一测试、修补、生成 PDF 和候选包。未验证的设备控制保持禁用。

### 2026-12-20 · 首次设置、原谱质量、固定对照及 OPUS 历史

- 基线 dev/v5.0 076d463a。first_run 与 Windows 发行程序共享 practice_files.FILES，包含附加合成练习与双语索引，旧学习目录保留。OPUS 文件级历史支持有限操作与参数，旧原件可按需读取。分屏固定结果复用专业图表。预处理、批量和工作流原谱质检保留仪器告警并标记孤立尖峰。
- Cospan 受限只读 xt55-practice · dsh-261220033404-a63647 · done · F:\new tool\desktop · deepseek-official/deepseek-flash。只发送六组合成练习说明。返回六行 JSON，按编号检查和编辑后用于练习索引。未提供仓库内容或科研数据。
- 仅开发和源码审阅，未执行新用例、分析器、构建。后续覆盖旧资料升级、新版首次使用、仪器警告复核、固定侧切换、真实 OPUS 历史块、PDF 与打包。未获授权与实机证据的原厂命令执行仍禁用。

### 2026-12-20 · 结构对照逐位点差异

上批在 GitHub、CNB 的 dev/v5.0 均核对至 bc0ab2501474c8b1b612088c103c599853a64235，树 1602cdf5824ee67fe1f98f0b66eb190a40fc9b6d。35 份文件。

本批以该版本为基线。结构对照新增 compare_sites 选择、明细与出版 CSV。勾选前需核对晶轴、原点、设置与位点标识，改选后需再次确认。周期最短像按首图度量，不能推断迁移。仅审阅源码，测试草稿、打包、PDF 均留待功能收尾。

### 2026-12-20 · PLS1 跨项目重建及集中核对

GitHub 与 CNB 的结构对照版本 dev/v5.0 均至 08d2ee1a9f96597ceb787816dc5866f6eb5421fc，树 70c19bfe6100800e1c217d2d8014aa0e60e6dd2c，README 7e761c6f07c5b7552445ce30ef5293786acb3538。22 份文件。

本批新增 pls_transfer 和新建 PLS1 时选择 pls-model.json 的入口。只对本工具出版模型执行本地重建，不执行外来模型。锁定原有标定和测试集，用本批新质控复核。维护在重建结果中的附件摘要不代替源文件备份。至此暂停扩项，开始集中核对。厂商授权、设备、实样和独立环境仍需单独取证。

### 2026-12-20 · 统一回归通过，开始生成 v5.0 Windows 候选

开发基线 08d2ee1a，叠加本批 PLS1 重建及修补。汇总见 docs/集中回归记录-v5.0.json。Python 121 个模块共 652 项，独立脚本 81 个，Flutter 428 项全部通过，静态检查仅 190 条弃用信息。分组复测时按模块去重。修复了报告、导入、序列复核编译、教学摘要、窄窗口画布、独立位点的指数坐标。A4 PDF 为 73 页、219 个内页跳转，与打包回执同步。

独立候选目录为 _desktop_build/candidate-v5.0-57ng86ly。构建后用 verify_candidate.py --window 确认图标、离线启动和退出，禁止使用旧目录代替。各组日志在 flutter_ui/build/regression-<编号>。临时工具目录 checks57-940a1c 和本轮隔离副本 regression-17222d97b4/src-og6ux7nk 的批量清理被自动审批拒绝，均不纳入版本库。

### 2026-12-20 · 候选包实际回执

GitHub 与 CNB 的 dev/v5.0 已同步 47d3b9d2580c02a9b333d9a017fb04edc1c3e54c，树 7187c48e6727af6bb90c59433a3b4cab8d6501de，40 个文件。后续文档提交仅补充构建证据。

候选 candidate-v5.0-57ng86ly 已完成。用完整绝对路径运行 packaging/verify_candidate.py 并指定 --window --record，退出码 0。Start.cmd 已指向该候选。新版应用、服务与安装器图标通过，两轮隔离启动退出正常。文件摘要及未验证事项见验证报告末节。不要重复构建相同源码或把安装器静态检查写成安装通过。下一步按干净机核验与独立实证清单执行，区分公开发布、开发分支同步和本机验证。

### 2026-12-20 · v5.0 读取校正和发布范围

基线 dev/v5.0 7341d97f。旧式 JWS 读取 X-Data，按轴识别信号。旧项目提示重读时创建有来源的关联版本，禁止覆写旧读数。二代 JWS/JRS 仅接收已列明布局。公开旧式 2 份和二代 6 份回放通过，1 份网格矛盾文件被拒绝。OPUS 两个块各 95 帧，导出逐点复核。详见对应公开样本报告。第 34 课增加 41 点样品束和参考束，学习中心和 PDF 同步为 30 章、34 课、74 页。补上目录不可用恢复、分库最近文件、离线 RRUFF 索引修复、模拟缩放与仪器图出版选项。

Cospan 工作区为 `F:\new tool\desktop`，路由 `deepseek-official/deepseek-flash`，两批均限制只读，只传合成规则。可在 DSH NEXT → Cospan → All 按编号查找。

| 短标签 | Job ID | 状态 | 复核结果 |
|---|---|---|---|
| xt59-repair | dsh-261220042208-4a7708 | done | 8 条参考包修复边界，见 tests/rruff_repair_cases.json |
| xt59-grid | dsh-261220043310-00dabb | done | 14 条损坏文件头用例，见 tests/jasco_grid_cases.json |

完成集中回归和受影响模块复测。按末次结果统计 682 项 Python、81 个脚本、451 项 Flutter。测试时使用开发机隔离目录和隔离桌面。按最新范围移除其他 Windows 10/11 干净机、实际仪器和硬件、独立专业复核，不再等待或排期，也不作通过声明。历史 57ng86ly 不包含本批修补，不能作为发布附件。只使用独立索引更新开发分支和发布记录，不改主工作区 HEAD、暂存区与四张未跟踪图片。

### 2026-12-20 · v5.0 最终构建回执

程序和随包资料来自 dev/v5.0 的 77dba2cc17e57374e058d7e19535e0309f10bc58，对应树 113d4a9fc861b25e2cd8889bdb012f844e6eb2bd。构建目录为 _desktop_build/candidate-v5.0-st5e2lo4，已执行 --window --record，Start.cmd 从 verified-v5.0.json 读取当前版本。见[发行核验](发行核验-v5.0.md)。程序包内的验证记录按构建时刻冻结。最终发行提交仅增加发行核验、README 与本条交接。

同机隔离测量通过，百万点双通道中位数 627.726 ms，千原子视图 97.09 和 71.04 FPS。本机系统拒绝创建隔离剪贴板站，未读写用户剪贴板。十万行四列 TSV 及 UTF-16 编解码通过。验证日志放在 flutter_ui/build/checks59-511a9d，不入库。公开发布状态以 GitHub 与 CNB 的 v5.0 版本页和附件为准。不要重复构建已核验的版本或覆盖同名发布文件。

### 2026-12-20 · v5.0.1 小版本修复

从 v5.0 的 9fbc6d27597769fe4cea653728cd52551db3cd5a 延续。工作根为 F:\new tool，桌面工具在 desktop。主工作区 HEAD 仍在更早的基线。对照维护分支核对差异，不能把默认 git status 的全部改动视为本轮新增。保留原暂存区和 4 张未跟踪图片，不在旧目录工作。

重点见[修复与验证](修复与验证-v5.0.1.md)和 [API 变动](API.md)。标定历史检查与提交同事务，保持同批复算和跨批独立质控的区别。抽稀后的完整网格只从归档结果取，保留原件哈希。联调大谱图时注意异步状态、任务归属和已提交的记录。源数据、研究库或含凭据配置不外传。

本机集中回归通过 718 项 Python 单元测试、81 个脚本和 461 项 Flutter 测试，另完成 v4.1 合成库迁移、十万行表和百万点光谱联调。静态检查 0 错误、0 警告、200 条弃用提示。离线构建使用 packaging/build_windows.py --offline，缺本地缓存时停止。不要重新下载已发布的附件。干净机、实际仪器、独立专业复核及实体打印按用户范围跳过，保留实验性边界。

### 2026-12-20 · v5.0.1 成品与接续位置

构建目录为 _desktop_build/candidate-v5.0.1-anmbssz5，启动回执为 _desktop_build/verified-v5.0.1.json。独立的 dev/v5.0.1 分支承载维护源码和 README，v5.0 原版标签继续保留。用 packaging/start_verified.ps1 -CheckOnly 核对入口，不要直接打开旧目录中的程序。详见[成品核验](成品核验-v5.0.1.md)。

已用同一离线 ZIP 完成含后台子进程的冻结服务验证。首次窗口检查拒绝新的目录名前缀，修复了核验脚本和对应测试，包内容未改动。复测通过两次独立桌面启动和正常退出。测试日志在 flutter_ui/build/checks61-9fbc6d2，完整性能报告为 workspace-performance-89cc087ee0104e668b68c02a61948d8b.json。百万点测得中位数 487.832 ms，千原子视图 119.84 和 86.06 FPS。未重新下载网络附件。

### 2026-12-20 · v5.0.2 改用 Start.exe

维护基线为 dev/v5.0.1 的 51a51071850192f834373159c1cc09ba54a223c5。本轮工作分支为 dev/v5.0.2，源码根 F:\new tool，应用在 desktop。仍保留原工作区 HEAD、真实暂存区和四张未跟踪图片。接手时请用独立索引对照维护分支。不要恢复旧的 Start.cmd 或启动脚本。

根目录 Start.exe 对应 _desktop_build/candidate-v5.0.2-129z3y3h。生成物留在本机，受版本、核验回执、相对路径及文件摘要约束，不单独分发。手动启动双击根目录 Start.exe。诊断使用 --check-only。程序、安装包、图标、数据保护及开发者操作见[启动与核验](启动与核验-v5.0.2.md)。新构建只在完成 packaging/verify_candidate.py 的 --window --record 核验后切换。历史构建不混用、用户原库不移动。

本次提交包括原生启动器源码、离线编译与切换逻辑、无参启动成品验证、测试和使用说明。定向 Python 81 项、脚本 1 个、Flutter 31 项通过。CMake 自身的编译器探测信息曾被识别成复核项，修正配置日志后重新执行启动器测试，最后 8 项全部通过。日志在 flutter_ui/build/checks62-51a5107。测试报告来源为 regression-eb1541dbef 及复跑的 regression-a0a345fd4b。

Cospan 工作区 F:\new tool\desktop，短标签 exe502-version，Job ID dsh-261220073025-24016b，状态 done。限制权限、只读，使用 deepseek-official/deepseek-flash，仅给定合成格式规则，不读工程文件。生成 3 个有效和 7 个异常清单，已审查后存入 tests/launcher_versions.json，通过实际原生启动器检查。

### 2026-12-20 · v5.0.3 当前晶体与导出

本轮用户明确要求更新并上传 5.0.3。源码基线 dev/v5.0.2 的 b39c00fa5c4ebd1368cd31a8420ba8e79a630fb3，维护分支 dev/v5.0.3。使用独立索引保护工作区 HEAD 和真实暂存区，不要用工作区旧 HEAD 覆盖文件。后续按[版本说明](发行说明-v5.0.3.md)及 docs/API.md 检查，保留原工作区的四张测试图和已有工具数据。

CrystalViewer 用当前模型打开，CrystalWalkView 只负责空白设计。不要再从“当前晶体”直接进入空白的 index.html。导出在本机 HTTP 分发时按明确的操作询问位置，目标不进入项目参数。新文件导出需要登记到 server/export_prompt.py，区分直接写出、项目副本和后台结果。

Cospan 工作区 F:\new tool\desktop，短标签“三维点选合成用例503”，任务 dsh-261220080024-36a194，DeepSeek Flash 只读受限模式，状态 done。只发合成点设计说明，6 组期望值经独立复算均符合后纳入 tests/test_crystal_current.py。

### 2026-12-20 · v5.1.0 多窗口工作台

- 本轮从已发布的 `dev/v5.0.3`（67b3359c39ec173d9be75f37658e76f619dbcbb5）接续。源码仅在 `F:\new tool`，桌面代码位于 `desktop`。工作区旧 HEAD 与发布树不一致，请按目标版本树比较，不要在主工作区重置或全量暂存。保留原有四张未跟踪测试图。发行路径按 [5.1.0 说明](发行说明-v5.1.0.md) 核对。
- `research_navigation.dart` 管理五个步骤和三个可配置的专业入口。自定义顺序、显示和自动展开随本机设置保存。Windows 工作台与编辑器通过 `tool_session.dart`、`tool_windows.dart` 和 `tool_window_view.dart` 协作。短对话框及课程实操保留原窗口。独立窗口按任务、样品、原件、来源版本区分，重复打开会唤回。关闭时可保留、继续或放弃。主窗口退出等待编辑器反馈。草稿保存在项目保护目录下的 `tool-drafts`，未归档的窗口设置不能替代迁移包。
- `server/curve_query.py` 负责光谱文件、选择顺序、区间和单位规则。项目输出的本机另存状态与内部文件校验分别显示。API 参数和状态见 [接口记录](API.md)。不要把外部另存路径写入归档。定量确认不随草稿恢复，外部模型重新导入。
- Cospan Job `dsh-261220104724-4a7dea`，标签 `win-drafts`，状态 `done`，工作区 `F:\new tool\desktop`，路由 `deepseek-official/deepseek-flash`。只读受限批次仅使用合成规则。8 组窗口身份对经复核后纳入 `flutter_ui/test/fixtures/tool_window_identity.json`，均通过。
- Flutter 全套 528 项通过，改版号后另核对首页与导航 15 项。Python 按模块复核，含更新和课程 29 项、打包及启动器 34 项。单独运行 `tests/verify_research_windows.py` 指向本机构建的 `crystal_ui.exe`，隔离桌面验证同名文件的两个窗口、冻结和恢复、分别关闭。系统文件与文件夹选择及 HTTP 取消共 6 项通过。手册已核对 74 页及 223 个内部链接。
- 后续重点为工作台初次加载期间的关闭响应、八种窗口逐一跨屏与高 DPI 复查、旧项目和实际打印。真实仪器、干净机和独立科研复核按本轮范围跳过。未逐条人工走完此前观察清单全部 68 条路径。

#### 5.1.0 成品核验

候选目录 `_desktop_build/candidate-v5.1.0-pwhqql30`。首次隔离启动检查中，一次主窗口关闭未能在 15 秒内结束。未改程序或延长时限，同一程序在独立临时库连续两次直接启停通过，随后重新执行完整核验通过，直接启动和 Start.exe 两次均正常退出。原因仍待定位，保留对冷启动中关闭操作的复查。校验清单 SHA-256 为 `cabc71fc0040b7ec05f3ba08522297f049c543a64f9bafaef108b51e23ae7b75`。

## 下一版本已确定为 v5.2.0「样品驱动科研工作台」

用户已确认采用[完整更新计划](更新计划-v5.2.0.md)。保留附件原文。当前状态为计划已确定，开发尚未启动。已发布基线为 v5.1.0（a5451a3）。

先实测 5.1.0，整理现有命令、入口和子界面，再贯通拉曼导入 → 预处理 → 找峰或拟合 → 归档 → 选区导出。验收双样品切换、计算来源、单位和导出一致性后再扩展到其他专业工作区。按计划第 7、8 节逐项记录实测证据和交付状态。

## 2026-12-26 · 5.2.0 样品驱动科研工作台已进入本机验收

本节接续上面的计划冻结点。版本源码、实录、中文手册和课程已按[原计划](更新计划-v5.2.0.md)完成本轮实现。**先提供独立试用包和对照证据，用户验收前不切换在用版本、不推送 GitHub/CNB，也不更新发布渠道。** 真实研究库不得用于演练。工作台试用入口见[发行说明](发行说明-v5.2.0.md)、[普通和专业模式对照](观察-v5.2.0/逐页对照.html)、[人工试用材料](试用材料-v5.2.0.md)和[空白记录表](试用记录-v5.2.0.html)。

### 继续前先确认工作树

- 唯一仓库 `F:\new tool`，桌面源码及测试工作目录 `F:\new tool\desktop`。每次先核对 `git rev-parse --show-toplevel`。不要使用旧 CSV 目录、安装目录或候选成品作为开发目录。
- 本轮进入时，当前分支 main 的 HEAD 为 `cdd937c17bff7f941a47bca4ddc9e4c287c572b2`，发布标签 v5.1.0 为 `a5451a37b5a8ec69f28e20dddeb79c7930307874`。实际索引与 HEAD 一致，但工作树已具有后续版本文件。以**临时索引**对照发布标签，初始时仅交接文末、原计划与四幅测试图片不同。直接对 HEAD 的大批增删不属于本轮新版差异。不要重置、全量暂存、整树清理或替用户提交。
- 保护 `docs/更新计划-v5.2.0.md` 原件、已有交接段落及原本未跟踪的 `tests/rst_morph_djms_yys/morph.png`、`tests/rst_vol_czlnxu97/{iso,slice}.png`、`tests/rst_xrdm_qmb_coii/match.png`。根目录 Start.exe 继续指向旧验收版。5.2.0 要用新解压目录内的产品 EXE，不调用旧启动器。
- 保留既有 v5.1.0 安装包与绿色包，[回退方案](迁移与回退-v5.2.0.md)要求在副本逐项核对。数据目录环境变量优先，切换前检查实际生效路径。现有发布标签、历史结果和旧版启动器均未改动。

### 本轮入口和不可破坏的约定

| 范围 | 本地入口 | 交接注意事项 |
| --- | --- | --- |
| 导航和教具 | `flutter_ui/lib/ui/command_registry.dart`、`studio_hub.dart`、`sample_workspace.dart`、`home_commands.dart`、`studio_example.dart` | 命令、标签、帮助和旧称共用一份定义。更名后核对 [195 个主命令及子操作](命令目录-v5.2.0.md)，同步课程和入口测试 |
| 样品、导入、表格 | `studio_intake.dart`、`studio_sheet.dart`、`studio_sources.dart`、`workbench/intake.py`、`tables.py` | 当前文件、批量勾选、固定对照和图层分开。检查选页、谱块与 SHA-256，不随焦点扩大计算集合 |
| 光谱 | `spectrum_document.dart`、`spectrum_sessions.dart`、`spectrum_view.dart`、`workbench/spectrum_workspace*.py` | 以项目、原件、通道、物理轴、父版本、区间和请求 ID 绑定。试算、应用和归档各有边界。恢复选区必须核对单位与实际点数。[接口细则](光谱工作区接口.md) |
| 结构、显微、模型 | `studio_crystal.dart`、`studio_micro.dart`、`studio_diffraction.dart`、`calibration_review.dart` | 不丢位点平移和二面角约定。标尺、图层及草稿逐图独立。无匹配的衍射峰和未获质控放行的未知样浓度不能填零 |
| 工作流与归档 | `studio_tasks.dart`、`workflow_studio.dart`、`workbench/batch_plans.py`、`workflow_recipes.py` | 复用冻结版本需再次预览。核对[任务中心](批量与任务中心-v5.2.0.md)中重试和回看对象，明确保留历史任务编号 |
| 出版与保存 | `print_proof.dart`、`workbench/figure_proof.py`、`server/figure_delivery.py`、`server/export_destination.py` | 清单与版本绑定。路径来自本机文件选择器。票据单次、限时，不能写入项目。事务失败只撤回仍能确认归属的副本，参见[接口契约](API.md) |

### Cospan 与 DeepSeek 实际协作记录

工作区均为 `F:\new tool\desktop`，在 DSH NEXT → Cospan → All 按 Job ID 查找。批次短标签用于本表对照。路由为 `deepseek-official/deepseek-flash`，只读且 restricted。仅发送合成输入或有限词条，要求返回结构化输出。由 Codex 核对数量、规则和例外后纳入，无自动合并。合计 70 条独立测试样例、30 章入口映射和 18 条英文界面词条，返工的 2 条只计一次。

| 短标签 | Job ID | 状态 | 实际采用范围 |
| --- | --- | --- | --- |
| range52 | `dsh-261226021549-a9214b` | done | 10 条闭区间与行号用例，纳入 spectrum_ranges.json |
| layers52 | `dsh-261226022139-71a43a` | done | 14 条叠加兼容性用例，纳入 spectrum_layers.json |
| intake52 | `dsh-261226030241-c231ba` | done | 8 条表格导入样例，先采纳 6 条，另 2 条需保留有意义的前导空格 |
| intake52q | `dsh-261226030459-75f26b` | done | 只修订上述 2 条，加引号后合并为 intake_cases.json 的 8 条 |
| proof52 | `dsh-261226032911-c9c0fc` | done | 16 条图层属性样例，5 条允许、11 条拒绝，纳入 artwork_cases.json |
| raman52 | `dsh-261226035509-e82467` | done | 10 条拉曼单位和谱型样例，6 条允许、4 条拒绝，纳入 raman_reference_cases.json |
| book52 | `dsh-261226041516-bb8125` | done | 30 章旧入口至新标签的逐项映射，对照命令注册表后用于 handbook.py |
| header52 | `dsh-261226042648-3d9e9f` | done | 12 条参考谱文件头样例，4 条允许、8 条拒绝，纳入 raman_header_cases.json |
| tabs52 | `dsh-261226052641-825dff` | done | 核对 18 条文档、检查器、来源和侧栏菜单词条及 3 组快捷键，纳入 documents.dart、studio_frame.dart |

可用同一 ID 查看已完成结果，超时时先查原 ID。下一位维护者应先看最新核验记录及待测范围，继续指定问题，不重写已交付的功能。真实原件、个人信息、令牌和整个项目不交给外部模型。

### 2026-12-26 · 界面复核与交付位置

**当前试用 EXE** 为 `F:\new tool\_desktop_build\试用-v5.2.0-复核\晶体数据处理工具.exe`。这是一份独立的绿色版解压目录，解压后已核对程序版本和所有文件，交付时「工具数据」为空。保留同级文件，勿改绑根目录的启动器。首轮 `试用-v5.2.0` 另存，可能已有使用者数据，不能当作临时文件清理。两个目录之间不自动传数据。若另行配置过固定路径，请先核对实际数据位置。

- 本轮选择 `_desktop_build/candidate-v5.2.0-of9rhy55` 中的绿色包及安装包。清单 SHA-256 为 `6712e9824da91689bb35a9950ef7753aa8f717662fe89d93acba29b64beb317e`，另有 `_desktop_build/Crystal-v5.2.0-trial.zip` 供人工任务。散列、检查明细和复测命令见[成品核验](成品核验-v5.2.0.md)及[原始核验项](成品核验-v5.2.0.json)。
- 前版检查发现活动文档右端越界、短屏丢失警告和点数、收起面板后误输入不可见、同名文件任务难以区分以及展开任务时滚动状态报错。已在 `documents.dart`、`studio_frame.dart`、`spectrum_document.dart`、`spectrum_inspector.dart`、`spectrum_view.dart`、`studio_tasks.dart` 等界面模块修复。未确认的文字只保存在当前文档的运行状态中。不要把它加入方法配方、计算、导出、磁盘草稿或旧版本。
- 晶体同步旋转在 `crystal_sync.dart` 缩小动态绘制边界并复用比例尺和符号。保留完整命中区域、深度顺序和科学坐标。八组画面逐像素一致。新增 `document_visibility_test.dart`、`spectrum_editing_test.dart`、`identity_lookup_test.dart` 和 `crystal_repaint_test.dart`，共 21 项。修正后的两个模式、12 组逻辑尺寸见[逐页对照](观察-v5.2.0/逐页对照.html)。
- [集中回归](集中回归记录-v5.2.0.json)中 `post_review` 是最后源码快照。Flutter 904 项通过，Dart 分析 0 错误、0 警告，264 条提示。Python 210 个模块及 27 个兼容脚本全通过。首个候选之后 420 个应用与打包文件仅 12 个界面源文件变化，又跑了接口、打包、仓库文件和主题 4 个模块。打包后的运行时 48 项、5.2 场景与包完整性 19 项、独立窗口 4 项均通过。不要把后续小组核查重复累加到全套用例数。
- 预留[人工试用](试用材料-v5.2.0.md)以及实际发版前的使用者确认。未安装、提交、推送、切换发布渠道或覆盖旧版。默认不下载材料。没有指定 RRUFF 532 nm 原始扫描、真人成对试用成绩、无开发环境的 Windows 机器、真实仪器、物理多屏和独立专业复核，均不得标为通过。
- 两轮复核的首份百万点原谱可操作分别为 1.831 s、2.090 s。十万点首次找峰累计分别为 3.128 s、2.791 s，首轮超过 3 s。千位点晶胞旋转 54.14、54.78 FPS，球棍旋转 79.77、82.45 FPS。球棍绘图区比首包小 3.63%，禁止把提升全部归因于某项改动。暖机 400 次可见反馈均在 200 ms 内。原生启动与探针数据分列，详见[观察记录](观察-v5.2.0/README.md)。
- 清理本轮校验用的临时副本与构建工作目录，保留测试证据、源文件、旧版回退材料、两个候选和两份试用目录。复测时使用脚本重建隔离环境。

### 2026-12-26 · v5.2.0 发布交接

用户在收到复核版试用入口后确认上传。以两端共同的 `v5.1.0` 为父提交，保留本地工作树、原启动器、原始研究库及四张未参与发布的本机图片。发布采用复核版原文件。105 份随包文档与对应版本源码生成结果一致，保留当时的记录。上传范围为源码、Windows 安装包和绿色包、SHA256SUMS.txt、中文手册及独立练习包。发布状态以 [GitHub](https://github.com/qdTXTbp/crystal-data-toolkit/releases/tag/v5.2.0) 和 [CNB](https://cnb.cool/qdTXTbp/crystal-data-toolkit/-/releases) 为准。核验时间、摘要及尚未实测的范围见[成品核验](成品核验-v5.2.0.md)。

### 2026-12-26 · v5.2.1 晶体遮挡修复

以 v5.2.0 的 f987ee5 为基线。修复在 mol3d.dart、crystal_depth.dart、crystal_overlay.dart。围绕固定晶胞中心投影，按深度切分晶胞棱、键和球面，晶轴标签避让原子。未改变科研坐标或存储格式。见[发行说明](发行说明-v5.2.1.md)及 [COD 1527410 回放](晶体遮挡-v5.2.1.png)。透明面彼此相交时仍有叠色限制。

50 项 Flutter、49 项 Python 专项检查通过。另将 4 份公开堇青石的工作区几何用于 48 个旋转平移视角，核对投影顶点和深度。候选 `candidate-v5.2.1-3qf9y6p8` 的 3057 个文件逐件核验，绿色版隔离运行 48 项、5.2 场景和文件检查 19 项通过。安装器仅核对静态文件。SHA256SUMS.txt 摘要为 `127af08d5be771800ce415e7a1be0d4d5e811c46e4fa8907311a87444c473553`。保留原有研究库和旧版。
