"""Real source-service HTTP recordings on public Raman data and a two-phase synthetic XRD profile.

Windows x64 only, after offline Flutter tests. See observe52_crystal.py for the isolated driver.
"""
import argparse
from contextlib import closing
import csv
import json
from math import isclose
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import tempfile
from uuid import uuid4
from xml.etree import ElementTree

import observe52 as observe
import observe52_current as current
from observe52_cases import action
from observe52_crystal import BUILD, prepare, with_mode
from observe52_native import private
from observe52_scene import DRIVER
from observe52_verify import check, sha, traces
from private_windows import ROOT, _private_child
from verify_gsas_reference import generate

RAMAN = {
    "studioDiamond": ("Diamond_Raman.dat", 1984, (1210, 1430), 1332),
    "studioQuartz": ("Quartz_Raman.dat", 1814, (380, 530), 464),
}
XRDS = {"studioAlNi1366": (1366, 768), "studioAlNi1920": (1920, 1080)}
CASES = [*XRDS, *RAMAN]
SEED = """
import os
from pathlib import Path
from workbench.store import Projects
store=Path(os.environ["CRYSTAL_DATA_ROOT"])
db=Projects(store / "项目/projects.sqlite3")
folder=store.parent
if (folder/'phases').exists():
    project=db.create('合成验证')["id"]
    raw=folder/"phases/raw.csv"
    db.import_file(project,"Al-Ni-合成谱.csv","xrd",raw.read_bytes(),
        conditions=dict(intensity_unit="counts",wavelength_angstrom=1.5406,instrument="GSAS-II synthetic"))
    for name in ("Al.cif","Ni.cif"):
        db.import_file(project,name,"structure",(folder/"phases"/name).read_bytes())
else:
    project=db.create("Kalluru · 532 nm")["id"]
    source,=folder.glob("*.dat")
    db.import_file(project,source.name,"raman",source.read_bytes(),conditions=dict(laser_nm=532,power_mw=1))
"""

ACTIONS = """
          case 'phase':
            final target=find.text('合成验证 · '+a[1]).first;
            await t.ensureVisible(target);
            await settle();
            where=t.getCenter(target.hitTestable());
            await t.tap(target.hitTestable());
          case 'field':
            final f=find.byKey(ValueKey<String>(a[1]));
            await t.ensureVisible(f);
            await settle();
            await t.enterText(f.hitTestable(),a[2]);
          case 'commit':
            await t.testTextInput.receiveAction(TextInputAction.done);
"""


def steps(name):
    def step(frame, event, expect=None):
        return action("合成双相 XRD" if name in XRDS else "公开实测拉曼", frame,
                      ["key", event] if isinstance(event, str) else event, expect)
    if name in XRDS:
        return [step("source", ["home", *XRDS[name]], "Al-Ni-合成谱.csv"),
                step("compare", "run-xrd", "XRD 多相对照"),
                step("al", ["phase", "Al.cif"], "相 1 权重"),
                step("ni", ["phase", "Ni.cif"], "相 2 权重"),
                step("archived", ["tap", "计算并归档"], "晶相与仪器"),
                step("labels", "diffraction-xrd.annotate", "标注 hkl"),
                step("cancel-labels", ["tap", "取消"], "晶相与仪器")]
    filename, _, bounds, _ = RAMAN[name]
    return [step("source", ["home", 1366, 768], filename),
            step("peaks", "run-peaks", "找峰"),
            step("from", ["field", "scope-low", str(bounds[0])]),
            step("to", ["field", "scope-high", str(bounds[1])]),
            step("range", ["commit"]),
            step("preview", "run-spectrum.preview", "预览 · 待应用"),
            step("apply", "run-spectrum.apply", "草稿 · 未归档"),
            step("archive", "run-spectrum.archive", "已归档 · v1"),
            step("choose-csv", "run-spectrum.export", "核对导出内容"),
            step("csv", "save-csv", "Raman.csv"),
            step("choose-svg", "run-spectrum.export", "核对导出内容"),
            step("svg", "save-svg", "Raman.svg")]


def verified_inputs(folder):
    if folder.name in XRDS:
        expected = json.loads((ROOT/"tests/gsas_reference/sha256.json").read_text(encoding="utf8"))["counts"]
        return {"Al-Ni-合成谱.csv":expected["raw.csv"],"Al.cif":expected["Al.cif"],"Ni.cif":expected["Ni.cif"]}
    checks = (ROOT/"tests/gem_reference/SHA256SUMS").read_text(encoding="ascii")
    hashes = {line.split()[1]:line.split()[0] for line in checks.splitlines()}
    file = RAMAN[folder.name][0]
    return {file:hashes[file]}


