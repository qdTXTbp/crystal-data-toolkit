"""Offline, versioned notes on the implementation. No project data are read."""
from html import escape
from .sc_fonts import guide_css

TITLE = "科研算法说明"
VERSION = "v5.2.3"
INTRO = ("本说明记录当前程序的计算口径。实验性结果须以独立标准和实测样品复核。"
         "复算时保留原件 SHA-256、通道、单位、区间、参数、来源版本、引擎版本和警告。"
         "下列算例只检验计算步骤，不能代替仪器校准和专业鉴定。")

# title, implementation modules, corresponding test modules, notes, hand check
SECTIONS = (
    ("光谱坐标、缺测和大文件", "analysis intake spectrum_workspace spectrum_workspace_source spectrum_workspace_export figure_proof large_spectrum spectrum_jobs spectrum_worker spectrum_output excel_tables jws_metadata beam_correction formula_engine grid_plots", "studio_intake spectrum_workspace spectrum_workspace_formats figure_proof large_spectrum spectrum_jobs spectrum_output excel_tables jasco jasco_beam_roles desktop_documents grid_plots sheet_uncertainty charts_tables", (
        "工作台按样品、原件摘要、通道、单位、区间、处理来源和参数核对预览。显示简化不更改计算点。选区导出使用闭区间中的实测点，预处理后的结果须按其自身网格、单位和父记录解释。应用只更新草稿，归档时校验预览摘要。图层样式及界面主题不修改源数组。",
        "XLSX 科研表按原件摘要与工作表名定位。显式选择的工作表按底层值读取，隐藏行列照录，内部空行和空单元格不补零。日期时间转 ISO 文本，百分数 25% 保存为 0.25。曲线入口保持单表、严格数值要求。",
        "公式列的 C1、C2 从第一列起计数，勾选表头时不将第一行纳入计算。sd 为样本标准差，分母为 n − 1。若 C2 为 1、2、3，则 (C2-mean(C2))/sd(C2) 得 −1、0、1。常数列不能除以零标准差。绝对不确定度随显示位数对齐，2.318(12) 对应 2.318 ± 0.012，导出前须注明不确定度的来源。",
        "XYZ 网格按 X、Y 的不同坐标排序，每对坐标只允许一条记录。热力图内边界在相邻坐标中点，外边界向外延半个相邻间距。空读数和未采样位置不补零。曲面须有完整的 2 × 2 区域，等高线还要求区内读数有起伏。展开最多 30 万格，曲面最多 5 万个面片。",
        "三元图按行归一。server/ternary_table.py 将三个同单位的非负数除以正的行和，得到 a、b、c。charts.py 按左下、右下、上顶点作重心投影。以左下为原点、边长为 1、向上为正，位置为 (b + c/2, √3 c/2)。例如 5、3、2 的位置约为 (0.4, 0.1732)。第四列分组仅决定标记。",
        "普通曲线接受 3–150,000 个采样点、1–32 个强度通道。横坐标严格单调，降序数据连同强度一起反转计算。非有限值、重复或折返坐标会被拒绝。离散索引峰表请按普通表格导入。",
        "拉曼位移及红外波数用 cm⁻¹，UV–Vis–NIR 波长用正值 nm，粉末 XRD 横坐标用 0–180° 的 2θ。反向显示不会把波数换成波长。",
        "JASCO 原始网格　复合文档有 X-Data 时逐点读取，核对长度、首末值、方向和单调性。保留坐标流摘要，不以平均步长推断峰位。JWS、JRS 的 SPECMAN 与 SPECIRM R2.0.0 单谱按 xᵢ = x₀ + iΔx 读出，起止坐标与步长矛盾时暂停。输出按采集方向排列。",
        "样品与参考校正　合成 V-730 样品束代码 10，参考束代码 9。暗信号 D 取零时，600 nm 处 T = (700 − D) / (1400 − D) = 0.50，A = −log₁₀(T) ≈ 0.3010。实测需检查暗信号和参比条件。原始强度不能直接作为透过率输入。对应第 34 课。",
        "JCAMP-DX 一维谱的坐标和差分还原　参照 IUPAC 交换规范，逐块独立处理。XYPOINTS 的数对分别乘 XFACTOR 和 YFACTOR。XYDATA 的 FIRSTX、LASTX 与 DELTAX 已为物理值，行首原码乘 XFACTOR 后与预期坐标比较，偏差超过四分之一个步长时拒绝。首末值及点数齐全时用 (LASTX − FIRSTX)/(NPOINTS − 1) 恢复有向网格，检查声明步长。DIF 在原码域累加，DUP 的计数含已读项，随后乘 YFACTOR。前一行以差分结束时，下一行的首值与上一行末值必须相同且仅保留一次。缺值不补零，点数不匹配不截断。参见合成示例与限制。",
        "仪器文本的行号与光谱网格　XYDATA 标记产生内部选列表头，点列沿用文件物理行号。先对原始数据核对 NPOINTS、FIRSTX、LASTX 和有向 DELTAX，再按已选列执行掩蔽或插值。步长比较使用相对容差 0.001、绝对容差 1e-8。导出时按原始列号匹配声明单位，重新核对归档记录并逐行对应。DPT 不自动补充缺失的测量声明。旧版多谱平均、相减和相似度入口要求相同横轴声明和相同坐标网格，方向相反时同步反转信号与横轴。现有入口只取第一条可用信号，需先核对信号种类。见仪器文本练习。",
        "大谱预览与分析曲线分开处理。导出区间按实测点截取。要继续常规分析，请选出 3–150,000 个实测点后派生曲线，核对记录中的实际端点与来源摘要。不得将显示抽稀点用作全谱分析输入。后台计算与归档分开。取消先于归档生效时，当前结果和派生文件一并撤回。",
    ), "输入 (3,30)、(2,20)、(1,10)，计算序列从 (1,10) 开始。只反转横坐标会使峰与强度错配。"),
    ("尖峰、平滑、基线和导数", "preprocessing preprocessing_compare", "preprocessing spike_review preprocessing_compare instrument_quality_flags", (
        "工作流与批量原谱质检使用单独的保守筛查。对至少七点的拉曼、红外及紫外可见近红外谱，五点中值残差须超过稳健一阶差分噪声的 12 倍且不小于局部幅差的 75%。仅保留连续一至两点、两侧各两点可用、局部最大与最小步距比不超过 1.5，且整段跳变超过两侧四点幅差六倍的候选。不据此删除窄峰或修复读数。",
        "先校验原件，再检测尖峰。检测至少需 7 点，候选宽度上限为 2 点。标记模式保留读数，修复模式在原坐标上用未标记点线性插值，端点不外推。真实窄峰也可能被标记，须核对重复测量。",
        "人工尖峰复核按原件摘要、通道、阈值和原始读数定位。处理方案对照逐条保留原网格，差值为同网格原谱减扣底谱，在归一化和求导前计算。形状模式只按各条处理谱的最大绝对值缩放显示。",
        "按需线性重采样，然后平滑、估计并扣除背景、归一化、求导。按点窗平滑、AsLS 和 SNIP 要求等间距。增大步长没有抗混叠保护。移动平均、中值和二次 SG 使用不超过谱长的奇数窗，SG 至少 5 点。三级 Haar 至少 8 点，末端对称补齐，细节系数采用软阈值。",
        "端点直线连接首尾读数。多项式使用缩放到 [−1,1] 的横坐标和 Legendre 基，需至少阶数加 2 个点。自适应选项迭代压低高于拟合背景的目标值，最多 30 轮。强荧光和宽带应对照原谱、背景和差值。",
        "最大值归一化除以最大绝对读数，面积归一化对扣底后各点绝对值作梯形积分，L2 除以欧氏范数。零尺度停止计算。用实际坐标做数值梯度，二阶导数重复求梯度，边界使用二阶差分近似。",
    ), "等距 X = 0、1、2，扣底后 Y = −1、1、−1。面积归一化的除数为 2，同窗有符号梯形积分为 0。"),
    ("峰表、吸收窗口和面扫描", "analysis spectral_bands spectral_map gem_windows absorption_bands reference raman_references", "raman_reference_scope peak_quality spectral_statistics gem_windows absorption_workflow", (
        "吸光度换算使用原值 A 或 A = −log₁₀(T)，百分数先除以 100。工作流从同一通道换算结果读取吸收窗。自动候选按原吸光度突出度筛查，积分可按端点直线扣底。候选与指定窗口可能重叠，不可重复合计。",
        "宝石联合对照按原始通道在窗口两端连线扣底，负谷翻转后按梯形积分，保留异号贡献。各组限同技术单谱配对。条件缺失、峰归属未确认或读数有风险时，位置和半高全宽的差值留空。",
        "本机拉曼库按经校验的轴单位及原始或处理状态读取扫描，在参考谱与所选实测谱的共同范围内核对峰位。原谱浏览仅展示参考峰。配对使用已归档峰表或拟合结果，区间外参考峰单列。容差、仪器分辨率及光源会影响命中，不可据此单独鉴定。",
        "峰表按横坐标升序编号。自动找峰按点数平滑，按突出度排序筛选，保留相隔至少三个采样序号且实际横坐标差达到最小峰距的峰。对不等距采样须核对局部峰形。峰高阈值用百分数。原始读数与扣底后读数分别保留。单点尖峰的宽度分辨率有限。出版图密集处可省略编号，完整记录以峰表为准。",
        "指定窗口必须在实测范围内且至少含 3 个实测点。仅在边界需要时线性插值。可先扣两端直线，负向吸收选择负峰后翻转符号，再对全窗做有符号梯形积分。一个窗口含多峰时不能把面积归给某单峰。比值分母缺失或为零时应留空。",
        "面扫描按测点坐标分组，分别映射空间 X、Y、谱轴及强度列。每个测点内不得有重复的谱轴值。先逐点计算窗内峰位、峰强、半高全宽或积分面积，再按坐标放入网格。核查逐点状态和窗口覆盖，缺测位置不得解释为零强度。",
    ), "波长 500、510、520 nm，透过率 80、60、80 %。选择端点直线和负向吸收，峰高为 20 个百分点，窗口面积为 200 %·nm。"),
    ("峰型、半高全宽和拟合面积", "fit_profiles bounded_fit joint_fit", "bounded_fit joint_fit nist_gauss", (
        "从已审阅峰表启动拟合时，初始中心取原峰位，高度取突出度，宽度取实测半高全宽。共享宽度取所选峰实测半高全宽的中位数。初值不等于最终测量值。按原件摘要、峰表版本、通道、处理版本和选定峰号追溯。",
        "单指数背景为 A exp[−k(x−x₀)]，x₀ 是区间最小实测坐标，A、k 均非负，不另加常数。若 k 的局部 95% 区间含零，暂停报告不确定度。自动补入的残差候选峰须独立复核。",
        "设中心为 c，峰高为 H，半高全宽（FWHM）为 w，z = (x−c)/w。对称峰的半高半宽（HWHM）为 w/2。Gaussian 为 H exp(−4 ln(2) z²)，Lorentzian 为 H/(1+4z²)。整轴面积分别为 H w √(π/(4 ln 2)) 和 H w π/2。",
        "伪 Voigt 用 η 混合等高等宽的两种峰型，η 是洛伦兹项系数。Voigt 使用卷积，输入占比是洛伦兹分量宽度除以两分量宽度之和，再求真实半高点并缩放。两种占比不能互换。非对称高斯左右尺度分别乘 1−s 和 1+s。",
        "报告的拟合面积是峰型模型在整轴上的面积，包含实测区间外的模型尾部。调整窗口或基线可能改变拟合面积。复核固定项、共享项、参数上下界和每段残差，边界命中或峰重叠时检查可辨识性。",
    ), "H = 2，w = 4 的洛伦兹峰在 c ± 2 时高为 1，整轴面积为 4π。"),
    ("残差、置信区间与信息准则", "analysis fit_diagnostics bounded_fit", "bounded_fit joint_fit", (
        "设观测数 n、自由参数数 p、残差平方和 RSS。RMSE = √(RSS/n)。协方差可用时，标准误为对角元平方根，相关矩阵按两参数标准误归一。95% 区间采用局部线性近似和约 1.96 倍标准误。",
        "信息准则也计入残差方差参数，k = p+1。令 D = n [ln(2π)+1+ln(RSS/n)]。AIC = D+2k，BIC = D+k ln n。n > k+1 时，AICc = AIC+2k(k+1)/(n−k−1)。只比较观测点、响应量及误差假设相同的模型。",
        "RSS 为零或 n ≤ p 时不报告信息准则。风险检查已有警告或协方差不合格时可停报区间。空值不表示零误差，局部区间也未覆盖仪器系统误差。",
    ), "n = 20，p = 3，RSS = 5。RMSE 为 0.5，k 为 4，AICc 比 AIC 高 40/15。"),
    ("多谱相似度、聚类和 PCA", "spectral_statistics spectral_noise", "spectral_statistics spectral_noise", (
        "偏振拉曼按采集记录关联每条谱与角度。等步长填角度仅用于已核对排序的文件。0° 与 360° 为同一方向，筛查后至少保留三个方向。极径按所选窗口的峰高、面积或比值解释，不能把未采角度当成零值。",
        "积分和偏振分析可选原谱 S/N 筛查。无峰窗至少 8 个实测点，拟合带截距直线，以 √(RSS/(n−2)) 估计噪声。先去除导入补点，原谱端点扣底峰高除以该噪声。任一窗口未达阈值或无法估算时排除并保留原记录。结果仅作探索性筛查。",
        "先求共同覆盖范围，每谱至少保留 3 个实测点。用各谱实测坐标和窗口边界的并集作为公共网格，上限 30 万个位置，逐谱线性插值。各网格位置等权，非均匀网格会强调密集区。",
        "默认逐谱除以最大绝对读数。关闭归一化须统一强度单位。余弦相似度使用向量夹角，Pearson 先减去各谱均值再算余弦。恒定信号无法计算相关性。层次聚类使用 1−Pearson 和平均连接。",
        "PCA 先按变量减去样品均值，再对样品 Gram 矩阵特征分解。最多报告三个可辨识主成分，最大绝对载荷定为正。解释率按全部特征值之和归一。分组受区间与归一化影响，不能自动用于产地或处理方式判断。",
    ), "两谱 (1,2,3) 与 (3,4,5) 的 Pearson 为 1，但余弦小于 1。两者相差恒定背景。"),
    ("晶胞、晶面与配位几何", "lattice coordination crystal_section crystal_views site_differences crystal_workspace analysis result_tables", "lattice crystal_section site_differences crystal_workspace crystal_tables crystal_views crystal_exports522", (
        "位点表从 CIF 独立位点逐行读取，按原顺序编号。分数坐标 x、y、z 是三个基矢的系数，位置向量为 x a + y b + z c。出版表头将三列归在「分数坐标」下，原始字段分开保存。缺少占位率列时标示 1 (默认)，不可把 ? 或 . 当作已测得的满占位。",
        "正交投影以晶胞中心为原点，初始深度轴朝向观察者所在的正晶向。上方取 c 轴投影，平行时改用 b 轴。依次绕视图固定轴 Y、X、Z 旋转后，projected-sites.csv 记录以 Å 表示的视图 X、Y 与深度。多面体白环标出周期像，晶胞平移量可参与测量，但不增加晶胞内的原子数。",
        "三维测量按所点原子的周期平移和三维坐标计算，不取最短像。A–B–C 的顶点是 B，A–B–C–D 的有向二面角沿 B–C。旧切片和三维测量采用相反的有向角符号约定。复核时保留工具、点序与平移，共线或重合导致的未定义角不能记为零。",
        "独立位点按显式标签和元素匹配，需人工确认设置、晶轴和原点。以首图晶胞度量对照图减首图的分数坐标差。先用逐分量取整得到距离上界 R，再按 (100)、(010)、(001) 面间距 d 枚举满足 |Δi+nᵢ| ≤ R/d 的整数平移并取最短距离。等距时仅报长度。RMS 为匹配位点距离平方均值的平方根，无占位加权。占位差仅取两份均明确给出的合法值。不展开对称等价点，不拟合结构或传播精修误差。",
        "以基矢为行组成矩阵 A。晶胞体积取 |det A|，晶向向量为 [u v w] A，晶面法向解 A n = (h,k,l)ᵀ，晶面间距为 1/‖n‖。长度用 Å，体积用 Å³，角度用度。晶面夹角报告 0–90° 的较小夹角。",
        "按指定中心、半径和元素筛选周期邻位。距离截断仅用来计数。部分占位、未知占位、无序和重合位点可能导致配位数及多面体指标停报。检查 CIF 对称操作、原点、轴设置和占位警告后再跨样品比较。",
        "同位点混占只画代表原子时，计量仍须累加各物种的占位率。经典 (001) 截段重算混占和分数坐标，保留截段内的笛卡尔位置。衍射使用独立物种位置，同一位置占位率之和超过 1 + 10⁻⁶ 时拒绝计算，不自动归一化。",
        "键长畸变用平均绝对偏差除以平均长度。体积按邻位凸包计算，只处理 4–16 个非共面邻位。图上旋转、投影与裁切不改变结构参数。",
    ), "边长 5 Å 的立方晶胞体积为 125 Å³，(200) 面间距为 2.5 Å，[010] 位于该面内。"),
    ("粉末 XRD 物相对照与晶胞精修", "analysis xrd_phases cell_refinement gsas_exchange gsas_reflections gsas_std gsas_pdcif", "powder_alignment_grid xrd_phases cell_refinement gsas_exchange gsas_reflections gsas_std gsas_reference gsas_pdcif", (
        "GSAS-II 交换 CIF 逐块解析相与位点。质量分数和标准不确定度按所选量纲同时换算为百分数，如 0.625(4) 对应 62.5% 与 0.4 个百分点。总量偏差超过 0.1 个百分点即拒绝，不作归一化。单波长核对容差 0.00005 Å，仅作文件一致性检查。相名匹配反射表，分数坐标保留原值，缺失标准不确定度留空。未独立复算物相定量或精修协方差。",
        "单相峰位比对使用完整模拟网格。对每组缩放 s 与零点偏移 b，在实测谱上按 s·2θ + b 线性插值，舍去区间外点，不作外推。双方均先做五点移动平均，再减去约 2° 的移动中值背景，以相关系数选择最佳对齐。端点窗口截短，偶数点取中间两项中的较大者。有效重叠至少 30 点。",
        "模拟点数和最佳对齐的重叠点数分别记为 simulated_points 和 alignment_points。新版比对和出版均使用保存的完整模拟网格，桌面显示可以只传极值包络。对于只剩包络的历史记录，无法从预览可靠重建未保留的峰形。旧版曾对部分密集模拟网格抽点，重新计算时峰位偏移或相关系数可能有变化。该缩放用于对齐，不直接代表晶胞精修值。",
        "GSAS-II 恒波长导出表以 2θ 减 Zero，取半角 θ，核对 Q = 4π sin θ / λ（Å⁻¹）。可选反射表再核对 2d sin θ 与 λ。分相刻线和正权重点的未加权 RMSE 仅供复核，不能据此推断含量或精修收敛。",
        "单 BANK、CONST 定步长的 GSAS STD 原件，起点与步长均由百分之一度转换为度。按声明的采样点数读取，不丢弃末点。贡献数 n 和计数 I 给出统计估计 σ = √(I/n)。I > 0 时权重 w = n/I，零计数权重为零。例如 n = 4、I = 100，导出的 σ 为 5，回读权重为 0.04。不要把估计值当作独立实测的标准差。",
        "仅对已核对各点贡献数和权重的 STD 原件复算逐点 Rwp (%) = 100 √[Σw(I − C)² / ΣwI²]。C 为导出表中已含背景的计算强度。使用原件权重，跳过排除行与零权重点。未扣背景，导出舍入或不同拟合范围会造成与外部结果的差异。该值与正权重点的未加权 RMSE 量纲不同。",
        "多相模拟逐相归一，显示权重控制叠加强度。检查波长、零点、峰形、背景及未解释峰。重叠候选或平顶峰不指定唯一归属。显示权重和匹配数不能作为物相含量。",
        "已索引峰的拟合量是 2θ（度）。以 q = 1/d² = hᵀ G* h 表示倒易度量，预测 2θ = 2 arcsin(λ√q/2) 换算为度后加零点。先作倒易空间线性初估，再在角度域做 Gauss–Newton 迭代。波长用 Å。",
        "给定 u(2θ) 时按该标准不确定度缩放残差，否则等权，以残差估计方差。至少保留 1 个残差自由度。重复等价反射、秩不足、度量不正定或不收敛时停止。缺少外部标准差且残差接近机器精度时，不报告假精确的不确定度。未计波长、样品位移等系统误差。",
    ), "d = 2 Å、λ = 2 Å、零点 +0.05°，预测 2θ 为 60.05°。一条反射不足以独立精修晶胞和零点。"),
    ("仪器展宽、Scherrer 和 Williamson–Hall", "line_width", "line_width width_reference", (
        "记录仪器、波长、校准范围、形状因子 K 及单相孤立峰条件。峰位为 2θ 度，实测与仪器 FWHM 同用度或同用弧度。高斯修正取 √(β观²−β仪²)，洛伦兹修正取 β观−β仪。观测宽度必须超过仪器宽度和判别余量之和，使用校准残差时余量至少为两倍校准 RMSE。",
        "将校正宽度 β 转为弧度，θ 取衍射角的一半。λ 用 Å 时，Scherrer D = Kλ/(10 β cos θ)，输出 nm。该模型估计相干衍射尺寸，不能直接等同显微颗粒直径。",
        "W–H 至少需要三个有效且角度不同的峰。线性模型取 m = 1，平方模型取 m = 2。对 x = (4 sin θ)ᵐ 和 y = (β cos θ)ᵐ 作普通最小二乘。截距和斜率通过误差判据后分别取 m 次根用于尺寸和微应变。明显负斜率停报联合尺寸与应变，不能解释为压应变。",
    ), "观测宽度 0.5°、仪器宽度 0.3°。高斯修正为 0.4°，洛伦兹修正为 0.2°。先核对峰型再计算尺寸。"),
    ("显微照片标尺、长度和面积", "microscopy", "microscopy micro_studio", (
        "以方向校正后原图左上边缘为原点，向右、向下为正。标尺两端跨度至少 2 像素。缩放视图不改变测点坐标。用已知长度除以跨度得到尺度 s。记录标尺来源、成像条件和长度单位。要求目标与标尺同平面、像素等距、图像未发生非等比变形。",
        "线段欧氏长度乘 s，投影面积乘 s²。三点角度以第二点为顶点，用叉积绝对值与点积的 atan2 求角度。面积轮廓自动闭合，不重复起点。拒绝自交、接触、重叠边及不足一平方像素的面积。",
    ), "合成标尺.png 中白线 200 像素对应 100 μm，黄色线 240 像素对应 120 μm。另一个示例 micro.png 的标尺比例相同，矩形 400 × 200 像素，面积为 400 × 200 × 0.5² = 20 000 μm²。"),
    ("透射色 XYZ、xy 与 Lab", "colorimetry", "colorimetry", (
        "指定光源 A、D50 或 D65，2° 或 10° 观察者，光程 mm，透过率比例或百分数。光谱应覆盖 360–830 nm，截断模式覆盖 380–780 nm。积分区间内采样间距超过 5 nm 时停止，不外推。参考表校验失败时停算。",
        "按 1 nm 网格线性插值。光源功率与配色函数逐点相乘，按完全透射时 Yₙ = 100 归一，再与透过率相乘累加为 XYZ。x = X/(X+Y+Z)，y = Y/(X+Y+Z)。Lab 以同条件完全透射体为白点。",
        "全零透射的 xy 无定义。截断模式同时截断白点，不能与全波段结果混用。光程只记录条件，程序不推算其他厚度。荧光、散射、切工与方向效应须另行评估。",
    ), "全波段恒定透过率 50% 时，Y = 50，xy 与该光源和观察者的白点一致。"),
    ("PLS1 分组验证与跨项目重建", "pls pls_model pls_transfer pls_plot calibration_reuse", "pls_transfer workflow_quantitation", (
        "在共同窗口内插值，按方法进行吸光度换算、端点扣底或 SNV。对同一实物的多次扫描求组均值，以组为单位划分验证折。每折只在训练组估计中心、缩放和潜变量。折外误差与独立测试误差分别按实物组等权计算。",
        "本工具模型记录在其他项目使用时，按原件摘要、技术、测量条件和选块匹配标准与独立测试谱，重算特征与模型。训练摘要和响应摘要必须相等。重算系数、验证指标、标定与测试预测按相对 1e−8、绝对 1e−10 取较宽容差核对。附件中的系数不进入本地计算。摘要只能核对内容，不能认证来源。",
        "沿用模型或按附件重建时，预览与归档都按同一项目的模型摘要核对历史用途、实物组和参考浓度。历史采集记录及其派生谱不能作为新质控。即使原件摘要不同，若换算信号并插值后，整段网格的响应与历史谱逐点完全相同，也会排除。此时还未扣底或缩放。该检查不能证明样品独立性。另选本批新测质控并复核测量条件。分组折外 Q² 不为正、独立测试或质控未通过时，未知样不报告浓度。单样超出训练浓度或谱域范围时也留空。需独立实样验证。",
    ), "两个独立实物组的残差分别为 (1, 1) 与 (3)，各组均方误差为 1 和 9，等组权均方根误差为 √5。"),
    ("单变量光谱外标与独立质控", "quantitation linear_model method_reconstruction spectral_bands quantitation_plot workflow_quantitation vendor_comparison", "quantitation linear_model method_reconstruction workflow_quantitation vendor_comparison", (
        "在每条原谱上分别截取同一物理区间，仅对窗口端点插值。透过率先转换为吸光度。响应可选正峰峰高或梯形法有符号面积。两端连线扣底与减去空白的平均响应是两个独立步骤。",
        "仅对标准样用不加权最小二乘拟合 y = a + bx，保留截距。至少三个不同浓度。质控回收率为反算浓度除以参考浓度乘 100%。质控须在标定区间内并通过本批设定的容差，未知样超出区间不外推。",
        "反算浓度 x₀ = (y₀ − a) / b。独立等方差且参考浓度误差可忽略时，单次响应的反算标准误估计为 s / |b| 乘以 √(1 + 1/n + (x₀ − x̄)² / Sxx)。其中 s 为响应残差标准差，Sxx 为标准浓度离均差平方和。残差接近计算精度时不报告标准误。未计入配标、空白和系统误差，不能直接作为扩展不确定度。",
        "模型摘要绑定训练原件、空白、特征窗口和信号等设置。更换质控和未知样保留同一模型摘要，逐次另存结果。独立验证、仪器漂移和基质效应需另行复核。",
        "沿用已存外标　按模型摘要核对训练样、参考浓度和窗口响应。读取归档斜率、截距、残差标准差、标定范围与空白均值，不重新拟合。旧记录未存平均响应和 Sxx 时，从原标准样的浓度和扣空白响应恢复这两个统计量。当前批次的回收率须独立计算，同一模型的历史质控及其派生谱不能作为新质控。文件摘要只能识别已记录的同源数据，无法替代实物样品的独立性核查。参见外标复用练习。",
        "对任务成员使用各自归档信号，前面工作流节点的分析只提供过程记录。锁定来源模型的原始通道、方法及阈值。外标保留标准和空白，PLS1 保留标准和独立测试集。重新提取响应并核对来源摘要，直接应用原系数。多份质控分别计算回收率，任一未通过时全批未知样浓度为缺失，不取平均回收率抵消偏差。PLS1 还使用原有分组折外 Q²、独立测试误差和谱域限制。组内逐条记录状态，空值不能参与浓度平均。",
        "复核摘要绑定模型和完整计算结果、成员顺序、原件指纹、模板版本、各运行修订及其上游结果编号。原件内容摘要或已知的派生来源用于识别复用的质控，不能单靠这些信息判定两个不同文件是否来自同一次真实采集，仍须人工核对采集记录。参见双质控示例。",
        "交换方法重建　用本地标准重新拟合。设本地和参考的斜率、截距及空白分别为 m、b、B 和 m₀、b₀、B₀。浓度 c 的偏差为 Δ(c) = ((m − m₀)c + b − b₀ + B − B₀) / m₀。取标准范围两端 |Δ| 的较大值与允许浓度差比较。超限或独立质控未通过时，保留诊断，未知样不报告浓度。仅限同一响应定义的线性模型，不说明方法等效。对照外部软件导出的结果表时，差值按本地预测减厂商读数计算，未知样、质控和测试样分组统计。不匹配、重复、限定符和无有效预测的记录只列原因。",
    ), "标准浓度 1、3、6 的原始响应为 9、15、24，空白为 4。扣空白后 y = 2 + 3x。质控浓度 4 的原始响应为 18，回收率 100%。未知样原始响应 21，反算浓度为 5。"),
    ("宝石分组、颜色与显微图层", "research research_gem research_images annotation_layout gemology microscopy", "research523 research_images523", (
        "分组频数按组内有效观测求百分比。零计数、未测和实测无磷光分开处理。全组未测时没有有效分母。逐级元素筛选取条件交集，各区间都含两端。ppma、ppmw 和质量百分数需先按同一基准换算，不能据此自动判定产地。",
        "多模态影像按样品、测点与成像方式配对。一个槽位只能关联一幅影像，缺图留在原位置。两组 CIELAB 数值在相同白点和观测条件下计算 ΔE*ab，采用三维欧氏距离。样照不参与数值计算。",
        "晶习素描、层级与取景框保存定向后原图的像素坐标。原点在左上，横向向右，纵向向下。各幅比例尺按同一物理标定和局部视口换算。没有标定则只显示像素。测点圆圈只指中心。标签随版面避让，顶点、取景框和箭头不随标签移动。",
    ), "有效磷光观测中 3 蓝、1 橙、另 1 未测，蓝色占 3/4 = 75%。颜色分量差为 1、2、−2 时，ΔE*ab = 3。"),
    ("位移概率椭球、配位与结构模式", "research_crystal crystal_adp crystal_adp_tensor crystal_adp_render ivton research_modes tilt_triplet tilt_symmetry tilt_render poly_raster", "adp523 ivton523 tilt523 crystal_panels523 crystal_studio_render523", (
        "使用 CIF 的各向异性位移张量六分量，B 除以 8π² 换为 U。晶胞基矢为矩阵 A 的列，倒易基矢长度组成对角阵 N，倒易基矢不含 2π。用 A N U N Aᵀ 转为直角坐标。须检查正定性，只有各向同性标量时不能推出方向信息。",
        "概率椭球半轴等于主方差平方根乘三维正态概率系数。中心和配位原子采用同一视角与深度，周期像保留位点和平移。IVTON 几何量依赖已确认的邻位集合。键价需要匹配的原子对、价态和参数来源。高位移、混占或缺位需核对原结构。",
        "八面体倾转的母子相配准和位移模式投影限定于本版支持的三层结构与基底。核对母相与子相的原子匹配、晶胞变换、模式重构和剩余位移。示例室温相用于倾转比较，中间相用于 M₁⁺ 的 Bi 位移箭头。倍率只改变箭头长度。",
    ), "正交基底下若 U = 0.01 I Å²，50% 概率半轴均为 1.5381722545 × 0.1 ≈ 0.153817 Å。"),
    ("状态方程、置信椭圆与晶体应变", "research_pressure pressure_eos pressure_tensor pressure_plots", "pressure523 pressure523_reference", (
        "三阶 Birch–Murnaghan 方程以 q=(V₀/V)^(2/3) 表示为 P=1.5 K₀ q^(5/2) (q−1) [1+0.75(K′−4)(q−1)]。按压力方向拟合，残差为实测减拟合。检查零压根、压缩分支与区间覆盖，体积误差不自动当作压力误差。",
        "K₀ 与 K′ 的二维联合置信椭圆由同一拟合协方差得到。二者相关时椭圆会倾斜。分别取单参数置信限不能代替联合置信区。分段拟合的样品归属、误差模型、外推和自由度应随结果保留。",
        "等压热膨胀和等温压缩性要求连续的同相、同基底晶胞。拟合六参数后求晶胞基矢对温度或压力的导数，用形变梯度的对称部分求主值与方向。压缩性带负号。检查迹与体积相对导数，避免把斜交轴长度导数当作三个主值。",
    ), "V = V₀ 时 q = 1，P = 0。立方晶胞沿三个方向的线膨胀系数均为 8 × 10⁻⁶ K⁻¹ 时，体膨胀系数为 24 × 10⁻⁶ K⁻¹。"),
    ("发射色品、LIBS、穆斯堡尔与三维网格", "research_spectra emission libs_pca mossbauer research_volume volume_analysis volume_grid volume_plot volume_rays volume_spectra volume_surface", "emission523 emission523_publication libs_pca523 mossbauer523 volume523 volume_publication523", (
        "对已校正的发射谱功率积分，按标准观察者选配色函数。光子通量须按单光子能量 hc/λ 换算。自发光测量不再乘照明光谱。x = X/(X+Y+Z)，y = Y/(X+Y+Z)，带限值另作标记。LIBS 先统一变量，再按所选预处理计算主成分。得分的符号可与另一实现相反，相应载荷也应同步反号。",
        "薄吸收体模型中，每组两条洛伦兹线等宽等面积，中心为 δ ± |ΔE_Q|/2。单线深度 h、半高全宽 Γ 时双峰面积为 πΓh。残差为实测减拟合。面积比还受厚度、织构及无反冲分数影响，不能直接解释为价态比例。",
        "倒易空间等值面按四面体剖分和边线性插值提取。h、k、l 是倒易基矢的分量。三维光谱体逐体素做分段积分或三条参考谱的非负最小二乘。切片按真实坐标边界定位，体绘制按射线路程合成。显示采样不改变归档原谱和数值附表。",
    ), "双峰 δ = 0.38、|ΔE_Q| = 0.72 mm/s，中心为 0.02 和 0.74 mm/s。强度恒为 10 的 410–450 nm 波段积分为 400 强度单位·nm。"),
    ("投影、分层插值、TAS 与同位素年龄", "research_geo geostatistics rock_fields research_isotopes isotope_ages isotope_line isotope_plots", "research_geo523 isotope523 isotope_reference523", (
        "采样位置图先核对坐标参考系和轴序。WGS 84 经度和纬度以度表示。分层普通克里金需要平面等距量纲坐标，权重和为 1。变程采用坐标单位，基台值含块金，单位为观测量单位的平方。留一残差为实测减留一预测。凸包之外默认掩膜。",
        "TAS 图纵轴为 Na₂O 与 K₂O 质量百分数之和，横轴为 SiO₂ 质量百分数。需要换算时以全部无水主量氧化物之和为分母。Middlemost (1994) 方案单独标示区界和图外点，化学分区不能单独代替岩石学定名。",
        "Tera–Wasserburg 以 ²³⁸U/²⁰⁶Pb 为横轴，²⁰⁷Pb/²⁰⁶Pb 为纵轴。Lu–Hf 等时线以 ¹⁷⁶Lu/¹⁷⁷Hf 对应 ¹⁷⁶Hf/¹⁷⁷Hf。按两轴误差和相关系数回归，记录衰变常数、校正方式、取舍理由和 MSWD。核对交点及地质条件，缺乏有效交点时不报告确定交点年龄。",
    ), "无水合计 98%，SiO₂ 为 49%、Na₂O 为 2.94%、K₂O 为 0.98%，换算后 TAS 点为 (50, 4)。"),
    ("多相精修、组件与计算追踪", "gsas_refine gsas_refine_worker gsas_refine_cif research_jobs components523 components523_fetch components523_remove workflows batch_plans", "gsas_refine523 research_jobs523 components523 workflow_nodes523 workflow_conditions523 batch_plans", (
        "GSAS-II 多相精修先检查实测粉末谱、物相、仪器条件及权重，按指定顺序放开参数。复核差值、反射、收敛和物理合理性。Rwp 使用加权残差平方和与加权观测平方和之比的平方根。标度因子不能直接作为物相质量分数。",
        "外部计算保留组件版本和本轮参数。任务取消或重试须核对运行编号。旧结果重开只读已保存的数值。跨机使用时重新检查本机组件，不能沿用原机的程序路径。",
        "工作流中重复方法通过节点编号区分。复用发射光谱、穆斯堡尔谱和年代学模板须逐件确认测量条件及剔除规则。预览、归档和出版读取同一结果版本，改变输入或方法后须重新核对。",
    ), "观察值为 3、4，计算值为 3、3，等权时 Rwp = √[1/(9+16)] = 20%。此例只演示残差计算。"),
)


