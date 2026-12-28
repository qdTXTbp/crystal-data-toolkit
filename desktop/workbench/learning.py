"""Local course progress. Exercises must reference the designated teaching project."""
from hashlib import sha256
from threading import Lock

from . import tutorial
from .lessons import BY_KEY, LABS
from datetime import datetime,timezone
from .store import pack,input_record

_START=Lock()


def now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def index(store):
    with store.connect() as db:
        progress={r["lesson"]:dict(r) for r in db.execute("SELECT * FROM learning ORDER BY rowid")}
    from .handbook import CHAPTERS
    return dict(chapters=CHAPTERS,lessons=[{k:v for k,v in lab.items() if k not in ("correct","why")} for lab in LABS],
                progress=progress)


def state(store,key):
    with store.connect() as db:
        row=db.execute("""SELECT l.*, t.kind,t.result AS original FROM learning l
            JOIN tutorials t ON t.project=l.project WHERE l.lesson=?""",(key,)).fetchone()
    if not row or row["kind"]!=BY_KEY[key]["kind"]:
        raise ValueError("请从学习中心开始本课。")
    result=dict(row)
    if key=="jasco_beams":
        from .jasco_lab import sources
        result["jasco_assets"] = sources(store, result["project"])
    if key=="quantitation":
        from .quantitation_lab import sources
        result["quantitation_assets"] = sources(store, result["project"])
    if key=="methods":
        with store.connect() as db:
            seed=db.execute("""SELECT id FROM results WHERE project=? AND asset=?
                               AND operation='preprocess' ORDER BY rowid LIMIT 1""",
                            (result["project"],result["asset"])).fetchone()
        if not seed:
            raise ValueError("教学预处理记录缺失，请检查备份。")
        result["original"]=seed["id"]
    if key=="series_flow":
        from .series_lab import spec
        result["spec"]=spec()
    if key=="review_fit":
        result["spec"]=dict(schema=1,kind="raman",channel=0,nodes=[
            {"op":"quality","from":"source","options":{}},
            {"op":"preprocess","from":"quality","options":{"baseline":"linear"}},
            {"op":"peaks","from":"preprocess","options":{}},
            {"op":"fit","from":"peaks","options":{"shape":"gaussian","max_peaks":2,"background":"none"}}])
    if key in ("micrometer","optical"):
        with store.connect() as db:
            original=db.execute("""SELECT id FROM results WHERE project=? AND asset=? AND operation=?
                                ORDER BY rowid LIMIT 1""",(result["project"],result["asset"],
                                "gem" if key=="micrometer" else "absorption")).fetchone()
        if original is None:
            raise ValueError("教学原始结果缺失，请检查备份。")
        result["original"]=original["id"]
    return result


