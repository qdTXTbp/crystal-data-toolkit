"""Run from desktop with python -B tests/verify_v41_migration.py.

Only the pinned release's Python modules are copied to a new test directory.
There is no checkout, installation, network operation or read of the live store.
"""
from contextlib import closing
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

DESKTOP = Path(__file__).resolve().parents[1]
PIN = "174742fb739e8c6ff7697f7de9d303f58ef6770f"

FIXTURE = """
from pathlib import Path
from workbench import archive,batches,tutorial,outputs,publication,store
root=Path.cwd()
assert Path(store.__file__).resolve().parent == root/"workbench"
db=store.Projects(root/"source.db")
contexts=[tutorial.create(db,kind) for kind in ("raman","xrd","gem")]
project=contexts[0]["project"]
source=contexts[0]["result"]
template=batches.handle(db,dict(project=project,action="save",result=source,
                               title="拉曼 · 464 cm⁻¹ · Å · μm · 2θ",publication=dict(width=120,dpi=600)))
job=batches.handle(db,dict(project=project,action="create",template=template["id"],
                            assets=[contexts[0]["asset"]]))
batches.handle(db,dict(project=project,action="step",job=job["id"]))
record=db.result(project,source)
raw=publication.build(record,"Synthetic v4.1",dict(width=85))
out=root/"拉曼-教学_v41.zip"
out.write_bytes(raw)
outputs.register(db,project,"publication",out,[(source,None)],raw)
path=Path(archive.backup(db,root)["path"])
path.rename(root/"source.crystalbackup")
"""


def check(ok, message):
    if not ok:
        raise AssertionError(message)


def extract(root):
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=DESKTOP)
    rev = git("rev-parse", "v4.1^{commit}").decode().strip()
    check(rev == PIN, "The local v4.1 tag does not match the recorded release.")
    names = git("ls-tree","-r","--name-only",PIN,"--",".").decode().splitlines()
    files = [n for n in names if re.fullmatch(r"(?:(?:workbench|core)/)?[a-zA-Z_0-9]+\.py",n)]
    check("workbench/archive.py" in files, "Wrong source directory")
    with ZipFile(io.BytesIO(git("archive","--format=zip",PIN,"--",*files))) as bundle:
        for name in files:
            path=root/name
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(bundle.read(name))
    subprocess.run([sys.executable,"-B","-s","-c",FIXTURE],cwd=root,check=True,timeout=120)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def contents(path,tables):
    db=sqlite3.connect(path.as_uri()+"?mode=ro",uri=True)
    try:
        return {name:db.execute(f"SELECT * FROM {name} ORDER BY rowid").fetchall() for name in tables}
    finally:
        db.close()


def check_interruption(root,source,original):
    from workbench import archive, outputs, store
    path=root/"中断演练"/"projects.sqlite3"
    path.parent.mkdir()
    shutil.copyfile(source,path)
    before=digest(path)
    with patch.object(outputs,"init",side_effect=OSError("injected near end")):
        try:
            store.Projects(path)
        except OSError as exc:
            check(str(exc)=="injected near end","Unexpected failure")
        else:
            raise AssertionError("Missing interruption")
    check(digest(path)==before,"Interrupted migration modified the original database")
    check(not list(path.parent.glob("*.partial")),"Migration left a partial copy")
    saved,=path.parent.glob("*.bak")
    check(contents(saved,archive.V3_TABLES)==original,"Backup differs after interruption")
    store.Projects(path)
    check(contents(path,archive.V3_TABLES)==original,"Retry lost rows")
    check(contents(path,archive.TABLES).keys()==set(archive.TABLES),"Retry did not finish schema")
    print("Interrupted schema, rollback, retained backup and retry PASS")


def check_bad_input(root,source,backup):
    from workbench import archive,store
    path=root/"受损原件"/"projects.sqlite3"
    path.parent.mkdir()
    shutil.copyfile(source,path)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("UPDATE assets SET content=zeroblob(size) WHERE rowid=(SELECT min(rowid) FROM assets)")
    before=digest(path)
    try:
        store.Projects(path)
    except ValueError as exc:
        check("原件" in str(exc),"Wrong integrity failure")
    else:
        raise AssertionError("Corrupt original accepted during migration")
    check(digest(path)==before and not list(path.parent.glob("*.partial")) and
          not list(path.parent.glob("*.bak")),"Corruption left a misleading backup or modified source")
    failures=root/"失败恢复"
    failures.mkdir()
    for case in ("missing","invalid","digest","truncated"):
        bad=root/(case+".crystalbackup")
        if case=="truncated":
            bad.write_bytes(backup.read_bytes()[:-20])
        else:
            with ZipFile(backup) as src, ZipFile(bad,"x") as dst:
                for name in src.namelist():
                    if case=="missing" and name=="tutorials.jsonl":
                        continue
                    data=src.read(name)
                    if name=="manifest.json":
                        meta=json.loads(data)
                        if case=="invalid":
                            meta["schema"]=True
                        if case=="digest":
                            meta["tables"]["tutorials"]["sha256"]="0"*64
                        data=json.dumps(meta).encode()
                    dst.writestr(name,data)
        try:
            archive.restore(bad,failures)
        except ValueError:
            pass
        else:
            raise AssertionError("Failed to reject "+case)
        check(not list((failures/"恢复副本").glob("*")),"Failed restore exposed an empty copy")
    for name in ("projects.sqlite3","projects.partial"):
        target=root/("保留已有-"+name)
        prior=target/"项目"/name
        prior.parent.mkdir(parents=True)
        prior.write_bytes(b"preexisting")
        with ZipFile(backup) as src:
            try:
                archive.restore_data(src,target)
            except (ValueError,FileExistsError):
                pass
            else:
                raise AssertionError("Restore reused "+name)
        check(prior.read_bytes()==b"preexisting","Restore modified "+name)
    print("Corrupt original, 4 rejected archive variants and 2 target collisions PASS")


