"""Offline v5.2.2 source-built fixture -> 5.2.3 recovery and rollback.

Run with python3.15 -I -B -X utf8 tests/verify_migration523.py. The only
accepted input library is built here, from a pinned release and teaching data.
Uses shared helpers from verify_v52_migration without replacing its entry point.
"""
from unittest.mock import patch
import importlib.util
import json
import os
from pathlib import Path
import shutil

import subprocess
import sys
import tempfile
from uuid import uuid4
from zipfile import ZipFile

SCRIPT = Path(__file__).resolve()
DESKTOP = SCRIPT.parents[1]
BUILD = DESKTOP / "flutter_ui" / "build"
PINS = {
    "v5.2.0": "f987ee5301650a0fbeb197b2d73b7782269700cb",
    "v5.2.1": "c6fd4d8e22682e1f06a1937523153b474128b118",
    "v5.2.2": "3d0806c55670d742479db633831300fff3d6b3a7",
}
TAG = sys.argv[2] if sys.argv[1:2]==["--tag"] and len(sys.argv)>2 else "v5.2.2"
if TAG not in PINS:
    raise SystemExit("Use a pinned 5.2 release")
PIN = PINS[TAG]
LOCAL = "local_research_jobs"
MARK = "SYNTHETIC-LOCAL-JOB-523"
OWNER = "verification-owner.txt"

# Reuse established relational checks and isolation without altering the old
# baseline lists, real data locations, or existing compatibility entry points.
module = importlib.util.spec_from_file_location("legacy_checks", SCRIPT.with_name("verify_v52_migration.py"))
old = importlib.util.module_from_spec(module)
module.loader.exec_module(old)
check, canonical, digest, files, DB = old.check, old.canonical, old.digest, old.files, old.DB


def guarded_root(root, token):
    check(root.resolve(strict=True) == root and root.parent == BUILD
          and root.name.startswith("migration52-523-") and len(token) == 32
          and (root / OWNER).is_file() and not (root / OWNER).is_symlink()
          and (root / OWNER).read_text("ascii") == token, "Scratch ownership mismatch")


def stage(root):
    old.PINS[TAG] = PIN
    info = old.stage(TAG, root)
    name = "红外-数据点表.dpt"
    raw = old.git("show", PIN + ":desktop/docs/示例工程/" + name)
    check(0 < len(raw) < 100000, "Unexpected IR exercise")
    data = root / "python" / "docs" / "示例工程"
    data.mkdir(parents=True)
    (data / name).write_bytes(raw)
    info["teaching_sha256"] = digest(raw)
    return info


def flow(db, project, action, run=None, **kwargs):
    from workbench import workflows
    if run:
        kwargs.update(run=run["id"], revision=run["revision"])
    return workflows.handle(db, dict(project=project, action=action, **kwargs))


def backups(db, root):
    from workbench import archive, project_package, protection
    backup = archive.backup(db, root)
    preview = project_package.preview(db, root, None)
    package = project_package.export(db, root, dict(project=None, review=preview["review"], confirmed=True))
    check(not package["unavailable"], "A teaching CSV is missing")
    point = protection.handle(db.path, root, dict(action="snapshot"))["id"]
    return dict(backup=Path(backup["path"]).relative_to(root).as_posix(),
                package=Path(package["path"]).relative_to(root).as_posix(), point=point)


