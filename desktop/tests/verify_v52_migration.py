"""Offline migration experiment. Run from desktop with python3.15 -B tests/verify_v52_migration.py.

No data-root or input-library options exist. Only pinned source modules and two named
teaching files are read. Each release runs in an isolated Python process on scratch copies.
"""
import argparse
from collections import Counter
from contextlib import chdir, closing
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from unittest.mock import patch
from uuid import uuid4
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
DESKTOP = HERE.parent
DB = Path("项目", "projects.sqlite3")
SAMPLE = DESKTOP / "docs" / "示例工程"
PACKAGE = SAMPLE / "科研工作台-合成示例-v50-8.crystalproject"
PACKAGE_SHA = "d725490bb2ed30abe0139c6dbd523b8d10f9150c3641308f479d945242282341"
PINS = {
    "v4.1": "174742fb739e8c6ff7697f7de9d303f58ef6770f",
    "v5.0": "9fbc6d27597769fe4cea653728cd52551db3cd5a",
    "v5.0.3": "67b3359c39ec173d9be75f37658e76f619dbcbb5",
    "v5.1.0": "a5451a37b5a8ec69f28e20dddeb79c7930307874",
}


def check(value, reason):
    if not value:
        raise AssertionError(reason)


def digest(raw):
    return sha256(raw).hexdigest()


def fingerprint(path):
    with path.open("rb") as source:
        return sha256_stream(source)


def sha256_stream(source):
    h = sha256()
    while block := source.read(1024 * 1024):
        h.update(block)
    return h.hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode()


def files(root):
    return {p.relative_to(root).as_posix(): fingerprint(p) for p in sorted(root.rglob("*")) if p.is_file()}


def git(*args):
    return subprocess.check_output(["git", *args], cwd=DESKTOP, timeout=60)


def stage(version, folder, baseline=None):
    """Load just the pinned Python surface, never import modules from an installed application."""
    pin = PINS[version]
    check(git("rev-parse", version + "^{commit}").decode().strip() == pin, "Unexpected tag " + version)
    paths = git("ls-tree", "-r", "--name-only", pin, "--", ".").decode().splitlines()
    modules = sorted(p for p in paths if re.fullmatch(r"(?:(?:workbench|core|server)/)?\w+\.py", p, re.ASCII))
    check({"workbench/archive.py", "workbench/store.py", "core/settings.py"} <= set(modules), "Wrong tree")
    src = folder / "python"
    hashes = {}
    with ZipFile(BytesIO(git("archive", "--format=zip", pin, "--", *modules))) as bundle:
        for name in modules:
            raw = bundle.read(name)
            if baseline is not None:
                candidate = (baseline / name).resolve(strict=True)
                check(candidate.is_relative_to(baseline), "Baseline link leaves source directory")
                supplied = candidate.read_bytes()
                check(supplied.replace(b"\r\n", b"\n") == raw.replace(b"\r\n", b"\n"),
                      "Baseline module differs from " + pin + " " + name)
                raw = supplied
            out = src / name
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(raw)
            hashes[name] = digest(raw.replace(b"\r\n", b"\n"))
    return dict(tag=version, commit=pin, modules=len(hashes), python_sha256=digest(canonical(hashes)),
                source="verified copy" if baseline is not None else "git archive")