def run(root):
    for key in ("TMP","TEMP","CRYSTAL_DATA_ROOT","MPLCONFIGDIR","LOCALAPPDATA","APPDATA"):
        os.environ[key]=str(root)
    os.environ.pop("CRYSTAL_PROJECT_DB",None)
    os.environ.pop("PYTHONPATH",None)
    os.environ["PYTHONUTF8"]="1"
    os.environ["MPLBACKEND"]="Agg"
    extract(root)
    sys.path.insert(0,str(DESKTOP))
    from workbench import archive, batches, outputs, publication, store
    check(Path(store.__file__).resolve().parent == DESKTOP/"workbench","Current reader not loaded")
    source=root/"source.db"
    backup=root/"source.crystalbackup"
    immutable={p:digest(p) for p in (source,backup,root/"拉曼-教学_v41.zip")}
    with ZipFile(backup) as z:
        manifest=json.loads(z.read("manifest.json"))
        check(manifest["schema"]==3 and set(manifest["tables"])==set(archive.V3_TABLES),"Wrong backup schema")
    original=contents(source,archive.V3_TABLES)
    check(all(original.values()),"One or more old table fixtures are empty")
    check(original["method_templates"][0][1]=="拉曼 · 464 cm⁻¹ · Å · μm · 2θ","Unicode title changed")
    check_interruption(root,source,original)
    check_bad_input(root,source,backup)
    live=root/"升级副本 Ω"/"项目"/"projects.sqlite3"
    live.parent.mkdir(parents=True)
    shutil.copyfile(source,live)
    restored=Path(archive.restore(backup,root)["path"])/"项目"/"projects.sqlite3"
    for path in (live,restored):
        db=store.Projects(path)
        check(contents(path,archive.V3_TABLES)==original,"Legacy rows changed")
        if path==live:
            candidates=list(path.parent.glob("*.pre-v44-*.bak"))
            check(len(candidates)==1 and contents(candidates[0],archive.V3_TABLES)==original,"Pre-upgrade copy changed")
            store.Projects(path)
            check(len(list(path.parent.glob("*.pre-v44-*.bak")))==1,"Repeated schema backup")
        count=0
        for item in db.list():
            project=item["id"]
            files=db.overview(project)
            for a in files["assets"]:
                store.input_record(db.asset(project,a["id"]))
            for r in files["results"]:
                result=db.result(project,r["id"])
                proof=result["params"]["provenance"]
                check(proof["output_sha256"]==hashlib.sha256(store.pack(result["data"]).encode()).hexdigest(),
                      "Historical result checksum mismatch")
                count+=1
            for output in outputs.history(db,project)["items"]:
                key=output["results"][0]["result"]
                info=outputs.inspect(db,project,output["id"],root,key)
                check(info["status"]=="verified" and info.get("image"),"External publication verification failed")
                image=publication.build(db.result(project,key),"v4.1",{},preview=True)
                check(image.startswith(b"\x89PNG"),"Preview failed")
        template=original["method_templates"][0][0]
        context=next(r for r in db.list() if "拉曼" in r["name"])
        project=context["id"]
        preview=batches.describe(db,project,template)
        check(not preview["items"][0]["reason"] and preview["spec"]["publication"]["width"]==120
              and preview["spec"]["publication"]["dpi"]==600,"Legacy template mismatch")
        args=dict(project=project,template=template,assets=[preview["items"][0]["id"]])
        job=batches.handle(db,dict(args,action="create"))
        done=batches.handle(db,dict(action="step",project=project,job=job["id"]))
        check(done["items"][0]["status"]=="done","Migrated template execution failed")
        after=contents(path,archive.V3_TABLES)
        for name,rows in original.items():
            check(after[name][:len(rows)]==rows,"Historic entries changed on template replay")
        snapshot=Path(archive.backup(db,root)["path"])
        copied=Path(archive.restore(snapshot,root)["path"])/"项目"/"projects.sqlite3"
        check(contents(copied,archive.TABLES)==contents(path,archive.TABLES),"Schema 8 roundtrip changed rows")
        before=digest(copied)
        store.Projects(copied)
        check(digest(copied)==before and not list(copied.parent.glob("*.bak")),"Reopen changed restored database")
        print("DB upgrade" if path==live else "schema 3 restore", "PASS",count,"historic results, schema 8 roundtrip PASS")
    check(all(digest(p)==h for p,h in immutable.items()),"Legacy inputs changed")
    print("v4.1",PIN,"PASS", {t:len(v) for t,v in original.items()})


if __name__=="__main__":
    with TemporaryDirectory(dir=DESKTOP/"tests",prefix="v41-") as folder:
        run(Path(folder))
