"""Offline GSAS-II + portable recovery check with only the public two-phase exercise.

Run from desktop with explicit --python and --gsas-root pointing at the local
test engine. Does not install, link, download, or read an actual user library.
"""
import argparse
from contextlib import nullcontext
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from io import BytesIO
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT/"tests")]
from verify_refine523 import INSTRUMENT, STAGES, check
from workbench import archive, gsas_refine as core, outputs, project_package, research_jobs as jobs
from workbench.figure_proof import Proof
from workbench.store import Projects, pack

DATA = ROOT / "docs/示例工程/科研制图/精修"


def staged_worker(folder):
    """Simulate the frozen host's __file__ and run just the staged worker."""
    spec = (ROOT / "packaging/server.spec").read_text("utf-8")
    check('(os.path.join(ROOT, "workbench", "gsas_refine_worker.py"), "workbench")' in spec,
          "server.spec must ship the standalone worker beside frozen workbench modules")
    stage = folder / "测试 空格/CrystalDataToolkit/CrystalServer/_internal/workbench"
    stage.mkdir(parents=True)
    host_path = stage / "gsas_refine.py"
    shutil.copyfile(core.__file__, host_path)
    shutil.copyfile(core._WORKER, stage / core._WORKER.name)
    loader = spec_from_file_location("workbench._frozen_probe", host_path)
    probe = module_from_spec(loader)
    loader.loader.exec_module(probe)
    host_path.unlink()
    check(probe._WORKER == stage / core._WORKER.name and probe._WORKER.is_file(), "worker not staged")
    return probe


class OfflineLab:
    def __init__(self, folder, python=None, gsas_root=None):
        self.root = folder
        self.runtime = dict(python=python,root=gsas_root) if python else None

    def status(self):
        return dict(ready=bool(self.runtime))

    def computation(self):
        check(self.runtime, "must never run an engine during recovery")
        return nullcontext(self.runtime)


def run_job(store, folder, engine, body):
    module = staged_worker(folder)
    started = monotonic()
    timings = {}

    def act(action, **kwargs):
        return jobs.handle(store, engine, dict(action=action, project=body["project"],
                            asset=body["asset"], id=job, **kwargs))

    def await_state(expected, cancel_live=False):
        deadline = monotonic() + 180
        while (status := act("status"))["status"] in jobs._RUNNING:
            if monotonic() > deadline:
                act("cancel")
                raise TimeoutError("offline job timeout")
            if status["percent"] >= 10:
                timings.setdefault("cold_worker_seconds", round(monotonic()-started, 3))
                if cancel_live:
                    act("cancel")
                    cancel_live = False
            sleep(.04)
        check(status["status"] == expected, status)
        while job in jobs._LIVE and monotonic() < deadline:
            sleep(.02)
        check(job not in jobs._LIVE and not list((engine.root/"scratch").iterdir()),"worker still active")
        check(not store.overview(body["project"])["results"], "unreviewed result archived")
        return status

    with patch.object(core, "run", module.run):
        job = jobs.start(store, engine, body)["id"]
        await_state("review")
        timings["cold_review_seconds"] = round(monotonic()-started, 3)
        cold = act("review")
        check(act("discard")["status"] == "discarded", "discard failed")
        job = jobs.start(store, engine, body)["id"]
        await_state("cancelled", cancel_live=True)
        cancelled = job
        run_worker = module._run_worker

        def damaged_copy(scratch, *args):
            # Only the throwaway phase copy is truncated. The real engine
            # must report its failed import and the retry must recreate it.
            phase = (scratch/"p01.cif").resolve(strict=True)
            check(phase.parent.parent==(engine.root/"scratch").resolve(strict=True)
                  and phase.is_relative_to(folder), "unowned worker folder")
            phase.write_bytes(b"data_empty\n")
            return run_worker(scratch, *args)

        with patch.object(module, "_run_worker", damaged_copy):
            job = act("retry")["id"]
            broken = await_state("failed")
            check(broken["retry_of"] == cancelled and "物相" in broken["message"], broken)
        failed = job
        job = act("retry")["id"]
        check(await_state("review")["retry_of"] == failed, "retry history")
        store = Projects(store.path)
        engine = OfflineLab(folder/"未安装")
        view = act("review")
        check(abs(view["metrics"]["GSAS-II Rwp (%)"]-cold["metrics"]["GSAS-II Rwp (%)"]) < 1e-6,
              "retry did not reproduce the original result")
        result = act("archive", review_sha256=view["review_sha256"])["result"]
        check(act("archive", review_sha256=view["review_sha256"])["result"] == result,
              "duplicate archive")
        check(len(store.overview(body["project"])["results"]) == 1, "extra results archived")
    return store.result(body["project"], result),dict(timings,cancelled=True,failed_phase=True,retry=True)