def isolate(root, source):
    """Run before any product imports. Eliminate app settings, user databases and network access."""
    check(root.parent == HERE and root.name.startswith("migration52-"), "Invalid scratch directory")
    os.chdir(root)
    tempfile.tempdir = str(root)
    for key in list(os.environ):
        if key.startswith("CRYSTAL_") or key in {"PYTHONPATH", "PYTHONHOME"}:
            del os.environ[key]
    for key in ("TMP", "TEMP", "TMPDIR", "MPLCONFIGDIR", "XDG_CACHE_HOME", "CRYSTAL_DATA_ROOT"):
        os.environ[key] = str(root)
    os.environ.update(MPLBACKEND="Agg", CRYSTAL_PROJECT_DB=str(root / "unused.sqlite3"),
                      CRYSTAL_DESKTOP_LANG="zh", PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")
    sys.path.insert(0, str(source))

    def guard(event, args):
        if event in ("socket.connect", "socket.getaddrinfo", "socket.bind"):
            raise PermissionError("Network disabled in the migration harness")
        if event == "sqlite3.connect":
            name = str(args[0])
            path = Path.from_uri(name.split("?")[0]) if name.startswith("file:") else Path(name)
            if name != ":memory:" and not path.resolve().is_relative_to(root):
                raise PermissionError("Database access outside the migration sandbox")
        if event == "open" and isinstance(args[0], (str, bytes)):
            path = Path(os.fsdecode(args[0]))
            writing = args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC)
            private = path.name == "工具设置.ini" or "工具数据" in path.parts
            if (writing or private) and not path.resolve().is_relative_to(root):
                if path.resolve() != Path(os.devnull).resolve():
                    raise PermissionError("Unexpected data path outside the migration sandbox")
    sys.addaudithook(guard)
    from core import settings
    settings._settings_path = lambda: str(root / "sandbox.ini")
    settings.data_root = lambda *args, **kw: str(root)
    from workbench import store
    check(Path(store.__file__).resolve() == source / "workbench" / "store.py", "Wrong workbench module")
    check(Path(settings.__file__).resolve() == source / "core" / "settings.py", "Wrong settings module")


def fixture_extras(db, root, raman, crystal, gem, evidence):
    """These teaching routines and storage types first exist in the 5.x fixtures."""
    from workbench import documents, example_project, microscopy, quantitation_lab, tables, tutorial
    p, a = raman["project"], raman["asset"]
    example_project.raman_flow(db, raman, lambda: None)
    example_project.cell_pair(db, crystal)
    ir = db.import_file(p, "红外-数据点表.dpt", "ir", (SAMPLE / "红外-数据点表.dpt").read_bytes(),
                        conditions=dict(intensity_unit="a.u."))
    db.calculate(p, ir["id"], "peaks", dict(baseline="linear"))
    paper = db.import_file(p, "表格 Ω.csv", "table", b"x,y\n1,2\n2,3\n3,4\n")
    rows = [["x", "y"], ["1", "2"], ["2", "3"], ["3", "4"]]
    cols = [dict(role="X"), dict(role="Y")]
    source = tables.handle(db, dict(action="save", project=p, asset=paper["id"],
                                    sha256=db.asset(p, paper["id"])["sha256"],
                                    columns=cols, header=True, rows=rows))
    db.calculate(p, source["id"], "sheet_table", {})
    ref = dict(project=p, asset=source["id"])
    receipt = tables.handle(db, ref)
    draft = [*rows[:-1], ["3", "41"]]
    tables.handle(db, dict(ref, action="draft", sha256=receipt["sha256"], columns=cols, header=True, rows=draft))
    revision = tables.handle(db, dict(ref, paged=True))["revision"]
    sheet = dict(sha256=receipt["sha256"], revision=revision, rows=4, cols=2, r=3, c=1, endR=1, endC=0,
                 firstRow=1, firstCol=0, chart=True)
    state = dict(tabs=[dict(asset=a, result=None, view="source"),
                       dict(asset=a, result=raman["result"], view="plot")],
                 active=raman["result"], pinned=a, left=268, right=234, ratio=.63, treeRight=True,
                 hideInfo=True, closed=[dict(asset=source["id"], result=None, view="source")],
                 sheetViews={source["id"]: sheet})
    evidence.update(layout=documents.layout(db, db.overview(p), state),
                    sheet=dict(ref, revision=revision, rows=draft))
    preset = root / "个人预设" / "publication" / ("1" * 32 + ".json")
    preset.parent.mkdir(parents=True)
    preset.write_bytes(canonical(dict(title="合成图件 · 版宽", value=dict(width=120, dpi=600))))
    gp = gem["project"]
    tutorial.gem_exercise(db, gp, "transmission")
    target = tutorial.gem_exercise(db, gp, "micrometer")
    parent = next(r["id"] for r in db.overview(gp)["results"] if r["asset"] == target)
    photo = microscopy.photo(db.asset(gp, target))
    cal = dict(length=100, unit="μm", source="教学标尺", points=[[100, 340], [300, 340]])
    opts = dict(confirmed=True, photo_sha256=photo["photo_sha256"], calibration=cal,
                items=[dict(kind="length", points=[[150, 130], [390, 130]])])
    db.calculate(gp, target, "microscopy", opts, parent)
    qp = db.create("教学 · 外标定量")["id"]
    unknown = quantitation_lab.create(db, qp)
    samples = []
    for key, role, c in zip(quantitation_lab.sources(db, qp),
                            ("blank", "standard", "standard", "standard", "qc", "unknown"),
                            (None, 1, 3, 6, 4, None), strict=True):
        samples.append(dict(asset=key, role=role, **({"concentration": c} if c is not None else {})))
    params = dict(analyte="X", unit="mg/L", feature="height", signal="counts", lo=460, hi=468,
                  baseline="linear", channel=0, tolerance_pct=10, confirmed=True, samples=samples)
    db.calculate(qp, unknown, "quantitation", params)



