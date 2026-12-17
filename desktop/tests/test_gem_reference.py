"""CC0 measured spectra. File labels identify fixtures, never unknown specimens."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from zipfile import ZipFile

from workbench import workflow_groups, workflows
from workbench.store import Projects, input_record, pack


DATA = Path(__file__).parent / "gem_reference"
RAMAN = {"CZ_Raman.dat": 1814, "Diamond_Raman.dat": 1984,
         "Quartz_Raman.dat": 1814, "SiC_Raman.dat": 1814}
REFLECTION = {f"{s}_specR.dat": 801 for s in ("CZ", "Diamond", "QTZ", "SiC")}
LASER = dict(laser_nm=532, power_mw=1)
SEARCH = dict(threshold=5, distance=10)


def node(op, source="quality", **options):
    return {"op": op, "from": source, "options": options}


class GemReference(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=DATA.parent)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = Projects(self.root / "reference.sqlite3")
        self.digests = {}
        for line in (DATA / "SHA256SUMS").read_text(encoding="ascii").splitlines():
            self.assertRegex(line, r"^[0-9a-f]{64}  [A-Za-z_]+\.dat$")
            digest, name = line.split("  ")
            self.assertNotIn(name, self.digests)
            self.digests[name] = digest
        self.assertEqual(set(self.digests), RAMAN.keys() | REFLECTION.keys())
        self.assertEqual(set(self.digests), {p.name for p in DATA.glob("*.dat")})

    def original(self, name, kind, count, conditions):
        raw = (DATA / name).read_bytes()
        self.assertEqual(sha256(raw).hexdigest(), self.digests[name])
        self.assertEqual(len(raw.splitlines()), count)
        project = self.db.create(name)["id"]
        key = self.db.import_file(project, name, kind, raw, conditions=conditions)["id"]
        asset = self.db.asset(project, key)
        self.assertEqual(asset["sha256"], self.digests[name])
        meta = json.loads(asset["metadata"])
        self.assertEqual(meta["points"], count)
        self.assertEqual(len(meta["channels"]), 1)
        for field, value in conditions.items():
            self.assertEqual(meta["conditions"][field], value)
        self.addCleanup(self.check_original, project, key, name, raw)
        return project, key

    def check_original(self, project, key, name, raw):
        self.assertEqual((DATA / name).read_bytes(), raw)
        self.assertEqual(self.db.asset(project, key)["content"], raw)

    def test_measured_raman_peak_tables(self):
        for name, count in RAMAN.items():
            with self.subTest(name=name):
                project, key = self.original(name, "raman", count, LASER)
                result = self.db.calculate(project, key, "peaks", dict(SEARCH))
                self.assertEqual(result["params"]["provenance"]["inputs"],
                                 [input_record(self.db.asset(project, key))])
                rows = result["data"]["rows"]
                self.assertTrue(rows)
                self.assertEqual(len(rows), len({row["peak_id"] for row in rows}))
                strongest = max(rows, key=lambda r: r["prominence"])
                self.assertGreater(strongest["prominence"], 0)
                print(f"{name}: {len(rows)} peaks, max prominence at {strongest['x']:.4f} cm^-1")

    def test_specular_reflectance_is_not_transmission(self):
        for name, count in REFLECTION.items():
            project, key = self.original(name, "uvvis", count, {"intensity_unit": "specular reflectance"})
            # Dummy path length only to exercise the unit guard with otherwise valid CIE options.
            for op, units, opts in (
                ("absorption", ("percent", "fraction", "absorbance"), {}),
                ("colorimetry", ("percent", "fraction"),
                 dict(illuminant="D65", observer="2", range="full", confirmed=True, path_mm=1)),
            ):
                for unit in units:
                    with self.subTest(name=name, operation=op, unit=unit):
                        with self.assertRaisesRegex(ValueError, "反射"):
                            self.db.calculate(project, key, op, dict(opts, unit=unit))
            self.assertEqual(self.db.overview(project)["results"], [])

    def test_diamond_workflow_export(self):
        self.check_workflow("Diamond_Raman.dat", 1332)

    def test_quartz_workflow_export(self):
        self.check_workflow("Quartz_Raman.dat", 464)

    def check_workflow(self, name, reference):
        project, key = self.original(name, "raman", RAMAN[name], LASER)
        graph = dict(schema=2, channel=0, kind="raman", nodes=[
            node("quality", "source"),
            node("preprocess", baseline="linear"),
            node("peaks", "preprocess", **SEARCH),
            node("fit", "peaks", lo=reference-20, hi=reference+20, max_peaks=1,
                 shape="split_gaussian", background="linear"),
        ], output=[
            node("layout", "fit", width=100),
            node("report", "layout", kind="experiment"),
            node("export", "report", formats=["html"]),
        ])

        def act(action, **options):
            return workflows.handle(self.db, dict(action=action, project=project, **options))

        def advance(run, action="step", **options):
            updated = act(action, run=run["id"], revision=run["revision"], **options)
            self.assertFalse(updated["state"].get("error"), updated["state"].get("error"))
            return updated

        template = act("save", title=name, spec=graph)
        run = advance(act("start", template=template["id"], asset=key))
        if run["state"]["done"]["quality"]["warnings"]:
            run = advance(run, "review")
        for _ in ("preprocess", "peaks", "peak_review"):
            run = advance(run)
        review = run["state"]["peak_review"]
        self.assertEqual(review["source_sha256"], self.digests[name])
        chosen = max((r for r in review["rows"] if not r["reason"]), key=lambda r: r["prominence"])
        self.assertAlmostEqual(chosen["x"], reference, delta=2)
        selection = dict(token=review["token"], ids=[chosen["peak_id"]])
        run = advance(run, peak_selection=selection)
        done = run["state"]["done"]
        fit = self.db.result(project, done["fit"]["id"])
        proof = fit["params"]["provenance"]
        self.assertEqual(proof["workflow"]["run"], run["id"])
        self.assertEqual(proof["inputs"], [input_record(self.db.asset(project, key))])
        self.assertEqual(proof["parent"], done["peaks"]["id"])
        review_trace = fit["params"]["reviewed_peaks"]
        self.assertEqual(review_trace["ids"], selection["ids"])
        self.assertEqual(review_trace["preparation"], done["preprocess"]["id"])
        self.assertEqual(review_trace["output_sha256"], review["output_sha256"])
        self.assertEqual(proof["output_sha256"], sha256(pack(fit["data"]).encode()).hexdigest())
        row, = fit["data"]["rows"]
        metrics = fit["data"]["metrics"]
        print(f"{name}: reviewed {chosen['x']:.4f}, fitted {row['center']:.4f} cm^-1, "
              f"R2={metrics['R²']:.6f}, RMSE={metrics['RMSE']:.5g}, {fit['data']['termination']}")
        self.assertEqual(metrics["收敛"], "是")
        self.assertAlmostEqual(row["center"], reference, delta=2)
        self.assertGreater(row["fwhm"], 0)

        def report(action, **options):
            body = dict(action=action, project=project, single=run["id"], **options)
            return workflow_groups.handle(self.db, body, folder=self.root / "exports")

        output = report("export", token=report("summary")["token"])
        self.assertEqual((output["exported"], output["skipped"]), (1, 0))
        with ZipFile(output["path"]) as bundle:
            info = json.loads(bundle.read("workflow.json"))
            self.assertEqual(sha256(bundle.read("report.html")).hexdigest(), info["report_sha256"])
            item, = info["items"]
            self.assertEqual(item["package"], "0001.zip")
            raw = bundle.read(item["package"])
            self.assertEqual(sha256(raw).hexdigest(), item["package_sha256"])
        with ZipFile(BytesIO(raw)) as package:
            manifest = json.loads(package.read("manifest.json"))
            self.assertEqual(manifest["result"], fit["id"])
            self.assertEqual(manifest["parent"], done["peaks"]["id"])
            self.assertEqual(json.loads(package.read("record.json")), fit)
            self.assertTrue({"table.csv", "figure.svg", "figure.png", "record.json"}
                            <= manifest["sha256"].keys())
            for entry, digest in manifest["sha256"].items():
                self.assertEqual(sha256(package.read(entry)).hexdigest(), digest, entry)