def child(label, name):
    folder = Path.cwd()
    stage = folder.parent
    if (stage.parent != BUILD or not stage.name.startswith("observe52-materials-") or
            name not in CASES or name != folder.name or not re.fullmatch("Observe52-[a-f0-9]{32}", label) or
            folder.resolve(strict=True) != folder or Path(os.environ["CRYSTAL_DATA_ROOT"]) != folder/"store"):
        raise ValueError("Unexpected material stage")
    private(label)
    sys.stdout = sys.stderr = (folder/"child.log").open("x", encoding="utf8", buffering=1)
    print("PRIVATE DESKTOP VERIFIED")
    expected = verified_inputs(folder)
    if name in XRDS:
        generate(folder/"phases", 0.0)
        for file, digest in expected.items():
            source = folder/"phases"/("raw.csv" if file.endswith(".csv") else file)
            check(observe.digest(source)==digest, "Unexpected GSAS-II input")
    else:
        file = RAMAN[name][0]
        source = ROOT/"tests/gem_reference"/file
        check(observe.digest(source)==expected[file], "Unexpected CC0 Raman data")
        (folder/file).write_bytes(source.read_bytes())
    with (folder/"seed.log").open("xb") as log:
        subprocess.run([sys.executable, "-B", "-X", "utf8", "-c", SEED], cwd=stage/"python",
                       stdout=log, stderr=subprocess.STDOUT, timeout=60, check=True,
                       creationflags=subprocess.CREATE_NO_WINDOW)
    current.CASES[name] = with_mode(steps(name), stage)
    observe.scene(stage, folder, name, dict(os.environ))


def xrd(folder, data, params):
    src = folder/"phases/raw.csv"
    points = [tuple(map(float,row[:2])) for row in list(csv.reader(src.read_text().splitlines()))[1:]]
    view = data["multiphase"]
    check([v["name"] for v in view["phases"]]==["Al.cif", "Ni.cif"], "Phase identity/order")
    check(params["instrument"]["wavelength"]==1.5406 and params["instrument"]["zero"]==0, "Wavelength or shift")
    check(len(points)==2201 and list(zip(view["x"],view["measured"],strict=True))==points, "Measurement changed")
    for y,calc,delta in zip(view["measured"], view["calculated"], view["residual"], strict=True):
        check(isclose(y-calc,delta,abs_tol=1e-10), "Residual sign or magnitude")
    ref = ROOT/"tests/gsas_reference/counts-hkl.csv"
    expected = json.loads((ref.parent/"sha256.json").read_text(encoding="utf8"))["counts"]["hkl.csv"]
    # GSAS-II produced CRLF. Git stores the text fixture with LF (see test_gsas_reference).
    original = ref.read_text(encoding="ascii").replace("\n", "\r\n").encode("ascii")
    check(sha(original)==expected, "Changed GSAS-II reflection file")
    rows = [r for r in csv.reader(ref.read_text(encoding="ascii").splitlines())
            if len(r)==14 and r[0]!="h"]
    discrepancies = []
    for row in rows:
        phase = view["phases"][int(row[-1])]
        family = sorted(abs(int(v)) for v in row[:3])
        match, = [g for g in phase["ticks"] if any(sorted(map(abs,h))==family for h in g["hkl"])]
        discrepancies.append(abs(match["x"] - float(row[4])))
    check(len(discrepancies)==13 and max(discrepancies)<.000006, "Independent Bragg angles")
    return dict(source="GSAS-II synthetic Al/Ni", points=len(points), degree_range=[10,120], wavelength_A=1.5406,
                matched=len(rows), max_delta_deg=max(discrepancies), gsas_hkl_sha256=expected,
                peaks=[v["x"] for v in view["peaks"]])