def group_course(db):
    from workbench import gem_library, learning, peak_library, tutorial, workflow_groups, workflows
    context = learning.handle(db, dict(action="start", lesson="group"))
    p = context["project"]
    items = [dict(project=p, asset=v["id"]) for v in sorted(db.overview(p)["assets"], key=lambda v: v["name"])
             if v["name"].startswith("窗口对照")]
    spec = dict(schema=1, kind="raman", channel=0, nodes=[
        {"op": "quality", "from": "source", "options": {}},
        {"op": "peaks", "from": "quality", "options": {}}])
    template = workflows.handle(db, dict(action="save", title="迁移 · 双样品", spec=spec))
    group = workflow_groups.handle(db, dict(action="start", project=p, template=template["id"],
                                            asset=context["asset"], items=items))
    peaks = []
    for row in group["items"]:
        for _ in spec["nodes"]:
            row = workflow_groups.handle(db, dict(action="step", project=p, group=group["id"],
                                                  run=row["run"], revision=row["revision"]))
        peaks.append(row["results"]["peaks"])
    verified = learning.handle(db, dict(action="verify", lesson="group", result=peaks[0]))
    check(verified["ok"], "Legacy group exercise failed")
    answer = learning.handle(db, dict(action="answer", lesson="group", answer=learning.BY_KEY["group"]["correct"]))
    check(answer["passed"], "Legacy course progress not saved")
    base = dict(title="教学条目", conditions="同一测量条件", citation="仅供迁移演示")
    peak_library.handle(db, dict(action="save", entry=dict(base, kind="raman", positions=[464, 608])))
    gem_library.handle(db, dict(action="save", entry=dict(base, ranges=dict(density=[2.64, 2.66]))))
    return tutorial.progress(db, p, step=2)


def create(root, version):
    from workbench import archive, batches, outputs, publication, store, tutorial
    db = store.Projects(root / DB)
    raman = tutorial.create(db, "raman") if version == "v4.1" else group_course(db)
    crystal, gem = [tutorial.create(db, k) for k in ("xrd", "gem")]
    project, source = raman["project"], raman["result"]
    evidence = dict(raman=raman, version=version)
    if version != "v4.1":
        fixture_extras(db, root, raman, crystal, gem, evidence)
    template = batches.handle(db, dict(project=project, action="save", result=source,
                                       title="教学 · 464 cm⁻¹ · 2θ · Å · μm",
                                       publication=dict(width=120, dpi=600)))
    evidence["template"] = template["id"]
    job = batches.handle(db, dict(project=project, action="create", template=template["id"],
                                  assets=[raman["asset"]]))
    done = batches.handle(db, dict(project=project, action="step", job=job["id"]))
    check(done["items"][0]["status"] == "done", "Original batch failed")
    folder = root / "分析结果"
    folder.mkdir()
    for context in (raman, crystal, gem):
        p, key = context["project"], context["result"]
        record = db.result(p, key)
        raw = publication.build(record, "合成迁移 · " + version, dict(width=120, dpi=300))
        out = folder / ("教学图_" + record["operation"] + ".zip")
        with out.open("xb") as f:
            f.write(raw)
        outputs.register(db, p, "publication", out, [(key, None)], raw)
    backup = archive.backup(db, root)
    evidence["backup"] = Path(backup["path"]).relative_to(root).as_posix()
    if version != "v4.1":
        from workbench import project_package, protection
        review = project_package.preview(db, root, None)
        package = project_package.export(db, root, dict(project=None, review=review["review"], confirmed=True))
        check(not package["unavailable"], "Missing legacy output")
        evidence["package"] = Path(package["path"]).relative_to(root).as_posix()
        evidence["point"] = protection.handle(db.path, root, dict(action="snapshot"))["id"]
    return evidence


