"""Shared field order, numeric types and display precision for saved results."""
from html import escape
import math
import re

HEADERS = {
    "segment":"区段","sample":"样品","file":"原件","seed_id":"初始峰序号","shape":"峰型","lorentz_fraction":"洛伦兹宽度占比",
    "asymmetry":"不对称系数","sigma":"高斯 σ","gamma":"洛伦兹半高半宽","left_hwhm":"左侧半高半宽","right_hwhm":"右侧半高半宽",
    "raw_y_error":"原始强度不确定度", "peak_id":"峰号", "center":"峰位", "center_err":"峰位 σ", "height":"峰高",
    "height_err":"峰高 σ", "area":"积分面积", "area_err":"面积 σ", "fwhm":"半高全宽",
    "fwhm_err":"半高全宽 σ", "eta":"η", "prominence":"突出度", "raw_y":"原始强度",
    "two_theta":"2θ (°)", "d":"d (Å)", "rel":"相对强度", "sim":"模拟 2θ (°)",
    "pred":"校正 2θ (°)", "obs":"实测 2θ (°)", "delta":"Δ2θ (°)", "status":"匹配",
    "site_id":"位点号", "label":"标签", "element":"元素", "occupancy":"占位率",
    "space_group":"空间群", "IT_number":"国际表编号", "V_Å³":"V (Å³)",
}


def headers(data, keys):
    names = dict(HEADERS)
    if data.get("series_trend"):
        trend = data["series_trend"]
        names.update(frame="帧号", channel="通道号", run="运行编号", plane="平面号",
                     z="Z 坐标", z_unit="Z 单位", w="W 坐标", w_unit="W 单位",
                     srt="帧起始 (s)", ert="帧结束 (s)", coordinate="横轴 · " + trend["coordinate_label"],
                     position="主峰位置", height="主峰高度", width="主峰 FWHM", area="主窗面积",
                     ref_position="参比峰位置", ref_height="参比峰高度", ref_width="参比峰 FWHM",
                     ref_area="参比窗面积", height_ratio="峰高比", area_ratio="面积比",
                     count="主窗点数", ref_count="参比窗点数", segment="连续段", status="帧状态")
        names[trend["metric"]] = trend["metric_label"]
    if data.get("beam_correction"):
        names.update(points="样品点数", invalid="无效点数", interpolated="插值点数",
                     min="校正最小值", max="校正最大值")
    if data.get("vendor_comparison"):
        unit = data["vendor_comparison"]["unit"]
        names.update(sample="厂商样品", name="本地原件", role="用途", analyte="组分", external="厂商值",
                     unit="厂商单位", local=f"本地预测 ({unit})", delta=f"差值 ({unit})",
                     relative_pct="相对差 (%)", limit=f"容差 ({unit})", status="对照结果",
                     source_status="厂商状态", local_status="本地状态", raw_value="厂商原文",
                     source_row="厂商记录序号", asset="原件编号", sample_sha256="本地原件摘要",
                     reported_sha256="厂商原件摘要")
    if data.get("method"):
        names.update(section="分区", parameter="参数", value="当前值", unit="单位",
                     previous="历史值", change="变化")
    if data.get("quantitation"):
        q = data["quantitation"]
        unit, response = q["unit"], q["response_unit"]
        names.update(name="原件", role="用途", reference=f"参考浓度 ({unit})",
                     response=f"响应 ({response})", predicted=f"反算浓度 ({unit})",
                     uncertainty=f"反算标准误估计 ({unit})", recovery_pct="回收率 (%)",
                     residual=f"标准样响应残差 ({response})", status="定量状态")
    if data.get("pls"):
        unit = data["pls"]["unit"]
        names.update(name="原件", group="分组", role="用途", reference=f"参考浓度 ({unit})",
                     predicted=f"拟合或预测浓度 ({unit})", residual=f"预测减参考 ({unit})",
                     cv_predicted=f"折外预测浓度 ({unit})", fold="交叉验证折号",
                     recovery_pct="回收率 (%)", distance="归一化距离", status="定量状态")
    if data.get("absorption_bands"):
        unit = data["absorption_bands"].get("unit")
        names[f"半高宽 ({unit})"] = f"半高全宽 ({unit})"
    if data.get("spectral_stats") or data.get("scan"):
        scan=data.get("scan",{})
        if scan:
            names.update(X="X ("+scan["space"]+")",Y="Y ("+scan["space"]+")")
        spec=scan.get("spectral_unit") or ("nm" if "nm" in data.get("axis","") else "cm⁻¹")
        intensity=scan.get("unit") or data.get("spectral_stats",{}).get("unit","")
        for key in ("峰位","半高宽","峰位漂移","峰宽变化","对照窗峰位"):
            names[key]=("半高全宽" if key == "半高宽" else key)+" ("+spec+")"
        for key in ("积分面积","窗口面积","对照窗面积"):
            names[key]=key+" ("+intensity+" · "+spec+")"
        for key in ("峰高","对照窗峰高"):
            names[key]=key+" ("+intensity+")"
    if "site_id" in keys:
        names.update(x="分数坐标 x", y="分数坐标 y", z="分数坐标 z")
    if data.get("preprocessing"):
        names.update(x=data["axis"],grid_raw="原谱（同网格）",despiked="尖峰处理后",filtered="平滑后",
                     background="背景",corrected="扣底后",removed="原谱 − 扣底后",
                     processed="处理谱 · "+data["ylabel"],alternative="对照谱 · "+data["ylabel"])
    if "absorbance" in keys:
        names.update(x=data["axis"],input="原始读数",absorbance="吸光度 A")
    if "peak_id" in keys:
        unit = "°" if "2θ" in data.get("axis","") else ("nm" if "nm" in data.get("axis","") else "cm⁻¹")
        names.update(x="峰位", y="处理强度", normalized_y="归一化强度（无量纲）")
        for key in ("x","center","center_err","fwhm","fwhm_err","left_hwhm","right_hwhm","sigma","gamma"):
            names[key] += " ("+unit+")"
    return [names.get(k,k.replace("_Å"," (Å)").replace("_deg"," (°)")) for k in keys]