def export_figures(store, record, folder):
    project, key = record["project"], record["id"]
    folder.mkdir(parents=True, exist_ok=True)
    ids = {}
    for kind, name in (("publication","双相精修.zip"),("report","样品报告.html")):
        request = dict(project=project, results=[key], kind=kind, action="preview")
        preview = Proof.open(store, request).render(True)
        check(preview["assets"] == 3, "all XRD/CIF sources must appear on the review page")
        final = Proof.open(store, dict(request,action="save",revision=preview["revision"]))
        payload = final.render(False)
        if kind == "publication":
            check(preview["image"].startswith("iVBOR"), "publication preview")
            with ZipFile(BytesIO(payload)) as package:
                check(json.loads(package.read("gsas-refinement.json")) == record["data"]["refinement"],
                      "archived fit changed")
                for file, digest in json.loads(package.read("manifest.json"))["sha256"].items():
                    check(sha256(package.read(file)).hexdigest() == digest, "publication checksum")
        else:
            html = payload.decode("utf-8")
            for match in (key,"GSAS-II","Rwp","data:image/png;base64,","Al.cif","Ni.cif","raw.csv",
                          record["params"]["provenance"]["review_sha256"]):
                check(match in html, "sample report missing " + match)
        path, entry = outputs.save_registered(store, project, kind, folder/name, final.links, payload)
        check(path.is_file(), "publication not saved")
        ids[entry] = kind
    return ids


def changed_backups(source, folder):
    """Change records and recompute transport checksums; receipt must detect it."""
    with ZipFile(source) as item:
        entries = {name:item.read(name) for name in item.namelist()}
    issues = ("phase-order","instrument","digest","residual","missing","version","retry","created")
    for issue in issues:
        row = json.loads(entries["results.jsonl"])
        params, data = json.loads(row["params"]), json.loads(row["data"])
        proof = params["provenance"]
        if issue == "phase-order":
            params["phases"].reverse()
        elif issue == "instrument":
            params["instrument"]["Zero"] += .1
        elif issue == "digest":
            proof["review_sha256"] = "0"*64
        elif issue == "residual":
            data["gsas_profile"][0][-1] = -100.
            row["data"] = pack(data)
            proof["output_sha256"] = sha256(row["data"].encode()).hexdigest()
        elif issue == "missing":
            del params["sigma_channel"]
        elif issue == "version":
            proof["version"] += 1
        elif issue == "retry":
            proof["retry_of"] = "1"*32
        elif issue == "created":
            row["created"] = "2000-01-01"
        row["params"] = pack(params)
        modified = (pack(row)+"\n").encode()
        manifest = json.loads(entries["manifest.json"])
        manifest["tables"]["results"]["sha256"] = sha256(modified).hexdigest()
        path = folder / f"{issue}.crystalbackup"
        with ZipFile(path,"x") as dest:
            for name, raw in entries.items():
                dest.writestr(name,{"results.jsonl":modified,"manifest.json":pack(manifest)}.get(name,raw))
        try:
            archive.restore(path, folder/"无效备份")
        except ValueError as exc:
            check("GSAS-II" in str(exc), "unexpected error " + str(exc))
        else:
            raise AssertionError("changed archive accepted: " + issue)
    check(not list((folder/"无效备份").rglob("*.sqlite3")), "damaged result committed")
    return len(issues)