def read_db(path):
    return closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True))


def history(path, tables):
    """Canonical digest per row keeps BLOBs, NULLs, text and numbers distinct, even after restore."""
    out = {}
    with read_db(path) as db:
        check(db.execute("PRAGMA integrity_check").fetchone() == ("ok",), "SQLite integrity failure")
        check(not db.execute("PRAGMA foreign_key_check").fetchone(), "Dangling relationship")
        for name in tables:
            check(re.fullmatch("[a-z_]+", name), "Unexpected table")
            records = db.execute(f"SELECT * FROM {name} ORDER BY rowid")
            fields = [k[0] for k in records.description]
            out[name] = [digest(canonical([fields, [dict(blob=digest(x), size=len(x))
                                                    if isinstance(x, bytes) else x for x in row]]))
                         for row in records]
    return out


def compare_history(path, expected, *, append=False):
    after = history(path, expected)
    for table, before in expected.items():
        rows = after[table]
        check((rows[:len(before)] if append else rows) == before, f"Changed legacy {table} in {path.name}")


def verify_extras(db, root, evidence, *, database_only=False):
    from workbench import documents, tables
    p = evidence["raman"]["project"]
    state = documents.read(db, db.overview(p))
    if database_only:
        check(not state and not Path(str(db.path) + ".drafts").exists(), "Unexpected backup sidecar")
        check(not (root / "个人预设").exists(), "A database backup must not inject private presets")
        return
    check(all(state.get(k) == val for k, val in evidence["layout"].items()), "Layout changed")
    sheet = evidence["sheet"]
    ref = dict(project=p, asset=sheet["asset"])
    check(tables.handle(db, ref)["draft"]["rows"] == sheet["rows"], "Draft values changed")
    check(tables.handle(db, dict(ref, paged=True))["revision"] == sheet["revision"], "Stale sheet view")
    preset = root / "个人预设" / "publication" / ("1" * 32 + ".json")
    check(json.loads(preset.read_bytes()) == dict(title="合成图件 · 版宽", value=dict(width=120, dpi=600)),
          "Preset changed")


def verify_publications(db, root, project, *, database_only):
    from workbench import outputs
    exports = outputs.history(db, project)["items"]
    for item in exports:
        check(len(item["results"]) == 1, "Missing output link")
        key = item["results"][0]["result"]
        info = outputs.inspect(db, project, item["id"], root / "分析结果", key)
        if database_only:
            check(info["status"] == "missing", "Backup must distinguish missing files from verified files")
            continue
        check(info["status"] == "verified" and info.get("image"), "Unverified output")
        with ZipFile(info["path"]) as z:
            check(json.loads(z.read("record.json")) == db.result(project, key), "Publication record changed")
            for name, expected in json.loads(z.read("manifest.json"))["sha256"].items():
                check(digest(z.read(name)) == expected, "Publication data changed")
    return len(exports)