def display(value, decimals):
    if value is None:
        return "—"
    if isinstance(value,float):
        if value and abs(value) < 0.5*10**-decimals:
            return f"{value:.{decimals}e}"
        return f"{value:.{decimals}f}"
    return str(value)


CIF_NUMBERS = {"a_Å", "b_Å", "c_Å", "α_deg", "β_deg", "γ_deg", "IT_number"}


def matrix(data):
    records = data.get("rows", [])
    if data.get("paper_table"):
        head=data["paper_table"]["headings"]
        return head, [[row[k] for k in head] for row in records]
    keys = list(dict.fromkeys(key for record in records for key in record))
    numeric = set()
    if "V_Å³" in keys:
        numeric.update(CIF_NUMBERS)
    if "site_id" in keys:
        numeric.update(("x", "y", "z", "occupancy"))

    measurements = {"two_theta", "d", "rel", "sim", "pred", "obs", "delta",
                    "raw_y", "normalized_y", "center", "fwhm", "area", "height",
                    "prominence", "均值", "样本标准差", "相对密度", "原始峰顶强度"}
    if "peak_id" in keys:
        measurements.update(("x", "y"))

    def value(key, raw):
        if key == "指标" and raw == "半高宽" and "有效 n" in keys and "分组" in keys:
            return "半高全宽"
        if key == "role" and data.get("pls"):
            return {"standard": "标准样", "test": "独立测试样", "qc": "质控样", "unknown": "未知样"}.get(raw, raw)
        if key == "role" and data.get("quantitation"):
            return {"standard": "标准样", "blank": "空白", "qc": "质控样", "unknown": "未知样"}.get(raw, raw)
        if key in measurements and type(raw) is int:
            return float(raw)
        # Convert only plain CIF numbers. Keep uncertainties, placeholders and IDs intact.
        if key in numeric and isinstance(raw, str) and re.fullmatch(
                r"[+-]?(?:[0-9]+(?:[.][0-9]*)?|[.][0-9]+)(?:[eE][+-]?[0-9]+)?", raw.strip()):
            number = float(raw)
            if math.isfinite(number):
                return int(number) if key == "IT_number" and number.is_integer() else number
        return raw

    return headers(data, keys), [[value(k, row.get(k)) for k in keys] for row in records]


def coordinate_columns(head):
    """Return a complete, ordered fractional x / y / z block, or None.

    Match only the publication labels. A generic X/Y scan, a Cartesian
    measurement and a partial or reordered coordinate selection stay flat.
    """
    names = ["分数坐标 " + axis for axis in "xyz"]
    return next((i for i in range(len(head)-2) if list(head[i:i+3]) == names), None)


def html_table(head, rows, digits):
    if not head:
        return ""
    start = coordinate_columns(head)
    if start is None:
        headings = "".join(f"<th>{escape(h)}</th>" for h in head)
    else:
        outer = [f'<th scope="col" rowspan="2">{escape(h)}</th>' for h in head]
        outer[start:start+3] = ['<th scope="colgroup" colspan="3">分数坐标</th>']
        inner = ''.join(f'<th scope="col" aria-label="分数坐标 {axis}">{axis}</th>' for axis in "xyz")
        headings = ''.join(outer) + "</tr><tr>" + inner
    body = "".join("<tr>" + "".join(f"<td>{escape(display(v, digits))}</td>" for v in row)
                   + "</tr>" for row in rows)
    return f"<table><thead><tr>{headings}</tr></thead><tbody>{body}</tbody></table>"


def report_tables(data, digits):
    if data.get("series_trend"):
        from .series_plot import excerpt, excerpt_note
        return "<p>" + escape(excerpt_note(data)) + "</p>" + html_table(*excerpt(data), digits)
    main = html_table(*matrix(data), digits)
    if data.get("gem_report"):
        from .gem_report import SECTIONS
        for key, title in SECTIONS.items():
            if data.get(key):
                head, rows = matrix({"rows": data[key]})
                if key in ("bands", "band_shifts"):
                    head = [label.replace("半高宽", "半高全宽") for label in head]
                main += "<h3>"+title+"</h3>"+html_table(head, rows, digits)
    if data.get("cell_refinement"):
        table=html_table(*matrix({"rows":data["cell_refinement"]["parameters"]}),digits)
        main="<h3>晶胞参数与标准不确定度</h3>"+table+"<h3>逐条反射</h3>"+main
    if data.get("line_width",{}).get("wh"):
        values=[{"参数":k,"数值":v} for k,v in data["line_width"]["wh"].items()]
        main+="<h3>Williamson–Hall</h3>"+html_table(*matrix({"rows":values}),digits)
    if data.get("statistics"):
        main += "<h3>分组统计</h3>" + html_table(*matrix({"rows": data["statistics"]}), digits)
    return main
