"""Offline numerical evidence for the 5.2 desktop workspaces.

Uses bundled teaching data, frozen exports and the existing validators only.
Does not search for instrument files, access a live library, download samples
or launch external GSAS-II or Gemmi. Results are JSON on stdout.
"""
import csv
from hashlib import sha256
from io import StringIO
import json
import math
import os
from pathlib import Path
import sys
import tempfile
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
EXAMPLES = ROOT/"docs"/"示例工程"


def check(ok, message):
    if not ok:
        raise AssertionError(message)


def digest(raw):
    return sha256(raw).hexdigest()


def gsas(db, folder):
    from test_gsas_reference import CASES, fixture, read_result, validate
    from verify_gsas_reference import hashes
    result = {}
    for name, zero, sigma in CASES:
        path = folder/name
        inputs = fixture(path, db, name, zero, sigma)
        saved = read_result(db, path, *inputs)
        measured = validate(saved, path, zero, sigma)
        check(db.result(inputs[0],saved["id"])["data"] == saved["data"], name)
        check(len(hashes(path))==7, "GSAS fixture set")
        result[name] = dict(measured, zero_deg=zero, independent_sigma=sigma, checked_files=7,
                            hkl_count=len(saved["data"]["gsas_reflections"]))
    return result


def crystal_input(db, project, name, raw):
    item = db.import_file(project, name, "structure", raw)
    check(db.asset(project,item["id"])["content"]==raw, "Crystal changed on import")
    return dict(project=project, asset=item["id"], sha256=digest(raw))


def cordierites(db):
    from workbench import crystal_workspace as crystal
    folder = HERE/"cordierite_refs"
    sources = json.loads((folder/"reference.json").read_text("utf8"))
    check(set(sources)=={"1527410","9001410","9002408","9005784"}, "COD set")
    project = db.create("COD·占位")["id"]
    report = {}
    for code, ref in sources.items():
        path, = folder.glob(f"*{code}.cif")
        raw = path.read_bytes()
        check(digest(raw.replace(b"\r\n",b"\n"))==ref["sha256"], code)
        via = crystal_input(db, project, path.name, raw)
        first = crystal.handle(db, dict(via, action="read"))["geometry"]
        levels = sorted({round(v["frac"][2]%1,3) for v in first["atoms"]})
        h = first["cell"][2]
        start, end = -.5*h-1e-5, ((levels[1]+levels[2])/2-.5)*h
        slab = crystal.handle(db, dict(via,action="read",options={
            "hkl":[0,0,1], "thickness":end-start, "offset":(start+end)/2}))["geometry"]
        volume = first["summary"]["cell_volume"]
        check(abs(volume-ref["volume"]) <= 1e-7, "Volume "+code)
        check(("occupancy_invalid" in first["summary"]["issues"])==(code=="9005784"), "Warning "+code)
        row = dict(reference_sha256_lf=ref["sha256"],volume_A3=volume,
                   volume_abs_error_A3=abs(volume-ref["volume"]),issues=first["summary"]["issues"])
        for field, data in (("cell", first), ("slab_001", slab)):
            summary, expected = data["summary"], ref[field]
            measured = dict(sites=len(data["atoms"]),positions=summary["positions"],mixed=summary["mixed"],
                            max_occupancy=summary["max_occupancy"])
            check(all(abs(v-expected[k])<1e-7 for k,v in measured.items()), code+" site counts")
            left, right = summary["chemistry"], expected["chemistry"]
            check(left.keys()==right.keys(), code+" elements")
            delta = max(abs(left[k]-right[k]) for k in right)
            check(delta<1e-7, code+" composition")
            row[field] = dict(measured,max_element_sum_abs_error=delta)
        check(path.read_bytes()==raw and db.asset(project,via["asset"])["content"]==raw, code+" changed")
        report[code]=row
    return report


