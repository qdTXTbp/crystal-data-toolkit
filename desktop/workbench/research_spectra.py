"""Publication methods for corrected emission, LIBS and 57Fe transmission spectra."""
from . import emission, libs_pca, mossbauer


def methods():
    from .research import Method, field
    return {
        "emission_cie": Method("发射光谱 CIE 色品图", (123,), (
            field("wavelength", "波长列 (nm)", aliases=("波长 (nm)", "波长", "Wavelength (nm)", "nm")),
            field("spectra", "发射谱列", "columns", help="每列一条谱，列名用作图例。请排除波长列。"),
            field("observer", "标准观察者", "choice", choices={
                "2": "CIE 1931 · 2°", "10": "CIE 1964 · 10°"}, group="测量条件"),
            field("quantity", "发射谱量", "choice", choices={
                "relative": "相对光谱辐射功率 · 每纳米", "power": "光谱辐射功率 · W/nm",
                "photons": "光谱光子通量 · 光子数/s/nm"}, group="测量条件"),
            field("excitation_nm", "激发波长 (nm)", "number", optional=True, low=1, high=1e5, group="测量条件"),
            field("band", "积分范围", "choice", "full", choices={
                "full": "360–830 nm", "visible": "380–780 nm · 带限估算",
                "measured": "实测范围与 360–830 nm 的交集 · 估算"}, group="积分"),
            field("corrected", "已扣暗信号并校正仪器光谱响应", "bool", False, group="测量条件",
                  help="仅用于发光样品。原始计数、透射率及吸光度不适用。"),
        ), emission.calculate, emission.draw,
            "选择波长和发射强度列，核对光谱量及观察者。发射色品不乘照明光源。",
            height=emission.height, attachments=emission.attachments),
        "libs_pca": Method("LIBS 三维 PCA 得分图", (133,), (
            field("sample", "样品或测点编号", aliases=("样品编号", "编号", "测点", "sample", "sample ID", "id")),
            field("group", "组别", aliases=("组别", "组", "group", "分组", "类别", "class")),
            field("features", "谱线强度列", "columns",
                  help="每行一条光谱，每列同一波长或谱线。请排除样品编号、组别和其他元数据。"),
            field("unit", "谱线强度单位", "choice", choices={"counts": "计数", "relative": "相对强度"}),
            field("normalize", "逐谱归一化", "choice", "none", choices={
                "none": "不归一化", "l2": "L² 范数", "total": "总强度"}, group="预处理"),
            field("scale", "逐列变换", "choice", "center", choices={
                "center": "均值中心化", "zscore": "标准化 · 样本标准差"}, group="预处理"),
            field("azimuth", "方位角 (°)", "number", -55, low=-180, high=180, group="视图"),
            field("elevation", "仰角 (°)", "number", 24, low=-80, high=80, group="视图"),
        ), libs_pca.calculate, libs_pca.draw,
            "同条件的 LIBS 光谱至少 4 条。组别只用于图例，不参与 PCA 运算。",
            height=libs_pca.height, attachments=libs_pca.attachments),
        "mossbauer": Method("⁵⁷Fe 穆斯堡尔谱双峰拟合", (151,), (
            field("velocity", "速度或通道列", aliases=("速度 (mm/s)", "速度", "通道", "velocity", "velocity (mm/s)")),
            field("signal", "透射信号列", aliases=("透射率 (%)", "透射率", "透射计数", "transmission", "counts")),
            field("unit", "透射单位", "choice", choices={"counts": "透射计数", "percent": "百分数 (%)",
                                                       "fraction": "小数 (0–1)"}),
            field("weight", "加权方式", "choice", "equal", choices={
                "equal": "等权", "sigma": "标准不确定度加权", "poisson": "原始计数方差近似"}, group="误差"),
            field("sigma", "标准不确定度列", optional=True, group="误差",
                  help="仅在标准不确定度加权时选择。每点为同量纲的 1σ。"),
            field("reference", "位移参照物及温度", "text", group="速度标定", help="如 α-Fe 箔，室温。"),
            field("zero", "原轴零速度位置", "number", 0, low=-1e8, high=1e8, group="速度标定"),
            field("factor", "速度系数 (mm/s 每原轴单位)", "number", 1, low=-1e4, high=1e4, group="速度标定",
                  help="速度 = (原轴值 − 零速度位置) × 系数。已校准 mm/s 轴取 0 和 1。"),
            field("calibrated", "已校准速度轴并核实参照物", "bool", False, group="速度标定"),
            field("background", "基线", "choice", "linear", choices={
                "constant": "常数", "linear": "线性"}, group="模型"),
            field("doublets", "双峰初值 (mm/s)", "doublets",
                  [dict(label="D1", shift=.4, split=.7, fwhm=.3),
                   dict(label="D2", shift=1.1, split=2.3, fwhm=.34)],
                  group="模型", help="每组给出中心位移、四极分裂绝对值和半高全宽。允许 1–5 组。"),
        ), mossbauer.calculate, mossbauer.draw,
            "适用于薄吸收体透射谱，每对洛伦兹线等宽等面积。请先完成速度折叠。拟合不自动判定铁价态。",
            height=lambda data, width: max(99, width * .83) + 3 * len(data["rows"]),
            attachments=mossbauer.attachments),
    }