def start(store,lab):
    key,kind=lab["key"],lab["kind"]
    with _START:
        with store.connect() as db:
            found=db.execute("SELECT 1 FROM learning WHERE lesson=?",(key,)).fetchone()
            group=db.execute("""SELECT l.project FROM learning l JOIN tutorials t ON t.project=l.project
                WHERE t.kind=? ORDER BY l.rowid DESC LIMIT 1""",(kind,)).fetchone()
        if found:
            with store.connect() as db:
                db.execute("UPDATE learning SET updated=? WHERE lesson=?",(now(),key))
            return state(store,key)
        guide=tutorial.progress(store,group["project"]) if group else tutorial.create(store,kind)
        project=guide["project"]
        asset=guide["asset"]
        if key in ("diamond_counts","displacements"):
            from .research_labs import start as start_research
            asset = start_research(store,project,key)
        if key=="jasco_beams":
            from .jasco_lab import create
            asset = create(store, project)
        if key=="series_flow":
            from .series_lab import create
            asset = create(store, project)
        if key=="quantitation":
            from .quantitation_lab import create
            asset = create(store, project)
        if key=="ticks":
            asset=store.result(project,guide["result"])["params"]["measured"]
        elif key=="group":
            ids=[store.import_file(project,label,"raman",raw,conditions={
                "point":f"P{i}","intensity_unit":"counts","laser_nm":532})["id"]
                for i,(label,raw) in enumerate(tutorial.group_samples(),1)]
            asset=ids[0]
        elif key=="paired":
            asset=tutorial.paired(store,project)
        elif key=="neutral":
            asset=store.import_file(project,"中性滤光片.csv","uvvis",tutorial.neutral_filter(),
                    conditions={"point":"P3","path_mm":1,"intensity_unit":"%T"})["id"]
        elif key in ("micrometer","optical"):
            asset=tutorial.gem_exercise(store,project,key)
        elif key=="width":
            filename="合成样品峰宽.csv"
            asset=store.import_file(project,filename,"table",tutorial.width_tables()[filename])["id"]
        elif key=="identifier":
            asset=store.import_file(project,"编号练习.csv","table",
                                    "编号,强度\n0032,10\n32,85\n0007,11\n".encode())["id"]
        elif key=="methods":
            # A distinct teaching asset keeps prior experiments out of the picker.
            raw=store.asset(project,asset)["content"]
            asset=store.import_file(project,"归一化练习.csv","raman",
                    b"Shift,Signal\n"+raw.split(b"\n",1)[1],
                    conditions={"intensity_unit":"a.u.","point":"P1","laser_nm":532})["id"]
            for mode in ("none","max"):
                store.calculate(project,asset,"preprocess",dict(baseline="linear",normalize=mode))
        elif key=="worksheet":
            asset=store.import_file(project,"练习数据表.csv","table",
                                    "位移,强度\n460,10\n464,85\n468,11\n".encode())["id"]
        elif key=="map":
            lines=["X,Y,shift,counts"]
            for y in range(3):
                for x in range(3):
                    for t in range(460,469):
                        value=5+(1+x+3*y)*(4-abs(t-464))
                        lines.append(f"{x},{y},{t},{value}")
            asset=store.import_file(project,"合成面扫描.csv","table","\n".join(lines).encode())["id"]
        with store.connect() as db:
            db.execute("INSERT OR IGNORE INTO learning(lesson,project,asset,updated) VALUES(?,?,?,?)",
                       (key,project,asset,now()))
    return state(store,key)


def verified_report(store,project,record,folder):
    import json
    from zipfile import ZipFile, BadZipFile
    from . import outputs
    proof=record["params"]["provenance"]
    if (not folder or record["operation"]!="peaks" or not proof.get("workflow")
            or not all(any(abs(r["x"]-p)<=1 for r in record["data"]["rows"]) for p in (464,608))):
        return False
    with store.connect() as db:
        rows=db.execute("""SELECT o.id FROM outputs o JOIN output_results r ON r.output=o.id
           WHERE o.project=? AND o.kind='batch' AND r.result=? ORDER BY o.rowid DESC""",
           (project,record["id"])).fetchall()
    for row in rows:
        info=outputs.inspect(store,project,row["id"],folder)
        if info["status"]!="verified":
            continue
        try:
            with ZipFile(info["path"]) as package:
                manifest=json.loads(package.read("workflow.json"))
                if (manifest.get("single") and manifest["id"]==proof["workflow"]["run"]
                        and manifest["settings"]["kind"]=="experiment"
                        and manifest["settings"]["operation"]=="peaks"
                        and manifest["items"][0]["results"]["peaks"]==record["id"]
                        and all(sha256(package.read("report."+k)).hexdigest()==manifest["reports"][k]
                                for k in ("html","pdf"))):
                    return True
        except (OSError,BadZipFile,KeyError,ValueError):
            continue
    return False


def verified_copy(context,record,folder,key):
    import json
    import re
    import sqlite3
    from contextlib import closing
    if (not folder or not isinstance(key,str) or not re.fullmatch("[0-9a-f]{12}",key)
            or record["id"]!=context["original"]):
        return False
    path=folder.parent/"恢复副本"/key/"项目"/"projects.sqlite3"
    if not path.is_file() or not path.resolve().is_relative_to(folder.parent.resolve()):
        return False
    try:
        with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)) as db:
            row=db.execute("""SELECT a.content,a.sha256,r.data,r.params FROM results r
                JOIN assets a ON a.id=r.asset AND a.project=r.project
                JOIN learning l ON l.project=r.project AND l.asset=r.asset
                WHERE l.lesson='protect' AND r.id=? AND a.id=? AND r.project=?""",
                (record["id"],context["asset"],context["project"])).fetchone()
            proof=record["params"]["provenance"]
            return bool(row and sha256(row[0]).hexdigest()==row[1]==proof["inputs"][0]["sha256"]
                        and sha256(row[2].encode()).hexdigest()==proof["output_sha256"]
                        and json.loads(row[3])==record["params"])
    except (sqlite3.Error,ValueError,OSError):
        return False


