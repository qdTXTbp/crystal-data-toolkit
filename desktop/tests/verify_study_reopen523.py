"""Reopen archived UI teaching exercises with the candidate's extracted service.

This is complementary to verify_study_paths523.py. It tests the frozen service
on copies of data saved by gesture tests. It is not a native window receipt.
No external network, real sample directories or desktop interaction.
"""
import argparse
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory
from urllib.parse import urlencode
from zipfile import ZipFile

from PIL import Image

import verify_study_paths523 as gestures
from verify_v52_candidate import ROOT, build_windows, launch, smoke_frozen, verify_candidate


def need(condition, message):
    if not condition:
        raise ValueError(message)


def frozen(folder, candidate, digest):
    app = verify_candidate.candidate_folder(candidate)
    need(re.fullmatch("[0-9a-f]{64}", digest) and
         verify_candidate.sha256(app / "SHA256SUMS.txt") == digest, "Manifest mismatch")
    portable, _, checked = verify_candidate.verify_manifest(app, with_digest=True)
    need(checked == digest, "Candidate changed")
    source = app / verify_candidate.APP
    files = build_windows.payload_files(source, build_windows.release_version())
    verify_candidate.extract_checked(portable, source, files, folder / "dist")
    return folder / "dist" / "CrystalServer" / "CrystalServer.exe"


def one(exe, root, stage, record):
    case = record["case"]
    number = int(case[-3:])
    source = stage / ("walk-" + case)
    # These paths must be within the approved, completed teaching run.
    db = gestures.checked_file(source, "store/项目/projects.sqlite3")
    zips = list((source / "chosen").glob("*.zip"))
    need(len(zips) == 1, f"{case} ambiguous ZIP")
    package = gestures.checked_file(source, "chosen/" + zips[0].name)
    need(gestures.fingerprint(package) == record["zip_sha256"], f"{case} ZIP changed")
    with ZipFile(package) as z:
        manifest, saved = gestures.verify_package(z, number)
    need(saved["id"] == record["result_id"] and saved["project"] == record["project_id"],
         f"{case} different record")
    cfg = dict(footnote="", tiff=False, eps=False, docx=False, transparent=False)
    cfg.update(manifest["style"])
    # Match the app's integer width/font and floating line (included in revision).
    for field in ("width", "font"):
        need(int(cfg[field]) == cfg[field], f"{case} unexpected teaching style")
        cfg[field] = int(cfg[field])
    before = gestures.fingerprint(db)
    data = root / "study"
    project = data / "项目/projects.sqlite3"
    project.parent.mkdir(parents=True)
    shutil.copyfile(db, project)
    need(gestures.fingerprint(project) == before, f"{case} copy changed")
    system = Path(os.environ["SystemRoot"])
    env = dict(SystemRoot=str(system), WINDIR=str(system), PATH=str(system / "System32"),
               CRYSTAL_DATA_ROOT=str(data), CRYSTAL_PROJECT_DB=str(project),
               MPLBACKEND="Agg", MPLCONFIGDIR=str(root.parent / "mpl"), USERPROFILE=str(root),
               APPDATA=str(root), LOCALAPPDATA=str(root), TMP=str(root), TEMP=str(root),
               OPENBLAS_NUM_THREADS="1", PYINSTALLER_RESET_ENVIRONMENT="1",
               HTTP_PROXY="http://127.0.0.1:9", HTTPS_PROXY="http://127.0.0.1:9",
               NO_PROXY="127.0.0.1,localhost")
    with launch(exe, env) as read:
        health = read("health")
        need(health["frozen"] is True and Path(health["data_root"]) == data
             and health["version"] == "5.2.3", f"{case} wrong runtime")
        params = dict(id=saved["project"], result=saved["id"])
        seen = read("desktop/project/result?" + urlencode(params))
        for key in ("id", "asset", "project", "operation", "engine", "params", "created"):
            need(seen[key] == saved[key], f"{case} changed {key}")
        need(seen["data"]["rows"] == saved["data"]["rows"], f"{case} table mismatch")
        proof = read("desktop/figures/proof",
                     dict(kind="publication", action="preview", project=saved["project"],
                          results=[saved["id"]], options=cfg))
        need(proof["revision"] == record["revision"], f"{case} changed revision")
        need(len(proof["results"]) == 1 and proof["results"][0]["id"] == saved["id"],
             f"{case} wrong publication")
        png = base64.b64decode(proof["image"], validate=True)
        with Image.open(io.BytesIO(png)) as picture:
            need(picture.format == "PNG" and min(picture.size) > 20, f"{case} PNG size")
            need(any(a != b for a, b in picture.convert("RGB").getextrema()), f"{case} blank")
            size = picture.size
    need(gestures.fingerprint(db) == before and gestures.fingerprint(package) == record["zip_sha256"],
         f"{case} fixture changed")
    return dict(case=case, operation=saved["operation"], result=saved["id"],
                revision=proof["revision"], zip_sha256=record["zip_sha256"],
                preview_sha256=hashlib.sha256(png).hexdigest(), pixels=size, rows=record["rows"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", type=Path)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--case", action="append", choices=[*gestures.catalog(), "auto005"])
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    build = ROOT / "flutter_ui/build"
    stage = args.stage.absolute()
    target = args.report.absolute()
    need(Path.cwd() == ROOT and __debug__ and stage.parent == build and stage.resolve() == stage
         and re.fullmatch(r"paperui523-[\w-]+", stage.name)
         and target.parent == stage and target.suffix == ".json" and not target.exists(),
         "Run from desktop, with a new JSON report in the gesture directory")
    names = args.case or [*gestures.catalog(), "auto005"]
    run = gestures.audit(stage, names)
    need(run["snapshot"]["verified"] and run["snapshot"]["workspace_match"]["ui"] and
         run["passed"] == len(names), "Incomplete gesture test or different UI snapshot")
    rows = []
    with TemporaryDirectory(prefix=smoke_frozen.verification_prefix(),
                            dir=smoke_frozen.STAGING) as scratch:
        folder = Path(scratch)
        smoke_frozen.require_verification_stage(folder)
        exe = frozen(folder, args.candidate, args.manifest)
        for record in run["cases"]:
            item = one(exe, folder / record["case"], stage, record)
            rows.append(item)
            print(item["case"], item["operation"], "PASS", item["rows"], flush=True)
    need(len(set(r["result"] for r in rows)) == len(names), "Duplicated result")
    with target.open("x", encoding="utf-8") as f:
        json.dump(dict(manifest=args.manifest, ui_sha256=run["ui_sha256"],
                       scope="Frozen service reopen from UI gesture data, not native UI",
                       checked=len(rows), cases=rows), f, ensure_ascii=False, indent=2)
    print("Reopened", len(rows), "gesture results with the frozen service")


if __name__ == "__main__":
    main()