def build_old(root):
    """Every call creating data below uses the pinned release modules."""
    from workbench import app, archive, batches, outputs, store, tutorial
    db = store.Projects(root / DB)
    raman = old.group_course(db)
    crystal, gem = (tutorial.create(db, kind) for kind in ("xrd", "gem"))
    evidence = dict(raman=raman, version=TAG)
    old.fixture_extras(db, root, raman, crystal, gem, evidence)
    p, a = raman["project"], raman["asset"]
    template = batches.handle(db, dict(project=p, action="save", result=raman["result"],
                                  title="教学 · 464 cm⁻¹ · 2θ · Å · μm", publication=dict(width=120, dpi=600)))
    evidence["template"] = template["id"]
    job = batches.handle(db, dict(project=p, action="create", template=template["id"], assets=[a]))
    check(batches.handle(db, dict(project=p, action="step", job=job["id"]))["items"][0]["status"] == "done",
          "5.2.2 batch failed")
    # A checkpoint with archived preprocessing is a real interrupted calculation,
    # not a fabricated JSON record. Keep an old schema-2 output branch attached.
    graph = dict(schema=2, kind="raman", channel=0, nodes=[
        {"op":"quality", "from":"source", "options":{}},
        {"op":"preprocess", "from":"quality", "options":{"baseline":"linear"}},
        {"op":"peaks", "from":"preprocess", "options":{}}],
        output=[{"op":"layout", "from":"peaks", "options":{"width":120,"dpi":600}},
                {"op":"report", "from":"layout", "options":{"kind":"experiment"}},
                {"op":"export", "from":"report", "options":{"formats":["html"]}}])
    recipe = flow(db, p, "save", title="未完成 · 预处理与寻峰", spec=graph)
    run = flow(db, p, "start", asset=a, template=recipe["id"])
    run = flow(db, p, "step", run)
    if run["state"]["done"]["quality"].get("warnings"):
        run = flow(db, p, "review", run)
    run = flow(db, p, "step", run)
    check(set(run["state"]["done"]) == {"quality", "preprocess"}, "Old checkpoint failed")
    run = flow(db, p, "pause", run)
    evidence["paused"] = dict(id=run["id"], revision=run["revision"], done=run["state"]["done"])
    output = root / "分析结果"
    output.mkdir()
    for exercise in (raman, crystal, gem):
        record = db.result(exercise["project"], exercise["result"])
        raw = app.csv_result(record["data"])
        doc = output / ("历史结果_" + record["operation"] + ".csv")
        doc.write_bytes(raw)
        outputs.register(db, exercise["project"], "csv", doc, [(record["id"], None)], raw)
    evidence.update(backups(db, root))
    evidence["tables"] = list(archive.TABLES)
    return evidence