def valid(store,lab,context,record,folder=None,copy=None):
    project=context["project"]
    key=lab["key"]
    op=record["operation"]
    params=record["params"]
    data=record["data"]
    rows=data.get("rows",[])
    trace=params["provenance"]
    if (record["project"]!=project or
            trace["output_sha256"]!=sha256(pack(data).encode()).hexdigest()):
        raise ValueError("练习结果或项目校验失败。")
    if key=="protect":
        return verified_copy(context,record,folder,copy)
    if key=="print":
        return record["id"]==context["original"] and tutorial.progress(store,project)["exported"]
    if record["id"]==context["original"]:
        return False
    if key=="replay":
        src=store.result(project,context["original"])
        return (trace.get("parent")==src["id"] and op==src["operation"] and
                trace["output_sha256"]==src["params"]["provenance"]["output_sha256"])
    if key=="report":
        return record["asset"]==context["asset"] and verified_report(store,project,record,folder)
    if key=="group":
        if op!="peaks" or record["asset"]!=context["asset"] or not trace.get("workflow"):
            return False
        from . import workflows, workflow_groups
        with store.connect() as db:
            run=workflows.read(db,project,trace["workflow"]["run"])
            if not run["state"].get("group"):
                return False
            group=workflow_groups.status(db,workflow_groups.read(db,project,run["state"]["group"]))
        rows=group["items"]
        if (len(rows)!=2 or any(r["project"]!=project for r in rows)
                or rows[0]["results"].get("peaks")!=record["id"]
                or [r["sha256"] for r in rows]!=[sha256(raw).hexdigest() for _,raw in tutorial.group_samples()]):
            return False
        spec=workflow_groups.settings(group,dict(operation="peaks",confirmed=True,window=[460,470]))
        result=workflow_groups.summarize(store,group,spec)
        return result["n"]==2 and abs(result["mean"]-465)<.1
    if key=="jasco_beams":
        from .jasco_lab import verify
        return verify(store,context,record)
    if key=="series_flow":
        from .series_lab import verify
        return verify(store,context,record)
    if key=="review_fit":
        proof=params.get("reviewed_peaks") or {}
        flow=trace.get("workflow") or {}
        if (op!="fit" or record["asset"]!=context["asset"] or not flow.get("run")
                or not proof.get("result") or len(proof.get("ids",[]))!=2 or not proof.get("preparation")):
            return False
        source=store.result(project,proof["result"])
        upstream=store.result(project,proof["preparation"])
        peaks=source["data"]["rows"]
        selected=[v for v in peaks if v["peak_id"] in proof["ids"]]
        return (len(rows)==len(selected)==2 and source["operation"]=="peaks"
                and upstream["operation"]=="preprocess" and upstream["params"]["baseline"]=="linear"
                and all(v["asset"]==record["asset"] and
                        v["params"]["provenance"].get("workflow",{}).get("run")==flow["run"]
                        for v in (source,upstream))
                and proof["output_sha256"]==sha256(pack(source["data"]).encode()).hexdigest()
                and all(any(abs(r["center"]-pos)<=2 for r in rows) and
                        any(abs(s["x"]-pos)<=2 for s in selected) for pos in (464,608)))
    if key in ("flow","assist"):
        if key=="assist" and (params.get("threshold")!=9 or params.get("distance")!=12 or params.get("channel")!=0):
            return False
        if (op!="peaks" or record["asset"]!=context["asset"] or not trace.get("workflow")
                or not trace.get("parent")):
            return False
        upstream=store.result(project,trace["parent"])
        return (upstream["operation"]=="preprocess" and upstream["asset"]==record["asset"]
                and upstream["params"]["baseline"]=="linear"
                and upstream["params"]["provenance"].get("workflow",{}).get("run")==trace["workflow"]["run"]
                and all(any(abs(row["x"]-pos)<=1 for row in rows) for pos in (464,608)))
    if op!=lab["method"]:
        return False
    if key not in ("worksheet","identifier","fieldbook","spread") and record["asset"]!=context["asset"]:
        return False
    if key in ("diamond_counts","displacements"):
        from .research_labs import verify
        return verify(key,params,data)
    if key=="quantitation":
        from .quantitation_lab import verify
        return verify(store, context, record)
    if key=="plugin":
        from .extension_contract import EXAMPLES,checksum
        from .analysis import selected_series
        asset=store.asset(project,context["asset"])
        xs,ys,_,_=selected_series(asset,{"channel":0})
        top=max(ys)
        return (params.get("digest")==checksum(next(s for s in EXAMPLES if s["id"]=="demo.relative"))
                and params.get("channel")==0 and len(rows)==len(xs) and top>0
                and input_record(asset)["sha256"]==trace["inputs"][0]["sha256"]
                and all(r["X"]==x and abs(r["Y"]-y/top)<1e-12 for r,x,y in zip(rows,xs,ys)))
    if key=="twins":
        return params.get("baseline")=="linear" and all(
            any(abs(r["x"]-p)<=1 for r in rows) for p in (464,608))
    if key=="baseline":
        return trace.get("parent")==context["original"] and len(data["baseline_counts"])>=3
    if key=="identifier":
        source=input_record(store.asset(project,context["asset"]))
        return (params.get("source_asset")==context["asset"] and params["source_sha256"]==source["sha256"]
                and params["header"] and len(rows)==3
                and all(len(r)==2 and list(r.values())[0]==code and str(list(r.values())[1]) in (v,v+".0")
                        for r,code,v in zip(rows,("S-0032","S-32","S-0007"),("10","85","11"))))
    if key=="methods":
        profiles=data.get("spectral_stats",{}).get("profiles",[])
        return (params.get("mode")=="methods" and params.get("display")=="shape"
                and params.get("channel")==0 and len(profiles)==2
                and {v["settings"]["normalize"] for v in profiles}=={"none","max"}
                and all(v["settings"]["baseline"]=="linear" for v in profiles)
                and context["original"] in [ref["id"] for ref in params["versions"]])
    if key=="worksheet":
        source=input_record(store.asset(project,context["asset"]))
        return (params.get("source_asset")==context["asset"] and params["source_sha256"]==source["sha256"]
                and params["header"] and len(rows)==3 and len(rows[0])>1
                and str(list(rows[0].values())[1]) in ("12","12.0"))
    if key=="smooth":
        return params["smooth"]!="none" and params["derivative"]==0
    if key=="fit":
        return bool(data.get("residual")) and all(
            any(abs(r["center"]-p)<=2 for r in rows) for p in (464,608))
    if key=="paper":
        return params["sources"]==[context["original"]] and len(rows)>=2
    if key=="map":
        if len(rows)!=9 or not all(r["峰高"] is not None for r in rows):
            return False
        best=max(rows,key=lambda r:r["峰高"])
        return (params["technique"]=="raman" and params["metric"]=="height" and
                params["space"]=="μm" and params["unit"]=="counts" and params["lo"]==460
                and params["hi"]==468 and best["X"]==best["Y"]==2)
    if key=="unitcell":
        return abs(rows[0]["V_Å³"]-5.431**3)<.001
    if key=="plane":
        return (params["hkl"]==[1,1,1] and params["uvw"]==[1,-1,0] and params.get("wavelength")==1.5406
                and data["lattice"]["zone"]==0 and abs(data["lattice"]["two_theta"]-28.44)<.03)
    if key=="orbit":
        return (params.get("direction")=="001" and params.get("camera")==dict(yaw=90,pitch=0,roll=0,zoom=1)
                and data["projection"]["camera"]==params["camera"]
                and len(rows)==1 and abs(rows[0]["体积 (Å³)"]-5.431**3)<.001)
    if key=="neighbors":
        return (data["metrics"].get("几何配位数")==4 and
                abs(data["metrics"]["平均距离 (Å)"]-2.35)<.01 and params["element"]=="Si")
    if key=="residual":
        return (trace.get("parent")==context["original"] and params["grid"]=="measured"
                and params["scale_mode"]=="least_squares" and params["background"]=="none"
                and len(data["residual"]["x"])>=30)
    if key=="ticks":
        original=store.result(project,context["original"])
        return ([a["id"] for a in params["phases"]]==[original["asset"]]
                and params["instrument"]["zero"]==.08 and params["instrument"]["wavelength"]==1.5406
                and any(r["状态"]=="候选" for r in rows))
    if key=="paired":
        delta={r["指标"]:r["B − A"] for r in data["deltas"]}
        return (params["mode"]=="treatment" and len(rows)==4 and
                [v["原件"] for v in rows]==["联合前观察.json","联合后观察.json","联合前拉曼.csv","联合后拉曼.csv"]
                and all(v["测点"]=="P4" and v["测量方向"]=="平行" for v in rows)
                and delta.get("相对密度") is not None and abs(delta["相对密度"]-.02)<1e-9
                and data["observations"][0]["双折射实测值"]==0)
    if key=="neutral":
        c=data["colorimetry"]
        return (params["illuminant"]=="D65" and params["observer"]=="2" and params["range"]=="full"
                and params["unit"]=="percent" and params["path_mm"]==1
                and abs(c["xyz"][1]-50)<1e-6 and abs(c["lab"][0]-76.06926)<.0001
                and abs(c["xy"][0]-.31273)<.0001 and abs(c["xy"][1]-.32902)<.0001)
    if key=="micrometer":
        from math import dist
        def near(p,a,b):
            return any(dist(x,a)<8 and dist(y,b)<8 for x,y in (p,p[::-1]))
        cal=params["calibration"]
        return (cal["unit"]=="μm" and cal["length"]==100 and near(cal["points"],(100,340),(300,340))
                and any(item["kind"]=="length" and near(item["points"],(150,130),(390,130))
                    and abs(row["数值"]-120)<=5 for row,item in zip(rows,params["items"])))
    if key=="optical":
        return (params["source_result"]==context["original"] and params["baseline"]=="linear"
                and len(rows)==2 and all(r["峰位 (nm)"]==pos and abs(r["积分面积 (A · nm)"]-area)<.01
                for r,(pos,area) in zip(sorted(rows,key=lambda row:row["起点 (nm)"]),[(460,18),(620,15)])))
    if key=="width":
        wh=data["line_width"].get("wh") or {}
        return (params["mode"]=="column" and params["unit"]=="deg" and params["columns"]==[1,2,3]
                and params["instrument"]=="Demo" and params["standard"]=="S1"
                and params["shape"]=="gaussian" and params["wh_model"]=="quadratic"
                and params["wavelength"]==1.5406 and params["k"]==.9 and data["metrics"]["有效峰"]==8
                and abs((wh.get("size_nm") or 0)-80)<.01 and abs((wh.get("strain") or 0)-.002)<1e-6)
    if key=="fieldbook":
        fields={r["项目"]:r["观察值"] for r in rows}
        return (fields.get("测点")=="P1" and fields.get("测次")=="4" and
                fields.get("相对密度")==2.65 and bool(fields.get("密度测法")))
    if key=="spread":
        expected=store.result(project,context["original"])["params"]["items"]
        stats=data.get("statistics",[])
        return (params["field"]=="相对密度" and len(stats)==1 and stats[0]["有效 n"]==3
                and abs(stats[0]["均值"]-2.65)<1e-8 and abs(stats[0]["样本标准差"]-.01)<1e-8
                and {v["id"] for v in params["items"]}=={v["id"] for v in expected})
    return False


