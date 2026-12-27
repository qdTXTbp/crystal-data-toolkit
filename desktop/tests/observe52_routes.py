"""Standard/expert page-level checks for the current studio. See observe52.py --workspace."""
from contextlib import closing
import csv
from math import dist, isclose
from xml.etree import ElementTree
from zipfile import ZipFile
import json
import sqlite3

from observe52_cases import CSV, JDX, CASES as BASE, curve, micro
from observe52_verify import check, csv_points, sha, traces


def header(expert):
    rows = [curve("home", ["home",1366,768], "打开拉曼示例")]
    if expert:
        rows.extend([curve("modes", "普通模式", "专业模式"),curve("expert", ["expertMode"], "专业模式",pumps=12)])
    return rows


def scope(lo, hi):
    return [curve("from", ["scopeInput", "scope-low", str(lo)]),
            curve("to", ["scopeInput", "scope-high", str(hi)]),
            curve("selected", ["finishScope"], pumps=9)]


def routes(workflow):
    out = {}
    for expert in (False, True):
        prefix = "studioExpert" if expert else "studioStandard"
        home = header(expert)
        baseline = workflow(1366,768)
        out[prefix+"Raman"] = [*home,*baseline[1:]]
        out[prefix+"Guide"] = [*home,baseline[1],
                               dict(baseline[2], action=["key","example-next"]), *baseline[3:9]]
        sample = [*home, curve("example", ["key","start-demo"], "合成拉曼.csv", pumps=23)]
        raw = [*sample,curve("intake", "导入数据", "导入到 ·"),
               curve("checked", "拉曼 · cm⁻¹", "600 点", fixture=CSV, pumps=15),
               curve("csv", "确认单位并导入", "demo.csv", pumps=18)]
        out[prefix+"Display"] = [
            *raw,*scope(407.84267241379314,490.4633620689655),*[
                {**row, "action": [*row["action"], width, height, scale]}
                for row, (width, height, scale) in zip(BASE["display"][8:], (
                    (w, h, s) for w,h in ((2560,1440),(1920,1080),(1366,768))
                    for s in (100,125,150,200)), strict=True)]]
        out[prefix+"Intake"] = [
            *raw,
            curve("technique", "导入数据", "导入到 ·"),
            curve("jcamp", "红外 · cm⁻¹", "可用 2 / 3 块", fixture=JDX),
            curve("block", ["contains","IR B - DIF"], "使用数据块 b2"),
            curve("ir", "使用数据块 b2", "JCAMP b2", pumps=18)]
        out[prefix+"Fit"] = [
            *sample,curve("fit", ["key","run-fit"],pumps=15), *scope(437.5,485),
            curve("preview", ["key","run-spectrum.preview"], pumps=16),
            curve("apply", ["key","run-spectrum.apply"], pumps=10),
            curve("archive", ["key","run-spectrum.archive"], pumps=18)]
        fitted=out[prefix+"Fit"]
        out[prefix+"Publication"] = [
            *fitted,curve("layout","排版出图",pumps=28),
            curve("choose",["key","print-save"],"确认保存",pumps=12),
            curve("save",["key","proof-confirm"],pumps=28)]
        out[prefix+"Report"] = [
            *fitted,curve("report","样品报告",pumps=14),
            curve("preview-report",["key","report-preview"],pumps=24),
            curve("choose",["key","report-save"],"确认保存",pumps=12),
            curve("save",["key","proof-confirm"],pumps=23)]
        out[prefix+"Panels"] = [
            *fitted,curve("menu",["key","area-report"]),
            curve("panels",["key","cmd-panels"],pumps=15),
            curve("add",["contains","合成拉曼.csv · 找峰 v1"]),
            curve("preview-panels",["key","plate-preview"],pumps=25),
            curve("choose",["key","plate-export"],"确认保存",pumps=12),
            curve("save",["key","proof-confirm"],pumps=25)]
        out[prefix+"Compare"] = [
            *sample,curve("create", ["hint","新建样品"]),
            curve("name", ["input","样品名称","合成样品 B"]),
            curve("created", ["button","新建样品"], pumps=12),*raw[len(sample):],
            curve("overlay", "叠加",pumps=12),
            curve("other", ["contains","合成样品 B · "]),
            curve("sample", ["contains","教学示例 · 拉曼峰表 · "]),
            curve("source", ["contains","合成拉曼.csv · "],pumps=15)]
        pair = out[prefix+"Compare"]
        out[prefix+"MissingUnit"] = [*pair]
        at = next(i for i,row in enumerate(pair) if row["frame"] == "csv")
        pair[at:at] = [curve("conditions","测量条件 · 空白表示未知"),
                       curve("units", ["scopeInput","intensity_unit","a.u."])]
        out[prefix+"Export"] = [
            *raw,*scope(407.84267241379314,490.4633620689655),
            curve("csv-dialog", ["key","run-spectrum.export"], "核对导出内容"),
            curve("csv-saved", ["key","save-csv"], "Raman.csv", pumps=18),
            curve("svg-dialog", ["key","run-spectrum.export"], "核对导出内容"),
            curve("svg-saved", ["key","save-svg"], "Raman.svg", pumps=18),
            curve("other-low", ["scopeInput", "scope-low", "510"]),
            curve("other-high", ["scopeInput", "scope-high", "700"]),
            curve("other-scope", ["finishScope"], pumps=9),
            curve("history", "导出历史", "导出历史与来源"),
            curve("expand", ["contains", "光谱选区_"]),
            curve("verified", "核验文件与路径", "文件校验一致"),
            curve("close", "关闭", "核验并定位原件选区"),
            curve("located", "核验并定位原件选区", "demo.csv", pumps=24),
            curve("inspect-scope", ["key","run-spectrum.export"], "核对导出内容")]
        out[prefix+"Directory"] = [
            *sample,curve("search", ["palette"]),
            curve("alias", ["scopeInput","directory-search","图形流程"], "科研工作流"),
            curve("workflow", ["key","cmd-workflow"], "自由画布", pumps=20),
            curve("back", "关闭", "合成拉曼.csv", pumps=17),
            curve("tools", ["key","area-tools"]),
            curve("xrd", ["scopeInput","directory-search","XRD"], "XRD 比对"),
            curve("global-xrd", ["key","directory-toggle-scope"], "CIF 与实测 XRD 比对"),
            curve("scoped-xrd", ["key","directory-toggle-scope"], "XRD 比对"),
            curve("phases", ["scopeInput","directory-search","物相对照"], "多相 XRD")]
        out[prefix+"Photo"] = [*home,
            micro("lessons","学习中心","搜索任务或知识点"),
            micro("search", ["input", "搜索任务或知识点", "显微"]),
            micro("lesson", "在显微图上量出真实长度"),
            micro("instructions", ["drag", 926, 620, 0, -300]),
            micro("practice", "进入实操",pumps=18),BASE["micro"][7],
            micro("bar-start", ["point",272,606]),
            micro("bar-end", ["point",497,606]),*BASE["micro"][10:13],
            micro("confirmed", ["point",1294,452],"200.00"),
            micro("a", ["point",328,370]),micro("b", ["point",598,370]),
            micro("scroll", ["drag",1261,561,0,-162]),*BASE["micro"][16:18],
            micro("vertex-a", ["point",328,370]),micro("vertex-b", ["point",598,370]),
            micro("vertex-c", ["point",598,505]),micro("vertex-d", ["point",328,505]),
            *BASE["micro"][22:25]]
    return out



