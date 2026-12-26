"""Synthetic microscopy checks. No user files, camera or sample library required."""
import base64
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from PIL import Image

from server import routes_desktop as api
from workbench.store import Projects


class StudioMicroscopy(TestCase):
    def setUp(self):
        folder = Path(self.enterContext(TemporaryDirectory(dir=Path(__file__).parent)))
        self.db = Projects(folder / "synthetic.db")
        self.enterContext(patch.object(api, "store", return_value=self.db))
        self.project = self.db.create("synthetic")["id"]
        self.path = folder / "test.jpg"
        exif = Image.Exif()
        exif[274] = 6
        exif[315] = "PRIVATE TEST"
        Image.new("RGB", (140, 200), "#256999").save(self.path, exif=exif)
        self.digest = sha256(self.path.read_bytes()).hexdigest()

    def save(self, mode):
        record = api.project_observe(dict(project=self.project, fields={"显微条件": mode},
                                          photo=str(self.path), photo_sha256=self.digest))
        source = self.db.asset(self.project, record["asset"])
        body = dict(project=self.project, asset=record["asset"], asset_sha256=source["sha256"])
        return record, body

    def test_quick_look_does_not_store_a_photo_and_checks_digest_before_archiving(self):
        inspected = api.microscopy(dict(action="inspect", photo=str(self.path)))
        self.assertEqual(inspected["photo_sha256"], self.digest)
        self.assertEqual((inspected["width"], inspected["height"]), (200, 140))
        self.assertNotIn(b"PRIVATE TEST", base64.b64decode(inspected["image"]))
        self.assertFalse(self.db.overview(self.project)["assets"])
        Image.new("RGB", (140, 200), "orange").save(self.path)
        with self.assertRaisesRegex(ValueError, "预览后已变更"):
            self.save("透射")
        self.assertFalse(self.db.overview(self.project)["assets"])

    def test_links_are_optional_and_restricted_to_the_verified_sample(self):
        raw = ("x,y\n" + "".join(f"{i},{i * 3}\n" for i in range(10, 90))).encode()
        raman = self.db.import_file(self.project, "spectrum.csv", "raman", raw)
        xrd = self.db.import_file(self.project, "powder.csv", "xrd", raw)
        digest = sha256(raw).hexdigest()
        def link(asset):
            return dict(id=asset["id"], sha256=asset.get("sha256", digest))
        body = dict(project=self.project, fields={"测点": "P1", "备注": "observed"})
        other = self.db.create("other")["id"]
        foreign = self.db.import_file(other, "spectrum.csv", "raman", raw)
        for invalid in [[link(foreign)], [link(raman), link(raman)], [dict(link(raman), sha256="d" * 64)]]:
            with self.assertRaises(ValueError):
                api.project_observe(dict(body, related=invalid))
        self.assertEqual(len(self.db.overview(self.project)["assets"]), 2)
        saved = api.project_observe(dict(body, related=[link(raman), link(xrd)]))
        source = self.db.asset(self.project, saved["asset"])
        doc = api.microscopy(dict(project=self.project, asset=saved["asset"],
                                  action="document", asset_sha256=source["sha256"]))
        self.assertFalse(doc["has_photo"])
        self.assertEqual(doc["related"], saved["data"]["related"])
        self.assertEqual([r["kind"] for r in doc["related"]], ["raman", "xrd"])
        self.assertEqual(doc["related"][0]["sha256"], digest)
        with self.assertRaises(ValueError):
            api.project_observe(dict(body, related=[link(source)]))

    def test_same_pixels_different_observations_are_not_interchangeable(self):
        first, source = self.save("透射")
        other, second = self.save("偏光")
        self.assertNotEqual(first["asset"], other["asset"])
        view = api.microscopy(dict(source, action="document"))
        self.assertEqual(view["fields"]["显微条件"], "透射")
        self.assertEqual(view["asset"], first["asset"])
        independent = api.microscopy(dict(source, action="image"))
        self.assertEqual(independent["asset_sha256"], source["asset_sha256"])
        self.assertEqual(independent["image"], view["image"])
        self.assertEqual(view["photo_sha256"], self.digest)
        self.assertEqual(view["photo_name"], self.path.name)
        with self.assertRaises(ValueError):
            api.microscopy(dict(second, asset_sha256=source["asset_sha256"], action="document"))
        cal = dict(points=[[0, 0], [100, 0]], source="stage ruler", length=0.5, unit="mm",
                   magnification="20×", direction="normal", recorded_at="2026-02-02T08:05:30Z")
        options = dict(confirmed=True, photo_sha256=self.digest, asset_sha256=source["asset_sha256"],
                       calibration=cal, items=[dict(kind="area", label="ROI 1",
                                                   points=[[10, 10], [50, 10], [50, 60], [10, 60]])])
        with self.assertRaisesRegex(ValueError, "版本"):
            api.microscopy(dict(second, action="preview", options=options))
        for update in [dict(direction=""), dict(magnification=" "), dict(recorded_at="2026-02-02"),
                       dict(recorded_at=123), dict(direction="bad\nvalue")]:
            with self.subTest(update=update), self.assertRaises(ValueError):
                api.microscopy(dict(source, action="preview",
                                    options=dict(options, calibration={**cal, **update})))
        preview = api.microscopy(dict(source, action="preview", options=options))
        self.assertEqual(preview["params"]["calibration"], cal)
        self.assertEqual(len(self.db.overview(self.project)["results"]), 2)
        result = api.project_analyze(dict(source, operation="microscopy", parent=first["id"],
                                          options=preview["params"]))
        self.assertEqual(result["data"]["microscopy"]["calibration"], cal)
        self.assertEqual(result["data"]["microscopy"]["scale"], .005)
        self.assertEqual(result["data"]["rows"][0]["单位"], "mm²")
        self.assertAlmostEqual(result["data"]["rows"][0]["数值"], .05)
        self.assertEqual(result["data"]["rows"], preview["data"]["rows"])
        self.assertEqual(result["params"]["provenance"]["parent"], first["id"])
        self.assertEqual(sha256(self.path.read_bytes()).hexdigest(), self.digest)
        revised = {**options, "calibration": {**cal, "length": 1}}
        updated = api.project_analyze(dict(source, operation="microscopy", parent=result["id"], options=revised))
        self.assertAlmostEqual(updated["data"]["rows"][0]["数值"], .2)
        original = self.db.result(self.project, result["id"])
        self.assertAlmostEqual(original["data"]["rows"][0]["数值"], .05)
        self.assertEqual(original["params"]["calibration"], cal)

    def test_observation_without_photo_opens_fields_only(self):
        record = api.project_observe(dict(project=self.project, fields={"备注": "synthetic"}))
        asset = self.db.asset(self.project, record["asset"])
        view = api.microscopy(dict(project=self.project, asset=record["asset"], action="document",
                                   asset_sha256=asset["sha256"]))
        self.assertFalse(view["has_photo"])
        self.assertEqual(view["fields"]["备注"], "synthetic")
        self.assertNotIn("image", view)