def raman(folder, db, events, result, data, params):
    filename, total, bounds, expected = RAMAN[folder.name]
    raw = (folder/filename).read_bytes()
    full = [tuple(map(float,r.split())) for r in raw.decode("ascii").splitlines()]
    points = [r for r in full if bounds[0] <= r[0] <= bounds[1]]
    check(len(full)==total and points, "Input count")
    w = params["workspace"]
    check(w["range"]==list(bounds) and w["source"]["x_unit"]=="cm⁻¹", "Range or unit")
    peak = max(data["rows"], key=lambda r:r["prominence"])["x"]
    check(abs(peak-expected)<=2, "Expected Raman peak outside regression tolerance")
    calls = [e for e in events if e.get("api")=="/api/desktop/spectroscopy/workspace"]
    exports = {e["format"]:e for e in calls if e["action"]=="export"}
    check(set(exports)=={"csv","svg"}, "Export types")
    copies = {}
    for kind, response in exports.items():
        path = folder/"chosen"/("Raman."+kind)
        payload = path.read_bytes()
        if kind=="csv":
            rows = list(csv.reader(payload.decode("utf-8-sig").splitlines()))[1:]
            pairs = [(float(r[0]),float(r[1])) for r in rows]
            meta = json.loads(rows[0][-1])
        else:
            svg = ElementTree.fromstring(payload)
            meta = json.loads(svg.find(".//{*}metadata").text)
            poly, = svg.findall(".//{*}polyline")
            pairs = [tuple(map(float,xy.split(","))) for xy in poly.get("points").split()]
        check(pairs==points and meta["range"]==list(bounds) and meta["source"]["sha256"]==sha(raw),
              "Export vertices or source changed")
        check(meta["result"]==response["result"]==result and meta["params_sha256"]==w["params_sha256"]
              and meta["output_sha256"]==params["provenance"]["output_sha256"], "Export linkage")
        file, digest = db.execute("SELECT filename,sha256 FROM outputs WHERE id=?",(response["output"],)).fetchone()
        check((folder/"store/分析结果"/file).read_bytes()==payload and digest==sha(payload), "Internal output mismatch")
        copies[kind] = digest
    return dict(source="Kalluru v1 DOI 10.17632/jbr5237xxd.1", points=total, laser_nm=532, power_mw=1,
                range_cm_inverse=bounds, selected=len(points), peak_cm_inverse=peak, exports=copies)


def verify(folder):
    events = [json.loads(line) for line in (folder/"events.jsonl").read_text(encoding="utf8").splitlines()]
    report = traces(folder, events)
    check(not report["alerts"], report["alerts"])
    expected = verified_inputs(folder)
    path = folder/"store/项目/projects.sqlite3"
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro", uri=True)) as db:
        originals = dict(db.execute("SELECT name,sha256 FROM assets"))
        check(originals==expected and all(sha(content)==expected[name] for name,content in
            db.execute("SELECT name,content FROM assets")), "Original changed")
        (key, operation, params, data), = db.execute("SELECT id,operation,params,data FROM results")
        params = json.loads(params)
        trace = params["provenance"]
        check(sha(data.encode())==trace["output_sha256"] and
              {a["name"]:a["sha256"] for a in trace["inputs"]}==expected, "Archive provenance")
        if folder.name in XRDS:
            check(operation=="multiphase", "Wrong XRD result")
            facts = xrd(folder,json.loads(data),params)
        else:
            check(operation=="peaks", "Wrong Raman result")
            facts = raman(folder,db,events,key,json.loads(data),params)
    return dict(report,originals=expected,result=key,output_sha256=trace["output_sha256"],**facts)


def main():
    if os.name != "nt" or Path.cwd()!=ROOT or BUILD.resolve()!=BUILD:
        raise ValueError("Run at desktop root on Windows")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case",choices=CASES,action="append")
    parser.add_argument("--expert",action="store_true",help="Run the 1366 px professional view")
    args=parser.parse_args()
    stage = Path(tempfile.mkdtemp(prefix="observe52-materials-", dir=BUILD))
    print(stage, flush=True)
    prepare(stage,DRIVER.replace("          case 'home':",ACTIONS+"          case 'home':"),expert=args.expert)
    failed=[]
    default = ["studioAlNi1366", *RAMAN] if args.expert else CASES
    for name in dict.fromkeys(args.case or default):
        folder = stage/name
        folder.mkdir()
        label = "Observe52-" + uuid4().hex
        argv = [sys.executable, "-B", "-X", "utf8", str(Path(__file__).resolve()), "--child", label, name]
        code = _private_child(label, folder, observe.environment(folder), argv)
        try:
            if code or not (folder/"child.log").read_bytes().startswith(b"PRIVATE DESKTOP VERIFIED"):
                raise RuntimeError("Material trial failed", name, code)
            facts = verify(folder)
            observe.save(folder/"facts.json", facts)
            print(name, facts["frames"], "frames verified", flush=True)
        except Exception as exc:
            print(name,repr(exc), flush=True)
            failed.append(name)
    if failed:
        raise SystemExit("Verify "+", ".join(failed))


if __name__ == "__main__":
    if len(sys.argv)==4 and sys.argv[1]=="--child":
        child(*sys.argv[2:])
    else:
        main()
