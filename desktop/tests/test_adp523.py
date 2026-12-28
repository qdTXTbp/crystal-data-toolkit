"""Independent ADP checks, ray depths, IDs and printing constraints."""
import csv
from hashlib import sha256
from io import BytesIO, StringIO
import json
import math
from pathlib import Path
from unittest import TestCase

import numpy as np
from PIL import Image

from workbench import crystal_adp as adp
from workbench import crystal_adp_render as plot
from workbench import paper_tables, poly_raster, publication, result_tables


# A numerical control transcribed from the crystallographic tables in
# Massoni & Chevreux (2016), doi:10.1107/S2056989016014225. The space
# group in Table 1 is P -1. The rows marked with a star contain Uiso,
# not measured anisotropic components. Only Hf1 has a full set.
HAFNIUM = b"""data_hf_reference
_cell_length_a 6.6123
_cell_length_b 8.7948
_cell_length_c 5.41074
_cell_angle_alpha 92.603
_cell_angle_beta 94.0843
_cell_angle_gamma 71.3262
_space_group_IT_number 2
loop_
_atom_site_label
_atom_site_fract_x
_atom_site_fract_y
_atom_site_fract_z
_atom_site_adp_type
_atom_site_U_iso_or_equiv
Na1 .8823 .0970 .2630 Uiso .035(4)
Na2 .3456 .5024 .7608 Uiso .011(3)
Hf1 .2880 .2710 .2201 Uani .0158(7)
Si1 .6528 .1435 .7769 Uiso .010(3)
Si2 .9381 .3380 .6861 Uiso .006(2)
O1 .307 .0382 .172 Uiso .0030(15)
O2 .865 .1777 .727 Uiso .0030(15)
O3 .494 .2081 .530 Uiso .0030(15)
O4 .562 .2522 .020 Uiso .0030(15)
O5 -.003 .3116 .401 Uiso .0030(15)
O6 .120 .3300 .872 Uiso .0030(15)
O7 .284 .5148 .288 Uiso .0030(15)
loop_
_atom_site_aniso_label
_atom_site_aniso_U_11
_atom_site_aniso_U_22
_atom_site_aniso_U_33
_atom_site_aniso_U_12
_atom_site_aniso_U_13
_atom_site_aniso_U_23
Hf1 .0148(10) .0177(11) .0126(10) .0003(7) .0035(7) .0111(8)
"""


def reference(name):
    return (Path(__file__).parent / "crystal_refs" / name).read_bytes()


def table(raw):
    return adp.analyze(raw, "adp_table", {})[1]


def view(raw=None, **options):
    return adp.analyze(raw if raw is not None else adp.example_cif(),
                       "adp_ellipsoids", options)[1]


