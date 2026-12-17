# GSAS-II 恒波长粉末谱与多相反射交换验证

本模块仍属实验功能。开发源码已用官方 GSAS-II 和合成 Al、Ni 两相数据完成三次不同条件的双向文件交换。尚未验证真实样品精修或物相定量。旧候选包 1hsejk63 不支持读回下述遮蔽行。

## 使用方法

1. 将 XRD 实测文件归档。声明单波长 λ，单位 Å。横轴必须是 2θ (°)。优先保留强度单位、仪器和测量批次。
2. 从 XRD 原件打开 GSAS-II 交换。按测量方式选择未归一化的整数计数，或选择与强度同量纲的独立实测标准差。核对后导出 XYE，保存文件校验值。在 GSAS-II 中通过 Topas XYE 读取，并独立配置匹配的仪器参数。
3. 在 GSAS-II 中完成计算，固定相同的 Histogram 和同一轮精修。从 Powder 导出菜单选择 `histogram CSV file`。如需分相刻线，再导出该谱的 `reflection list CSV file`。不要使用堆叠表、拼接结果或电子表格重存的低精度副本。两个菜单名和各列约定见 [GSAS-II CSV 导出源码](https://gsas-ii.readthedocs.io/en/latest/_modules/GSASII/exports/G2export_csv.html)。
4. 将导出的每个文件作为普通表格导入原样品。从原 XRD 选择“读回精修谱”，指定整谱和可选反射表。对照文件名、摘要及仪器记录后再确认。换表或修改条件须重新预览。
5. 如果在 GSAS-II 的 Excluded 中排除了某段数据，请照录该轮的 2θ 起止角（度）。每行一段，按角度升序，例如 `30,32`。两个端点都计入，区间不能相交。没有排除区则留空。若预览提示遮蔽与声明不一致，请回查原计算设置，不要把缺失值改成零。
6. 阅读正权重点 RMSE、排除区提醒、分相统计和谱内刻线。图中相号与 GSAS-II 的 phase # 一致，起始编号为 0。相名及谱内、总反射数见预览和结果表。归档并生成出版包后，核对 `gsas-profile.csv` 和可选 `gsas-reflections.csv`。前者含实测减计算的逐点差值，后者含完整反射，谱外记录也会保留。

## 校验边界

- 支持单个 Histogram、PXC 或 PNC、单波长 Lam、常规三指数 hkl。拒绝 TOF、双波长、调制相和无法区分采样点的六位有效数字导出。最多 12 相、50,000 条反射。无谱内反射的相保留空统计，整张表均在谱外时拒绝。
- 原件、整谱表和可选反射表均在同一项目内读取并校验 SHA-256。原件只有经过选列、方向统一后的 2θ 与实测强度逐点匹配才可回读。插值、删点和派生数据不作为原件。明确标示 Q、d、弧度或 TOF 的坐标不可冒充度制 2θ。无单位表头仍须使用者确认。每秒计数即使恰好为整数也不可直接按原始计数赋权。
- 每段排除区须命中原件采样点，最多 100 段。整谱对应行的 x、计算强度、背景与 Q 必须同时为 `nan`。这些点按原件行序定位，仍逐点校验观测强度，无法独立验证外部角度和 Q。图中以空心点表示，计算谱、背景和残差断开。保留权重供审计，排除点一律不计入 RMSE。
- 对未遮蔽点用原件角度 x 和仪器零点 Zero 校验 Q (Å⁻¹)。公式为 Q = 4π sin[(x − Zero) π / 360] / Lam，参见 [GSAS-II Pos2dsp](https://gsas-ii.readthedocs.io/en/latest/_modules/GSASII/GSASIIlattice.html#Pos2dsp)。考虑 Q 六位有效数字、Zero 与 Lam 六位小数的舍入。旧版已归档结果可供查看，若历史表使用占位 Q 列，重新计算会拒绝，须从 GSAS-II 重新导出。
- 反射表的 Histogram 必须与整谱相同。相号对照与重复表头逐相验证。phase 是相位列，phase # 才是相号。d 按 Å 读取，2θ、sig、gam、FWHM 按度读取。校验 2d sin θ 与 λ 的相容性，考虑 d 和 2θ 的五位小数舍入，允许额外 0.02° 的 2θ 差异。这是本工具的单位和来源筛查容差。样品位移、透明度等校正超出容差时会被拒绝，须先复核条件，可单独回读整谱。没有反推样品位移或改写原始反射。
- 正权重点 RMSE 为实测减计算的未加权均方根，计算强度已含背景。相同的 Histogram、波长与几何关系不能保证反射表与整谱同轮生成，归档前须人工核对。校验不会证明收敛、物相存在、相含量、峰宽模型或仪器校正有效。不会读取 GPX 或运行脚本。

## 已执行和待补验证

- Python 定向测试 `tests/test_gsas_exchange.py` 与 `tests/test_gsas_reflections.py` 共 10 项通过。采用合成整谱 `tests/gsas_powder.csv`、两相反射及非零零点变体。旧 `tests/gsas_synthetic.csv` 的 Q 占位值保留，作为拒绝错误单位的反例。覆盖预览不落库、存档重算、逐点 CSV、出版包和相号刻线、错配文件及输入保护。
- Flutter 对话框 4 项通过，覆盖换表、编辑后重新预览、边界数量和窄窗口。真实本地服务联测 1 项通过，显式录入波长，核对回读与 SQLite 归档。另有 3 项离线参考测试，包含对下面各组文件的逐点复算与错误输入拒绝。

## Windows 官方程序联测

使用 [GSAS-II 源码 b6f4b9e4](https://github.com/AdvancedPhotonSource/GSAS-II/tree/b6f4b9e4807523c0df467684d9475572ac571bdd) 和 [Windows 计算库 v1.0.1](https://github.com/AdvancedPhotonSource/GSAS-II-buildtools/releases/tag/v1.0.1) 的 win_64_p3.12_n2.2.tgz，在隔离环境中调用 [GSASIIscriptable](https://gsas-ii.readthedocs.io/en/latest/GSASIIscriptable.html)。Python 3.12.13，NumPy 2.2.6，SciPy 1.18.1，PyCifRW 5.0.1。源码 ZIP 的 SHA-256 为 `3332bbfa868659803570387ea425193b36750c3fc7de7d9a2a22a9032515c55f`，计算库压缩包为 `d94d4ea1e63248cdfad0782173471ccf17925e72ab263d8b911e8e680dffe5e7`。

单波长 PXC，λ = 1.5406 Å，范围 10–120°，步长 0.05°，每组 2201 点。Al、Ni 均为 Fm-3m，晶胞边长分别为 4.0495 Å 和 3.5238 Å。在 10.5° 处设置一个零计数点。三组均从工具导出 XYE，经 GSAS-II 读取，回读同轮单谱和分相反射表。

| 组 | 权重输入 | Zero | 外部操作 | 排除点 | RMSE 用点 |
|---|---|---|---|---:|---:|
| counts | 整数计数 | 0° | 正向计算 | 0 | 2200 |
| sigma | 独立标准差 | +0.036° | 正向计算 | 0 | 2200 |
| excluded | 独立标准差 | +0.036° | 排除 30–32°，仅调整比例因子，最多两轮 | 41 | 2159 |

逐点核对权重、实测强度、有效 Q、差值与 RMSE。每组 Al 8 条、Ni 5 条，核对相号、反射族、重数和立方晶胞几何。三组最大绝对偏差向上取整后，2θ 为 0.00000492°，d 为 0.00000501 Å。用导出表已舍入的 sig 和 gam 复算 Thompson–Cox–Hastings 峰宽，最大差异小于 0.00000904°。这些指标检验文件一致性和单位。部分仪器参数导出时会舍入，须另存仪器原件。

在 desktop 下运行 `python3.15 -B tests/run_isolated.py --run test_gsas_reference` 可离线核对[原始摘要](../tests/gsas_reference/sha256.json)。仓库中的 CSV 读回时恢复 Windows 换行。每组校验两份 CIF、模拟仪器、原始谱、XYE 和两份导出表。第二次实际运行的 21 份文件摘要与首轮一致。

如需重做外部计算，仅在受信的独立环境运行[验证脚本](../tests/verify_gsas_reference.py)。从 desktop 执行 `python3.15 -B tests/verify_gsas_reference.py --gsas-root "<包含 GSASII 子目录的目录>" --python "<外部环境的 python.exe>"`。该脚本只生成合成输入，桌面工具不会自动调用它。

待补独立已知多相实测样品、仪器校准、谱外反射、PNC、定量与精修精度基准，以及干净机验证。