def verify_exports(folder, db, events):
    values = csv_points((folder.parent / "CrystalDataToolkit" / CSV).read_bytes())
    low, high = 407.84267241379314, 490.4633620689655
    targets = [(x,y) for x,y in values if low<=x<=high]
    check(len(targets)==55,"Unexpected comparison source")
    exports = {e["format"]:e for e in events if e.get("action")=="export"}
    check(set(exports)=={"csv","svg"},"Missing CSV or SVG")
    meta = {}
    for fmt,reply in exports.items():
        output, = db.execute("SELECT * FROM outputs WHERE id=?",(reply["output"],))
        raw=(folder/"chosen"/("Raman."+fmt)).read_bytes()
        check(sha(raw)==reply["sha256"]==output["sha256"] and
              (folder/"store/分析结果"/output["filename"]).read_bytes()==raw, "Export copy changed")
        if fmt=="svg":
            root=ElementTree.fromstring(raw)
            meta[fmt]=json.loads(root.find(".//{*}metadata").text)
            line,=root.findall(".//{*}polyline")
            points=[tuple(map(float,pair.split(","))) for pair in line.attrib["points"].split()]
        else:
            rows=list(csv.reader(raw.decode("utf-8-sig").splitlines()))
            points=[(float(x),float(y)) for x,y,note in rows[1:]]
            meta[fmt]=json.loads(rows[1][-1])
        check(points==targets and reply["points"]==55 and reply["sampled_range"]==[408.5,489.5],
              "Selected coordinates differ")
    pair=meta["csv"]
    check(pair==meta["svg"] and pair["range"]==[low,high] and
          pair["source"]["sha256"]==sha((folder.parent/"CrystalDataToolkit"/CSV).read_bytes()) and
          all(pair[k] is None for k in ["result","output_sha256","params_sha256","options_sha256"]),
          "Wrong original or unexpected result metadata")
    check(any(e.get("status")=="verified" and e.get("output")==exports["svg"]["output"] for e in events),
          "Not verified from history")
    before, located, prompt = [next(folder.glob("*-"+step+".txt")).read_text("utf8")
                               for step in ("other-scope","located","inspect-scope")]
    verified = [e["output"] for e in events if e.get("status")=="verified"]
    check(verified==[exports["svg"]["output"]]*2 and "510 – 700 cm⁻¹" in before and "127 点" in before
          and "已定位原件 · 通道 1 · 55 点" in located and "demo.csv" in located
          and f"{low} – {high} cm⁻¹" in prompt and "408.5 – 489.5 · 55 点" in prompt,
          "History failed to restore original channel and exact non-sampled limits")
    return dict(source=pair["source"]["sha256"],window=pair["range"],limits=pair["sampled_range"],
                points=pair["points"],digests={fmt:item["sha256"] for fmt,item in exports.items()},
                restored_from=verified[-1],other_window=[510,700],other_points=127)