def audit_library(root, info, *, database_only=False, current=False, paused=True):
    from workbench import batches, gem_library, learning, peak_library, store, workflow_groups, workflows
    db = store.Projects(root / DB)
    r = info["raman"]
    p = r["project"]
    meta = json.loads(db.asset(p, r["asset"])["metadata"])
    check(meta.get("axis")=="拉曼位移 (cm⁻¹)" and meta["conditions"]["intensity_unit"]=="a.u."
          and meta["conditions"]["laser_nm"]==532,"Raman units or excitation changed")
    ops = {}
    hashes = {}
    count = 0
    for project in db.list():
        proj = project["id"]
        overview = db.overview(proj)
        for item in overview["assets"]:
            asset = db.asset(proj, item["id"])
            check(len(asset["content"]) == asset["size"] and digest(asset["content"]) == asset["sha256"],
                  "Original data or SHA-256 changed")
            hashes[asset["id"]] = asset["sha256"]
            store.input_record(asset)
        for row in overview["results"]:
            result = db.result(proj, row["id"])
            data, op = result["data"], result["operation"]
            trace = result["params"]["provenance"]
            check(trace["output_sha256"] == digest(store.pack(data).encode()), "Historical result mismatch")
            ops[op] = ops.get(op, 0) + 1
            if op == "microscopy":
                check((data["rows"][0]["单位"],data["rows"][0]["数值"]) == ("μm",120), "Calibration changed")
            if op == "quantitation":
                from workbench import quantitation_lab
                context = dict(project=proj,quantitation_assets=quantitation_lab.sources(db,proj))
                check(quantitation_lab.verify(db,context,result), "Concentration, unit or QC changed")
            if op == "fit":
                check(abs(data["rows"][0]["center"]-464.) < .01, "Fit changed")
            if current and op in ("peaks","preprocess","fit"):
                from workbench.spectrum_workspace_view import restore
                page = restore(db, db.asset(proj, result["asset"]), result)
                check(page["result"] == result["id"], "Spectrum workspace lost the historical record")
                count += 1
    check([v["x"] for v in db.result(p,r["result"])["data"]["rows"]] == [464.,608.],
          "Raman peak table changed")
    style = batches.describe(db,p,info["template"])
    check(any(s["id"]==r["asset"] and not s["reason"] for s in style["items"]),
          "Template incompatible with teaching source")
    page = style["spec"]["publication"]
    check(page["width"] == 120 and page["dpi"] == 600, "Template publication size changed")
    old.verify_extras(db, root, info, database_only=database_only)
    check(learning.state(db, "group")["passed"], "Course not available")
    peak, = peak_library.handle(db,dict(action="list"))["items"]
    gem, = gem_library.handle(db,dict(action="list"))["items"]
    check(peak["entry"]["positions"]==[464,608] and gem["entry"]["ranges"]["density"]==[2.64,2.66],
          "Reference libraries changed")
    with db.connect() as conn:
        workflow_groups.verify_groups(conn)
        for record in conn.execute("SELECT * FROM workflow_runs"):
            state = workflows.read(conn,record["project"],record["id"])
            workflows.verify_state(conn,state,restoring=True)
        exports = conn.execute("SELECT * FROM outputs").fetchall()
        check(len(exports)==3,"Historical CSV links lost")
        for row in exports:
            path = root / "分析结果" / row["filename"]
            if database_only:
                check(not path.exists(), "Database-only archive injected external files")
            else:
                check(old.fingerprint(path)==row["sha256"], "A historical CSV differs")
        check((LOCAL in {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")})
              == current, "Unexpected local task table")
        if current:
            check(not conn.execute("SELECT 1 FROM local_research_jobs").fetchone(), "Imported a local job")
    if paused:
        run = flow(db, p, "status", run=info["paused"])
        check(run["state"].get("paused") and run["state"]["done"] == info["paused"]["done"]
              and run["revision"] == info["paused"]["revision"], "Interrupted workflow changed")
    return dict(files=len(hashes), roots=digest(canonical(hashes)), metadata=meta.get("conditions"),
                axis=meta.get("axis"), operations=ops, workspace=count)


def restore_routes(area, live, info, snapshots):
    from workbench import archive, project_package
    backup = live / snapshots["backup"]
    with ZipFile(backup) as bundle:
        doc = json.loads(bundle.read("manifest.json"))
        check(doc["schema"]==8 and set(doc["tables"])==set(info["tables"]), "Wrong backup schema")
        for table, meta in doc["tables"].items():
            raw = bundle.read(table + ".jsonl")
            check(digest(raw)==meta["sha256"] and len(raw.splitlines())==meta["count"],
                  "Invalid backup checksum or count")
    package = live / snapshots["package"]
    for path in (backup,package):
        with ZipFile(path) as bundle:
            check(all(not any(k in nm.lower() for k in ("gsas.json",LOCAL,".exe",".py",".bak"))
                      and MARK.encode() not in bundle.read(nm) for nm in bundle.namelist()),
                  "Trust state or local task included in exchange file")
    recovered = project_package.restore(package,area/"项目包")
    check(not recovered["unavailable"], "A package lost output data")
    return dict(backup=Path(archive.restore(backup,area/"样品库")["path"]),
                project=Path(recovered["path"]),snapshot=old.point_copy(live,snapshots["point"]))


def compare(route, destination, info, before, paused=True):
    old.compare_history(destination/DB,before)
    stable = old.fingerprint(destination/DB)
    summary = audit_library(destination,info,database_only=route=="backup",current=True,paused=paused)
    check(old.fingerprint(destination/DB)==stable, "Application read modified "+route)
    if paused:
        check({**summary,"workspace":0}==info["audit"], "Legacy data changed on "+route)
    return summary


def migration(root, source, info):
    from workbench import archive, store
    from server.routes_desktop import _component_manager
    check(list(archive.TABLES)==info["tables"] and LOCAL not in archive.TABLES, "Unexpected exchange tables")
    frozen = files(source)
    before = old.history(source/DB,info["tables"])
    check(all(before.values()),"At least one teaching table has no records")
    old.interrupted(root,source,before)
    old.backup_damage(root,source/info["backup"])
    live = root/"升级副本 Ω"
    shutil.copytree(source,live)
    check(files(live)==frozen,"Copy incomplete")
    db = store.Projects(live/DB)
    backups_before = tuple(db.path.parent.glob("*.bak"))
    check(len(backups_before)==1 and ".pre-v523-" in backups_before[0].name,
          "Expected one pre-upgrade backup")
    old.compare_history(backups_before[0],before)
    with old.read_db(backups_before[0]) as conn:
        check(not conn.execute("SELECT 1 FROM sqlite_master WHERE name=?",(LOCAL,)).fetchone(),
              "Pre-upgrade backup already contains local jobs")
    restored = restore_routes(root/"来自旧版",live,info,info)
    audits = {k:compare(k,path,info,before) for k,path in {"copy":live,**restored}.items()}
    check(tuple(db.path.parent.glob("*.bak"))==backups_before,"Read created another migration backup")
    check(not list(db.path.parent.glob("*.partial")),"Uncommitted migration")
    # Exercise both continuing a checkpoint and promoting the recipe to schema 3.
    r = info["raman"]
    p, a = r["project"],r["asset"]
    state = flow(db,p,"status",run=info["paused"])
    run = flow(db,p,"resume",state)
    if not run["state"].get("reviewed") and run["state"]["done"]["quality"].get("warnings"):
        run = flow(db,p,"review",run)
    run = flow(db,p,"step",run)
    done = run["state"]["done"]
    check(set(done)=={"quality","preprocess","peaks"} and all(done[k]==v for k,v in info["paused"]["done"].items()),
          "Resume repeated upstream work")
    graph = json.loads(canonical(run["flow"]["spec"]))
    check(graph["schema"]==2,"Expected original schema-2 recipe")
    graph["schema"] = 3
    for n in graph["nodes"]:
        n["id"] = n["op"]
    graph["nodes"].append({"id":"peaks__2","op":"peaks","from":"preprocess","options":{"distance":2}})
    graph["output"][0]["from"] = "peaks__2"
    recipe = flow(db,p,"save",title=run["flow"]["title"],base=run["template"],spec=graph)
    revised = flow(db,p,"revise",run,template=recipe["id"])
    check(revised["state"]["done"]==done,"Schema promotion dropped successful work")
    revised = flow(db,p,"step",revised)
    second = revised["state"]["done"]["peaks__2"]["id"]
    record = db.result(p,second)
    check(record["params"]["provenance"]["workflow"]["node"]=="peaks__2","Second result lost lineage")
    selected = old.replay(db,live,info)
    # The local task sentinel deliberately has no scientific payload or executable
    # content. Only the new machine-internal table may contain it.
    with db.connect() as conn:
        stamp = store.now()
        conn.execute("""INSERT INTO local_research_jobs
            (id,project,asset,created,updated,owner,status,percent,message,spec,snapshot)
            VALUES (?,?,?,?,?,?,?,?,?,?,?)""",(uuid4().hex,p,a,stamp,stamp,0,"cancelled",0,MARK,"{}","{}"))
    trust = _component_manager()
    check(trust.root==Path(os.environ["LOCALAPPDATA"])/"CrystalDataToolkit"/"Components",
          "Wrong machine-local component root")
    trust.root.mkdir(parents=True)
    trust.state.write_bytes(canonical(dict(schema=1,active={"id":"e"*64,"fingerprint":"a"*64,"slot":""},
                                             previous=None,owned=[],healthy=True)))
    check(trust._read()["active"],"Trust sentinel not prepared")
    trust_before = old.fingerprint(trust.state)
    # Simulate a look-alike settings file next to portable data. Neither the
    # package nor a restored project may gain a component association from it.
    stray = live/"CrystalDataToolkit"/"Components"/"gsas.json"
    stray.parent.mkdir(parents=True)
    stray.write_bytes(trust.state.read_bytes())
    after = old.history(db.path,info["tables"])
    for table in before:
        if table!="workflow_runs":
            check(after[table][:len(before[table])]==before[table],"Unexpected rewrite of "+table)
    check(len(after["results"])==len(before["results"])+4,"Unexpected recomputation count")
    newer = backups(db,live)
    restored_new = restore_routes(root/"来自新版",live,info,newer)
    from workbench import spectrum_workspace_view
    for k,path in restored_new.items():
        check(not list(path.rglob("gsas.json")), "Component permissions copied")
        alternate = root/"全新用户"/k
        alternate.mkdir(parents=True)
        with patch.dict(os.environ,{"LOCALAPPDATA":str(alternate),"CRYSTAL_DATA_ROOT":str(path)}):
            clean = _component_manager()
            check(clean.root == alternate/"CrystalDataToolkit"/"Components","Component path followed the project")
        check(clean._read()["active"] is None and not clean._read()["owned"],"Restored project trusted an engine")
        compare(k,path,info,after,paused=False)
        reopened = store.Projects(path/DB)
        interval = spectrum_workspace_view.restore(reopened,reopened.asset(p,a),reopened.result(p,selected))
        check(interval["range"]==[430,490] and len(interval["rows"])==1, "Recalculation lost its interval")
        check(flow(reopened,p,"status",revised)["state"]["done"]["peaks__2"]["id"]==second,
              "Restored workflow lost its second branch")
    check(old.fingerprint(trust.state)==trust_before,"Different local environment modified")
    check(files(source)==frozen, "Original 5.2.2 library changed")
    original, rollback = root/"完整回退",root/"自动备份回退"
    shutil.copytree(source,original)
    shutil.copytree(source,rollback)
    shutil.copyfile(backups_before[0],rollback/DB)
    return dict(tables={k:len(v) for k,v in before.items()},audit=audits["copy"], routes=list(audits),
                live_recovery=list(restored_new), before=digest(canonical(before)), after=digest(canonical(after)),
                fixture=digest(canonical(frozen)), rollback=digest(canonical(files(original))),
                result_count_after=len(after["results"]),backup=backups_before[0].name,
                resumed=True, local_job_excluded=True, machine_trust_excluded=True)


def worker(action, root, token):
    guarded_root(root,token)
    old.HERE = BUILD
    old.SAMPLE = root/"python"/"docs"/"示例工程"
    old.isolate(root, DESKTOP if action=="upgrade" else root/"python")
    source = root/"公开教学库"
    fixture = root/"旧版教学.json"
    if action=="create":
        info = build_old(source)
        info["audit"] = audit_library(source,info)
        fixture.write_bytes(canonical(info))
    elif action=="upgrade":
        report = migration(root,source,json.loads(fixture.read_bytes()))
        (root/"核验.json").write_bytes(canonical(report))
    elif action=="reopen":
        info = json.loads(fixture.read_bytes())
        for folder in (root/"完整回退",root/"自动备份回退"):
            before = files(folder)
            check(audit_library(folder,info)==info["audit"],"Rollback failed in "+TAG)
            check(files(folder)==before,"Rollback read changed the old database")
    else:
        raise ValueError("Unexpected verification mode")


def main():
    check(sys.dont_write_bytecode and sys.flags.isolated, "Please run with -I -B")
    check(Path(old.git("rev-parse","--show-toplevel").decode().strip()).resolve()==DESKTOP.parent
          and old.git("rev-parse","--show-prefix").strip()==b"desktop/","Wrong source tree")
    check(old.git("rev-parse",TAG+"^{commit}").decode().strip()==PIN,"Unexpected tag")
    check(BUILD.resolve()==BUILD, "Build directory is redirected")
    BUILD.mkdir(parents=True,exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix="migration52-523-",dir=BUILD))
    token = uuid4().hex
    (root/OWNER).write_text(token,encoding="ascii")
    try:
        guarded_root(root,token)
        meta = stage(root)
        # Empty synthetic user profile. No tokens, real databases or model credentials
        # are inherited by the release or candidate worker.
        profile = root/"模拟主机"
        profile.mkdir()
        env = {k:os.environ[k] for k in ("SystemRoot","WINDIR","ComSpec","PATH","PATHEXT","PROCESSOR_ARCHITECTURE",
                                           "NUMBER_OF_PROCESSORS","SYSTEMDRIVE") if k in os.environ}
        for name in ("HOME","USERPROFILE","APPDATA","LOCALAPPDATA","TEMP","TMP","TMPDIR"):
            env[name] = str(profile)
        for action in ("create","upgrade","reopen"):
            print(TAG,PIN[:10],action,flush=True)
            subprocess.run([sys.executable,"-I","-B","-X","utf8",str(SCRIPT),"--tag",TAG,action,str(root),token],
                           cwd=DESKTOP,env=env,check=True,timeout=240)
        result = json.loads((root/"核验.json").read_bytes())
        check(result["fixture"]==result["rollback"], "Complete rollback bytes differ")
        print(json.dumps({**meta,**result},ensure_ascii=False,sort_keys=True))
    finally:
        guarded_root(root,token)
        shutil.rmtree(root)
    print(f"PASS {TAG} -> 5.2.3 -> isolated {TAG}; scratch cleaned")


if __name__=="__main__":
    if sys.argv[1:2]==["--tag"] and len(sys.argv)>=3:
        del sys.argv[1:3]
    if len(sys.argv)==1:
        main()
    elif len(sys.argv)==4:
        worker(sys.argv[1],Path(sys.argv[2]),sys.argv[3])
    else:
        raise SystemExit("No external library or path arguments are supported.")