def verify(folder, python, root):
    original = folder / "原库"
    store = Projects(original / "项目/projects.sqlite3")
    project = store.create("双相精修实验")["id"]

    def asset(name, kind):
        return store.import_file(project, name, kind, (DATA/name).read_bytes())["id"]

    body = dict(project=project, asset=asset("raw.csv","xrd"), options=dict(
        phases=[asset(n,"structure") for n in ("Al.cif","Ni.cif")], confirmed=True, channel=0,
        sigma_channel=1, weights="sigma", wavelength=1.5406, excluded_ranges=[[30.,32.]],
        instrument_confirmed=True, instrument=INSTRUMENT, stages=STAGES, cycles=5, background_terms=3))
    record, timings = run_job(store, folder, OfflineLab(folder/"实验室",python,root), body)
    check(len(record["data"]["gsas_profile"]) == 2201 and
          len(record["data"]["gsas_reflections"]) == 13, "unexpected exercise")
    old = export_figures(store,record,original / "分析结果")
    paths = [("备份", archive, Path(archive.backup(store,original)["path"]))]
    for name, scope in (("单样品",project),("全库",None)):
        preview = project_package.preview(store,original,scope)
        check(not preview["unavailable"], "missing local artifacts")
        package = project_package.export(store,original,dict(project=scope,confirmed=True,review=preview["review"]))
        paths.append((name,project_package,Path(package["path"])))
    with patch.object(core,"run",side_effect=AssertionError("must not refit")), \
         patch.object(core,"_WORKER",folder/"不存在的组件/worker.py"):
        for name, module, path in paths:
            with ZipFile(path) as archive_file:
                check("local_research_jobs.jsonl" not in archive_file.namelist(), "local job leaked")
                check(str(root).replace("\\","\\\\").encode() not in archive_file.read("results.jsonl"),
                      "engine path leaked")
            restored = Path(module.restore(path,folder/name)["path"])
            db = Projects(restored / "项目/projects.sqlite3")
            check(db.result(project,record["id"]) == record, "archived result changed")
            with db.connect() as conn:
                check(not conn.execute("SELECT 1 FROM local_research_jobs").fetchone(), "job migrated")
            for key, kind in old.items():
                result = outputs.inspect(db,project,key,restored/"分析结果",record["id"])
                check(result["status"] == ("missing" if module is archive else "verified"),
                      "documents are only carried by a project package")
                if kind=="publication" and module is project_package:
                    check(result["image"], "missing transported preview")
            export_figures(db,record,restored/"分析结果")
            try:
                jobs.start(db,OfflineLab(restored/"未安装"),body)
            except ValueError as exc:
                check("先安装" in str(exc), "expected an actionable component message")
            else:
                raise AssertionError("unexpected new refinement")
        rejected = changed_backups(paths[0][2],folder)
    check(store.result(project,record["id"]) == record, "original changed")
    return dict(timings, worker_stage=True, archives=3, exports=8, rejections=rejected,
                transport_files=4, offline_recovery=True, local_jobs_restored=0)


if __name__ == "__main__":
    check(Path.cwd() == ROOT, "run only from desktop")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--python", type=Path, required=True)
    cli.add_argument("--gsas-root", type=Path, required=True)
    args = cli.parse_args()
    with TemporaryDirectory(dir=ROOT/"flutter_ui/build",prefix="gsas-recovery523-") as tmp:
        print(json.dumps(verify(Path(tmp),args.python.resolve(strict=True),args.gsas_root.resolve(strict=True))))