def verify_proof(folder, db, events):
    calls=[e for e in events if e.get("api")=="/api/desktop/figures/proof"]
    preview, choice, saved=calls[-3:]
    check([c["action"] for c in calls[-3:]]==["preview","choose","save"] and
          preview["revision"]==choice["revision"]==saved["revision"] and saved["leaf"]==choice["leaf"],
          "Proof or destination changed")
    payload=(folder/"chosen"/saved["leaf"]).read_bytes()
    output,=db.execute("SELECT * FROM outputs WHERE id=?",(saved["output"],))
    check(len(payload)==saved["bytes"] and sha(payload)==saved["sha256"]==output["sha256"] and
          (folder/"store/分析结果"/output["filename"]).read_bytes()==payload,"Changed proof")
    actual={r[0] for r in db.execute("SELECT result FROM output_results WHERE output=?",(saved["output"],))}
    wanted={row["id"] for row in preview["results"]}
    check(actual==wanted,"Saved report references differ from preview")
    fit,=(r for r in preview["results"] if r["method"]=="fit")
    check(fit["range"]==[437.5,485.] and fit["points"]==96 and fit["version"]==1,
          "Wrong fit scope in preview")
    if saved["leaf"]=="Report.html":
        html=payload.decode("utf-8-sig")
        check(saved["revision"] in html and all(r["id"] in html and r["sha256"] in html for r in preview["results"]),
              "Missing report source or version")
        files=1
    else:
        with ZipFile(folder/"chosen"/saved["leaf"]) as bundle:
            manifest=json.loads(bundle.read("manifest.json"))
            checks=manifest["sha256"]
            check(set(bundle.namelist())==set(checks)|{"manifest.json"} and
                  all(sha(bundle.read(k))==v for k,v in checks.items()),"Invalid figure contents")
            records={json.loads(bundle.read(k))["id"] for k in checks if k.endswith("record.json")}
            check(records==wanted,"Wrong records in publication")
            files=len(checks)
    return dict(kind=preview["kind"],revision=preview["revision"],references=sorted(wanted),entries=files,
                bytes=len(payload),sha256=sha(payload))


