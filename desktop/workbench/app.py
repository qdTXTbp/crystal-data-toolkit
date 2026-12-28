"""Single-user workbench served on loopback."""

import argparse
import csv
from hmac import compare_digest
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
from pathlib import Path
import re
import secrets
from urllib.parse import parse_qs, urlsplit
import webbrowser

from . import analysis, sc_fonts, research
from .store import Projects, pack
from .result_tables import report_tables
from .spectrum_output import desktop_view

ROOT = Path(__file__).resolve().parents[1]
STATIC = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
          "/style.css": ("style.css", "text/css")}
MAX_UPLOAD = 32 * 1024 * 1024
LABELS = {"series_trend":"序列趋势（实验性）","beam_correction":"样品与参考校正（实验性）","vendor_comparison":"厂商结果对照（实验性）","instrument_method":"仪器方法记录","pls":"PLS1 光谱定量（实验性）","quantitation":"光谱定量（实验性）","crystal_view":"晶胞视角","spectrum_window":"原谱区间统计","extension":"扩展分析","gem_report":"宝石联合对照","colorimetry":"CIE 透射色度","absorption_bands":"吸收带与特征窗口","microscopy":"显微照片测量","gsas_profile":"GSAS-II 精修谱复核","width_standard":"仪器展宽校准","crystallite":"晶粒尺寸与微应变","cell_refine":"晶胞参数精修","multiphase":"XRD 多相对照","section":"晶面切片与测量","lattice":"晶胞几何","peak_match":"特征峰对照","spectral_stats":"光谱统计","spectral_map":"光谱面扫描","joint_fit":"联合拟合","preprocess":"光谱预处理","paper_table":"论文三线表","sheet_grid":"网格制图","sheet_plot":"数据表联动图","sheet_table":"派生三线表","baselines":"基线比较","contrast":"样品对照与统计","gem":"宝石观察记录","absorption":"吸收光谱","cell": "晶胞参数表", "sites": "分数坐标与占位率表", "peaks": "找峰", "fit": "分峰拟合", "simulate": "粉末 XRD 模拟", "compare": "实测与模拟比对", "difference": "XRD 差值图"}


LABELS.update(research.LABELS)
LABELS["gsas_refine"] = "GSAS-II 多相精修"


# Match the whole field before allowing a leading sign. CIF uncertainties
# can precede or follow the exponent, never both. Do not strip whitespace
# or controls when deciding whether the whole field is just a number.
_CSV_SIGNED_NUMBER = re.compile(
    r"[+-](?:\d+(?:\.\d*)?|\.\d+)"
    r"(?:(?:[eE][+-]?\d+)?(?:\(\d+\))?|\(\d+\)[eE][+-]?\d+)", re.ASCII)
_CSV_FORMULA_PREFIX = re.compile(r"\s*[=+@\x00-\x1f\x7f-\x9f\u200b\ufeff-]")


def _csv_literal(value):
    if (isinstance(value, str) and _CSV_FORMULA_PREFIX.match(value)
            and not _CSV_SIGNED_NUMBER.fullmatch(value)):
        return "'" + value
    return value


def csv_result(data):
    if data.get("beam_correction"):
        from .beam_plot import csv_bytes
        return csv_bytes(data)
    rows = data.get("rows", [])
    if data.get("series_trend"):
        from .series_plot import csv_rows
        rows = csv_rows(data)
    elif data.get("vendor_comparison"):
        from .vendor_plot import csv_rows
        rows = csv_rows(data)
    elif data.get("quantitation"):
        from .quantitation_plot import csv_rows
        rows = csv_rows(data)
    elif data.get("pls"):
        from .pls_plot import csv_rows
        rows = csv_rows(data)
    columns = list(dict.fromkeys(key for row in rows for key in row))
    if not columns:
        return "没有可导出的记录\n".encode("utf-8-sig")
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=columns)
    if (data.get("method") or data.get("research") or
            {"site_id", "label", "element", "occupancy"} <= set(columns)):
        writer.writerow({key: _csv_literal(key) for key in columns})
        rows = ({k: _csv_literal(v) for k, v in row.items()} for row in rows)
    else:
        writer.writeheader()
    writer.writerows(rows)
    return output.getvalue().encode("utf-8-sig")