def references(modules, tests):
    return ("实现文件　" + "、".join(f"workbench/{m}.py" for m in modules.split()),
            "核对入口　" + "、".join(f"tests/test_{t}.py" for t in tests.split()))


def markdown():
    out = [f"# {TITLE}", VERSION, INTRO]
    for i,(title,modules,tests,notes,check) in enumerate(SECTIONS,1):
        out.extend([f"## {i:02}　{title}", *notes, "**手算核对**　"+check,
                    *references(modules,tests)])
    text = "\n\n".join(out)+"\n"
    for caption, target in (
            ("IUPAC 交换规范", "https://old.iupac.org/jcamp/protocols/dxir01.pdf"),
            ("合成示例与限制", "JCAMP光谱交换.md"), ("仪器文本练习", "仪器文本与数据点表.md"),
            ("外标复用练习", "线性外标复用.md"), ("双质控示例", "工作流整批定量.md"),
            ("交换方法重建", "仪器外标重建.md")):
        text = text.replace(caption, f"[{caption}]({target})")
    return text


_PAGE = """<!doctype html>
<html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>科研算法说明 · 晶体数据处理工具</title>
<style>
""" + guide_css() + """
*{box-sizing:border-box}
body{margin:0;background:#f3f7fd;color:#132d51;font:16px/1.85 "Crystal Sans SC","Source Han Sans SC","Noto Sans SC","Microsoft YaHei",sans-serif}
header{background:white;border-bottom:1px solid #d3e1f4}
header div,main{max-width:1120px;margin:auto;padding:28px}
small,output{color:#305074;font-size:14px}
h1,h2{margin:.2em 0;line-height:1.5}
h2{font-size:21px}
h2 span{color:#175bc8;margin-right:12px;font-variant-numeric:tabular-nums}
header p{margin:10px 0;max-width:52em}
main{display:grid;grid-template-columns:285px minmax(0,1fr);gap:26px}
aside{position:sticky;top:12px;align-self:start;max-height:95vh;overflow:auto}
nav a{display:block;text-decoration:none;color:#134d9e;line-height:1.55;padding:8px 6px}
nav a:hover,nav a:focus{background:#deedff}
input{font:inherit;color:inherit;width:100%;padding:6px 12px;border:1px solid #92afd4;border-radius:6px}
section{scroll-margin-top:16px;background:white;border:1px solid #d6e3f5;border-radius:12px;padding:26px;margin-bottom:22px;overflow-wrap:anywhere}
section:target{border-color:#2577e2}
.check{background:#ecf5ff;border-left:3px solid #1c64ca;padding:12px 16px}
footer{word-break:break-word;color:#435b79;font-size:13px}
[hidden]{display:none}
@media(max-width:820px){main{display:block}aside{position:static;max-height:none;margin-bottom:16px}section,main,header div{padding:16px}}
@media print{@page{size:A4;margin:17mm}body{background:white;font-size:11pt}main{display:block;padding:0}aside{display:none}
header div,section{padding:0;border:0}section,section[hidden]{display:block;break-before:page}section:first-child{break-before:auto}}
@media print{body{font-family:"Crystal Serif SC","Source Han Serif SC","Noto Serif SC","SimSun",serif}}
</style>
<body>
"""
_FILTER = """</div></main>
<script>
const input=document.querySelector('input');
const entries=Array.from(document.querySelectorAll('section'));
const links=document.querySelectorAll('nav a');
function filter(){
 const term=input.value.trim().toLowerCase();
 let count=0;
 entries.forEach((entry,i)=>{
   const show=entry.textContent.toLowerCase().includes(term);
   entry.hidden=links[i].hidden=!show;
   if(show) count++;
 });
 document.querySelector('output').textContent=count ? '显示 '+count+' / '+entries.length+' 节' : '没有匹配项，请尝试其他关键词';
}
input.addEventListener('input',filter);
filter();
</script></body></html>"""


def html():
    out = [_PAGE, f"<header><div><small>{VERSION}</small><h1>{TITLE}</h1><p>{INTRO}</p></div></header>",
           '<main><aside><input type="search" aria-label="检索算法" placeholder="检索公式、单位或方法">',
           '<output aria-live="polite"></output><nav>']
    for i,(title,*_) in enumerate(SECTIONS,1):
        out.append(f'<a href="#m{i}">{i:02}　{escape(title)}</a>')
    out.append('</nav></aside><div>')
    for i,(title,modules,tests,notes,check) in enumerate(SECTIONS,1):
        out.append(f'<section id="m{i}"><h2><span>{i:02}</span>{escape(title)}</h2>')
        out.extend(f'<p>{escape(note)}</p>' for note in notes)
        out.append(f'<p class="check"><strong>手算核对　</strong>{escape(check)}</p>')
        out.append('<footer>'+'<br>'.join(map(escape,references(modules,tests)))+'</footer></section>')
    out.append(_FILTER)
    return "\n".join(out).encode("utf-8")
