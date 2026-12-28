"""End-to-end local analysis, independent counts and archived paper outputs."""
from pathlib import Path
from io import BytesIO
from tempfile import TemporaryDirectory
import csv
import hashlib
import json
import unittest
from zipfile import ZipFile

from workbench import research, publication, batches, workflows
from workbench.store import Projects

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "docs" / "示例工程" / "科研制图"
FIXTURES = ROOT / "tests" / "fixtures523"


class ResearchTest(unittest.TestCase):
    def setUp(self):
        sandbox = TemporaryDirectory(dir=ROOT / "tests")
        self.addCleanup(sandbox.cleanup)
        self.db = Projects(Path(sandbox.name) / "test.sqlite3")
        self.project = self.db.create("试验 A")["id"]

    def asset(self, name, data=None, kind="table"):
        return self.db.import_file(self.project, name, kind, data if data is not None else (SAMPLES/name).read_bytes())["id"]

    def proof(self, asset, operation, options):
        request = dict(asset=asset, project=self.project, operation=operation, options=options)
        response = research.route(self.db, dict(request, action="preview"))
        result = self.db.calculate(self.project, asset, operation, response["options"], review_sha256=response["review_sha256"])
        self.assertTrue(response["figure"].startswith("iVBOR"))
        self.assertEqual(result, self.db.result(self.project, result["id"]))
        return result