def verify_legacy(root, evidence=None, *, database_only=False, current=True):
    """Open through the release's normal readers, without fitting or repairing historical rows."""
    from workbench import batches, store
    db = store.Projects(root / DB)
    summary = Counter(projects=len(db.list()))
    ops = Counter()
    for item in db.list():
        p = item["id"]
        view = db.overview(p)
        summary["assets"] += len(view["assets"])
        summary["results"] += len(view["results"])
        for a in view["assets"]:
            source = db.asset(p, a["id"])
            check(len(source["content"]) == source["size"], "Asset size changed")
            store.input_record(source)
        for row in view["results"]:
            record = db.result(p, row["id"])
            data, params, op = record["data"], record["params"], record["operation"]
            ops[op] += 1
            proof = params["provenance"]
            check(proof["output_sha256"] == digest(store.pack(data).encode()), "Result checksum mismatch")
            if current and op in ("peaks", "fit", "preprocess"):
                from workbench.spectrum_workspace_view import restore
                opened = restore(db, db.asset(p, record["asset"]), record)
                check(opened["legacy"] and opened["result"] == record["id"], "Wrong legacy record")
                summary["workspace"] += 1
            if op == "peaks" and proof["inputs"][0]["kind"] == "raman":
                name = proof["inputs"][0]["name"]
                expected = {"窗口对照-1.csv": [464.], "窗口对照-2.csv": [466.]}.get(name, [464., 608.])
                check([r["x"] for r in data["rows"]] == expected, "Raman teaching peaks changed")
            elif op == "fit":
                check(abs(data["rows"][0]["center"] - 464.) < .01, "Teaching fit changed")
            elif op == "contrast" and data.get("projection"):
                check(abs(data["rows"][1]["相对首图 ΔV (%)"] - 1) < 1e-8, "Crystal comparison changed")
            elif op == "microscopy":
                check(data["rows"][0]["数值"] == 120 and data["rows"][0]["单位"] == "μm",
                      "Microscopy calibration changed")
            elif op == "quantitation":
                from workbench import quantitation_lab
                context = dict(project=p, quantitation_assets=quantitation_lab.sources(db, p))
                check(quantitation_lab.verify(db, context, record), "Calibration, QC or unknown changed")
            elif op == "absorption":
                check(len(data["rows"]) == 351, "UV-Vis rows changed")
        summary["outputs"] += verify_publications(db, root, p, database_only=database_only)
    check(summary["outputs"] == 3, "Unexpected publication count")
    if evidence:
        r = evidence["raman"]
        spec = batches.describe(db, r["project"], evidence["template"])
        check(any(it["id"] == r["asset"] and not it["reason"] for it in spec["items"]), "Template mismatch")
        style = spec["spec"]["publication"]
        check(style["width"] == 120 and style["dpi"] == 600, "Template style changed")
        if "layout" in evidence:
            verify_extras(db, root, evidence, database_only=database_only)
    if not evidence or "layout" in evidence:
        from workbench import workflows, workflow_groups
        with db.connect() as conn:
            workflow_groups.verify_groups(conn)
            runs = list(conn.execute("SELECT id,project FROM workflow_runs"))
            check(len(runs) == (3 if evidence else 1), "Workflow runs lost")
            for run in runs:
                state = workflows.read(conn, run["project"], run["id"])
                workflows.verify_state(conn, state, restoring=True)
                expected = {"quality", "peaks"} if state["state"].get("group") else {
                    "quality", "preprocess", "peaks", "fit"}
                check(set(state["state"]["done"]) == expected, "Workflow nodes lost")
        if evidence:
            from workbench import gem_library, learning, peak_library
            progress = learning.state(db, "group")
            check(progress["passed"] and progress["result"], "Teaching progress lost")
            peak, = peak_library.handle(db, dict(action="list"))["items"]
            gem, = gem_library.handle(db, dict(action="list"))["items"]
            check(peak["entry"]["positions"] == [464, 608] and
                  gem["entry"]["ranges"]["density"] == [2.64, 2.66], "Reference library changed")
    return dict(summary, operations=dict(ops))



def worker(command, folder):
    root = folder.parent
    version = folder.name
    isolate(root, folder / "python")
    source = folder / "原始合成库"
    info = folder / "fixture.json"
    if command == "make":
        evidence = create(source, version)
        evidence["summary"] = verify_legacy(source, evidence, current=False)
        info.write_bytes(canonical(evidence))
    elif command == "reopen":
        evidence = json.loads(info.read_bytes())
        for name in ("回退副本", "回退预演"):
            copy = folder / name
            if copy.exists():
                before = files(copy)
                check(verify_legacy(copy, evidence, current=False) == evidence["summary"],
                      "Old release cannot reopen the rollback")
                check(files(copy) == before, "Rollback reopen changed the copy")
    else:
        raise ValueError("Unknown worker operation")


