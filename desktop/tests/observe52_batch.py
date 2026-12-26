"""Windows x64. Exercise review, cancel, retry and history against isolated local HTTP.

Run after offline Flutter tests. Each case uses a new generated 3-scan library,
and a separate fixture with incompatible units. No system picker or user DB.
"""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import re
import sqlite3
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

CASES = {"studioBatch1366": (1366, 768), "studioBatch1920": (1920, 1080)}
SEED = r"""
import json
import math
import os
from pathlib import Path
from uuid import uuid4
from workbench import batches, spectrum_workspace as workspace
from workbench.store import Projects,pack

store=Path(os.environ["CRYSTAL_DATA_ROOT"])
db=Projects(store / "项目/projects.sqlite3")
project=db.create("选区批次")["id"]
def synthetic(shift):
    def y(x):
        return 2+sum(a * math.exp(-4*math.log(2)*((x-c-shift)/14)**2)
                     for c,a in [(340,5),(450,12),(550,8),(660,5),(760,6)])
    return ("Wavelength (nm),A (counts)\n"+"".join(f"{x},{y(x)}\n" for x in range(300,801))).encode()

assets=[]
for name,delta in (("甲",0),("乙",3),("丙",7)):
    assets.append(db.import_file(project,name+".csv","uvvis",synthetic(delta))["id"])
db.import_file(project,"不同单位.csv","uvvis",synthetic(11).replace(b"counts",b"mV"))
def call(action,**fields):
    body=dict(project=project,asset=assets[0],request_id=uuid4().hex,action=action,**fields)
    return json.loads(pack(workspace.request(db,store,body)()))
def batch(action,**fields):
    return batches.handle(db,dict(action=action,project=project,**fields))
source=call("read")["source"]
prep=call("preview",source=source,operation="preprocess",range=[380,630],
    options=dict(baseline="linear",normalize="max",spikes="none"))
recipe={k:prep[k] for k in ("range","options","review_sha256")}
trial=call("preview",source=source,operation="peaks",range=[400,600],preparation=recipe,options={})
origin=call("archive",**{k:trial[k] for k in ("source","operation","range","options","preparation","review_sha256")})
template=batch("save",result=origin["result"],title="选区复核")["id"]
plan=batch("plan",template=template,assets=assets)
job=batch("submit",template=template,assets=assets,review_sha256=plan["review_sha256"])["id"]
def step(i,changed=False):
    item=plan["items"][i]
    # Deliberately stale receipt for file 2. Exercise the real failure path.
    return batch("step",job=job,reviewed_item=dict(id=item["id"],proof_sha256="0"*64 if changed else item["proof_sha256"]))
step(0)
prior=step(1,True)
if [row["status"] for row in prior["items"]]!=["done","failed","pending"]:
    raise RuntimeError("Unexpected setup")
(store.parent/"initial.json").write_text(pack(dict(job=job,assets=assets,task=prior,
    checks={v["name"]:v["sha256"] for v in db.overview(project)["assets"]})),encoding="utf8")
"""

EXTRA = """
          case 'checkTask':
            final control=find.byWidgetPredicate((w)=>w is Checkbox &&
                (w.semanticLabel??'').startsWith('加入比较 · '+(a.length>2?a[2]:'找峰'))).at(a[1]);
            await t.ensureVisible(control);
            await settle();
            where=t.getCenter(control.hitTestable());
            await t.tap(control.hitTestable());
"""


def steps(width, height):
    def step(frame, event, expect=None):
        return action("批量预检与恢复", frame, event, expect)
    return [
        step("open", ["home", width, height], "甲.csv"),
        step("tasks", "任务", "本样品 · 批次"),
        step("old", "选区复核 v1", "失败 1"),
        step("cancel", "取消剩余项", "已取消项可在新任务中重试"),
        step("cancelled", "确认取消", "已取消 1"),
        step("retry", ["tap", "单项重试", 0], "确认批量分析 · 1 份"),
        step("reconsider", "返回核对", "失败 1"),
        step("review", "仅重试失败项", "确认批量分析 · 1 份"),
        step("confirmed", "确认运行", "成功 1 · 待处理 0 · 失败 0"),
        step("reuse", "复用此集合 (1)", "复制到新批次"),
        step("copied", "确认运行", "成功 1 · 待处理 0 · 失败 0"),
        step("new", "新建任务", "已选 0 份原件"),
        step("choose", "全选兼容项 (3)", "已选 3 份原件"),
        step("check", "开始批处理", "全部成功时生成 6 条归档记录"),
        step("done", "确认运行", "成功 3 · 待处理 0 · 失败 0"),
        step("close", "关闭", "任务"),
        step("history", "任务", "本样品 · 批次"),
        step("old-left", ["checkTask", 0, "选区复核"], "比较 (1/2)"),
        step("old-right", ["checkTask", 1, "选区复核"], "比较 (2/2)"),
        step("batch-differences", "比较 (2/2)", "比较参数与来源"),
        step("back", ["escape"], "清空勾选"),
        step("clear", "清空勾选", "比较 (0/2)"),
        step("filter", ["input", "名称、方法或编号", "peaks"], "本样品 · 归档版本"),
        step("left", ["checkTask", 0], "比较 (1/2)"),
        step("right", ["checkTask", 1], "比较 (2/2)"),
        step("differences", "比较 (2/2)", "比较参数与来源"),
    ]


