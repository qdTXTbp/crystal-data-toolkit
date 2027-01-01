"""An export must match the proof, use native paths and complete both copies."""
import base64
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from test_spectrum_workspace import WorkspaceCase, synthetic
from workbench import artwork, outputs
from workbench.store import pack

PATH = "/api/desktop/figures/proof"


class PrintChecks(WorkspaceCase):
    def setUp(self):
        super().setUp()
        self.first = self.archive(self.preview("peaks", [400, 600]))
        self.second = self.archive(self.preview("fit", [420, 490], {"max_peaks": 1}))
        self.output = self.root / "对照输出"
        self.output.mkdir()
        self.spec = dict(kind="publication", project=self.project, results=[self.first["result"]],
                         options=dict(width=85, dpi=300, transparent=True,
                                      appearance={"y": "计数", "series": {"0": {
                                          "color": "#936749", "dash": "dot", "width": 1.5}}}))

    def request(self, action, spec=None, **kw):
        from server.export_destination import run_interactive
        body = {"action": action, **(spec or self.spec), **kw}
        return run_interactive("POST", PATH, self.routes.ROUTES["POST", PATH], body)

    def choose(self, proof, name):
        fields = {k:proof[k] for k in ("project", "kind", "revision")}
        with patch("server.export_prompt.ask", return_value=self.output / name) as popup:
            response = self.request("choose", fields)
            self.assertEqual(Path(popup.call_args.args[0].name).suffix, Path(name).suffix)
        self.assertEqual(response["path"], str(self.output / name))
        self.assertEqual(list(self.output.iterdir()), [])
        return {"revision": response["revision"], "ticket":response["ticket"]}

    def test_proof_keeps_units_grid_bytes_and_frozen_source(self):
        proof = self.request("preview")
        self.assertEqual(proof["layers"][0]["points"], 201)
        self.assertEqual(proof["results"][0]["range"], [400, 600])
        self.assertEqual(proof["results"][0]["x"], "nm")
        self.assertTrue(base64.b64decode(proof["image"]).startswith(b"\x89PNG"))
        args = self.choose(proof, "图1.zip")
        saved = self.request("save", **args)
        blob = Path(saved["path"]).read_bytes()
        self.assertEqual(sha256(blob).hexdigest(), saved["sha256"])
        self.assertEqual(saved["revision"], proof["revision"])
        with ZipFile(BytesIO(blob)) as z:
            manifest = json.loads(z.read("manifest.json"))
            self.assertEqual(manifest["style"]["appearance"], self.spec["options"]["appearance"])
            self.assertEqual(manifest["workspace"]["range"], [400, 600])
            self.assertEqual(manifest["rendering"]["pdf"], "vector")
            self.assertTrue(manifest["rendering"]["pdf_font_embedded"])
            self.assertIn(b"#936749", z.read("figure.svg").lower())
            self.assertEqual(len(json.loads(z.read("record.json"))["data"]["rows"]), 2)
            self.assertNotIn(str(self.output), z.read("manifest.json").decode())
        from server.export_destination import external_status
        self.assertEqual(external_status(self.root, saved["output"]), "present")
        self.assertEqual(len(outputs.history(self.db, self.project)["items"]), 1)
        with self.assertRaisesRegex(ValueError, "失效"):
            self.request("save", **args)
        self.assertEqual(self.db.asset(self.project, self.asset)["content"], self.original)

    def test_proof_paper_placements_bind_version_not_scientific_coordinates(self):
        initial = self.request("preview")
        self.assertIn("legend", initial["objects"])
        peak = next(k for k in initial["objects"] if k.startswith("peak:"))
        moved = {"legend": [.5, .23], peak: [.62, .56]}
        appearance = dict(self.spec["options"]["appearance"], placements=moved)
        spec = dict(self.spec, options=dict(self.spec["options"], appearance=appearance))
        edited = self.request("preview", spec)
        self.assertNotEqual(edited["revision"], initial["revision"])
        self.assertEqual(edited["results"], initial["results"])
        for key, point in moved.items():
            x0, y0, x1, y1 = edited["objects"][key]["rect"]
            self.assertAlmostEqual((x0+x1)/2, point[0], delta=.004)
            self.assertAlmostEqual((y0+y1)/2, point[1], delta=.004)
        proof = self.choose(edited,"标注与图例.zip")
        saved = self.request("save", spec, **proof)
        with ZipFile(saved["path"]) as z:
            manifest = json.loads(z.read("manifest.json"))
            self.assertEqual(manifest["style"]["appearance"]["placements"], moved)
            self.assertEqual(manifest["workspace"]["range"],[400,600])
            self.assertNotIn("placements", json.loads(z.read("record.json"))["data"])
        for bad in ({"peak:999":[.1,.4]}, {"legend":[False,.5]},
                    {"legend":[.1,1.2]}, {peak:[float("nan"),0]}, [1,2]):
            with self.assertRaises(ValueError):
                artwork.validate({"series":[{"x":[1],"y":[1],"label":"L"}]},
                                 {"placements":bad})

    def test_range_fit_panels_and_style_preview_version(self):
        first, second = self.first["result"], self.second["result"]
        cfg = dict(kind="panels", project=self.project, options={
            "panels":[dict(result=key, x=100*i, y=0, w=98, h=130) for i, key in enumerate((first,second))],
            "width":200, "height":150, "font":8, "dpi":300, "shared":False})
        proof = self.request("preview", cfg)
        self.assertEqual([r["points"] for r in proof["results"]], [201,71])
        choice = self.choose(proof, "多子图.zip")
        result = self.request("save", cfg, **choice)
        with ZipFile(result["path"]) as z:
            self.assertIn(b'"result":', z.read("manifest.json"))
            self.assertEqual(json.loads(z.read("B/record.json"))["id"], second)
            self.assertIn("420", z.read("caption.txt").decode())

    def test_report_is_an_explicit_version_set_and_inert_note(self):
        spec = dict(kind="report", project=self.project, results=[self.second["result"]],
                    options={"title":"硅 & 石英", "template":"comparison", "note":"<script>1</script>"})
        proof = self.request("preview", spec)
        args = self.choose(proof, "冻结报告.html")
        self.archive(self.preview("peaks", [300, 500]))
        response = self.request("save", spec, **args)
        html = Path(response["path"]).read_text("utf8")
        self.assertIn("硅 &amp; 石英", html)
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;1&lt;/script&gt;", html)
        self.assertIn(self.second["result"], html)
        self.assertNotIn(self.first["result"], html)
        self.assertIn("420", html)
        self.assertIn("71 点", html)
        self.assertIn("方法与版本对照", html)
        self.assertIn("data:image/png;base64,", html)
        self.assertIn(self.second["output_sha256"], html)
        self.assertIn(proof["revision"], html)
        self.assertNotIn(str(self.output), html)
        self.assertEqual([r["result"] for r in outputs.history(self.db, self.project)["items"][0]["results"]],
                         [self.second["result"]])

    def test_reject_late_or_injected_destination_and_edited_parameters(self):
        from server.export_destination import ExportCancelled
        proof = self.request("preview")
        fields = {k:proof[k] for k in ("project", "kind", "revision")}
        with patch("server.export_prompt.ask", return_value=None), self.assertRaises(ExportCancelled):
            self.request("choose", fields)
        with self.assertRaisesRegex(ValueError, "选择"):
            self.routes.figure_proof(dict(fields, action="choose", path=str(self.output / "bad.zip")))
        changed = dict(self.spec, options={"width":200})
        with self.assertRaisesRegex(ValueError, "重新预览"):
            self.request("save", changed, **self.choose(proof, "changed.zip"))
        dead = self.choose(proof, "dead.zip")
        self.request("discard", fields, ticket=dead["ticket"])
        with self.assertRaisesRegex(ValueError, "失效"):
            self.request("save", **dead)
        with self.assertRaisesRegex(ValueError, "选择"):
            self.request("save", **fields, ticket=None)
        with self.assertRaisesRegex(ValueError, "失效"):
            self.request("save", ticket="forged", revision=proof["revision"])
        with self.assertRaisesRegex(ValueError, "选择"):
            self.request("preview", target=str(self.output/"evil.zip"))
        self.assertFalse(list(self.output.iterdir()))
        self.assertFalse(outputs.history(self.db,self.project)["items"])

    def test_collision_or_disk_failure_leaves_no_success_history(self):
        proof = self.request("preview")
        args = self.choose(proof, "外部.zip")
        occupied = self.output / "外部.zip"
        occupied.write_bytes(b"preserve me")
        with self.assertRaises(FileExistsError):
            self.request("save", **args)
        self.assertEqual(occupied.read_bytes(), b"preserve me")
        occupied.unlink()
        args = self.choose(proof, "存储不足.zip")
        with patch("server.export_destination.shutil") as copier:
            copier.copyfileobj.side_effect = OSError("disk full")
            with self.assertRaisesRegex(ValueError, "disk full"):
                self.request("save", **args)
        self.assertFalse(outputs.history(self.db,self.project)["items"])
        self.assertFalse(list(self.output.iterdir()))
        self.assertFalse(list((self.root/"分析结果").glob("*.zip")))

    def test_protects_against_changed_bytes_and_wrong_project(self):
        proof = self.request("preview")
        foreign = self.db.create("另一个样品")["id"]
        with self.assertRaisesRegex(ValueError, "不属于"):
            self.request("preview", project=foreign)
        args = self.choose(proof, "篡改.zip")
        with self.db.connect() as db:
            db.execute("UPDATE assets SET content=? WHERE id=?", (synthetic(9),self.asset))
        with self.assertRaises(ValueError):
            self.request("save", **args)
        self.assertFalse(outputs.history(self.db,self.project)["items"])

    def test_raw_export_history_reuses_verified_selection_not_the_file_name(self):
        for fmt in ("csv", "svg"):
            item = self.export(self.raw, fmt, range=[404.125, 472.5])
            request = {"action":"verify","project":self.project,"output":item["output"]}
            verified = self.routes.project_outputs(request)
            self.assertEqual(verified["status"], "verified")
            selected = verified["spectrum"]
            self.assertEqual(selected["points"], 68)
            self.assertEqual(selected["range"], [404.125, 472.5])
            self.assertEqual(selected["source"]["asset"], self.asset)
            self.assertEqual(selected["source"]["channel"], 0)
            self.assertIsNone(selected["result"])
            Path(item["path"]).write_bytes(b"other")
            changed = self.routes.project_outputs(request)
            self.assertEqual(changed["status"],"changed")
            self.assertNotIn("spectrum",changed)

    def test_layer_cases(self):
        samples = json.loads(Path(__file__).with_name("artwork_cases.json").read_text("utf8"))
        self.assertEqual(len({item["id"] for item in samples}), 16)
        data = {"series":[dict(label="ABC", x=[1,2], errors=[.1,.2]), dict(label="ABC", x=[1,2])]}
        frozen = pack(data)
        for case in samples:
            with self.subTest(case=case["id"]):
                if case["accept"]:
                    artwork.validate(data, case["value"])
                else:
                    with self.assertRaises(ValueError):
                        artwork.validate(data, case["value"])
        self.assertEqual(pack(data),frozen)