def _profile_summary(asset):
    profile = asset["metadata"].get("instrument_source", {}).get("profile")
    if not profile:
        return ""
    parts = [f"本机仪器档案 {profile['label']} v{profile['revision']}",
             profile["vendor"], profile["model"], profile["software"], profile["firmware"]]
    receipt = asset["metadata"]["instrument_source"].get("acquisition")
    if receipt:
        parts += ["外部完成回执", "测次 " + receipt["run"], receipt["started"] + " 至 " + receipt["observed"],
                  "回执 SHA-256 " + receipt["sha256"]]
        if receipt.get("method_sha256"):
            parts += ["方法 SHA-256 " + receipt["method_sha256"], receipt.get("method_title", "未唯一匹配方法")]
    latest = profile.get("latest")
    if latest:
        parts += ["接收前的历史查询，不代表采集时状态", latest["checked"], latest["message"]]
        if latest.get("observed"):
            parts.append("观测时间 " + latest["observed"])
    return escape(" · ".join(v for v in parts if v)) + "<br>"


def _instrument_summary(asset):
    meta = asset.get("metadata") or {}
    origin = meta.get("derivation") or {}
    if origin.get("method") == "series_trend":
        note = (f"逐帧派生表 · {origin['metric']} · 版本 {origin['version']} · "
                f"来源结果 {origin['result']} · {origin['output_sha256']}")
        return escape(note) + "<br>"
    if origin.get("method") == "beam_correction":
        note = (f"校正派生谱 · {origin['unit']} · 版本 {origin['version']} · "
                f"来源结果 {origin['result']} · {origin['output_sha256']}")
        return escape(note) + "<br>"
    if meta.get("jws"):
        jws = meta["jws"]
        parts = [f"JWS {jws['axis'] or jws['axis_code']} · {jws['start']:.8g} → {jws['end']:.8g}",
                 f"{jws['points']} 点", ("原始逐点坐标 X-Data" if jws.get("grid") == "X-Data"
                                     else f"步长 {jws['step']:.8g}" + ("（由端点计算）" if jws["derived_step"] else ""))]
        if jws.get("container"):
            parts.insert(0, f"{jws['container']} · {jws['version']} · {jws['instrument']}")
        for entry in jws["signals"]:
            signal = entry["signal"] or "未知"
            parts.append(f"通道 {entry['channel'] + 1} {signal}")
        return escape(" · ".join(parts)) + "<br>"
    if info := meta.get("instrument_text"):
        parts = [f"XYDATA · 原件第 {info['start_line']}–{info['end_line']} 行 · 原始 {info['points']} 点",
                 info["data_type"], f"{info['first']:.8g} → {info['last']:.8g} {info['axis']}"]
        for channel in meta["quality"]["channels"]:
            col = channel["column"]
            parts.append(f"原件第 {col} 列 {info['signals'][col-2] or '信号未声明'}")
        parts.extend(f"{f['label']} {f['value']}（第 {f['line']} 行）" for f in info["fields"])
        parts.extend(info["warnings"])
        return escape(" · ".join(p for p in parts if p)) + "<br>"
    if meta.get("jcamp"):
        block = meta["jcamp"]
        parts = [f"JCAMP-DX · {block['original_name']} · 谱块 {block['id']}（共 {block['count']} 块）",
                 block.get("title"), block.get("data_type"), block.get("format"), block.get("encoding"),
                 f"{block['first']:.8g} → {block['last']:.8g} {block.get('axis') or '横轴单位未声明'}",
                 f"{block['points']} 点", block.get("signal") or "信号单位未声明"]
        parts.extend(block.get("warnings", []))
        return escape(" · ".join(part for part in parts if part)) + "<br>"
    if meta.get("spc"):
        series = meta["spc"]
        parts = [f"SPC · {series['original_name']} · {series['count']} 条",
                 series["axis"], series["signal"] or "信号未声明"]
        for channel, trace in enumerate(series["selected"], 1):
            coords = " ".join(f"{k.upper()}={trace[k]:.8g}{trace[k+'_unit']}"
                              for k in ("z", "w") if trace[k] is not None)
            parts.append(f"通道 {channel} ← #{trace['index']+1} {coords}".strip())
        history = series["history"]
        parts.append(f"FMods {history['fmods']} / FProcs {history['fprocs']}")
        return escape(" · ".join(parts + series["warnings"])) + "<br>"
    block = meta.get("opus")
    if not block:
        return ""
    parts = [f"OPUS {block['id']} · {block['label']} · {block['points']} 点",
             f"{block['start']:.8g} → {block['end']:.8g} {block['axis']}",
             f"CSF {block['parameters']['CSF']}"]
    if "series" in block:
        sequence = block["series"]
        parts[-1] = f"实存 {sequence['count']} 帧 / 声明 {sequence['declared']} 帧"
        for channel, t in enumerate(sequence["selected"], 1):
            run = "" if t["run"] is None else f" 测次 {t['run']}"
            parts.append(f"通道 {channel} ← 帧 #{t['index']+1}{run} · "
                         f"{t['srt']:.9g}–{t['ert']:.9g} s · CSF {t['csf']:.8g}")
        parts.extend(sequence["warnings"])
    if history := block.get("history"):
        from .opus_history import label
        parts.append("OPUS 文件历史（未归属当前谱块）")
        parts.extend(f"{s['block']} #{s['entry']} {label(s)}" for s in history["steps"])
        parts.extend(block.get("warnings", []))
    for source, title in (("sample", "样品"), ("reference", "参考")):
        fields = block.get("settings", {}).get(source)
        if fields:
            parts.append(title + " " + " / ".join(f"{k} {v}" for k, v in fields.items()))
    return escape(" · ".join(parts)) + "<br>"