def release(command, folder):
    code = "import runpy,sys,pathlib;runpy.run_path(sys.argv[1])['worker'](sys.argv[2],pathlib.Path(sys.argv[3]))"
    subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", "-c", code, str(Path(__file__).resolve()),
                    command, str(folder)], cwd=DESKTOP, check=True, timeout=240)


def interrupted(folder, source, expected):
    """4.1 needs schema creation. Failure must preserve the test input and a usable prior backup."""
    from workbench import outputs, store
    path = folder / "中断演练" / DB
    path.parent.mkdir(parents=True)
    shutil.copyfile(source / DB, path)
    before = fingerprint(path)
    with patch.object(outputs, "init", side_effect=OSError("stop in final schema step")):
        try:
            store.Projects(path)
        except OSError as exc:
            check(str(exc) == "stop in final schema step", "Unexpected interruption")
        else:
            raise AssertionError("Interrupted upgrade committed")
    check(before == fingerprint(path) and not list(path.parent.glob("*.partial")), "Partial migration leaked")
    backup, = path.parent.glob("*.bak")
    compare_history(backup, expected)
    store.Projects(path)
    compare_history(path, expected)
    broken = folder / "损坏演练" / DB
    broken.parent.mkdir(parents=True)
    shutil.copyfile(source / DB, broken)
    with closing(sqlite3.connect(broken)) as conn, conn:
        conn.execute("UPDATE assets SET content=zeroblob(size) WHERE rowid=(SELECT min(rowid) FROM assets)")
    before = fingerprint(broken)
    try:
        store.Projects(broken)
    except ValueError as exc:
        check("原件" in str(exc), "Wrong corruption diagnostic")
    else:
        raise AssertionError("Corrupt source accepted")
    check(fingerprint(broken) == before and not list(broken.parent.glob("*.bak"))
          and not list(broken.parent.glob("*.partial")), "Failed migration modified corrupt input")


def backup_damage(folder, source):
    from workbench import archive
    bad = folder / "受损.crystalbackup"
    with ZipFile(source) as z, ZipFile(bad, "x") as dest:
        for name in z.namelist():
            raw = z.read(name)
            if name == "manifest.json":
                meta = json.loads(raw)
                meta["tables"]["results"]["sha256"] = "0" * 64
                raw = canonical(meta)
            dest.writestr(name, raw)
    target = folder / "拒绝恢复"
    try:
        archive.restore(bad, target)
    except ValueError as exc:
        check("校验" in str(exc), "Wrong backup rejection")
    else:
        raise AssertionError("Corrupt backup restored")
    check(not list((target / "恢复副本").glob("*")), "Rejected restore left a selectable copy")


def replay(db, root, evidence):
    from workbench import batches, spectrum_jobs, spectrum_workspace
    r = evidence["raman"]
    p, a = r["project"], r["asset"]
    job = batches.handle(db, dict(action="create", project=p, template=evidence["template"], assets=[a]))
    result = batches.handle(db, dict(action="step", project=p, job=job["id"]))
    status = result["items"][0]
    check(status["status"] == "done", "Replaying the legacy template failed")
    peaks = db.result(p, status["result"])
    check([row["x"] for row in peaks["data"]["rows"]] == [464., 608.], "Replayed peak table changed")

    def call(action, **kwargs):
        body = dict(action=action, project=p, asset=a, request_id=uuid4().hex, **kwargs)
        return spectrum_workspace.request(db, root, body)()

    try:
        source = call("read")["source"]
        draft = call("preview", operation="peaks", source=source, range=[430, 490],
                     options=dict(baseline="linear"))
        check(draft["points"] == 121 and [v["x"] for v in draft["rows"]] == [464.],
              "New analysis did not use the selected interval")
        token = {k: draft[k] for k in ("operation", "source", "range", "options", "review_sha256")}
        saved = call("archive", **token)
        restored = call("restore", result=saved["result"])
        check(restored["range"] == [430, 490] and restored["rows"] == draft["rows"]
              and restored["output_sha256"] == saved["output_sha256"], "New result lost its scope")
        return saved["result"]
    finally:
        spectrum_jobs.shutdown()


