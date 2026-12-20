"""Report whole-group predictions from archived results, without fitting or predicting."""
from hashlib import sha256

from .store import pack

_METHODS = {"quantitation": "线性外标", "pls": "PLS1"}


def records(store, group):
    if (group.get("single") or group["flow"]["spec"]["kind"] not in ("raman", "uvvis", "ir")
            or any(item["project"] != group["project"] or item["status"] != "done" for item in group["items"])):
        return []
    from .workflow_quantitation import archived
    return archived(store, group)


def fingerprint(record):
    return sha256(pack(record).encode()).hexdigest()


def describe(group, record, index):
    """Map by asset ID, not display filename or position in the model's training list."""
    params, data, op = record["params"], record["data"], record["operation"]
    trace = params["provenance"]
    method = data[op]
    items = group["items"]
    order = {item["asset"]: i for i, item in enumerate(items, 1)}
    ref = method.get("reconstruction")
    gates = list(method.get("gates", []))
    if op == "quantitation":
        if method["qc_status"] != "pass":
            gates.append("质控未通过" if method["qc_status"] == "fail" else "缺少质控")
        if ref and ref["status"] != "pass":
            gates.append("重建曲线偏差超限")
    blocked = bool(gates) or method["qc_status"] != "pass" or (op == "pls" and method["test_status"] != "pass")
    rows = []
    for sample, row in zip(params["samples"], data["rows"], strict=True):
        if sample["role"] not in ("qc", "unknown"):
            continue
        key = sample["asset"]
        if key not in order or sample["role"] != row["role"]:
            raise ValueError("批量定量的样品或用途与归档不符。")
        if blocked and row["role"] == "unknown" and row["predicted"] is not None:
            raise ValueError("未通过独立复核的定量记录含未知样浓度，停止导出。")
        rows.append(dict(row, asset=key, item=order[key]))
    rows.sort(key=lambda row: row["item"])
    if [r["asset"] for r in rows] != [item["asset"] for item in items]:
        raise ValueError("定量记录未逐一覆盖工作流任务中的全部原件。")
    return dict(result=record["id"], version=trace["version"], operation=op,
                **({"reconstruction": ref} if ref else {}),
                source=method["source"], model_sha256=method["model_sha256"],
                output_sha256=trace["output_sha256"], record_sha256=fingerprint(record),
                analyte=method["analyte"], unit=method["unit"], range=method["range"],
                channel=method["channel"], tolerance_pct=method["tolerance_pct"],
                qc_status=method["qc_status"], test_status=method.get("test_status"),
                gates=gates, warnings=data["warnings"], rows=rows,
                experimental=True, summary=data["summary"], package=f"{index:04d}.zip",
                label=_METHODS[op], index=index)


def csv_bytes(entries):
    """Machine-readable, unrounded rows for every saved batch, never the calibration set."""
    import csv
    from io import StringIO

    def inert(value):
        return "'" + value if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")) else value

    stream = StringIO(newline="")
    out = csv.writer(stream)
    refs = {}
    if any(entry.get("reconstruction") for entry in entries):
        refs = {"method_result": "交换方法记录", "title": "交换方法名称", "vendor": "厂商",
                "sha256": "交换文件 SHA-256", "status": "重建偏差判定",
                "low": "低端浓度", "high": "高端浓度", "delta_low": "低端浓度差",
                "delta_high": "高端浓度差", "worst_delta": "最大绝对浓度差", "max_delta": "浓度差限值"}
    out.writerow(["定量子包", "结果", "版本", "方法", "组分", "浓度单位", "任务序号", "原件编号", "文件名",
                  "实物组", "用途", "参考浓度", "预测浓度", "回收率 (%)", "状态", "质控", "独立测试",
                  "停止报告原因", "来源结果", "来源版本", "模型 SHA-256", "结果 SHA-256", "实验性", *refs.values()])
    for entry in entries:
        source = entry["source"]
        comparison = [entry.get("reconstruction", {}).get(k) for k in refs]
        for row in entry["rows"]:
            out.writerow(map(inert, [entry["package"], entry["result"], entry["version"], entry["label"],
                entry["analyte"], entry["unit"], row["item"], row["asset"], row["name"], row.get("group"),
                row["role"], row["reference"], row["predicted"], row["recovery_pct"], row["status"],
                entry["qc_status"], entry["test_status"], "、".join(entry["gates"]), source["result"],
                source["version"], entry["model_sha256"], entry["output_sha256"], "是", *comparison]))
    return stream.getvalue().encode("utf-8-sig")


def chapter(entries, section, para, table, fmt):
    section("整批定量与独立质控（实验性）")
    para("各版本使用本组归档原谱及各自锁定的定量方法，未将前述工作流节点的输出代入模型。"
         "标准样、空白和独立测试集见相应定量子包。每版单独核对质控，横线表示缺失、不适用或停止报告。")
    for entry in entries:
        source = entry["source"]
        lo, hi = entry["range"]
        title = f'{entry["package"]}　{entry["label"]} · {entry["analyte"]} · 结果 v{entry["version"]}'
        verdict = {"pass": "通过", "fail": "未通过", "missing": "缺失"}
        para(f'{title}　沿用来源 v{source["version"]}，通道 {entry["channel"]+1}。'
             f'标定范围 {fmt(lo)}–{fmt(hi)} {entry["unit"]}，'
             f'质控回收率允许偏差 ±{fmt(entry["tolerance_pct"])}%。'
             f'本批质控{verdict[entry["qc_status"]]}。')
        if entry.get("reconstruction"):
            from .quantitation_plot import reconstruction_lines
            for line in reconstruction_lines(entry["reconstruction"]):
                para(line)
        if entry["operation"] == "pls":
            para(f'独立测试{verdict[entry["test_status"]]}。' +
                 ("停止报告未知样浓度，" + "、".join(entry["gates"]) + "。" if entry["gates"] else ""))
        values = [{"序号": r["item"], "原件": r["name"],
                   "用途": "质控" if r["role"] == "qc" else "未知",
                   "参考浓度": r["reference"], "预测浓度": r["predicted"],
                   "回收率 (%)": r["recovery_pct"], "状态": r["status"]}
                  for r in entry["rows"]]
        table(f'本批定量（{entry["unit"]}） · {entry["package"]}', list(values[0]), values)
        for warning in entry["warnings"]:
            para("复核提示　" + warning)


def lineage(entries, para):
    para("workflow-quantitation.csv 汇集各版质控样和未知样，任务序号对应原件清单。")
    for entry in entries:
        source = entry["source"]
        para(f'{entry["package"]}　{entry["label"]}定量结果 {entry["result"]}（v{entry["version"]}）\n'
             f'结果 SHA-256　{entry["output_sha256"]}\n模型 SHA-256　{entry["model_sha256"]}\n'
             f'直接来源 {source["result"]}（v{source["version"]}）　初始标定 {source["origin"]}\n'
             f'来源结果 SHA-256　{source["output_sha256"]}')
