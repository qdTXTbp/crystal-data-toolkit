"""5.2 endpoints with synthetic inputs on a local source or a verified staged ZIP.

Run with --source, or --candidate ABSOLUTE_CANDIDATE --manifest TRUSTED_SHA256.
No active application, export chooser, installed program or user study is used.
"""
from argparse import ArgumentParser
from contextlib import contextmanager
import base64
import csv
import json
import math
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "packaging"))
import build_windows
import smoke_frozen
import verify_candidate
from prepare_v52_trials import fixture_files, verify, digest
from smoke_frozen import check


@contextmanager
def launch(exe, env):
    if exe:
        with smoke_frozen.service(exe, env) as read:
            yield read
        return

    # Use the packaged smoke driver's real HTTP client and watchdog. Replace
    # only its first process argument so the exact same calls run from source.
    def create_process(command, **opts):
        if command[0] != ROOT / "server_main.py":
            raise ValueError("Local source server expected")
        return subprocess.Popen([sys.executable, "-B", "-X", "utf8", *command], **opts)

    runner = SimpleNamespace(Popen=create_process, PIPE=subprocess.PIPE, STDOUT=subprocess.STDOUT,
                             CREATE_NO_WINDOW=subprocess.CREATE_NO_WINDOW,
                             TimeoutExpired=subprocess.TimeoutExpired)
    with patch.object(smoke_frozen, "subprocess", runner):
        with smoke_frozen.service(ROOT / "server_main.py", env) as read:
            yield read


def endpoints(read, root, originals, frozen):
    data = root / "新建库"
    health = read("health")
    check("separate 5.2 data and server", health["frozen"] == frozen and
          health["version"] in build_windows.release_version() and Path(health["data_root"]) == data)
    check("empty teaching library", not read("desktop/projects")["projects"])
    project = read("desktop/project/create", {"name": "离线验收 · 双峰与选区"})["id"]

    def upload(name, kind, **extra):
        path = str(root / name)
        r = read("desktop/project/import", dict(project=project, paths=[path], kind=kind,
                 reviewed_files={path: digest(originals[name])}, **extra))
        assert len(r["added"]) == 1, r.get("errors")
        return r["added"][0]["id"]

    demo = str(root / "demo.csv")
    raw = read("desktop/documents/inspect", dict(path=demo, mode="table"))
    check("intake raw rows, width and SHA-256",
          raw["count"] == 601 and raw["width"] == 2 and raw["sha256"] == digest(originals["demo.csv"]))
    layout = dict(header=True, sha256=raw["sha256"], columns=[
        dict(role="X", unit="cm⁻¹"), dict(role="Y", unit="a.u.")])
    upload("demo.csv", "table", table_selections={demo: layout})
    jdx = str(root / "JCAMP-三谱块.jdx")
    rejected = read("desktop/project/import", dict(project=project, paths=[jdx], kind="ir",
                    mapping={"jcamp_block": "b2"}))
    check("unreviewed LINK block refused", not rejected["added"] and bool(rejected["errors"]))
    blocks = read("desktop/project/jcamp", dict(path=jdx, kind="ir"))
    second = blocks["blocks"][1]
    assert second["available"] and second["id"] == "b2" and second["points"] == 13
    jdx_id = upload("JCAMP-三谱块.jdx", "ir", jcamp_selections={
        jdx: dict(sha256=blocks["sha256"], block=second["id"])})
    ir = read("desktop/spectroscopy/workspace",
              dict(action="read", project=project, asset=jdx_id, request_id=uuid4().hex))
    check("JCAMP b2 declared, descending and 13 points", ir["points"] == 13 and
          ir["source"]["direction"] == "descending" and ir["series"][0]["x"] == list(range(1080, 1201, 10)))
    owner = dict(project=project, asset=upload("合成拉曼.csv", "raman"))

    def spectrum(action, **kw):
        packet = dict(owner, action=action, request_id=uuid4().hex, **kw)
        r = read("desktop/spectroscopy/workspace", packet)
        assert all(packet[k] == r[k] for k in ("asset", "project", "request_id"))
        return r

    source = spectrum("read")["source"]
    check("Raman raw identity", source["sha256"] == digest(originals["合成拉曼.csv"]) and source["x_unit"] == "cm⁻¹")
    limits = [300, 700]
    prep = spectrum("preview", source=source, range=limits, operation="preprocess",
                    options={"baseline": "linear", "normalize": "none", "smooth": "none"})
    recipe = {k: prep[k] for k in ("range", "options", "review_sha256")}
    peaks = spectrum("preview", source=source, range=limits, operation="peaks", options={"distance": 12},
                     preparation=recipe)
    check("trial has no side effect", not read("desktop/project?id=" + project)["results"])
    archived = spectrum("archive", **{k: peaks[k] for k in ("source", "operation", "range", "options",
                        "preparation", "review_sha256")})
    check("frozen parent and 801-point peak archive", archived["points"] == 801 and
          [r["x"] for r in archived["rows"]] == [464, 608] and archived["source"]["parent"] and
          len(read("desktop/project?id=" + project)["results"]) == 2)
    result = archived["result"]
    assert spectrum("restore", result=result)["series"] == peaks["series"]
    fit = spectrum("preview", source=source, range=[437.5, 485], operation="fit",
                   options={"max_peaks": 1, "shape": "gaussian", "background": "linear"})
    check("96-point isolated Raman fit", fit["points"] == 96 and
          math.isclose(fit["rows"][0]["center"], 464, abs_tol=0.01))
    proof = read("desktop/figures/proof", dict(kind="publication", action="preview", project=project,
                 results=[result], options=dict(width=85, dpi=300, appearance={"series": {
                     "0": {"width": 1.5, "dash": "dot", "color": "#1758D1"}}})))
    check("frozen-result publication proof", proof["results"][0]["range"] == limits and
          base64.b64decode(proof["image"]).startswith(b"\x89PNG") and len(proof["revision"]) == 64)
    report = read("desktop/figures/proof", dict(kind="report", action="preview", project=project,
                  results=[result], options={}))
    check("single-result HTML report preview", report["kind"] == "report" and
          len(report["results"]) == 1 and report["revision"] != proof["revision"])
    samples = []
    for fmt in ("csv", "svg"):
        # Test the lower-level internal export only. Interactive save and
        # cancel are exercised independently on an inactive Windows desktop.
        saved = spectrum("export", source=source, range=[437.5, 485], format=fmt)
        path = Path(saved["path"]).resolve(strict=True)
        assert path.is_relative_to(data) and digest(path.read_bytes()) == saved["sha256"]
        if fmt == "csv":
            with path.open(encoding="utf-8-sig", newline="") as f:
                reader = csv.reader(f)
                next(reader)
                samples.append([(float(r[0]), float(r[1])) for r in reader])
        else:
            line = ET.parse(path).find(".//{*}polyline")
            samples.append([tuple(map(float, pair.split(","))) for pair in line.get("points").split()])
    truth = [tuple(map(float, line.split(","))) for line in originals["合成拉曼.csv"].decode().splitlines()[1:]]
    check("CSV and SVG equal all 96 source values", samples[0] == samples[1] ==
          [p for p in truth if 437.5 <= p[0] <= 485] and len(samples[0]) == 96)

    key = "选点参考.cif"
    material = dict(project=project, asset=upload(key, "structure"), sha256=digest(originals[key]))
    scene = read("desktop/crystallography/workspace", dict(material, action="read"))
    assert len(scene["geometry"]["atoms"]) == 4
    request = dict(material, action="measure", view_id=scene["view_id"], options=scene["options"],
                   picks=list(range(4)))
    m = read("desktop/crystallography/workspace", request)["metrics"]
    check("CIF four picks, distances, angle and signed dihedral", all(math.isclose(m[k], target)
          for k, target in (("A–B (Å)", 2), ("B–C (Å)", 2), ("A–B–C (°)", 90), ("A–B–C–D (°)", -45))))
    return owner, result, archived["output_sha256"], proof["revision"]