def child(label, name):
    folder = Path.cwd()
    stage = folder.parent
    if (stage.parent != BUILD or not stage.name.startswith("observe52-batch-") or
            name not in CASES or name != folder.name or not re.fullmatch("Observe52-[a-f0-9]{32}", label) or
            folder.resolve(strict=True) != folder or Path(os.environ["CRYSTAL_DATA_ROOT"]) != folder/"store"):
        raise ValueError("Unexpected batch stage")
    private(label)
    sys.stdout = sys.stderr = (folder/"child.log").open("x", encoding="utf8", buffering=1)
    print("PRIVATE DESKTOP VERIFIED")
    with (folder/"seed.log").open("xb") as log:
        subprocess.run([sys.executable, "-B", "-X", "utf8", "-c", SEED], cwd=stage/"python",
                       stdout=log, stderr=subprocess.STDOUT, timeout=60, check=True,
                       creationflags=subprocess.CREATE_NO_WINDOW)
    current.CASES[name] = with_mode(steps(*CASES[name]), stage)
    observe.scene(stage, folder, name, dict(os.environ))


def verify(folder):
    events = [json.loads(line) for line in (folder/"events.jsonl").read_text(encoding="utf8").splitlines()]
    report = traces(folder, events)
    check(not report["alerts"], report["alerts"])
    actions = [e["action"] for e in events if e.get("api") == "/api/desktop/project/batch"]
    check(actions.count("status")==3, "Expected one resume lookup and two task comparisons")
    check([a for a in actions if a not in ("preview", "list", "status")] ==
          ["cancel", "plan", "plan", "submit", "step", "plan", "submit", "step",
           "plan", "submit", "step", "step", "step"], "Unexpected execution or missing review")
    seed = json.loads((folder/"initial.json").read_text(encoding="utf8"))
    a, b, c = seed["assets"]
    path = folder/"store/项目/projects.sqlite3"
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        check({v["name"]:sha(v["content"]) for v in db.execute("SELECT * FROM assets")}==seed["checks"],
              "Modified input")
        jobs = [v[0] for v in db.execute("SELECT id FROM analysis_jobs ORDER BY rowid")]
        check(len(jobs)==4 and jobs[0]==seed["job"], "Job count or identity")
        for index, ids in enumerate(([a,b,c], [b], [b], [a,b,c])):
            rows = list(db.execute("SELECT * FROM analysis_items WHERE job=? ORDER BY rowid", (jobs[index],)))
            check([row["asset"] for row in rows]==ids, "File order or selection")
            if not index:
                check([row["status"] for row in rows]==["done","failed","cancelled"] and
                      rows[0]["result"]==seed["task"]["items"][0]["result"] and
                      rows[1]["error"]==seed["task"]["items"][1]["error"], "Old history was altered")
            else:
                check(all(row["status"]=="done" for row in rows), "New task failure")
            for row in rows:
                if not row["result"]:
                    continue
                saved = db.execute("SELECT params,data FROM results WHERE id=?", (row["result"],)).fetchone()
                params = json.loads(saved["params"])
                trace = params["provenance"]
                receipt = trace["batch"]
                if index in (1,2):
                    check(receipt["source"]["job"]==jobs[index-1] and
                          receipt["source"]["action"]==("retry" if index==1 else "copy"), "Lost provenance")
                check(params["workspace"]["range"]==[400,600] and
                      params["preparation"]["workspace"]["range"]==[380,630] and trace["parent"] and
                      receipt["job"]==jobs[index] and len(receipt["proof_sha256"])==64, "Wrong scope")
                delta = {a:0,b:3,c:7}[row["asset"]]
                check([q["x"] for q in json.loads(saved["data"])["rows"]]==[450+delta,550+delta],
                      "Unexpected peak positions")
        results = list(db.execute("SELECT * FROM results"))
        check(len(results)==14 and all(sha(v["data"].encode())==json.loads(v["params"])["provenance"]["output_sha256"]
                                      for v in results), "Unexpected result or output digest")
    return dict(report, jobs=jobs, originals=seed["checks"], checked_actions=actions, records=len(results),
                ranges_nm=[[380,630],[400,600]], images={p.name:observe.digest(p) for p in folder.glob("*.png")})


def main():
    if os.name!="nt" or Path.cwd()!=ROOT or BUILD.resolve()!=BUILD:
        raise ValueError("Run at desktop root on Windows")
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=CASES, action="append")
    parser.add_argument("--expert", action="store_true")
    args=parser.parse_args()
    stage=Path(tempfile.mkdtemp(prefix="observe52-batch-", dir=BUILD))
    print(stage, flush=True)
    prepare(stage, DRIVER.replace("          case 'home':", EXTRA+"          case 'home':"), expert=args.expert)
    for name in dict.fromkeys(args.case or (["studioBatch1366"] if args.expert else CASES)):
        folder = stage/name
        folder.mkdir()
        label = "Observe52-" + uuid4().hex
        cmd = [sys.executable, "-B", "-X", "utf8", str(Path(__file__).resolve()), "--child", label, name]
        code = _private_child(label, folder, observe.environment(folder), cmd)
        if code or not (folder/"child.log").read_bytes().startswith(b"PRIVATE DESKTOP VERIFIED"):
            raise RuntimeError("Batch trial failed",name,code)
        facts=verify(folder)
        observe.save(folder/"facts.json",facts)
        print(name,facts["frames"],"frames verified",flush=True)


if __name__=="__main__":
    if len(sys.argv)==4 and sys.argv[1]=="--child":
        child(*sys.argv[2:])
    else:
        main()