def verify_calibration(store, result):
    """Check the source model and any attached workflow before reusing a result."""
    if "workspace" in result.get("params", {}) or "workspace" in result.get("data", {}):
        from .spectrum_workspace_view import restore
        restore(store, store.asset(result["project"], result["asset"]), result)
    if result["operation"] == "paper_table":
        from .paper_sources import verify
        verify(store, result)
    if result["operation"] in ("quantitation", "pls") and (
            "quant_group" in result["data"] or "quant_group" in result["params"]["provenance"]):
        from .workflow_quantitation import verify_record
        verify_record(store, result)
    if result["operation"] == "quantitation" and (result["data"]["quantitation"].get("source")
                                                   or "reconstruction" in result["data"]["quantitation"]
                                                   or "method_result" in result["params"]
                                                   or result["params"].get("source_result")):
        from .linear_model import verify_source
        verify_source(store, result)


def report_has_figure(result, *, archived):
    data = result["data"]
    if data.get("photo_preview") or result["operation"] == "instrument_method":
        return False
    specialist = ("research", "microscopy", "absorption_bands", "colorimetry", "gem_report", "quantitation",
                  "pls", "vendor_comparison", "beam_correction", "series_trend")
    return any(data.get(k) for k in specialist) or (archived and any(data.get(k)
               for k in ("series", "paper_table", "projection", "grid_plot", "section", "gsas_profile",
                  "spectral_stats", "cell_refinement", "line_width", "joint_fit", "multiphase",
                  "evidence", "preprocessing")))