def handle(store,body,folder=None):
    action=body.get("action")
    if action=="catalog":
        return index(store)
    key=body.get("lesson")
    if not isinstance(key,str) or key not in BY_KEY:
        raise ValueError("课程不存在，请更新学习中心。")
    lab=BY_KEY[key]
    if action=="start":
        return start(store,lab)
    current=state(store,key)
    if action=="verify":
        rid=body.get("result")
        if not isinstance(rid,str):
            raise ValueError("请先完成本课练习，再检查结果。")
        record=store.result(current["project"],rid)
        ok=valid(store,lab,current,record,folder,body.get("copy"))
        if ok:
            with store.connect() as db:
                db.execute("UPDATE learning SET result=?,updated=? WHERE lesson=?",(rid,now(),key))
        return dict(ok=ok,feedback=("实操已通过。"+record["data"]["summary"] if ok else
                    "还差一步。请核对以下目标，再用本课工具生成新结果。"+lab["goal"]))
    if action=="answer":
        answer=body.get("answer")
        if type(answer) is not int or not 0<=answer<len(lab["answers"]):
            raise ValueError("请选择一个答案。")
        ok=answer==lab["correct"]
        if ok and current["result"]:
            with store.connect() as db:
                db.execute("UPDATE learning SET passed=1,updated=? WHERE lesson=?",(now(),key))
        return dict(ok=ok,passed=bool(ok and current["result"]),feedback=lab["why"])
    raise ValueError("未知的学习操作。")
