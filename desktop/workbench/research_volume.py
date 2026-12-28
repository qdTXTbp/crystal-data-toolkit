"""Publication methods for reciprocal scattering and volumetric PL mapping."""


def methods():
    from .research import Method, field
    from . import volume_analysis as analysis, volume_plot
    intensity = {
        "counts": "计数", "cps": "计数率 (s⁻¹)", "relative": "相对强度",
    }
    sources = dict(field("blocks", "同网格的其他分块", "sources", [], optional=True, group="输入",
                         help="可选同项目、相同表头且坐标不重复的数据表。各分块须统一单位和实验条件。"),
                   kind="table")
    mask = field("mask", "掩码列（1 为排除）", optional=True, group="网格",
                 help="每个测点须填写 0（保留）或 1（排除）。长表中同一体素的所有波长须一致。")
    layers = field("expected_z", "预期层数", "integer", optional=True, low=2, high=4096, group="网格",
                   help="可用于发现整层漏测。允许非等间距，网格内不可缺点。")
    angles = (
        field("azimuth", "方位角 (°)", "number", -50, low=-180, high=180, group="视角"),
        field("elevation", "仰角 (°)", "number", 28, low=-90, high=90, group="视角"),
    )

    def pick(labels):
        return tuple(field("pick_"+key, f"切片位置 {label}", "number", optional=True, group="交互切片",
                           help="留空时取默认测点。点击预览切片可选取最近实测点。")
                     for key, label in zip("xyz", labels, strict=True))

    return {
        "reciprocal_volume": Method("三维倒易空间等值面", (74,), (
            field("x", "h 列 (r.l.u.)", aliases=("h", "h (r.l.u.)", "Δh")),
            field("y", "k 列 (r.l.u.)", aliases=("k", "k (r.l.u.)", "Δk")),
            field("z", "l 列 (r.l.u.)", aliases=("l", "l (r.l.u.)", "Δl")),
            field("intensity", "散射强度列", aliases=("I", "散射强度", "强度", "intensity", "counts")),
            field("unit", "强度单位", "choice", choices=intensity),
            sources,
            field("frame", "输入坐标", "choice", "absolute", group="目标反射",
                  choices={"absolute": "绝对 h、k、l", "offset": "相对目标反射的 Δh、Δk、Δl"}),
            *(field(axis+"0", f"目标反射 {axis}", "integer", low=-100000, high=100000, group="目标反射")
              for axis in "hkl"),
            field("level_type", "阈值方式", "choice", "range", group="等值面", choices={
                "range": "实测极差的百分比", "absolute": "指定强度值"}),
            field("level", "阈值", "number", 40, group="等值面",
                  help="百分比模式取 Imin + 百分比 × (Imax − Imin)。指定值使用所选强度单位。"),
            mask, layers, *angles, *pick("hkl"),
        ), analysis.reciprocal, volume_plot.draw,
            "每行一个 h、k、l 和实测强度。填入目标反射整数指数。切片选点使用绝对倒易坐标。",
            height=volume_plot.height, attachments=analysis.reciprocal_files, template=False, stream=True),
        "spectral_volume": Method("三维光谱体与体素原谱", (164,), (
            *(field(key, label+" 坐标列", aliases=(label, key, label+" (μm)", label+" (mm)", label+" (nm)"))
              for key, label in zip("xyz", "XYZ", strict=True)),
            field("position_unit", "空间单位", "choice", choices={"um": "μm", "mm": "mm", "nm": "nm"}),
            field("unit", "光谱强度单位", "choice", choices=intensity),
            field("format", "谱表布局", "choice", "wide", choices={
                "wide": "宽表 · 每行一个体素", "long": "长表 · 每行一个体素的一个波长"}),
            field("spectra", "宽表光谱列", "columns", optional=True,
                  help="列名使用波长数值，如 415.2 nm。长表请留空。"),
            field("wavelength", "长表波长列 (nm)", optional=True, aliases=("波长 (nm)", "波长", "wavelength")),
            field("intensity", "长表强度列", optional=True, aliases=("强度", "I", "intensity")),
            sources, mask, layers,
            field("excitation_nm", "激发波长 (nm)", "number", optional=True, low=1., high=1e5, group="测量条件"),
            field("corrected", "已扣暗信号并校正仪器响应", "bool", False, group="测量条件"),
            field("decomposition", "分解方式", "choice", "bands", group="通道", choices={
                "bands": "三波段积分", "reference": "三条参考谱 · 非负最小二乘"}),
            dict(field("reference", "参考谱数据表", "source", optional=True, group="通道",
                       help="仅供非负分解。表头依次为 波长 (nm)、R、G、B。各列对应单独的纯组分。"),
                 kind="table"),
            field("background", "积分基线", "choice", "none", group="积分", choices={
                "none": "不扣除", "linear": "逐波段扣除端点连线"}),
            *(field(f"{band}_{limit}", f"{name}通道{title} (nm)", "number", value,
                     low=.001, high=1e6, group="积分")
              for band, name, bounds in (("b", "蓝", (410., 450.)), ("g", "绿", (490., 550.)),
                                         ("r", "红", (650., 750.)))
              for limit, title, value in zip(("min", "max"), ("下限", "上限"), bounds, strict=True)),
            field("normalize", "伪彩色标度", "choice", "global", group="视图", choices={
                "global": "统一最大值", "channel": "各通道单独拉伸"}),
            field("density", "体绘制不透明度系数", "number", 6., low=.01, high=100., group="视图",
                  help="数值越高，前方体素遮挡越明显。仅影响显示。"),
            *angles,
            field("cut_azimuth", "剖面法向方位角 (°)", "number", -25, low=-180, high=180, group="斜剖面"),
            field("cut_elevation", "剖面法向仰角 (°)", "number", 12, low=-90, high=90, group="斜剖面",
                  help="剖面经过所选测点，移除指向法向的半空间。"),
            *pick("XYZ"),
        ), analysis.spectral, volume_plot.draw,
            "选择三维坐标和光谱。宽表选波长列，长表选波长与强度。预览切片可定位原始光谱。",
            height=volume_plot.height, attachments=analysis.spectral_files, template=False, stream=True),
    }