def result_report(store, project, overview=None, *, proof=None):
    overview = overview or store.overview(project)
    title = escape(overview["name"])
    sources = {asset["id"]: asset["name"] for asset in overview["assets"]}
    assets = "".join(
        f"<li>{escape(asset['name'])} · {analysis.KINDS[asset['kind']]}<br>"
        f"{_profile_summary(asset)}{_instrument_summary(asset)}<code>SHA-256 {asset['sha256']}</code></li>" for asset in overview["assets"]
    )
    sections = []
    intro = ""
    heading = title + " · 分析报告"
    if proof is not None:
        from .figure_proof import _hash, _summary, report_intro, report_entry
        heading, intro = report_intro(proof)
    for index, item in enumerate(reversed(overview["results"])):
        result = store.result(project, item["id"])
        verify_calibration(store, result)
        if proof is not None:
            reviewed = proof["results"][index]
            if reviewed["id"] != result["id"] or reviewed["parameters_sha256"] != _hash(result["params"]) or (
                    reviewed["sha256"] != _summary(result)["sha256"]):
                raise ValueError("生成期间报告引用的结果发生变化，请重新预览。")
        params = dict(result["params"])
        if "measured" in params:
            params["measured"] = sources.get(params["measured"], params["measured"])
        data = desktop_view(result)["data"]
        batch = params.get("provenance", {}).get("batch", {})
        digits = batch.get("publication", {}).get("decimals", 4)
        tables = report_tables(data, digits)
        warnings = " · ".join(escape(str(v)) for v in data.get("warnings", []))
        metrics = "<p>" + escape(pack(data["metrics"])) + "</p>" if "metrics" in data else ""
        photo = ""
        if data.get("series_trend"):
            from .series_plot import report
            metrics = report(data)
        elif data.get("beam_correction"):
            from .beam_plot import report
            metrics = report(data)
        elif data.get("vendor_comparison"):
            from .vendor_plot import report
            metrics = report(data)
        elif data.get("quantitation"):
            from .quantitation_plot import report
            metrics = report(data)
        elif data.get("pls"):
            from .pls_plot import report
            metrics = report(data)
        show_image = proof is None or proof["options"]["figures"]
        if show_image and report_has_figure(result, archived=proof is not None):
            import base64
            from .publication import build
            annotated=base64.b64encode(build(result,overview["name"],{},preview=True)).decode("ascii")
            alt=LABELS[result["operation"]]
            photo=f'<img width="620" style="max-width:100%" alt="{alt}" src="data:image/png;base64,{annotated}">'
        if show_image and data.get("photo_preview"):
            photo = '<img width="480" alt="包裹体照片" src="data:image/jpeg;base64,' + escape(data["photo_preview"]) + '">'
        label = LABELS[result['operation']]
        lead = ""
        if proof is not None:
            lead = report_entry(reviewed)
            label = f"{index+1}　{label} · v{reviewed['version'] or '未标明'}"
            if photo:
                photo = f"<figure>{photo}<figcaption>图 {index+1} · {label} · 归档结果 {escape(result['id'])} 的嵌入图像</figcaption></figure>"
        sections.append(
            f"<section id='item-{index+1}'><h2>{label}</h2>{lead}"
            f"<p>{escape(sources[result['asset']])} · {escape(result['created'])} · "
            f"计算引擎 {escape(result['engine'])}</p>"
            f"<p>{escape(data['summary'])}</p>{metrics}<p>{warnings}</p>{photo}"
            f"<pre>{escape(json.dumps(params, ensure_ascii=False, indent=2))}</pre>"
            f"{tables}</section>"
        )
    return ("<!doctype html><html lang='zh-CN'><meta charset='utf-8'>"
            f"<title>{heading}</title>"
            "<style>body{font:16px/1.5 " + sc_fonts.PAPER_STACK + ";max-width:960px;margin:40px auto;padding:0 20px;color:#132748}"
            "h1,h2{color:#1758d1}th{background:#e5efff}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #d9e3f1;padding:6px;text-align:left}"
            "code,pre{overflow-wrap:anywhere}pre{white-space:pre-wrap}section{margin:32px 0}table{overflow-wrap:anywhere}"
            "article,figure{margin:1em 0;break-inside:avoid}td,th{text-align:left}a{color:#174d9e}tr{break-inside:avoid}"
            "figcaption,aside{font-size:14px;color:#345270}img{height:auto;max-width:100%}h2{break-after:avoid}</style>"
            f"<main><h1>{heading}</h1>{intro}<h2>原始数据</h2><ul>{assets}</ul>"
            + ("".join(sections) or "<p>还没有分析记录。</p>") + "</main></html>").encode("utf-8")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def send_payload(self, content, mime="application/json", code=200):
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        try:
            self.wfile.write(content)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def send_json(self, obj, code=200):
        self.send_payload(pack(obj).encode("utf-8"), "application/json; charset=utf-8", code)

    def do_GET(self):
        path = urlsplit(self.path).path
        font = sc_fonts.ui_font_asset(path)
        if font:
            return self.send_payload(font.read_bytes(), "font/ttf")
        target = STATIC.get(path)
        if target is None:
            return self.send_json({"error": "页面不存在。"}, 404)
        source, mime = target
        self.send_payload((ROOT / "workbench" / source).read_bytes(), mime + "; charset=utf-8")

    def do_POST(self):
        if not compare_digest(self.headers.get("X-Workbench-Token", "").encode(), self.server.token.encode()):
            return self.send_json({"error": "请从启动窗口打开工作台的完整地址。"}, 403)
        try:
            self.dispatch()
        except LookupError as exc:
            self.send_json({"error": str(exc)}, 404)
        except (ValueError, ArithmeticError, csv.Error, analysis.legacy.JwsError, analysis.structurelib.StructureError) as exc:
            self.send_json({"error": str(exc)}, 400)
        except Exception as exc:
            print(f"请求失败 ({self.path}): {type(exc).__name__}: {exc}", flush=True)
            self.send_json({"error": "操作失败。请查看启动窗口中的错误详情。"}, 500)

    def dispatch(self):
        url = urlsplit(self.path)
        length = int(self.headers.get("Content-Length", "0"))
        if url.path == "/api/import":
            if not 0 < length <= MAX_UPLOAD:
                return self.send_json({"error": "请选择非空文件，每个文件最多 32 MiB。"}, 413)
            query = {key: values[0] for key, values in parse_qs(url.query).items()}
            content = self.rfile.read(length)
            if len(content) != length:
                raise ValueError("文件上传未完成。")
            return self.send_json(self.server.store.import_file(
                query.get("project"), query.get("name"), query.get("kind"), content))
        if not 0 <= length <= 65536:
            raise ValueError("操作参数过大。")
        body = json.loads(self.rfile.read(length) or b"{}")
        if not isinstance(body, dict):
            raise ValueError("参数格式无效。")
        store = self.server.store
        project, asset = body.get("project"), body.get("asset")
        options = body.get("options", {})
        if not isinstance(options, dict):
            raise ValueError("操作参数格式无效。")
        if url.path == "/api/projects":
            return self.send_json(store.list())
        if url.path == "/api/create":
            return self.send_json(store.create(body.get("name")))
        if url.path == "/api/project":
            return self.send_json(store.overview(project))
        if url.path == "/api/example":
            return self.send_json([store.import_file(project, filename, kind, (ROOT / "examples" / filename).read_bytes())
                                   for filename, kind in (("raman-demo.csv", "raman"), ("silicon-demo.cif", "structure"))])
        if url.path == "/api/preview":
            data = analysis.preview(store.asset(project, asset), options)
            if isinstance(data, str):
                return self.send_payload(data.encode("utf-8"), "text/html; charset=utf-8")
            return self.send_json(data)
        if url.path == "/api/analyze":
            return self.send_json(desktop_view(store.calculate(project, asset, body.get("operation"), options)))
        if url.path == "/api/result":
            from workbench.instrument_methods import view
            return self.send_json(desktop_view(view(store.result(project, body.get("result")))))
        if url.path == "/api/result-csv":
            result = store.result(project, body.get("result"))
            verify_calibration(store, result)
            return self.send_payload(csv_result(result["data"]), "text/csv; charset=utf-8")
        if url.path == "/api/original":
            return self.send_payload(store.asset(project, asset)["content"], "application/octet-stream")
        if url.path == "/api/report":
            return self.send_payload(result_report(store, project), "text/html; charset=utf-8")
        return self.send_json({"error": "操作不存在。"}, 404)


def main():
    parser = argparse.ArgumentParser(description="晶体数据处理工作台")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--database", type=Path, default=ROOT / "data" / "projects.sqlite3")
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        server.store = Projects(args.database)
        server.token = secrets.token_urlsafe(24)
        address = f"http://127.0.0.1:{server.server_port}/#{server.token}"
        print(f"晶体数据处理工具  {address}", flush=True)
        print("按 Ctrl+C 关闭工作台。", flush=True)
        if not args.no_browser:
            webbrowser.open(address)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