def verify_toolbar(events):
    screens = [e for e in events if "toolbar" in e]
    expected = {"run-preprocess","run-peaks","run-fit","run-spectrum.export",
                "run-spectrum.compare","spectrum-layers"}
    check(len(screens) == 12 and all(expected <= set(v["commands"]) for v in screens),
          "Screen command visibility")
    seen = set()
    for entry in screens:
        data = entry["toolbar"]
        w, h = data["screen_px"]
        scale = data["scale_percent"]
        seen.add((w,h,scale))
        check(data["logical_px"] == [w*100//scale,h*100//scale], "Logical screen size")
        details = data["details"]
        if data["logical_px"] == [683,384]:
            visible, alerts, source = (details[k] for k in (
                "spectrum-visible-range","spectrum-alerts","source-details-open"))
            check(all(x["hit"] and x["inside"] and x["enabled"] for x in
                      (visible,alerts,source)), "Short screen range, alerts or source unavailable")
            check(not visible["elided"] and "407.8427" in visible["value"] and
                  "490.4634" in visible["value"] and "55 点" in visible["value"] and
                  "2" in alerts["value"] and source["has_source"] and
                  details["chart_height"] > 100, "Short screen range, alerts or chart")
        if data["logical_px"] in ([1092,614],[910,512]):
            low, high = details["scope-low"], details["scope-high"]
            check(low["value"]=="407.84267241379314" and high["value"]=="490.4633620689655" and
                  all(x["hit"] and x["inside"] and x["text_width"] <= x["content_width"]+.01
                      for x in (low,high)) and low["bounds"][3] <= high["bounds"][1],
                  "Long range inputs clipped, unreachable or side by side")
        tab = data["active_document"]
        check(tab.get("name") == "demo.csv" and tab["title_hit"] and tab["close_hit"],
              "Document title or close button clipped")
        if tab["kind"] == "tab":
            left, top, right, bottom = tab["bounds"]
            x0,y0,x1,y1 = tab["viewport"]
            check(not tab["elided"] and x0-.01 <= left < right <= x1+.01 and
                  y0-.01 <= top < bottom <= y1+.01, "Active tab outside viewport")
        else:
            check(tab["kind"] == "menu" and tab["returned"], "Document menu unavailable")
        for button in ["run-spectrum.compare","spectrum-layers"]:
            target = data[button]
            check(target["hit"] and target["opened"] and target["returned"] and
                  min(target["size"]) > 0, "Unreachable toolbar action "+button)
            if target["name"] == "视图":
                check(target["modes"] == ["框选","缩放","平移","复位视野"], "View menu")
    check(seen == {(w,h,s) for w,h in ((2560,1440),(1920,1080),(1366,768))
                   for s in (100,125,150,200)}, "Display matrix")


def validate_session(folder, db, events, report):
    name=folder.name
    sources={r["id"]:r for r in db.execute("SELECT * FROM assets")}
    package=folder.parent/"CrystalDataToolkit"
    check(all(sha(r["content"])==r["sha256"] for r in sources.values()),"Changed original bytes")
    check(not report["alerts"],"Unexpected HTTP or framework failure")
    if name.endswith("Display"):
        verify_toolbar(events)
    elif name.endswith("Guide"):
        from observe52_native import inspect_peaks
        report["peaks"]=inspect_peaks(folder / "store")
        forward=[e for e in events if e.get("action") in (["key","example-next"], ["key","run-spectrum.preview"],
                 ["key","run-spectrum.apply"], ["key","run-peaks"], ["key","run-spectrum.archive"])]
        check([e["action"][1] for e in forward] == ["example-next", "run-spectrum.preview", "run-spectrum.apply",
              "run-peaks", "run-spectrum.preview", "run-spectrum.apply", "run-spectrum.archive"],
              "Guide did not follow actual controls")
        result,=db.execute("SELECT * FROM results WHERE id=?",(report["peaks"]["peaks"],))
        lineage=json.loads(result["params"])["provenance"]
        check(len(forward)==7 and lineage["version"]==2 and
              lineage["output_sha256"]==sha(result["data"].encode()),"Wrong guided archive")
        report["guide"]=dict(clicks=len(forward),version=2,output_sha256=lineage["output_sha256"])
    elif name.endswith(("Publication","Panels","Report")):
        report["proof"]=verify_proof(folder,db,events)
    elif name.endswith("Intake"):
        jcamp, = (a for a in sources.values() if a["kind"]=="ir")
        demo, = (a for a in sources.values() if a["name"]=="demo.csv")
        meta=json.loads(jcamp["metadata"])["jcamp"]
        check(meta["id"]=="b2" and meta["points"]==13 and jcamp["content"]==(package/JDX).read_bytes() and
              demo["content"]==(package/CSV).read_bytes(),"Wrong JCAMP or CSV data")
        report["jcamp"]={k:meta[k] for k in ["id","title","points","first","last","sha256"]}
    elif name.endswith("Fit"):
        row, = db.execute("SELECT * FROM results WHERE operation='fit'")
        params, data=json.loads(row["params"]),json.loads(row["data"])
        proof=params["workspace"]
        peak, = data["rows"]
        check(proof["points"]==96 and proof["range"]==[437.5,485] and
              proof["source"]["sha256"]==sources[row["asset"]]["sha256"] and
              len(data["residual"]["x"])==96 and abs(peak["center"]-464.0051)<.0001 and
              sha(row["data"].encode())==params["provenance"]["output_sha256"],"Mismatch in fit or provenance")
        report["fit"]=dict(window=proof["range"],points=proof["points"],center=peak["center"],
                           fwhm=peak["fwhm"],rmse=data["metrics"]["RMSE"],review=proof["review_sha256"])
    elif name.endswith("Photo"):
        photo, = db.execute("SELECT * FROM results WHERE operation='microscopy'")
        params=json.loads(photo["params"])
        calibration=params["calibration"]
        length, area=json.loads(photo["data"])["rows"]
        check(calibration["unit"]=="μm" and calibration["length"]==100 and len(params["items"][1]["points"])==4 and
              length["单位"]=="μm" and area["单位"]=="μm²" and isclose(length["数值"],120) and
              isclose(area["数值"],7200),"Unexpected scale, line or polygon")
        report["microscopy"]=dict(photo_sha256=params["photo_sha256"],pixels=dist(*calibration["points"]),
                                    length_um=length["数值"],polygon_um2=area["数值"])
    elif name.endswith("Export"):
        report["exports"]=verify_exports(folder,db,events)
    elif name.endswith(("Compare","MissingUnit")):
        accepted=name.endswith("Compare")
        demo, = (r for r in sources.values() if r["name"]=="demo.csv")
        ref, = (r for r in sources.values() if r["name"]=="合成拉曼.csv")
        unit=json.loads(demo["metadata"])["conditions"]["intensity_unit"]
        reads = [e for e in events if e.get("action")=="read" and e.get("source")]
        seen = {(e["source"]["sha256"],e["points"]) for e in reads}
        labels=next(folder.glob("*-source.txt")).read_text("utf8")
        shown="教学示例 · 拉曼峰表 / 合成拉曼.csv #1" in labels
        if not accepted:
            check("当前谱的强度单位未确认" in labels and "FormatException" not in labels,
                  "Overlay should say which unit is missing and how to supply it")
        check(demo["project"]!=ref["project"] and
              {(demo["sha256"],600),(ref["sha256"],801)}.issubset(seen)
              and shown==accepted and (unit=="a.u." if accepted else not unit),
              "Incorrect overlay or missing unit guard")
        report["overlay"]=dict(main=demo["id"],reference=ref["id"],shown=shown,
                               main_unit=unit,sizes=[600,801])


def inspect(folder):
    if folder.name.endswith("Raman"):
        from observe52_verify import studio
        return studio(folder)
    events = [json.loads(line) for line in (folder / "events.jsonl").read_text("utf8").splitlines()]
    report = traces(folder,events)
    path = folder / "store/项目/projects.sqlite3"
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True)) as db:
        db.row_factory=sqlite3.Row
        report["sources"] = [dict(id=row["id"], name=row["name"], sha256=row["sha256"],
            kind=row["kind"],points=json.loads(row["metadata"]).get("points"))
            for row in db.execute("SELECT id,name,sha256,kind,metadata FROM assets")]
        report["results"] = [dict(row) for row in db.execute(
            "SELECT id,asset,operation FROM results ORDER BY rowid")]
        validate_session(folder,db,events,report)
    return report