def point_copy(root, key):
    from workbench import protection
    verified = protection.handle(root / DB, root, dict(action="verify", id=key))
    check(verified["verified"] and not verified["unavailable"], "Unusable recovery point")
    recovered = protection.handle(root / DB, root, dict(action="recover", id=key))
    check(not recovered["unavailable"], "Snapshot dropped files")
    target = Path(recovered["path"])
    check(target.parent == root / "恢复副本" and target != root, "Snapshot replaced live data")
    return target


def new_backup(live, evidence, selected):
    from workbench import archive, protection, store
    from workbench.spectrum_workspace_view import restore
    before = fingerprint(live / DB)
    db = store.Projects(live / DB)
    current = history(db.path, archive.TABLES)
    backup = Path(archive.backup(db, live)["path"])
    restored = Path(archive.restore(backup, live)["path"])
    point = protection.handle(db.path, live, dict(action="snapshot"))
    full = point_copy(live, point["id"])
    for target in (restored, full):
        compare_history(target / DB, current)
        copied = store.Projects(target / DB)
        r = evidence["raman"]
        record = copied.result(r["project"], selected)
        scope = restore(copied, copied.asset(r["project"], r["asset"]), record)
        check(not scope["legacy"] and scope["range"] == [430, 490] and scope["points"] == 121,
              "Recovered result scope changed")
        if "layout" in evidence:
            verify_extras(copied, target, evidence, database_only=target == restored)
        for p in copied.list():
            verify_publications(copied, target, p["id"], database_only=target == restored)
        previous = fingerprint(target / DB)
        store.Projects(target / DB)
        check(previous == fingerprint(target / DB), "Second open modified the restored database")
    check(before == fingerprint(live / DB), "Recovery replaced the upgraded database")
    return dict(backup_sha256=fingerprint(backup), new_history_sha256=digest(canonical(current)),
                snapshot_records=point["counts"]["results"])


