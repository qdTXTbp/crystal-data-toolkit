"""Verify the desktop A/B proof and the native save boundary with a local reference."""
import base64
from hashlib import sha256
import io
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock

from PIL import Image

import polyrender
from server import core, export_destination, export_prompt, routes_structure as views

_ROUTE = "/api/structure/panels"


class ReviewPanels(TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.source = self.folder / "堇青石 + A&B.cif"
        ref = next((Path(__file__).parent / "cordierite_refs").glob("*1527410.cif"))
        self.source.write_bytes(ref.read_bytes())
        self.original = sha256(self.source.read_bytes()).digest()
        self.enterContext(mock.patch.dict(core.STATE, cif=str(self.source), edit_model=None,
                                         edit_undo=[], edit_redo=[], files=[]))
        self.enterContext(mock.patch.object(core.J, "data_root", return_value=str(self.folder)))
        view = views.geometry({})["view_id"]
        self.params = dict(expected_cif=[str(self.source)], view=[view], centre=["60"],
                           element=["Mg"], context=["cell"], w=["1600"], h=["800"],
                           cols=["2"], periodic=["zh"], language=["zh"],
                           yaw=["34.123"], pitch=["-17.902"], roll=["62.03"])
        self.saved = self.folder / "局部与整体.png"
        self.picker = self.enterContext(mock.patch.object(export_prompt, "ask", return_value=self.saved))

    def tearDown(self):
        self.assertEqual(sha256(self.source.read_bytes()).digest(), self.original)
        self.assertFalse((self.folder / "导出").exists())
        self.assertFalse(list(self.folder.glob(".crystal-*")))

    def run_route(self, **kwargs):
        return export_destination.run_interactive("GET", _ROUTE, views.panels, dict(self.params, **kwargs))

    def proof(self):
        with mock.patch.object(export_destination, "export_target", side_effect=AssertionError("wrote during preview")), \
                mock.patch.object(polyrender.tempfile, "TemporaryDirectory", side_effect=AssertionError("wrote panel")):
            preview = self.run_route(preview=["1"])
        self.picker.assert_not_called()
        self.assertEqual(list(self.folder.iterdir()), [self.source])
        self.assertNotIn("path", preview)
        png = base64.b64decode(preview["png"], validate=True)
        self.assertEqual(sha256(png).hexdigest(), preview["review_sha256"])
        with Image.open(io.BytesIO(png)) as image:
            self.assertEqual(image.size, (1600, 800))
            for left in [0, 809]:
                # Both subplots must contain a substantial structure besides labels.
                section = image.crop((left+130, 95, left+745, 695)).convert("L")
                self.assertGreater(sum(section.histogram()[:240]), 1500)
        return preview["review_sha256"], png

    def test_exact_reviewed_pixels_and_native_prompt(self):
        digest, png = self.proof()
        result = self.run_route(review_sha256=[digest])
        self.picker.assert_called_once()
        self.assertEqual(self.saved.read_bytes(), png)
        self.assertEqual(result["path"], str(self.saved))
        self.assertNotIn("png", result)
        with self.assertRaises(FileExistsError):
            self.run_route(review_sha256=[digest])
        self.assertEqual(self.saved.read_bytes(), png)

    def test_changed_orientation_invalidates_review(self):
        digest, _ = self.proof()
        with self.assertRaisesRegex(ValueError, "图像与预览不一致"):
            self.run_route(review_sha256=[digest], roll=["0"])
        self.assertFalse(self.saved.exists())

    def test_cancel_and_stale_source_never_save(self):
        self.picker.return_value = None
        with self.assertRaises(export_destination.ExportCancelled):
            self.run_route(review_sha256=["b"*64])
        self.picker.return_value = self.saved
        with self.assertRaisesRegex(ValueError, "已更改"):
            self.run_route(review_sha256=["b"*64], view=["invalid"])
        with self.assertRaisesRegex(ValueError, "已切换"):
            self.run_route(preview=["1"], expected_cif=["another.cif"])
        with self.assertRaisesRegex(ValueError, "保存位置"):
            views.panels(dict(self.params, review_sha256=["b"*64]))
        self.assertFalse(self.saved.exists())

    def test_no_client_path_duplicate_or_alternative_source(self):
        for args in (dict(out=[str(self.saved)]), dict(path=[str(self.saved)]),
                     dict(save=["1"]), dict(cifs=[str(self.source)]), dict(ss=["4"]),
                     dict(w=["5999"]), dict(centre=["60","1"]), dict(context=[""]),
                     dict(pitch=["nan"]), dict(yaw=["inf"]), dict(roll=["1e309"]),
                     dict(review_sha256=["b"*64]), dict(view=[])):
            with self.subTest(args=args), self.assertRaises(ValueError):
                self.run_route(preview=["1"], **args)
        self.picker.assert_not_called()
        self.assertIsNotNone(export_prompt.plan_for("GET", _ROUTE, {"preview": ["1", "0"]}))
        self.assertIsNotNone(export_prompt.plan_for("GET", _ROUTE, {}))
        self.assertFalse(self.saved.exists())

    def test_roll_acts_after_yaw_and_pitch(self):
        import math
        # Coordinate basis: x -> -z on +90° Y; -z -> +y on +90° X;
        # +y -> -x on +90° Z (positive depth is toward the viewer).
        actual = polyrender._rot((1., 0., 0.), *([math.pi/2]*3))
        for computed, reference in zip(actual, (-1, 0, 0)):
            self.assertAlmostEqual(computed, reference, places=12)