def geometry(db):
    from test_independent_crystals import CASES, source
    from workbench import crystal_workspace as crystal
    project = db.create("周期像对照")["id"]
    check(len(CASES)==15, "Gemmi fixture set")
    errors = dict(d_A=[], distance_A=[], angle_deg=[], torsion_deg=[])
    for ref in CASES:
        raw=source(ref)["content"]
        via=crystal_input(db,project,Path(ref["file"]).name,raw)
        geo=ref["geometry"]
        pick=geo["picks"]
        # Translate all four reference sites by one common lattice vector,
        # never independently to nearest neighbours.
        low=[min(math.floor(v["frac"][i]+1e-6) for v in pick) for i in range(3)]
        target=[[value-n for value,n in zip(v["frac"],low,strict=True)] for v in pick]
        reps=[1+max(math.floor(v[i]+1e-6) for v in target) for i in range(3)]
        hkl=ref["lines"][0]
        view=crystal.handle(db,dict(via,action="read",options=dict(reps=reps,hkl=hkl["hkl"])))
        errors["d_A"].append(abs(view["geometry"]["summary"]["d_spacing"]-hkl["d"]))
        indices=[]
        for point, goal in zip(pick,target,strict=True):
            index,=[a["index"] for a in view["geometry"]["atoms"] if point["label"]==a["label"]
                    and max(abs(x-y) for x,y in zip(goal,a["frac"],strict=True))<2e-5]
            indices.append(index)
        m=crystal.handle(db,dict(via,action="measure",options=view["options"],
                                 view_id=view["view_id"],picks=indices))["metrics"]
        for key,value in zip(("A–B","B–C","C–D"),geo["distances"],strict=True):
            errors["distance_A"].append(abs(m[key+" (Å)"]-value))
        for key,value in zip(("A–B–C","B–C–D"),geo["angles"],strict=True):
            errors["angle_deg"].append(abs(m[key+" (°)"]-value))
        # Legacy section and current 3D view use opposite torsion signs.
        errors["torsion_deg"].append(abs((m[crystal.TORSION]+geo["torsion"]+180)%360-180))
    tolerances=dict(d_A=1e-8,distance_A=.0002,angle_deg=.02,torsion_deg=.02)
    check(all(max(v)<=tolerances[k] for k,v in errors.items()),"Geometry tolerance")
    return {k:dict(count=len(v),max_abs_error=max(v),tolerance=tolerances[k]) for k,v in errors.items()}


def jasco_examples(db, folder):
    from workbench import jws_exchange
    from workbench.spectrum_workspace_source import read_scan
    result = {}
    project = db.create("JASCO 教学核对")["id"]
    for name, code in (("JASCO-合成样品.jws",10), ("JASCO-合成参考.jrs",9)):
        raw = (EXAMPLES/name).read_bytes()
        item = db.import_file(project,name,"uvvis",raw)
        asset = db.asset(project,item["id"])
        source = read_scan(db,asset,0)
        packet = jws_exchange.export(db,project,item["id"],folder/"分析结果")
        with ZipFile(packet["path"]) as z:
            manifest = json.loads(z.read("signals.json"))
            check(manifest["source"]["sha256"]==digest(raw) and manifest["order"]=="native", name)
            check(all(digest(z.read(f))==sha for f,sha in manifest["sha256"].items()),name+" digest")
            channel, = manifest["channels"]
            check(channel["code"]==code and channel["signal"]=="INTENSITY",name+" signal")
            records = list(csv.DictReader(StringIO(z.read("points.csv").decode("utf-8-sig"))))
            jdx = z.read(channel["file"])
        check(len(records)==41 and source.source["direction"]=="descending",name+" count")
        check((source.x[-1], source.x[0]) == (700, 500), name+" limits")
        check((source.source["x_unit"], source.source["y_unit"]) == ("nm", ""), name+" units")
        check([float(r["x"]) for r in records]==list(reversed(source.x)),name+" x")
        check([float(r["channel_1"]) for r in records]==list(reversed(source.y)),name+" y")
        readback = db.import_file(project,"readback.jdx","uvvis",jdx)
        restored = read_scan(db,db.asset(project,readback["id"]),0)
        check(source.x==restored.x and source.y==restored.y,name+" JDX")
        result[name]=dict(sha256=digest(raw), code=code, points=len(records),
                          x_unit=source.source["x_unit"], y_unit=source.source["y_unit"],
                          native_limits=[source.x[-1],source.x[0]], exact_jcamp_and_csv=True)
    return result