def migrate(folder):
    from workbench import archive, project_package, store
    evidence = json.loads((folder / "fixture.json").read_bytes())
    source = folder / "原始合成库"
    immutable = files(source)
    legacy = evidence["version"] == "v4.1"
    tables = archive.V3_TABLES if legacy else archive.TABLES
    before = history(source / DB, tables)
    check(all(before.values()), "One or more release tables lack sample rows")
    backup = source / evidence["backup"]
    with ZipFile(backup) as z:
        meta = json.loads(z.read("manifest.json"))
        check(meta["schema"] == (3 if legacy else 8) and set(meta["tables"]) == set(tables),
              "Unexpected old schema")
        for name in tables:
            check(meta["tables"][name]["count"] == len(before[name])
                  and meta["tables"][name]["sha256"] == digest(z.read(name + ".jsonl")),
                  "Original backup differs from its release manifest")
    if legacy:
        interrupted(folder, source, before)
    backup_damage(folder, backup)
    live = folder / "升级副本 Ω"
    shutil.copytree(source, live)
    check(files(live) == immutable, "Input copy mismatch")
    # A v5.x library may have the full exchange schema and still predate the
    # machine-local research queue. Read the actual schema before opening it.
    with read_db(live / DB) as conn:
        original = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    required = {*archive.TABLES,"cif_index","local_research_jobs"}
    missing = required - original
    expected_backups = int(bool(missing))
    store.Projects(live / DB)
    backups = list((live / DB).parent.glob("*.bak"))
    check(len(backups) == expected_backups, "Unexpected migration backup")
    with read_db(live / DB) as conn:
        check(required <= {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")},
              "Incomplete candidate schema")
    if backups:
        marker = ".pre-v523-" if missing=={"local_research_jobs"} else ".pre-v44-"
        check(marker in backups[0].name, "Wrong migration era in backup name")
        compare_history(backups[0], before)
        rollback = folder / "回退预演"
        shutil.copytree(source, rollback)
        shutil.copyfile(backups[0], rollback / DB)
    else:
        check(fingerprint(live / DB) == fingerprint(source / DB), "5.x read changed the database")
    restored = Path(archive.restore(backup, folder / "还原旧备份")["path"])
    candidates = [("copy", live), ("backup", restored)]
    if not legacy:
        package = project_package.restore(source / evidence["package"], folder / "导入旧包")
        check(not package["unavailable"], "Lost package output")
        candidates.append(("package", Path(package["path"])))
        candidates.append(("snapshot", point_copy(live, evidence["point"])))
    for route, target in candidates:
        compare_history(target / DB, before)
        db_sha = fingerprint(target / DB)
        stats = verify_legacy(target, evidence, database_only=route == "backup")
        check({k: v for k, v in stats.items() if k != "workspace"} == evidence["summary"],
              f"Historical result inventory changed on {route}")
        check(fingerprint(target / DB) == db_sha, f"Read changed {route}")
        check(len(list((live / DB).parent.glob("*.bak"))) == expected_backups, "Repeated schema upgrade")
    selected = replay(store.Projects(live / DB), live, evidence)
    compare_history(live / DB, before, append=True)
    check(len(history(live / DB, ("results",))["results"]) == len(before["results"]) + 2,
          "Expected one template replay and one selected result")
    after = new_backup(live, evidence, selected)
    check(files(source) == immutable, "Original release fixture changed")
    rollback = folder / "回退副本"
    shutil.copytree(source, rollback)
    release("reopen", folder)
    check(files(rollback) == immutable and files(source) == immutable, "Rollback did not restore exact bytes")
    return dict(stats=stats, routes=[k for k, _ in candidates], schema=meta["schema"],
                table_counts={k: len(v) for k, v in before.items()}, history_sha256=digest(canonical(before)),
                database_sha256=fingerprint(source / DB), backup_sha256=fingerprint(backup),
                fixture_sha256=digest(canonical(immutable)), rollback_sha256=digest(canonical(files(rollback))),
                published_sha256={f.name: fingerprint(f) for f in sorted((source / "分析结果").iterdir())},
                after=after)


def fixed_example(root):
    from workbench import project_package
    check(fingerprint(PACKAGE) == PACKAGE_SHA, "Distributed example has changed")
    copied = root / PACKAGE.name
    shutil.copyfile(PACKAGE, copied)
    recovered = project_package.restore(copied, root)
    check(not recovered["unavailable"], "Incomplete teaching project")
    path = Path(recovered["path"])
    before = fingerprint(path / DB)
    first = verify_legacy(path)
    check(first == verify_legacy(path) and before == fingerprint(path / DB), "Reopen changed teaching data")
    check((first["projects"], first["assets"], first["results"]) == (4, 7, 13), "Teaching inventory changed")
    check(fingerprint(copied) == fingerprint(PACKAGE) == PACKAGE_SHA, "Teaching package changed")
    return dict(sample_sha256=PACKAGE_SHA, stats=first)


def main():
    parser = argparse.ArgumentParser(description="Verify isolated Crystal release-to-candidate migration")
    parser.add_argument("--baseline", type=Path, help="Optional clean v5.1.0 desktop source, checked against tag")
    parser.add_argument("--versions", nargs="+", choices=list(PINS), default=list(PINS))
    parser.add_argument("--json", action="store_true", help="Print detailed hashes after all checks")
    args = parser.parse_args()
    baseline = args.baseline.resolve(strict=True) if args.baseline else None
    check(Path(git("rev-parse", "--show-toplevel").decode().strip()).resolve() == DESKTOP.parent,
          "Run from the repository containing this script")
    check(sys.dont_write_bytecode, "Please run with -B")
    report = dict(python=sys.version.split()[0], sqlite=sqlite3.sqlite_version, releases={})
    with tempfile.TemporaryDirectory(dir=HERE, prefix="migration52-") as tmp, chdir(tmp):
        root = Path(tmp)
        isolate(root, DESKTOP)
        for version in dict.fromkeys(args.versions):
            folder = root / version
            info = stage(version, folder, baseline if version == "v5.1.0" else None)
            print(f"{version} {info['commit']} | creating isolated fixture", flush=True)
            release("make", folder)
            report["releases"][version] = item = dict(info, **migrate(folder))
            print(f"{version} PASS | {item['stats']} | {item['routes']} | "
                  f"original = rollback = {item['fixture_sha256']}", flush=True)
        report["distributed"] = fixed_example(root)
        print(f"fixed package PASS | {report['distributed']}", flush=True)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    print("Migration, independent restore and release rollback checks PASS")


if __name__ == "__main__":
    main()