class CoreCIFTests(TestCase):
    def test_adp_csv_preserves_signed_terms_and_uncertainties(self):
        raw = adp.example_cif()
        row = raw.split(b"_atom_site_aniso_U_23", 1)[1].decode().strip()
        expected = [line.split() for line in row.splitlines()]
        data = table(raw)
        # The project export marks its operation differently from the raw analysis.
        for kind in ("method", "research"):
            saved = publication.csv_result({kind: "adp_table", "rows": data["rows"]})
            cells = list(csv.reader(StringIO(saved.decode("utf-8-sig"), newline="")))
            self.assertEqual(cells[1:], expected)
            self.assertEqual(cells[2][-1], "-0.0004(1)")

    def test_csv_numeric_exception_cannot_hide_formulas_or_controls(self):
        good = ["-.01(34)", "-1(2)", "+2.00", "-4.2e-4", "-3.0(2)E-2",
                "+1.02e+3(5)", "-5.0(0)", "Mg1", "?", ".", 0.5, None]
        bad = ["=-1(2)", "@SUM(2)", "+SUM(2)", "-1+2", "-1(2)+1", "-1(2) ",
               " -1(2)", "\t-1(2)", "\r-1", "\n+1", "\x00-1", "\ufeff=1",
               " \u200b-1", "-1(2)\n", "--1(2)", "+-1(2)", "-1(2)(3)", "-1((2))",
               "-1(2)e-1(4)", "-1(2)e--1", "-1()", "-1(2)Å", "-.e2", "-１(2)"]
        for marker in ({"method": "sensor"}, {"research": "adp_table"}, {}):
            with self.subTest(marker=marker):
                fields = {} if marker else dict(site_id=1, label="O1", element="O", occupancy=1)
                rows = [{**fields, "=column": value} for value in good + bad]
                out = publication.csv_result({**marker, "rows": rows}).decode("utf-8-sig")
                cells = list(csv.reader(StringIO(out, newline="")))
                self.assertEqual(cells[0][-1], "'=column")
                self.assertEqual([r[-1] for r in cells[1:]],
                                 ["" if v is None else str(v) for v in good] + ["'" + v for v in bad])

    def test_no_bare_ueq_as_anisotropic_tensor(self):
        raw = adp.example_cif().split(b"loop_\n_atom_site_aniso_label")[0]
        with self.assertRaisesRegex(ValueError, "六分量"):
            table(raw)
        raw = HAFNIUM.replace(b"Uiso", b"?")
        scene = view(raw, center="Hf1", radius=2.36, element="O")["adp_scene"]
        self.assertEqual(scene["counts"], dict(position=6, isotropic=0, anisotropic=1))
        for obj in scene["atoms"][1:]:
            self.assertIsNone(obj["radii"])
            self.assertIsNone(obj["axes"])

    def test_raw_order_su_and_missing_values_are_preserved(self):
        # CIF order is not guaranteed to match the fractional-coordinate loop.
        demo = adp.example_cif()
        header, items = demo.split(b"Mg1 0.0100(2)")
        lines = (b"Mg1 0.0100(2)"+items).splitlines()
        raw = header+b"\n".join(lines[::-1])
        raw = raw.replace(b"0.0100(2)", b"1.00(2)e-2").replace(b"0.0225(3)", b"2.25e-2(3)")
        raw = raw.replace(b"0.0400(4)", b"?").replace(b"0.0000(1)", b".", 1)
        data = table(raw)
        self.assertEqual(list(data["rows"][0].values())[:5], ["Mg1", "1.00(2)e-2", "2.25e-2(3)", "?", "."])
        first = data["adp"]["records"][0]
        self.assertEqual(first["values"][:4], [.01, .0225, None, None])
        self.assertEqual(first["su"][:4], [.0002, .0003, None, None])
        self.assertEqual(first["state"], "missing")
        self.assertIsNone(first["u_cart"])
        self.assertTrue(any("不全" in t for t in data["warnings"]))

    def test_dotted_names_and_separate_uncertainty(self):
        raw = HAFNIUM.replace(b"_atom_site_aniso_", b"_atom_site_aniso.")
        raw = raw.replace(b"_atom_site_aniso.U_11\n", b"_atom_site_aniso.U_11\n_atom_site_aniso.U_11_su\n")
        raw = raw.replace(b".0148(10)", b".0148 .0010")
        data = table(raw)
        self.assertEqual(data["adp"]["records"][2]["su"][0], .001)
        self.assertEqual(data["rows"][2]["U¹¹ (Å²)"], "0.0148(10)")
        with self.assertRaisesRegex(ValueError, "不一致"):
            table(raw.replace(b".0148 .0010", b".0148(9) .0010"))

    def test_b_is_converted_with_its_uncertainty(self):
        raw = adp.example_cif().replace(b"_atom_site_aniso_U_", b"_atom_site_aniso_B_")
        d = table(raw)
        first = d["adp"]["records"][0]
        self.assertEqual(first["source"], "B")
        self.assertEqual(first["raw"][0], "0.0100(2)")
        self.assertAlmostEqual(first["values"][0], .0100/(8*math.pi**2), places=14)
        self.assertAlmostEqual(first["su"][0], .0002/(8*math.pi**2), places=14)

    def test_no_ambiguity_wrong_labels_damaged_loops_or_nonfinite_tokens(self):
        demo = adp.example_cif()
        for raw in (b"", demo+demo, demo.rstrip() + b" 0.1", demo.replace(b"Si1 Si", b"Mg1 Si"),
                    demo.replace(b"Mg1 0.0100", b"C99 0.0100"),
                    demo.replace(b"0.0100(2)", b"NaN"), demo.replace(b"0.0100(2)", b"Inf"),
                    demo.replace(b"0.0100(2)", b"2.0(1)e-2(1)"),
                    demo.replace(b"0.0100(2)", b"1.e8000000000"),
                    demo.replace(b"_atom_site_aniso_U_12", b"_atom_site_aniso_U_11")):
            with self.subTest(sha=sha256(raw).hexdigest()[:10]), self.assertRaises(ValueError):
                table(raw)

    def test_invalid_tensor_is_tabulated_but_cannot_draw(self):
        raw = HAFNIUM.replace(b".0148(10)", b"-.0148(10)")
        d = table(raw)
        self.assertEqual(d["rows"][2]["U¹¹ (Å²)"], "-.0148(10)")
        self.assertEqual(d["adp"]["records"][2]["state"], "non_positive")
        with self.assertRaisesRegex(ValueError, "正定"):
            view(raw, center="Hf1", element="O")

    def test_conflicting_site_symmetry_is_not_silently_averaged(self):
        raw = reference("cod_9011577.cif").replace(b"0.00155", b"0.00200")
        d = table(raw)
        self.assertEqual(d["adp"]["records"][0]["state"], "site_symmetry_conflict")
        with self.assertRaisesRegex(ValueError, "正定"):
            view(raw, center="C1")


