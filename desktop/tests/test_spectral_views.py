import io
import json
import math
import tempfile
import unittest
import zipfile
from pathlib import Path

from matplotlib.figure import Figure
from workbench import spectral_views, publication
from workbench.store import Projects

CASES = json.loads(Path(__file__).with_name("gray_cases.json").read_text())


class SpectralViews(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(root.cleanup)
        self.db = Projects(Path(root.name)/"spectra.db")
        self.items = []
        for c in CASES:
            project = self.db.create(c["sample"])["id"]
            lines = ["X,Y"]
            for x in range(90,211):
                y = c["offset"] + c["height"]*math.exp(-((x-c["peak"])/5)**2)
                lines.append(f"{x},{y}")
            asset = self.db.import_file(project,"s.csv","raman","\n".join(lines).encode(),
                                        conditions=dict(point=c["point"],polarization=c["polarization"],
                                                        intensity_unit="counts"))
            self.items.append(dict(project=project,id=asset["id"]))

    def run_view(self, **options):
        first = self.items[0]
        return self.db.calculate(first["project"], first["id"], "contrast",
                                 dict(items=self.items, palette="mono", **options))

    def test_shared_scale_and_grouping(self):
        for group, panels in [("point", [[0,1],[2,3],[4,5]]),
                              ("polarization", [[0,2,4],[1,3,5]])]:
            result = self.run_view(group=group,facets=True)
            data = result["data"]
            self.assertEqual(data["spectral_view"]["panels"], panels)
            fig = Figure()
            spectral_views.draw(fig, data, publication.style(dict(mono=True,reverse=True)))
            self.assertEqual(len(fig.axes), len(panels))
            self.assertEqual(len({ax.get_ylim() for ax in fig.axes}),1)
            self.assertTrue(all(ax.xaxis_inverted() for ax in fig.axes))
            self.assertEqual(sum(len(ax.lines) for ax in fig.axes),6)
            self.assertEqual(len({line.get_marker() for ax in fig.axes for line in ax.lines}),6)
            self.assertEqual(len({tuple(c["style"]["dash"]) for c in data["series"]}),6)
            self.assertEqual(len({line.get_color() for ax in fig.axes for line in ax.lines}),1)

    def test_saved_gray_export(self):
        result = self.run_view(group="point")
        reopened = Projects(self.db.path).result(result["project"],result["id"])
        self.assertEqual(result, reopened)
        preview = publication.build(reopened, "Demo", {}, True)
        self.assertEqual(preview, publication.build(result, "Demo", {"mono":True}, True))
        self.assertNotEqual(preview, publication.build(result, "Demo", {"mono":False}, True))
        with zipfile.ZipFile(io.BytesIO(publication.build(result, "Demo", {}))) as package:
            svg = package.read("figure.svg").decode()
            for i in range(1,7):
                self.assertIn(f"-0{i}",svg)
            self.assertIn("stroke-dasharray",svg)
            self.assertIn("VV",svg)
            self.assertIn("VH",svg)
            self.assertNotIn("#0072b2",svg.lower())
            self.assertEqual(json.loads(package.read("record.json")),reopened)

    def test_six_gray_layouts(self):
        from PIL import Image
        for group, facets, width, count in [
            ("point", False, 85, 1), ("point", True, 85, 3),
            ("polarization", False, 120, 1), ("polarization", True, 120, 2),
            ("project", False, 180, 1), ("project", True, 180, 6),
        ]:
            with self.subTest(group=group, facets=facets):
                record = self.run_view(group=group, facets=facets)
                data = record["data"]
                self.assertEqual(len(data["spectral_view"]["panels"]), count)
                saved = Projects(self.db.path).result(record["project"], record["id"])
                preview = publication.build(saved, "Demo", {"width":width}, True)
                image = Image.open(io.BytesIO(preview)).convert("RGB")
                r, g, b = [channel.tobytes() for channel in image.split()]
                self.assertTrue(r == g == b)
                self.assertLess(min(r), 60)
                self.assertEqual(saved["data"], data)

    def test_exclusions_and_units(self):
        self.items[1]["exclude"]="test"
        data = self.run_view(group="point", facets=True)["data"]
        self.assertEqual([v["number"] for v in data["series"]],[1,3,4,5,6])
        self.assertIsNone(data["rows"][1]["曲线号"])
        self.assertEqual(data["statistics"][0]["有效 n"],1)
        p = self.items[-1]["project"]
        asset = self.db.import_file(p,"other.csv","raman",b"X,Y\n1,2\n2,3\n3,4",conditions={"intensity_unit":"mV"})
        self.items[-1]["id"] = asset["id"]
        with self.assertRaisesRegex(ValueError,"单位"):
            self.run_view()
        data = self.run_view(normalize=True)["data"]
        self.assertTrue(all(v["均值"] is None for v in data["statistics"]))
        self.assertTrue(data["warnings"])

