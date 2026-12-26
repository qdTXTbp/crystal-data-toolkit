"""Windows source-service observation of the archived linear models and PLS1 calibration."""
import argparse
from contextlib import closing
import json
from math import isclose
import os
from pathlib import Path
import re
import sqlite3
import shutil
import subprocess
import sys
import tempfile
from uuid import uuid4

import observe52 as observe
import observe52_current as current
from observe52_cases import action
from observe52_crystal import BUILD, prepare, with_mode
from observe52_native import private
from observe52_scene import DRIVER
from observe52_verify import check, sha, traces
from private_windows import ROOT, _private_child

CASES = {"studioModels1366": (1366, 768)}
SEED = r"""
import json, os
from pathlib import Path
from workbench.store import Projects
from test_pls_transfer import CONDITIONS, METHOD, RETAINED, spectrum

folder=Path(os.environ["CRYSTAL_DATA_ROOT"]).parent
db=Projects(folder/"store/项目/projects.sqlite3")
project=db.create("标定复核 · 合成谱")["id"]
cases={row["id"]:row for row in json.loads((folder/"quantitation_cases.json").read_text("utf8"))}
index={}

def linear(name,key):
    src=cases[key]
    records=[("blank",src["blank"],None)]
    records.extend(("standard",y,x) for x,y in src["standards"])
    records.extend([("qc",src["qc"][1],src["qc"][0]),("unknown",src["unknown"],None)])
    samples=[]
    for i,(role,response,known) in enumerate(records):
        values=[0., response/2, response, response/2, 0.]
        rows=["nm,counts"]+[f"{500+i},{v}" for i,v in reversed(list(enumerate(values)))]
        filename=(name if role=="unknown" else f"{key}-{role}-{i}")+".csv"
        raw="\n".join(rows).encode()
        file=db.import_file(project,filename,"uvvis",raw,conditions={"path_mm":10,"instrument":"fixture"})
        sample=dict(role=role,asset=file["id"])
        if known is not None:sample["concentration"]=known
        samples.append(sample)
    options=dict(analyte="模拟组分",unit="mg/L",feature="height",baseline="linear",
                 lo=500.,hi=504.,channel=0,signal="counts",samples=samples,tolerance_pct=10.,confirmed=True)
    result=db.calculate(project,samples[-1]["asset"],"quantitation",options)
    index[name]=result["id"]

linear("外标甲","pass_alpha")
linear("外标乙","fail_high")
linear("外标丙","pass_unknown_above")
samples=[]
for i,(role,level) in enumerate([*RETAINED,("qc",6),("unknown",3.75)]):
    filename=("训练甲" if i==0 else f"PLS-{role}-{i}")+".csv"
    source=db.import_file(project,filename,"raman",spectrum(level),conditions=CONDITIONS)
    item=dict(asset=source["id"],role=role,group=f"S{i+1}")
    if role!="unknown":item["concentration"]=level
    samples.append(item)
result=db.calculate(project,samples[0]["asset"],"pls",dict(METHOD,samples=samples,confirmed=True))
index["训练甲"]=result["id"]
(folder/"versions.json").write_text(json.dumps(index,ensure_ascii=False),encoding="utf8")
"""
IMPORTS = """
import 'package:crystal_ui/ui/calibration_review.dart';
"""
ACTIONS = r"""
          case 'reveal':
            final item=find.byKey(Key(a[1]));
            await t.ensureVisible(item);
            await settle();
            where=t.getCenter(item.hitTestable());
            await t.tapAt(where);
          case 'selectReading':
            final item=find.byKey(ValueKey(('calibration-row',a[1] as int)));
            await t.ensureVisible(item);
            await settle();
            where=t.getCenter(item.hitTestable());
            await t.tapAt(where);
"""
FACTS = r"""
        final editors=find.byType(CalibrationReview);
        if(editors.evaluate().isNotEmpty){
          final editor=t.widget<CalibrationReview>(editors.first);
          final model=CalibrationRecord(editor.result);
          final unknown=model.rows.singleWhere((r)=>r['role']=='unknown');
          record({'model_editor':id,'asset':editor.asset['id'],'result':editor.result['id'],
            'valid':model.valid,'qc':model.method['qc_status'],'value':model.estimate(unknown),
            'expert':editor.expert,'units':model.unit,'range':model.range,
            'train':model.count('standard'),'held_out':model.count('test')});
        }
"""


def steps(folder,width,height):
    ids=json.loads((folder/"versions.json").read_text("utf8"))

    def step(label,event,expect=None,**options):
        return action("标定结果",label,event,expect,**options)

    def view(key,name,expected):
        return [step(key+"-search",["input","样品、文件、结果",name+".csv"]),
                step(key,["key","sample-result-"+ids[name]],expected,pumps=16)]

    return [
        step("home",["home",width,height],"标定复核"),
        *view("linear","外标甲","QC · 通过"),
        step("unknown",["reveal","model-unknown"]),
        step("estimate",["selectReading",5],"反算"),
        *view("bad-qc","外标乙","不报告未知样浓度"),
        step("failed",["reveal","model-unknown"],"质控未通过"),
        *view("outside","外标丙","不外推"),
        step("withheld",["reveal","model-unknown"],"不外推"),
        *view("pls","训练甲","独立测试 · 通过"),
        step("cv-off",["reveal","calibration-cv"]),
        step("cv-on",["reveal","calibration-cv"]),
        step("held-out",["reveal","model-test"]),
        step("test-row",["selectReading",4],"反算"),
        step("prediction",["reveal","model-unknown"],"3.75 mg/L"),
        step("distance",["selectReading",7],"谱距 / 限值"),
    ]