class ProbabilityControls(TestCase):
    def test_probability_is_three_dimensional_not_a_2d_confidence_curve(self):
        seen = []
        for probability in (50, 99):
            scene = view(probability=probability)["adp_scene"]
            atom = scene["atoms"][0]
            k = scene["factor"]
            # Analytic spherical integral of the unit normal distribution.
            integral = math.erf(k/math.sqrt(2)) - k*math.sqrt(2/math.pi)*math.exp(-.5*k*k)
            self.assertAlmostEqual(integral, probability/100, places=14)
            np.testing.assert_allclose(atom["radii"], np.array([.1, .15, .2])*k, atol=1e-14)
            self.assertEqual(scene["counts"]["anisotropic"], 7)
            seen.append(plot._frame(scene, (610, 490))[0])
        np.testing.assert_allclose(*seen, atol=1e-10)
        for invalid in (.5, 0, 100, "99%", True):
            with self.subTest(value=invalid), self.assertRaises(ValueError):
                view(probability=invalid)

    def test_hexagonal_graphite_repeated_eigenspace(self):
        # COD 9011577 has a=b, gamma=120 and U11=U22=2*U12. The basal
        # plane is isotropic in Cartesian coordinates. A naive eigensolve
        # on unconverted U would split its two equal radii.
        data = view(reference("cod_9011577.cif"), center="C1")
        record = data["adp"]["records"][0]
        np.testing.assert_allclose(record["u_cart"], np.diag([.0031, .0031, .016]), atol=1e-14)
        self.assertEqual(record["su"], [None]*6)
        self.assertAlmostEqual(record["ueq"], .0074)
        k = 1.5381722544550522
        np.testing.assert_allclose(data["adp_scene"]["atoms"][0]["radii"],
                                   np.sqrt([.0031, .0031, .016])*k, atol=1e-13)

    def test_general_position_tensor_rotates_under_nontrivial_symmetry(self):
        d = view(reference("cod_9007668.cif"), scope="cell", element="As")
        sites = [o for o in d["adp_scene"]["atoms"] if o["label"] == "Fe" and not any(o["shift"])]
        self.assertEqual(len(sites), 4)
        self.assertEqual({round(o["u_cart"][0][1], 7) for o in sites}, {-.00010, .00010})
        for item in sites:
            np.testing.assert_allclose(item["radii"], sites[0]["radii"], atol=1e-14)

    def test_published_triclinic_hafnium_disilicate(self):
        opts = dict(center="Hf1,Si1,Si2", element="O", radius=2.36, scope="cell", probability=99)
        params, d = adp.analyze(HAFNIUM, "adp_ellipsoids", opts)
        replay = adp.analyze(HAFNIUM, "adp_ellipsoids", json.loads(json.dumps(params)))
        self.assertEqual(replay, (params, d))
        json.dumps(d, allow_nan=False)
        scene = d["adp_scene"]
        self.assertEqual(scene["counts"], {"anisotropic": 2, "isotropic": 32, "position": 0})
        self.assertEqual(sorted(len(p["faces"]) for p in scene["polyhedra"]), [4, 4, 4, 4, 8, 8])
        self.assertTrue(any(any(a["shift"]) for a in scene["atoms"]))
        self.assertAlmostEqual(d["adp"]["records"][2]["ueq"], .0158, delta=.0007)
        distances = {(n["center"], n["label"]): n["distance"] for n in d["neighbors"]}
        for label, expected in {("Hf1", "O1"):2.017, ("Hf1", "O3"):2.060,
                                ("Si1", "O2"):1.567, ("Si1", "O3"):1.644}.items():
            self.assertAlmostEqual(distances[label], expected, delta=.004)
        # Independent reciprocal-space quadratic form vs Cartesian ellipsoid.
        a = np.asarray(scene["basis"]).T
        reciprocal = np.linalg.inv(a).T
        u = np.array([[.0148,.0003,.0035], [.0003,.0177,.0111], [.0035,.0111,.0126]])
        site = next(x for x in scene["atoms"] if x["label"] == "Hf1")
        axes = np.asarray(site["axes"])
        radius = np.asarray(site["radii"])
        for hkl in ((1,2,0),(-1,1,4),(0,0,-1),(1,-1,-1)):
            q = np.asarray(hkl) * np.linalg.norm(reciprocal, axis=0)
            principal = axes.T @ (reciprocal @ hkl)
            self.assertAlmostEqual(q @ u @ q, np.sum((principal*radius)**2)/scene["factor"]**2, places=14)