def raman(db):
    from test_gem_reference import DATA, LASER, RAMAN, SEARCH
    sums = {name:sha for sha,name in (line.split() for line in (DATA/"SHA256SUMS").read_text("ascii").splitlines())}
    result = {}
    # Regression values of the four supplied files at the specified settings.
    # These positions are discrete samples, not fitted centres or identifications.
    expected = {"CZ_Raman.dat": (7, 464.08), "Diamond_Raman.dat": (1, 1331.45),
                "Quartz_Raman.dat": (3, 464.08), "SiC_Raman.dat": (4, 776.909)}
    check(SEARCH == {"threshold": 5, "distance": 10} and RAMAN.keys() == expected.keys(),
          "Raman search settings or source set changed")
    project = db.create("Kalluru 532 nm")["id"]
    for name, count in RAMAN.items():
        raw = (DATA/name).read_bytes()
        check(digest(raw)==sums[name] and len(raw.splitlines())==count,name)
        item = db.import_file(project,name,"raman",raw,conditions=LASER)
        saved = db.calculate(project,item["id"],"peaks",dict(SEARCH))
        rows = saved["data"]["rows"]
        best = max(rows,key=lambda row:row["prominence"])
        check(best["prominence"]>0 and db.asset(project,item["id"])["content"]==raw,name)
        check((len(rows), best["x"]) == expected[name], name+" full scan")
        result[name] = dict(points=count, peaks=len(rows), sha256=sums[name],
                            strongest_cm_inverse=best["x"])
    return dict(measurement=LASER,full_scan_parameters=SEARCH,files=result)


def historical_only():
    # These binaries are deliberately not bundled. Match the pinned fixture
    # list and original report, without claiming a live instrument rerun.
    import verify_jasco_modern as modern
    import verify_jws_reference as legacy
    manifest = json.loads((HERE/"gsas_neutron_d1a.json").read_text("utf8"))
    check(len(legacy.DIGESTS)==4 and len(modern.DIGESTS)==8, "JASCO fixture index")
    sizes = {k:v[0] for k,v in modern.CASES.items()}
    check(sum(sizes.values())==12672 and len(sizes)==6, "JASCO point count")
    check(modern.DIGESTS.keys()-sizes.keys()=={"uvvis_abs.txt","uvvis_refl.jws"}, "JASCO exclusions")
    check((manifest["native"],manifest["exchange"],manifest["n_hkl"])==(2678,2679,89), "ILL fixture")
    check(len(manifest["sha256"])==6 and manifest["flutter_sqlite"],"ILL report")
    return dict(external_input_rerun=False,jasco_legacy_expected_files=len(legacy.DIGESTS),
                jasco_modern_expected_files=len(modern.DIGESTS),jasco_modern_file_points=sizes,
                jasco_modern_total=sum(sizes.values()),ill_native=manifest["native"],
                ill_xye=manifest["exchange"],ill_hkl=manifest["n_hkl"],
                ill_reported_wR_delta_pp=abs(manifest["recomputed_wR"]-manifest["wR"]))


def main():
    if ROOT!=Path.cwd() or not __debug__ or len(sys.argv)!=1:
        raise SystemExit("From desktop, run python3.15 -B -X utf8 tests/verify_v52_references.py")
    with tempfile.TemporaryDirectory(prefix="workspace-reference-",dir=HERE) as tmp:
        folder=Path(tmp)
        os.environ.update(CRYSTAL_DATA_ROOT=tmp,CRYSTAL_PROJECT_DB=str(folder/"db.sqlite"),
                          CRYSTAL_DESKTOP_LANG="zh",MPLCONFIGDIR=tmp,TMP=tmp,TEMP=tmp)
        tempfile.tempdir=tmp
        sys.path.insert(0,str(ROOT))
        from core import settings
        settings._settings_path=lambda:str(folder/"reference.ini")
        from workbench.store import Projects
        db=Projects(folder/"db.sqlite")
        report=dict(historical_only=historical_only(),jasco_synthetic=jasco_examples(db,folder),
                    gsas_frozen=gsas(db,folder),cordierites=cordierites(db),
                    geometry=geometry(db),raman_measured=raman(db))
    print(json.dumps(report,ensure_ascii=False,allow_nan=False,sort_keys=True,indent=2))


if __name__=="__main__":
    main()

