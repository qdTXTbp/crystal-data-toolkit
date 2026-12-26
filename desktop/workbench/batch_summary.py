"""Review completed items without recomputing or mixing unmatched peaks."""
from hashlib import sha256
import math
from statistics import fmean, stdev
from .store import pack


def peak_window(row, item, result, window):
    """Add a peak audit row. Return a position only for a unique, unflagged peak."""
    op, data = result["operation"], result["data"]
    key = "x" if op == "peaks" else "center"
    rows_in = data["rows"]
    row["峰数"] = len(rows_in)
    if op == "fit":
        row["RMSE"] = data["metrics"]["RMSE"]
    if window:
        peaks = [r for r in rows_in if window[0] <= r[key] <= window[1]]
        row["窗内峰数"] = len(peaks)
        if op == "fit":
            bounds = [result["params"]["lo"], result["params"]["hi"]]
        else:
            bounds = data.get("prepared_range") or [data["series"][0]["x"][i] for i in (0,-1)]
        if bounds[0] > window[0] or bounds[1] < window[1]:
            row["统计"] = "未覆盖全窗"
        elif len(peaks) != 1:
            row["统计"] = "多峰歧义" if peaks else "未检出"
        else:
            peak = peaks[0]
            row["峰位"] = peak[key]
            row["半高宽"] = peak.get("fwhm")
            if op == "fit":
                row["拟合峰面积"] = peak.get("area")
            else:
                row["突出度"] = peak.get("prominence")
            row["统计"] = "待复核" if item["review"] else "计入"
            if not item["review"]:
                return peak[key]


def summarize(store, info, spec, window=None, consume=None):
    op = spec["operation"]
    is_peak = op in ("peaks","fit")
    if window is not None:
        if not is_peak or not isinstance(window, list) or len(window) != 2 or any(
                type(x) not in (int, float) or not math.isfinite(x) for x in window) or window[0] >= window[1]:
            raise ValueError("峰位统计需要找峰或拟合任务及递增的有限区间。")
    rows, values = [], []
    for index, item in enumerate(info["items"], 1):
        row = {"序号": index, "文件": item["name"], "状态": item["status"],
               "复核提示": " · ".join(item["review"]), "错误": item["error"], "结果": item["result"]}
        rows.append(row)
        if item["status"] != "done":
            continue
        result = store.result(info["project"], item["result"])
        trace = result["params"]["provenance"]
        origin = trace.get("batch") or {}
        if (origin.get("job") != info["id"] or origin.get("template") != info["template"] or
            result["operation"] != op or result["asset"] != item["asset"] or
            trace["output_sha256"] != sha256(pack(result["data"]).encode()).hexdigest()):
            raise ValueError(f"第 {index} 项批次来源或结果校验失败。")
        data = result["data"]
        if scope := data.get("workspace"):
            row.update({"选区下限": scope["range"][0], "选区上限": scope["range"][1],
                        "横轴单位": scope["source"]["x_unit"], "信号单位": scope["output_unit"] or "未注明",
                        "采样点数": scope["points"]})
        from .acquisition_receipts import summary as receipt_summary
        row.update(receipt_summary(trace["inputs"][0]))
        row.update({"原件 SHA-256": trace["inputs"][0]["sha256"], "版本": trace["version"],
                    "结果 SHA-256": trace["output_sha256"], "摘要": data["summary"]})
        if is_peak:
            value = peak_window(row, item, result, window)
            if value is not None:
                values.append(value)
        if consume is not None:
            consume(index, item, result)
    if window:
        for row in rows:
            row.setdefault("统计","未完成")
            row.setdefault("峰位",None)
    return dict(rows=rows, operation=op, axis=spec.get("axis"), window=window,
                n=len(values), mean=fmean(values) if values else None,
                sd=stdev(values) if len(values)>1 else None)


def write_summary(archive, info, summary):
    from .app import csv_result
    rows = []
    for row in summary["rows"]:
        # Keep formulas inert when a file name or diagnostic is opened in a spreadsheet.
        rows.append({k:("'"+v if isinstance(v,str) and v.lstrip().startswith(("=","+","-","@")) else v)
                     for k,v in row.items()})
    payload = csv_result({"rows":rows})
    archive.writestr("batch-summary.csv", payload)
    info["statistics"] = {k:v for k,v in summary.items() if k not in ("rows", "quantitations")}
    info["summary_sha256"] = sha256(payload).hexdigest()