class DepthRendering(TestCase):
    def test_tilted_ellipsoid_matches_analytic_ray_intersection(self):
        # Major axis in xz at 45 degrees. At x=4 rays on opposite sides
        # have different front depth despite an identical 2-D footprint.
        angle = math.pi/4
        c, s = math.cos(angle), math.sin(angle)
        axes = np.array([[c,0,-s],[0,1,0],[s,0,c]])
        radii = np.array([12., 7., 4.])
        geo = plot._Ellipsoid(axes, radii, .42)
        z = np.full((1, 3), -np.inf)
        rgb = np.ones((1, 3, 3))
        geo.paint(np.array([[-4., 4., 15.]]), np.array([[0.]]), z, rgb, (0.,0.,2.), np.ones(3))
        self.assertGreater(z[0, 1], z[0, 0])
        self.assertTrue(np.isneginf(z[0, 2]))
        for index, x in enumerate((-4., 4.)):
            dz = z[0, index] - 2.
            self.assertAlmostEqual(((x+dz)*c/12)**2 + ((x-dz)*c/4)**2, 1., places=12)

    def test_bonds_and_polygons_share_front_surface_with_ellipsoids(self):
        geo = plot._Ellipsoid(np.eye(3), np.array([20., 10., 8.]), .42)
        items = [((30., 30., 0.), 20., (200, 90, 10), geo)]
        def sample(height, tile):
            image = Image.new("RGB", (60, 60), "white")
            face = ((0.,0.,height), (60.,0.,height), (30.,60.,height))
            line = [(0.,30.,height), (60.,30.,height)]
            poly_raster.render(image, (), [(face, (0,255,0), 255)], [(line,(0,0,255),255,2.)],
                               tile=tile, ellipsoids=items)
            return np.array(image)
        back = sample(2., 13)
        front = sample(10., 13)
        self.assertGreater(back[30,30,0], 0)
        self.assertTupleEqual(tuple(front[30,30]), (0,0,255))
        self.assertTupleEqual(tuple(front[25,30]), (0,255,0))
        np.testing.assert_array_equal(back, sample(2., 64))

    def test_rotation_common_projection_and_transparency(self):
        for yaw in (0., 44., -97.):
            scene = view(camera={"yaw":yaw, "pitch":-19.})["adp_scene"]
            image, points, _, _, scale = plot.raster(scene, (290, 231), 150)
            projected = np.asarray([o["position"] for o in scene["atoms"]]) @ np.asarray(scene["rotation"]).T
            np.testing.assert_allclose(points-points[0], (projected-projected[0])*[scale, -scale, scale],
                                       atol=1e-10)
            clear = plot.raster(scene, (290, 231), 150, transparent=True)[0]
            self.assertEqual(clear.getextrema()[-1], (0,255))
            alpha = np.asarray(clear)[:, :, 3]
            self.assertTrue(((alpha > 0) & (alpha < 255)).any())
            flattened = Image.alpha_composite(Image.new("RGBA", clear.size, "white"), clear).convert("RGB")
            self.assertLessEqual(np.max(np.abs(np.asarray(flattened, dtype=float) - np.asarray(image))), 1.)
        mono = np.asarray(plot.raster(scene, (310, 280), 150, mono=True)[0])
        np.testing.assert_array_equal(mono[:,:,0], mono[:,:,2])

    def test_printed_adp_text_is_legible_in_narrow_columns(self):
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        from matplotlib.figure import Figure
        from itertools import combinations

        local = {"Mg1", "O1", "O2", "O3", "O4", "O5", "O6", "Mg", "O"}
        cases = [
            (view(), local | {"50%"}),
            (view(probability=99), local | {"99%"}),
            (view(scope="cell", probability=99, center="Mg1,Si1"), {"Mg", "Si", "Na", "O", "99%"}),
            (view(HAFNIUM, center="Hf1", element="O", radius=2.45), {"Hf1", "Uiso 6", "50%"}),
        ]
        for data, required in cases:
            data["research"] = dict(operation="adp_ellipsoids", figure=True)
            for width, font, dpi in ((70, 8, 300), (70, 6, 300), (85, 8, 600)):
                with self.subTest(width=width, font=font, dpi=dpi, summary=data["summary"]):
                    cfg = publication.style(dict(width=width, font=font, dpi=dpi))
                    fig = Figure(figsize=(width/25.4, 78/25.4), dpi=150, layout="constrained")
                    canvas = FigureCanvasAgg(fig)
                    publication.render(data, *result_tables.matrix(data), cfg, target=fig)
                    canvas.draw()
                    ax, = fig.axes
                    texts = [t for t in ax.texts if t.get_text()]
                    actual = {t.get_text() for t in texts}
                    self.assertTrue(required | {"a","b","c"} <= actual, actual)
                    self.assertTrue(any(s.endswith(" Å") for s in actual))
                    extents = []
                    for text in texts:
                        self.assertGreaterEqual(text.get_fontsize(), 6., text.get_text())
                        box = text.get_window_extent(canvas.get_renderer())
                        if text.get_path_effects():
                            box = box.padded(.75*fig.dpi/72.)  # 1.5 pt outline
                        for p in box.get_points():
                            self.assertTrue(ax.bbox.contains(*p), text.get_text())
                        extents.append((text.get_text(), box))
                    for (label, a), (other, b) in combinations(extents, 2):
                        self.assertFalse(a.overlaps(b), (label, other))
                    fig.clear()

    def test_preview_and_exports_match_scale_caption_and_all_label_positions(self):
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        from matplotlib.figure import Figure
        data = view()
        data["research"] = dict(operation="adp_ellipsoids", figure=True)
        layouts = []
        for preview, dpi in [(True, 300), (False, 300), (False, 600)]:
            cfg = publication.style(dict(width=70, font=8, dpi=dpi))
            fig = Figure(figsize=(70/25.4, 78/25.4), dpi=150, layout="constrained")
            FigureCanvasAgg(fig)
            publication.render(data, *result_tables.matrix(data), cfg, preview=preview, target=fig)
            ax, = fig.axes
            layouts.append({t.get_text(): [t.get_fontsize(), *(
                np.asarray(t.get_position()) / ax.get_xlim()[1])] for t in ax.texts if t.get_text()})
            fig.clear()
        for other in layouts[1:]:
            self.assertEqual(other.keys(), layouts[0].keys())
            for label in other:
                np.testing.assert_allclose(other[label], layouts[0][label], atol=1e-8)

    def test_actual_research_renderer_exports_transparent_85mm(self):
        data = view()
        data["research"] = dict(operation="adp_ellipsoids", figure=True)
        cfg = publication.style(dict(width=85, dpi=300, transparent=True))
        files = publication.render(data, *result_tables.matrix(data), cfg)
        self.assertTrue(files["figure.pdf"].startswith(b"%PDF"))
        self.assertIn(b"<svg", files["figure.svg"])
        with Image.open(BytesIO(files["figure.png"])) as png:
            self.assertAlmostEqual(png.width, 85*300/25.4, delta=1.)
            self.assertEqual(png.mode, "RGBA")
            self.assertEqual(png.getextrema()[-1], (0, 255))


