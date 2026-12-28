"""Compare the offline 5.2.3 worker to a separate, direct GSAS-II calculation.

Run from desktop with --python PATH and --gsas-root PATH (contains GSASII/).
The trusted engine is read-only. Inputs, reference project, publication files
and database are generated inside a private test directory and removed on exit.
"""
import argparse
from concurrent.futures import CancelledError
import csv
from hashlib import sha256
from io import BytesIO, StringIO
import json
import math
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import threading
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
INSTRUMENT = {"Zero":.036, "Polariz.":.7, "U":2., "V":-2., "W":5., "X":.5,
              "Y":.4, "Z":0., "SH/L":.002}
STAGES = ["background", "scale", "cell", "zero"]


def check(ok, what):
    if not ok:
        raise AssertionError(what)


def close(left, right, what, absolute=1e-8, relative=1e-8):
    if not math.isclose(left, right, rel_tol=relative, abs_tol=absolute):
        raise AssertionError(f"{what} differs: {left} != {right}")


def independent_reference(path):
    """Build directly from the original files, without the Crystal adapter."""
    sys.path.insert(0, path)
    from GSASII import GSASIIscriptable as g2
    raw = list(csv.reader(Path("raw.csv").read_text("ascii").splitlines()))[1:]
    with Path("direct.xye").open("w", encoding="ascii") as f:
        f.write("# Angle intensity sigma\n")
        for row in raw:
            f.write(" ".join(row)+"\n")
    project = g2.G2Project(newgpx="direct.gpx")
    hist = project.add_powder_histogram("direct.xye", "synthetic.instprm", fmthint="Topas")
    for name in ("Al", "Ni"):
        project.add_phase(name+".cif", phasename=name, histograms=[hist], fmthint="CIF", useNet=False)
    hist.Excluded([[30.,32.]])
    project.set_Controls("cycles", 5)
    steps = [
        {"clear":{"Sample Parameters":["Scale"]},
         "set":{"Background":{"type":"chebyschev-1", "no. coeffs":3, "refine":True, "coeffs":[0,0,0]}}},
        {"set":{"PhaseFraction":True}},
        {"set":{"Cell":True}},
        {"set":{"Instrument Parameters":["Zero"]}}]
    rounds = []
    for refined in project.iter_refinements(steps):
        rounds.append(float(refined.histogram(0).get_wR()))
    hist = project.histogram(0)
    hist.Export("official", ".csv", "histogram CSV file")
    hist.Export("official_hkl", ".csv", "reflection list CSV file")
    fit = dict(rounds=rounds, zero=float(hist.InstrumentParameters["Zero"][1]),
               cells=[float(project.phase(name).get_cell()["length_a"]) for name in ("Al","Ni")])
    Path("direct.json").write_text(json.dumps(fit, allow_nan=False), encoding="ascii")


