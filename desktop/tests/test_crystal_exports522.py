"""Round-trip tests for Quick structure, with disposable synthetic copies only."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock

from PIL import Image
import polyrender
import structurelib
from server import core, routes_structure as views, routes_struct_pick as edit, routes_struct_edit as ruler
from server.core import STATE
from server.export_destination import destination
from workbench.poly_raster import render
from workbench.sc_fonts import paper_font


class QuickExportTests(TestCase):
    def setUp(self):
        self.folder = TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.source = self.root / "晶体结构" / "堇青石 + A&B.cif"
        self.source.parent.mkdir()
        ref = next((Path(__file__).parent / "cordierite_refs").glob("*1527410.cif"))
        self.source.write_bytes(ref.read_bytes())
        self.hash = sha256(self.source.read_bytes()).digest()
        current = mock.patch.dict(STATE, cif=str(self.source), edit_model=None, edit_undo=[], edit_redo=[], files=[])
        current.start()
        self.addCleanup(current.stop)
        data = mock.patch.object(core.J, "data_root", return_value=str(self.root))
        data.start()
        self.addCleanup(data.stop)

    def tearDown(self):
        self.assertEqual(sha256(self.source.read_bytes()).digest(), self.hash)
        self.assertFalse(list(self.root.glob(".crystal-*")))
        self.assertFalse((self.root / "导出").exists())

    def body(self, view):
        return dict(expected_cif=str(self.source), view=view, geometry_only=True)

    def query(self, view):
        return dict(expected_cif=[str(self.source)], view=[view], w=["440"], h=["340"], ss=["1"])

    def test_explicit_source_only(self):
        STATE["cif"] = None
        legacy = views.get_cif({})
        self.assertEqual(legacy["path"], str(self.source))
        self.assertFalse(legacy["selected"])
        views.post_cif({"path": str(self.source)})
        self.assertTrue(views.get_cif({})["selected"])
        STATE["cif"] = str(self.source.with_name("gone.cif"))
        self.assertIsNone(views.get_cif({})["path"])

    def test_edit_and_history_follow_the_rendered_version(self):
        old = views.geometry({})
        self.assertFalse(old["can_undo"] or old["can_redo"])
        old_model = STATE["edit_model"]
        new = edit.edit(dict(self.body(old["view_id"]), op="move", index=0, x=.12, y=.24, z=.36))
        self.assertTrue(new["can_undo"])
        self.assertFalse(new["can_redo"])
        self.assertNotEqual(old["view_id"], new["view_id"])
        self.assertNotIn("png", new)
        self.assertEqual(new["view_id"], views.geometry({})["view_id"])
        new_model = STATE["edit_model"]
        restored = edit.undo(self.body(new["view_id"]))
        self.assertEqual(restored["view_id"], old["view_id"])
        self.assertIs(STATE["edit_model"], old_model)
        self.assertTrue(restored["can_redo"])
        self.assertEqual(edit.redo(self.body(restored["view_id"])), new)
        self.assertIs(STATE["edit_model"], new_model)
        reset = edit.reset(self.body(new["view_id"]))
        self.assertEqual(reset["view_id"], old["view_id"])
        self.assertFalse(reset["can_undo"] or reset["can_redo"])

    def test_reject_stale_source_or_model_before_writing(self):
        old = views.geometry({})
        edit.edit(dict(self.body(old["view_id"]), op="move", index=1, x=.12, y=.24, z=.36))
        for wrong_path in (False, True):
            key = views.geometry({})["view_id"] if wrong_path else old["view_id"]
            body, query = self.body(key), self.query(key)
            if wrong_path:
                body["expected_cif"] = "other.cif"
                query["expected_cif"] = ["other.cif"]
            for fn, payload in [(edit.edit, dict(body, op="delete", index=1)), (edit.undo, body),
                                (edit.redo, body), (edit.reset, body), (edit.pick, dict(query, index=["0"])),
                                (views.figure, query), (views.anim, query), (views.panels, query),
                                (views.view_export, body), (edit.export, dict(query, save=["1"]))]:
                target = self.root / "stale.png"
                with self.subTest(wrong_path=wrong_path, fn=fn.__name__), destination(target):
                    with self.assertRaisesRegex(ValueError, "已更改|已切换"):
                        fn(payload)
                    self.assertFalse(target.exists())
        self.assertEqual(len(STATE["edit_undo"]), 1)

    def test_invalid_or_failed_edit_does_not_consume_history(self):
        key = views.geometry({})["view_id"]
        body = self.body(key)
        for op in [dict(op="delete", index=-1), dict(op="move", index=0, x=float("inf"), y=0, z=0)]:
            with self.assertRaises(ValueError):
                edit.edit(dict(body, **op))
        with mock.patch.object(edit, "_react", side_effect=OSError("no image")), self.assertRaises(OSError):
            edit.edit(dict(body, geometry_only=False, op="delete", index=2))
        self.assertEqual(views.geometry({})["view_id"], key)
        self.assertEqual(STATE["edit_undo"], [])

    def test_outputs_include_edited_sites_and_non_silicon_centre(self):
        old = views.geometry({})
        new = edit.edit(dict(self.body(old["view_id"]), op="supercell", a=2, b=1, c=1))
        model = STATE["edit_model"]
        self.assertEqual(len(model["atoms"]), 2*len(old["atoms"]))
        centre = next(p["index"] for p in structurelib.polyhedra(model) if p["element"] == "Mg")
        q = self.query(new["view_id"])
        for kind, fn, method, opts in [
                ("figure.png", views.figure, "render_poly", {}),
                ("pair.png", views.panels, "render_panels", dict(context=["cell"], centre=[str(centre)], element=["Mg"])),
                ("rotation.gif", views.anim, "render_anim", dict(frames=["6"]))]:
            path = self.root / kind
            with self.subTest(kind=kind), destination(path), mock.patch.object(
                    polyrender, method, wraps=getattr(polyrender, method)) as renderer:
                result = fn(dict(q, **opts))
                self.assertEqual(result["path"], str(path))
                if fn == views.panels:
                    a, b = renderer.call_args.args[1]
                    self.assertIs(a["model"], model)
                    self.assertIs(b["model"], model)
                    self.assertEqual(a["opts"]["cluster"], dict(centre=centre, element="Mg", shells=1))
                    self.assertEqual(b["opts"], {"show_cell": True})
                else:
                    self.assertIs(renderer.call_args.args[0], model)
                with Image.open(path) as im:
                    self.assertEqual(im.size, (440, 340))
                    if fn == views.anim:
                        self.assertEqual(im.n_frames, 6)
        data = core.structure_png(500, 360, True, query=q)
        self.assertEqual(len(data["geom"]["atoms"]), len(model["atoms"]))
        wrong = self.root / "element.png"
        with destination(wrong), self.assertRaisesRegex(ValueError, "元素"):
            views.panels(dict(q, context=["cell"], centre=[str(centre)], element=["Si"]))
        self.assertFalse(wrong.exists())

    def test_periodic_sites_are_unique_read_only_and_measured_at_the_clicked_image(self):
        import math
        g = views.geometry({})
        model = STATE["edit_model"]
        images = g["periodic_sites"]
        self.assertEqual(len(g["atoms"]), 120)
        self.assertEqual(len(images), 36)
        self.assertEqual(len({(row["source_index"], tuple(row["shift"])) for row in images}), 36)
        self.assertEqual(len(polyrender.build_scene(model)[1]), 76 + 36)
        for i, row in enumerate(images, start=120):
            site = g["atoms"][row["source_index"]]
            self.assertEqual(row["index"], i)
            self.assertEqual(site["element"], "O")
            self.assertTrue(any(v < 0 or v > 1 for v in row["frac"]))
            self.assertEqual([v+d for v, d in zip(site["frac"], row["shift"])], row["frac"])
            for k, key in enumerate("xyz"):
                delta = sum(axis[k]*d for axis, d in zip(g["cell_axes"], row["shift"]))
                self.assertAlmostEqual(row[key] - site[key], delta, places=7)
        image = next(row for row in images if row["source_index"] == 98 and row["shift"] == [0,0,-1])
        key = g["view_id"]
        q = dict(i=["98"], j=[str(image["index"])], view=[key])
        with self.assertRaises(ValueError):
            ruler.measure(q)
        with self.assertRaises(ValueError):
            ruler.measure(dict(q, images=["1"], view=["wrong"]))
        reply = ruler.measure(dict(q, images=["1"]))
        self.assertEqual(reply["d12"], round(g["cell"][2], 3))
        centre = next(p for p in structurelib.polyhedra(model) if p["index"] == 60)
        neighbours = [n for n in centre["neighbours"] if n["image"]]
        self.assertEqual(len(neighbours), 3)
        def find(n):
            return next(row for row in images if row["source_index"] == n["index"]
                        and row["shift"] == list(n["shift"]))
        first, second = [find(n) for n in neighbours[:2]]
        q = dict(i=[str(first["index"])], j=["60"], k=[str(second["index"])],
                 images=["1"], view=[key])
        result = ruler.measure(q)
        a, b, c = [tuple(item[k] for k in "xyz") for item in [first, g["atoms"][60], second]]
        ab, bc, ac = math.dist(a, b), math.dist(b, c), math.dist(a, c)
        truth = math.degrees(math.acos((ab**2 + bc**2 - ac**2)/(2*ab*bc)))
        self.assertEqual(result["angle"], round(truth, 2))
        with self.assertRaises(ValueError):
            edit.edit(dict(self.body(key), op="delete", index=image["index"]))
        self.assertEqual(len(STATE["edit_model"]["atoms"]), 120)

    def test_panel_marker_and_language_are_independent_of_model_data(self):
        g = views.geometry({})
        target = self.root / "AB.png"
        with destination(target), mock.patch.object(polyrender, "render_panels",
                wraps=polyrender.render_panels) as fn:
            views.panels(dict(self.query(g["view_id"]), context=["cell"], centre=["60"],
                              language=["zh"], periodic=["zh"], w=["900"], h=["410"]))
        a, b = fn.call_args.args[1]
        self.assertEqual(a["caption"], "Mg #61 · 局部配位")
        self.assertEqual(b["caption"], "整体结构")
        self.assertEqual([p["opts"]["periodic"] for p in (a,b)], ["zh", "zh"])
        self.assertEqual(g["view_id"], views.geometry({})["view_id"])

    def test_no_empty_image_or_overwriting_sibling_scratch_files(self):
        path = self.root / "panels.png"
        sentinel = self.root / "_panel_0.png"
        sentinel.write_bytes(b"user content")
        data = dict(cell_matrix=[[5,0,0],[0,5,0],[0,0,5]], bonds=[],
                    atoms=[dict(element="O", cart=(1, 1, 1))])
        with self.assertRaisesRegex(ValueError, "没有可绘制"):
            polyrender.render_panels(path, [dict(model=data)], width=440, height=300)
        self.assertFalse(path.exists())
        polyrender.render_panels(path, [dict(src=str(self.source))], width=440, height=300)
        self.assertEqual(sentinel.read_bytes(), b"user content")


class PublicationDepthTests(TestCase):
    def test_crossing_planes_and_sphere_occlusion(self):
        red, blue, green = (220, 0, 0), (0, 0, 210), (0, 230, 0)
        # Both triangles have the same footprint. The nearer one changes
        # halfway across the image. No ordering by mean depth can solve it.
        t1 = [(0, 0, -40), (80, 0, 40), (0, 80, -40)]
        t2 = [(0, 0, 0), (80, 0, 0), (0, 80, 0)]
        for size, planes in [(13, [(t1, red, 255), (t2, blue, 255)]),
                             (224, [(t2, blue, 255), (t1, red, 255)])]:
            image = Image.new("RGB", (80, 80), "white")
            render(image, [((10, 10, -10), 4, green), ((10, 32, 5), 4, green)], planes,
                   [(((8, 18, -1), (75, 18, -1)), (0,0,0), 255, 2)], tile=size)
            self.assertEqual(image.getpixel((10, 10)), blue)
            self.assertEqual(image.getpixel((10, 18)), blue)
            self.assertEqual(image.getpixel((58, 10)), red)
            self.assertGreater(image.getpixel((10, 32))[1], 160)

    def test_translucent_coplanar_faces_have_no_internal_seam(self):
        a, b, c, d = [(x, y, 0) for x, y in ((0,0),(32,0),(32,32),(0,32))]
        im = Image.new("RGB", (32, 32), "white")
        render(im, [], [(pts, (255,0,0), 128) for pts in ([a,b,c], [c,d,a])], [], tile=7)
        self.assertEqual(im.getcolors(), [(1024, (255, 127, 127))])
        masks = []
        result = structurelib._coordination_faces([a,b,c,d], (0,0,-3), masks)
        self.assertEqual(len(result), 2)
        self.assertCountEqual(masks, [3, 6])

    def test_font_chain_preserves_subscripts_superscripts_and_rare_han(self):
        self.assertEqual(paper_font(18).getname()[0], "Crystal Serif SC")
        self.assertEqual(paper_font(18, "rare").getname()[0], "Crystal Sans SC")
        face = paper_font(30, "math")
        tofu = bytes(face.getmask("\u0378"))
        for ch in "⁻₂":
            self.assertNotEqual(bytes(face.getmask(ch)), tofu)
