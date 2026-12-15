# 晶体学与宝石学工具 · Codex ↔ DeepSeek Harness 交接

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

目标是完成 desktop/docs/晶体学与宝石学升级计划.md 的 UI、科研、易用性各项。先按需看 docs/升级实施记录.md 末尾和 docs/API.md 对应小节。先补功能，每批仅做相关核对。全部功能齐备后集中回归、微调。节约额度，避免扫描全仓、重复已完成任务或读取整段日志。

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