def child(label, name):
    folder = Path.cwd()
    stage = folder.parent
    if (stage.parent != BUILD or not stage.name.startswith("observe52-models-") or name not in CASES
            or name != folder.name or not re.fullmatch("Observe52-[a-f0-9]{32}", label)
            or folder.resolve(strict=True) != folder or Path(os.environ["CRYSTAL_DATA_ROOT"]) != folder/"store"):
        raise ValueError("Unexpected calibration stage")
    private(label)
    sys.stdout = sys.stderr = (folder/"child.log").open("x", encoding="utf8", buffering=1)
    print("PRIVATE DESKTOP VERIFIED")
    shutil.copyfile(ROOT/"tests/quantitation_cases.json",folder/"quantitation_cases.json")
    shutil.copyfile(ROOT/"tests/test_pls_transfer.py",stage/"python/test_pls_transfer.py")
    subprocess.run([sys.executable, "-B", "-X", "utf8", "-c", SEED], cwd=stage/"python",
                   stdout=sys.stdout, stderr=sys.stderr, timeout=45, check=True,
                   creationflags=subprocess.CREATE_NO_WINDOW)
    current.CASES[name] = with_mode(steps(folder,*CASES[name]), stage)
    observe.scene(stage, folder, name, dict(os.environ))


def verify(folder):
    logs=[json.loads(line) for line in (folder/"events.jsonl").read_text("utf8").splitlines()]
    facts=traces(folder,logs)
    check(not facts["alerts"],"Calibration UI or HTTP failure")
    snapshots={e["model_editor"][3:]:e for e in logs if "model_editor" in e}
    index=json.loads((folder/"versions.json").read_text("utf8"))
    views={"linear":"外标甲","bad-qc":"外标乙","outside":"外标丙","pls":"训练甲"}
    path=folder/"store/项目/projects.sqlite3"
    checks={}
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True)) as db:
        db.row_factory=sqlite3.Row
        sources={r["id"]:r for r in db.execute("SELECT * FROM assets")}
        records={r["id"]:r for r in db.execute("SELECT * FROM results")}
        check(set(index.values())==set(records) and all(sha(r["content"])==r["sha256"] for r in sources.values()),
              "Source or archive changed")
        reads=[e.get("returned") for e in logs if e.get("api")=="/api/desktop/project/result"]
        for step,name in views.items():
            info=snapshots[step]
            row=records[index[name]]
            check(info["result"]==row["id"] and row["id"] in reads and info["asset"]==row["asset"]
                  and sources[row["asset"]]["name"]==name+".csv","Wrong record or original")
            method=json.loads(row["data"])[row["operation"]]
            params=json.loads(row["params"])
            expected=5 if step=="linear" else 3.75 if step=="pls" else None
            check(info["qc"]==method["qc_status"]==("fail" if step=="bad-qc" else "pass")
                  and info["valid"]==(step!="bad-qc") and info["units"]=="mg/L"
                  and (info["value"] is None if expected is None else isclose(info["value"],expected))
                  and params["provenance"]["output_sha256"]==sha(row["data"].encode()),
                  "Unknown gate or output digest mismatch")
            checks[step]=dict(id=row["id"],model=method["model_sha256"],qc=info["qc"],
                              displayed=info["value"],range=info["range"])
        check(snapshots["distance"]["train"]==4 and snapshots["distance"]["held_out"]==2,
              "Wrong split")
    facts.update(models=checks, originals=len(sources))
    return facts


def main():
    if os.name != "nt" or Path.cwd()!=ROOT or BUILD.resolve()!=BUILD:
        raise ValueError("Run at desktop root on Windows")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expert",action="store_true",help="Run the 1366 px professional view")
    parser.add_argument("--case", choices=CASES)
    args = parser.parse_args()
    stage = Path(tempfile.mkdtemp(prefix="observe52-models-", dir=BUILD))
    print(stage, flush=True)
    driver = DRIVER.replace("import 'dart:async';","import 'dart:async';"+IMPORTS)
    driver = driver.replace("          case 'home':", ACTIONS+"          case 'home':")
    driver = driver.replace("        final need=row['expect'];", FACTS+"        final need=row['expect'];")
    prepare(stage, driver, expert=args.expert)
    for name in ([args.case] if args.case else ["studioModels1366"] if args.expert else CASES):
        folder = stage/name
        folder.mkdir()
        label = "Observe52-" + uuid4().hex
        command = [sys.executable, "-B", "-X", "utf8", str(Path(__file__).resolve()), "--child", label, name]
        code = _private_child(label, folder, observe.environment(folder), command)
        if code or not (folder/"child.log").read_bytes().startswith(b"PRIVATE DESKTOP VERIFIED"):
            raise RuntimeError("Calibration review trial failed", name, code)
        facts = verify(folder)
        observe.save(folder/"facts.json", facts)
        print(name, facts["frames"], "frames verified", flush=True)


if __name__ == "__main__":
    if len(sys.argv)==4 and sys.argv[1]=="--child":
        child(*sys.argv[2:])
    else:
        main()