class WideScientificTables(TestCase):
    def test_every_tensor_component_and_site_survives_split(self):
        data = table(adp.example_cif())
        head, rows = result_tables.matrix(data)
        paper = {"title":"", "note":""}
        import matplotlib as mpl
        for width in (70, 85, 180, 220):
            style = publication.style(dict(width=width, font=8))
            with self.subTest(width=width), mpl.rc_context(publication.print_settings(style)):
                layout = paper_tables.page_layout(paper, head, rows, style, groups=data["table_groups"])
                parts = layout.get("parts", [layout])
                self.assertEqual(len(parts), 2 if width <= 85 else 1)
                for part in parts:
                    labels = ["".join(cells[0]) for cells,_ in part["lines"][1:]]
                    self.assertEqual(labels, [r[0] for r in rows])
                    self.assertFalse(part["footer"])
                total = sum(len(part["widths"])-1 for part in parts)
                self.assertEqual(total, 6)

    def test_grouped_table_manifest_and_derived_sample_column(self):
        data = table(adp.example_cif())
        style = publication.style(dict(width=85, font=8))
        info = {}
        publication.render(data, *result_tables.matrix(data), style, preview=True, table_info=info)
        self.assertEqual(info["columns"], 7)
        self.assertEqual(info["shown"], 13)
        self.assertEqual(info["groups"], [[0,1,2,3], [0,4,5,6]])
        head, rows = result_tables.matrix(data)
        import matplotlib as mpl
        with mpl.rc_context(publication.print_settings(style)):
            layout = paper_tables.page_layout({"title":"", "note":""}, ["样品", *head],
                [["A01", *r] for r in rows], style, 120, total_rows=80)
        self.assertTrue(all(g[:2] == [0,1] for g in layout["groups"]))
        self.assertEqual(len(layout["parts"][0]["lines"]), len(layout["parts"][1]["lines"]))
        self.assertIn("/80", "".join(layout["parts"][-1]["footer"]))
        self.assertLessEqual(layout["height"], 120)

    def test_bad_groups_or_tiny_panel_never_hide_unpaired_components(self):
        data = table(adp.example_cif())
        head, rows = result_tables.matrix(data)
        paper = {"title":"", "note":""}
        style = publication.style(dict(width=70, font=8))
        for invalid in ([[0,1,2]], [[0,1,2,3], [4,5,6]], [[0,0,1,2,3,4,5,6]], [[0,1,2,3,4,5,6,7]]):
            with self.subTest(groups=invalid), self.assertRaises(ValueError):
                paper_tables.page_layout(paper, head, rows, style, groups=invalid)
        import matplotlib as mpl
        with mpl.rc_context(publication.print_settings(style)), self.assertRaises(ValueError):
            paper_tables.page_layout(paper, head, rows, style, max_height=8)
