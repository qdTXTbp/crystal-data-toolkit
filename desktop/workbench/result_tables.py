"""Shared field order, numeric types and display precision for saved results."""
from html import escape
import math
import re

HEADERS = {
    "raw_y_error":"原始强度不确定度", "peak_id":"峰号", "center":"峰位", "center_err":"峰位 σ", "height":"峰高",
    "height_err":"峰高 σ", "area":"积分面积", "area_err":"面积 σ", "fwhm":"半高宽",
    "fwhm_err":"半高宽 σ", "eta":"η", "prominence":"突出度", "raw_y":"原始强度",
    "two_theta":"2θ (°)", "d":"d (Å)", "rel":"相对强度", "sim":"模拟 2θ (°)",
    "pred":"校正 2θ (°)", "obs":"实测 2θ (°)", "delta":"Δ2θ (°)", "status":"匹配",
    "site_id":"位点号", "label":"标签", "element":"元素", "occupancy":"占位率",
    "space_group":"空间群", "IT_number":"国际表编号", "V_Å³":"V (Å³)",
}


def headers(data, keys):
    names = dict(HEADERS)
    if "site_id" in keys:
        names.update(x="分数坐标 x", y="分数坐标 y", z="分数坐标 z")
    if "absorbance" in keys:
        names.update(x=data["axis"],input="原始读数",absorbance="吸光度 A")
    if "peak_id" in keys:
        unit = "°" if "2θ" in data.get("axis","") else ("nm" if "nm" in data.get("axis","") else "cm⁻¹")
        names.update(x="峰位", y="处理强度", normalized_y="归一化强度（无量纲）")
        for key in ("x","center","center_err","fwhm","fwhm_err"):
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


def html_table(head, rows, digits):
    if not head:
        return ""
    headings = "".join(f"<th>{escape(h)}</th>" for h in head)
    body = "".join("<tr>" + "".join(f"<td>{escape(display(v, digits))}</td>" for v in row)
                   + "</tr>" for row in rows)
    return f"<table><thead><tr>{headings}</tr></thead><tbody>{body}</tbody></table>"


def report_tables(data, digits):
    main = html_table(*matrix(data), digits)
    if data.get("statistics"):
        main += "<h3>分组统计</h3>" + html_table(*matrix({"rows": data["statistics"]}), digits)
    return main
