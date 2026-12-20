"""Read-only diagnostics for the first blocking error and explicit corrections."""
import csv
import io
from core import curve_import
from core.output import save_version

HINTS = {
    "instrument": "核对 XYDATA 前的点数、端点、步长和单位。多次扫描请分别导出。",
    "duplicate": "核对测次与重复采样记录，分开导入独立扫描。",
    "order": "按原扫描方向检查相邻横坐标，拆分往返扫描。",
    "unit": "核对横轴单位与所选测试类型。",
    "width": "检查分隔符、引号和缺少的字段。",
    "missing": "核对原始值或选择掩蔽、插值。横坐标不可补值。",
    "encoding": "使用仪器软件重新导出 UTF-8 文本。",
    "finite": "检查仪器溢出或无效读数。",
}


def diagnose(content, exc):
    code = getattr(exc, "code", "validation")
    line = getattr(exc, "line", None)
    col = getattr(exc, "column", None)
    item = dict(code=code, line=line, column=col, reason=str(exc),
                hint=HINTS.get(code, "核对原文件、列映射及仪器设置。"))
    if line and code != "encoding":
        try:
            for n, row in curve_import.records(content):
                if n == line:
                    item["cells"] = [[i+1, row[i][:256]] for i in range(max(0,col-3),min(len(row),col+2))]
                    break
        except curve_import.CurveError:
            pass
    return item


def export(check, folder):
    lines = []
    if check.get("issue"):
        lines.append(check["issue"])
    quality = check.get("quality", {})
    for loc in quality.get("corrections", []):
        policy = quality["missing_policy"]
        lines.append(dict(code=policy,line=loc["line"],column=loc["column"],
                          reason="缺失强度值",hint="整行掩蔽" if policy=="mask" else "按横坐标线性插值"))
    if not lines:
        raise ValueError("未发现可导出的异常或修正记录。")
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(["文件名","SHA-256","行","列","质检码","原因","建议或处理"])
    name = check["name"]
    if name.lstrip().startswith(("=", "+", "-", "@")):
        name = "'" + name
    for v in lines:
        writer.writerow([name,check["sha256"],v["line"],v["column"],v["code"],v["reason"],v["hint"]])
    folder.mkdir(parents=True,exist_ok=True)
    path = save_version(folder/"导入质检.csv",stream.getvalue().encode("utf-8-sig"))
    return dict(path=str(path), count=len(lines))