def run(args):
    scratch_parent = smoke_frozen.STAGING
    if Path.cwd().resolve() != ROOT or not __debug__ or scratch_parent.resolve() != scratch_parent:
        raise RuntimeError("Run without optimization from the desktop source folder")
    originals = fixture_files()
    verify(originals)
    with TemporaryDirectory(prefix=smoke_frozen.verification_prefix(), dir=scratch_parent) as stage:
        folder = Path(stage)
        smoke_frozen.require_verification_stage(folder)
        exe = None
        if args.candidate:
            app = verify_candidate.candidate_folder(args.candidate)
            if not args.manifest or verify_candidate.sha256(app / "SHA256SUMS.txt") != args.manifest.lower():
                raise RuntimeError("Trusted candidate manifest digest required")
            portable, _, checked = verify_candidate.verify_manifest(app, with_digest=True)
            if checked != args.manifest.lower():
                raise ValueError("Package changed during inspection")
            source = app / verify_candidate.APP
            files = build_windows.payload_files(source, build_windows.release_version())
            verify_candidate.extract_checked(portable, source, files, folder / "dist")
            exe = folder / "dist" / "CrystalServer" / "CrystalServer.exe"
        root = folder / "合成 样品 μm"
        data = root / "新建库"
        data.mkdir(parents=True)
        for name, raw in originals.items():
            (root / name).write_bytes(raw)
        system = Path(os.environ["SystemRoot"])
        env = dict(SystemRoot=str(system), WINDIR=str(system), PATH=str(system / "System32"),
                   CRYSTAL_DATA_ROOT=str(data), CRYSTAL_PROJECT_DB=str(data / "项目/projects.sqlite3"),
                   MPLBACKEND="Agg", MPLCONFIGDIR=str(root / "mpl"), USERPROFILE=str(root),
                   APPDATA=str(root), LOCALAPPDATA=str(root), TMP=str(root), TEMP=str(root),
                   OPENBLAS_NUM_THREADS="1", PYINSTALLER_RESET_ENVIRONMENT="1")
        with launch(exe, env) as read:
            owner, result, before, revision = endpoints(read, root, originals, bool(exe))
        with launch(exe, env) as read:
            reopened = read("desktop/spectroscopy/workspace",
                            dict(owner, action="restore", result=result, request_id=uuid4().hex))
            check("restored archive after real service restart", reopened["output_sha256"] == before and
                  [r["x"] for r in reopened["rows"]] == [464, 608])
            check("fresh scope verified and all eight input files retained",
                  all((root / k).read_bytes() == v for k, v in originals.items()) and len(revision) == 64)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--source", action="store_true")
    mode.add_argument("--candidate", type=Path)
    parser.add_argument("--manifest")
    run(parser.parse_args())