def reference(folder, python, root):
    system = Path(os.environ["SystemRoot"])
    env = {k:str(v) for k,v in dict(SystemRoot=system, WINDIR=system, PATH=system/"System32",
           HOME=folder, USERPROFILE=folder, LOCALAPPDATA=folder, APPDATA=folder,
           TEMP=folder, TMP=folder, MPLBACKEND="Agg", MPLCONFIGDIR=folder/"mpl",
           OPENBLAS_NUM_THREADS=1, OMP_NUM_THREADS=1).items()}
    cmd = [str(python), "-I", "-B", "-X", "utf8", str(Path(__file__).resolve()),
           "--independent", str(root)]
    ref = subprocess.run(cmd, cwd=folder, env=env, timeout=180,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if ref.returncode:
        raise AssertionError(ref.stdout.decode("utf-8", "replace")[-1800:])


def compare(data, folder):
    direct = json.loads((folder/"direct.json").read_text("ascii"))
    fit = data["refinement"]
    check([p["name"] for p in fit["phases"]] == ["Al.cif","Ni.cif"], "phase order")
    check([step["stage"] for step in fit["stages"]] == STAGES, "stage order")
    check([step["nvars"] for step in fit["stages"]] == [3,5,7,8], "free variable count")
    for i, (step, rwp) in enumerate(zip(fit["stages"], direct["rounds"], strict=True)):
        close(step["rwp"], rwp, f"Rwp stage {i}")
    close(fit["zero"], direct["zero"], "zero")
    for p, a in zip(fit["phases"], direct["cells"], strict=True):
        close(p["cell"]["length_a"], a, "a")
        close(p["cell"]["volume"], a**3, "cubic volume")
        check(p["cell_esd"]["length_a"] > 0, "missing cell esd")
    raw = list(csv.reader((folder/"raw.csv").read_text("ascii").splitlines()))[1:]
    official = list(csv.reader((folder/"official.csv").read_text("ascii").splitlines()))
    start = official.index(["x","y_obs","weight","y_calc","y_bkg","Q"])+1
    squares, norms, norms_all, weighted = [], [], [], []
    for i, (r, a, c) in enumerate(zip(raw, data["gsas_profile"], official[start:], strict=True)):
        x, y, sigma = map(float, r)
        w = 1/sigma**2 if y else 0
        check(a[:3] == [x, y, w], f"angle, counts or weight {i}")
        norms_all.append(w*y*y)
        if 30 <= x <= 32:
            check(a[3:] == [None]*4 and c[0].lower()=="nan", "mask mismatch")
            continue
        for j in (3,4):
            close(a[j], float(c[j]), f"profile {i} column {j}", absolute=1e-8, relative=5.02e-6)
        close(a[5], 4*math.pi*math.sin(math.radians((x-direct["zero"])/2))/1.5406, f"Q {i}")
        close(a[6], y-a[3], f"residual {i}")
        if y:
            squares.append(a[6]**2)
            norms.append(w*y*y)
            weighted.append(w*a[6]**2)
    metrics = data["metrics"]
    check(metrics["总点数"] == len(raw) == 2201, "point count")
    check(metrics["排除点数"] == 41, "closed interval mask")
    check(metrics["正权重点数"] == len(squares) == 2159, "weight count")
    close(metrics["正权重点 RMSE"], math.sqrt(math.fsum(squares)/len(squares)), "RMSE")
    close(metrics["有效点 Rwp (%)"], 100*math.sqrt(math.fsum(weighted)/math.fsum(norms)), "active Rwp")
    close(metrics["GSAS-II Rwp (%)"], 100*math.sqrt(math.fsum(weighted)/math.fsum(norms_all)), "engine Rwp")
    peaks = data["gsas_reflections"]
    check(len(peaks)==13 and [p["反射数"] for p in data["rows"]]==[8,5], "reflection count")
    exported = [row for row in csv.reader((folder/"official_hkl.csv").read_text("ascii").splitlines())
                if len(row)==14 and row[0]!="h"]
    worst = 0.
    for row, ext in zip(peaks, exported, strict=True):
        check([row[k] for k in ("h","k","l","phase_id")] == [int(ext[j]) for j in (0,1,2,13)],
              "reflection assignment")
        n = sum(row[k]**2 for k in "hkl")
        d = direct["cells"][row["phase_id"]] / math.sqrt(n)
        angle = 2*math.degrees(math.asin(1.5406/(2*d))) + direct["zero"]
        close(row["d_A"], d, "spacing", absolute=5.01e-6, relative=0)
        worst = max(worst, abs(row["two_theta_deg"]-angle))
    check(worst <= 5.01e-6, f"Bragg angle {worst}")
    return dict(metrics=metrics, rounds=direct["rounds"], cells=direct["cells"],
                max_angle_deg=worst, engine=fit["revision"])


def check_publication(a, phases, params, data):
    from workbench import publication
    from workbench.store import input_record
    from PIL import Image
    trace = dict(version=1, inputs=[input_record(x) for x in [a,*phases]])
    record = dict(id="synthetic-523", project=a["project"], asset=a["id"], engine="5.2.3",
                  operation="gsas_refine", params=dict(params,provenance=trace), data=data)
    preview = publication.build(record, "合成双相 XRD", {}, preview=True)
    Image.open(BytesIO(preview)).verify()
    with ZipFile(BytesIO(publication.build(record, "合成双相 XRD", {}))) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        for name, digest in manifest["sha256"].items():
            check(sha256(archive.read(name)).hexdigest() == digest, "publication digest")
        check(manifest["inputs"] == trace["inputs"], "publication provenance")
        caption = archive.read("caption.txt").decode("utf-8")
        check("本机 GSAS-II" in caption and "单谱 Powder CSV" not in caption, "local caption")
        check(json.loads(archive.read("gsas-refinement.json")) == data["refinement"], "refine report")

        def table(part):
            return list(csv.DictReader(StringIO(archive.read("gsas-" + part + ".csv").decode("utf-8-sig"))))

        points = table("profile")
        check(len(points) == 2201 and sum(int(r["excluded"]) for r in points) == 41, "profile export")
        check(len(table("reflections")) == 13 and len(table("variables")) == 23, "hkl/parameter exports")
        check([r["结构原件"] for r in table("cells")] == ["Al.cif", "Ni.cif"], "cell export")
        Image.open(BytesIO(archive.read("figure.png"))).verify()
        return len(manifest["sha256"])


def verify(args):
    if ROOT != Path.cwd():
        raise ValueError("Run only from desktop")
    python, root = (v.resolve(strict=True) for v in (args.python, args.gsas_root))
    sys.path[:0] = [str(ROOT), str(HERE)]
    from verify_gsas_reference import generate
    from workbench.gsas_refine import run
    from workbench.store import Projects
    with TemporaryDirectory(dir=HERE, prefix="verify523-") as tmp:
        base = Path(tmp)
        folder = base/"reference"
        generate(folder, .036)
        reference(folder, python, root)
        db = Projects(base/"lab.sqlite")
        p = db.create("合成双相 XRD")["id"]

        def asset(name, kind):
            obj = db.import_file(p, name, kind, (folder/name).read_bytes())
            return db.asset(p, obj["id"])

        a = asset("raw.csv","xrd")
        phases = [asset(i+".cif","structure") for i in ("Al","Ni")]
        opts = dict(confirmed=True, wavelength=1.5406, weights="sigma", channel=0, sigma_channel=1,
                    instrument_confirmed=True, instrument=INSTRUMENT, stages=STAGES,
                    cycles=5, background_terms=3, excluded_ranges=[[30,32]])
        scratch = base/"精修 工作区"
        settings = dict(python=python, gsas_root=root, scratch=scratch)
        progress = []
        params, data = run(a, phases, opts, progress=lambda pc, _:progress.append(pc), **settings)
        check(progress == sorted(progress) and progress[-1] == 98, "progress")
        check(not list(scratch.iterdir()), "successful run left files")
        check(str(base) not in json.dumps([params,data], ensure_ascii=False), "local path leaked")
        results = compare(data, folder)
        results["publication_files"] = check_publication(a, phases, params, data)
        cancel = threading.Event()
        try:
            run(a, phases, opts, cancel=cancel,
                progress=lambda pc, _:cancel.set() if pc >= 10 else None, **settings)
        except CancelledError:
            check(not list(scratch.iterdir()), "cancelled run left files")
        else:
            raise AssertionError("live cancellation did not raise")
        for obj in [a, *phases]:
            check(sha256(db.asset(p,obj["id"])["content"]).hexdigest()==obj["sha256"], "source changed")
        print(json.dumps(dict(results, cancelled=True, unchanged=True), ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    if sys.argv[1:2] == ["--independent"]:
        independent_reference(sys.argv[2])
    else:
        cli = argparse.ArgumentParser(description=__doc__)
        cli.add_argument("--python", type=Path, required=True)
        cli.add_argument("--gsas-root", type=Path, required=True)
        verify(cli.parse_args())