class GemTests(ResearchTest):
    def test_review_is_required_for_http_save(self):
        from unittest.mock import patch
        from server import routes_desktop as api
        asset = self.asset("钻石磷光.csv")
        request = dict(project=self.project, asset=asset, operation="phosphorescence",
                       options={"group": "体色", "category": "磷光"})
        with patch.object(api, "store", return_value=self.db):
            proof = api.research_preview(dict(request, action="preview"))
            for invalid in (None, [], "a" * 64):
                with self.assertRaisesRegex(ValueError, "预览"):
                    api.project_analyze(dict(request, review_sha256=invalid))
            token = proof["review_sha256"]
            changed = dict(request["options"], normalize="count")
            with self.assertRaisesRegex(ValueError, "预览"):
                api.project_analyze(dict(request, options=changed, review_sha256=token))
            self.assertFalse(self.db.overview(self.project)["results"])
            record = api.project_analyze(dict(request, review_sha256=token))
            shown = api.project_log(dict(id=[self.project], result=[record["id"]]))
            self.assertEqual(shown["data"], record["data"])
            self.assertEqual(len(shown["data"]["rows"]), proof["count"])
            self.assertGreater(len(self.db.result(self.project, record["id"])["data"]), len(shown["data"]))

    def test_instrument_conditions_are_confirmed_per_batch_input(self):
        payload = (SAMPLES/"光谱/发射光谱.csv").read_bytes()
        a = self.asset("复测 A.csv", payload)
        b = self.asset("复测 B.csv", payload.replace(b"0.00000000", b"0.00000001", 1))
        result = self.proof(a, "emission_cie", dict(wavelength="波长 (nm)", spectra=["样品 A"],
                            observer="2", quantity="relative", corrected=True, excitation_nm=405))
        template = batches.save(self.db, dict(project=self.project, result=result["id"], title="发射色品"))
        request = dict(project=self.project, template=template["id"], assets=[a, b])
        with self.assertRaisesRegex(ValueError, "预检"):
            batches.handle(self.db, dict(request, action="create"))
        plan = batches.handle(self.db, dict(request, action="plan"))
        checks = {row["id"]:row["condition_review"]["sha256"] for row in plan["items"]}
        self.assertNotEqual(checks[a], checks[b])
        self.assertIn("405", "".join(plan["items"][0]["condition_review"]["terms"]))
        submit = dict(request, action="submit", review_sha256=plan["review_sha256"])
        for invalid in ({}, {a:checks[a]}, {a:checks[b], b:checks[a]}):
            with self.assertRaisesRegex(ValueError, "每份原件"):
                batches.handle(self.db, dict(submit, condition_reviews=invalid))
        self.assertFalse(batches.handle(self.db, dict(project=self.project, action="list"))["jobs"])
        job = batches.handle(self.db, dict(submit, condition_reviews=checks))
        step = dict(project=self.project, job=job["id"], action="step")
        for row in plan["items"]:
            receipt = dict(id=row["id"], proof_sha256=row["proof_sha256"], condition_sha256=checks[row["id"]])
            job = batches.handle(self.db, dict(step, reviewed_item=receipt))
            item = next(i for i in job["items"] if i["asset"] == row["id"])
            self.assertEqual(item["status"], "done", item.get("error"))
            record = self.db.result(self.project, item["result"])
            self.assertEqual(record["params"]["provenance"]["batch"]["condition_review"],
                             row["condition_review"])
        for missing in (True, False):
            job = batches.handle(self.db, dict(submit, condition_reviews=checks))
            step = dict(project=self.project, job=job["id"], action="step")
            if not missing:
                step["reviewed_item"] = dict(id=a, proof_sha256=plan["items"][0]["proof_sha256"],
                                             condition_sha256=checks[b])
            first = batches.handle(self.db, step)["items"][0]
            self.assertEqual(first["status"], "failed")
            self.assertIsNone(first["result"])
        self.assertEqual(len(self.db.overview(self.project)["results"]), 3)

    def test_counts_and_history(self):
        name = "钻石磷光.csv"
        source = self.asset(name)
        options = {"group": "体色", "category": "磷光"}
        result = self.proof(source, "phosphorescence", options)
        self.assertEqual([list(row.values()) for row in result["data"]["rows"]][:2],
                         [["无色", "蓝色", 3, 4, 1, 75], ["无色", "橙色", 1, 4, 1, 25]])
        self.assertEqual(result["data"]["rows"][-1]["组内百分比 (%)"], None)
        self.assertEqual(self.db.asset(self.project, source)["sha256"], hashlib.sha256((SAMPLES/name).read_bytes()).hexdigest())
        with self.assertRaisesRegex(ValueError, "预览"):
            self.db.calculate(self.project, source, "phosphorescence", options, review_sha256="old")
        self.assertEqual(len(self.db.overview(self.project)["results"]), 1)
        changed = self.db.calculate(self.project, source, "phosphorescence", dict(options, normalize="count"), result["id"])
        self.assertEqual(changed["params"]["provenance"]["version"], 2)
        self.assertEqual(result["params"]["normalize"], "percent")
        with ZipFile(BytesIO(publication.build(result, "教学", {"width":85}))) as z:
            for path in ("figure.png", "figure.svg", "figure.pdf", "table.csv", "table.xlsx", "report.html", "caption.txt"):
                self.assertGreater(len(z.read(path)), 50)
            rows = list(csv.reader(z.read("table.csv").decode("utf-8-sig").splitlines()))
            self.assertEqual(rows[1], ["无色", "蓝色", "3", "4", "1", "75.0"])
            self.assertIn("未测", z.read("caption.txt").decode())
            self.assertEqual(json.loads(z.read("manifest.json"))["result"], result["id"])
        template = dict(title="测定频数", project=self.project, result=result["id"])
        self.assertTrue(batches.save(self.db, template))
        self.assertTrue(workflows.validate(dict(schema=1, kind="table", channel=0, nodes=[
            {"op":"quality", "from":"source", "options":{}},
            {"op":"phosphorescence", "from":"quality", "options":options}])))

    def test_missing_zero_and_independent_groups(self):
        tests = json.loads((FIXTURES/"phosphorescence.json").read_bytes())
        for case in tests:
            with self.subTest(case=case["name"]):
                data = "体色,磷光\n" + "\n".join(",".join(r) for r in case["rows"])
                source = self.asset("试样.csv", data.encode())
                result = self.db.calculate(self.project, source, "phosphorescence", dict(group="体色",category="磷光"))
                actual = [list(row.values()) for row in result["data"]["rows"]]
                # Manual fixture only enumerates observed categories. The application also
                # reports zero counts for categories measured in other groups.
                expected = [[g, c or "未测", *rest] for g, c, *rest in case["expected"]]
                self.assertEqual([r for r in actual if r[2] or not r[3]], expected)
                for g,cat,count,total,lost,prop in actual:
                    if not count and total:
                        self.assertEqual(prop, 0)
                        self.assertNotIn([g,cat], case["rows"])

    def test_general_frequency_uses_single_population(self):
        table = self.asset("pearls.csv","样品,内部结构\n1,空腔\n2,空腔\n3,实心\n4,未测".encode())
        result = self.proof(table, "phosphorescence", {"category":"内部结构"})
        self.assertEqual([list(row.values()) for row in result["data"]["rows"]],
            [["全体","空腔",2,3,1,200/3],["全体","实心",1,3,1,100/3]])
        self.assertNotIn("磷光", result["data"]["axis"])

    def test_screen_and_boundaries(self):
        source = self.asset("微量元素筛选.csv")
        spec = dict(sample="编号",group="群",x="Fe_ppm",y="Ga_ppm",unit="ppmw",
                    filters=[dict(column="Fe_ppm",low=200,high=350),dict(column="Ga_ppm",low=10,high=32)])
        result = self.proof(source, "element_screen", spec)
        selected = [row["样品编号"] for row in result["data"]["rows"] if row["状态"] == "保留"]
        self.assertEqual(selected, ["S01","S02","S03","S06","S11","S12","S17","S18"])
        self.assertIn("未测", result["data"]["rows"][-1]["状态"])
        with self.assertRaises(ValueError):
            self.db.calculate(self.project, source, "element_screen", dict(spec, y="Fe_ppm"))
        with self.assertRaises(ValueError):
            self.db.calculate(self.project, source, "element_screen", dict(spec, filters=[dict(column="Fe_ppm",low=300,high=299)]))

    def test_bad_identifiers_and_cross_project(self):
        source = self.asset("分类.csv","颜色,余辉\n白,无磷光\n白,未测\n".encode())
        other = self.db.create("试验 B")["id"]
        with self.assertRaises(LookupError):
            self.db.calculate(other, source, "phosphorescence", dict(group="颜色",category="余辉"))
        with self.assertRaises(ValueError):
            self.db.calculate(self.project, source, "phosphorescence", dict(group="颜色",category="颜色"))
        result = self.db.calculate(self.project, source, "phosphorescence", dict(group="颜色",category="余辉"))
        self.assertEqual(list(result["data"]["rows"][0].values()), ["白", "无磷光", 1, 1, 1, 100])
