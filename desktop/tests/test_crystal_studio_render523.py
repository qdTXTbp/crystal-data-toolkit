"""Independent camera checks and result -> publication tests on a disposable project."""
import copy
import csv
from hashlib import sha256
from io import BytesIO
import math
from unittest import TestCase, mock
from zipfile import ZipFile

import numpy as np
from PIL import Image

import test_crystal_workspace as fixtures
from workbench import (crystal_adp, crystal_section, crystal_studio_render as draw,
                       publication, result_tables)


def matrices(y, p, r):
    """Independent 3×3 fixed-axis rotations, applying the rightmost first."""
    cy, sy = math.cos(y), math.sin(y)
    cp, sp = math.cos(p), math.sin(p)
    cr, sr = math.cos(r), math.sin(r)
    yaw = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    pitch = np.array([[1, 0, 0], [0, cp, -sp], [0, sp, cp]])
    roll = np.array([[cr, -sr, 0], [sr, cr, 0], [0, 0, 1]])
    return roll @ pitch @ yaw


def png(data, **style):
    cfg = publication.style(dict(width=85, **style))
    return publication.render(data, *result_tables.matrix(data), cfg, preview=True)["figure.png"]


class StudioViews(TestCase):
    def setUp(self):
        self.env = fixtures.CrystalWorkspace()
        self.env.setUp()
        self.addCleanup(self.env.doCleanups)
        self.owner = self.env.add("配位与视角.cif", crystal_adp.example_cif())
        self.scene = self.env.run_route(**self.owner)
        self.state = self.scene["state"]
        self.number = 0

    def archive(self, scene=None, viewport=None, **state):
        scene = scene or self.scene
        self.number += 1
        return self.env.run_route("archive", **self.owner, **fixtures.grid(scene),
                                  request_id=f"view-{self.number}",
                                  viewport=viewport if viewport is not None else [900., 600.],
                                  state={**scene["state"], **state})

    def test_perspective_translation_orbit_and_pins_share_transform(self):
        camera = dict(yaw=.34, pitch=-.12, roll=1.204, pan_x=-.1, pan_y=.05,
                      zoom=1.22, perspective=True)
        record = self.archive(style="polyhedra", camera=camera, picks=[0, 1, 2], paths=[[1, 2, 3]])
        data = record["data"]
        frozen = data["section"]["studio"]["render"]
        self.assertEqual(record["params"]["viewport"], frozen["viewport"])
        self.assertEqual(record["params"]["render_revision"], 1)
        view = draw.frame(data)
        self.assertTrue(frozen["faces"])
        self.assertFalse(frozen["bonds"])
        self.assertTrue(view["perspective"])
        self.assertFalse(view["refit"])
        geom = self.scene["geometry"]
        corners = np.asarray(geom["cell_corners"])
        origin = (corners[0]+corners[-1])/2
        matrix = matrices(.34, -.12, 1.204)
        atoms = np.asarray([[a[k] for k in "xyz"] for a in geom["atoms"]])
        radius = max([math.dist(origin, c) for c in corners] +
                     [math.dist(origin, v)+a["r"] for a, v in zip(geom["atoms"], atoms)])
        reference = []
        for p in np.vstack([atoms, corners]):
            x, y, z = matrix @ (p-origin)
            scale = (600-48)*1.22*math.sqrt(15/16)/(2*radius)/(1-z/(4*radius))
            reference.append([360+x*scale,330-y*scale,z*scale])
        np.testing.assert_allclose(np.vstack([view["points"], view["corners"]]), reference, atol=1e-10)
        for leader, i, j, k, mask in frozen["faces"]:
            self.assertIn(mask, range(8))
            source, = [poly for poly in geom["polys"] if poly["centre"] == leader]
            self.assertIn(atoms[[i,j,k]].tolist(), source["faces"])
        restored = self.env.run_route(**self.owner, **fixtures.history(record))
        self.assertEqual(restored["state"]["camera"], camera)
        self.assertAlmostEqual(restored["metrics"]["A–B (Å)"], math.dist(atoms[0], atoms[1]))
        self.assertEqual(data["section"]["studio"]["measurements"][0]["atoms"], [2,3,4])

    def test_orthographic_plane_keeps_its_basis_even_if_saved_camera_rotates(self):
        scene = self.env.run_route(**self.owner, options={"hkl": [1,-1,2], "reps": [2,1,1]})
        pose = dict(scene["state"]["camera"], pitch=.7, roll=-.7, perspective=True)
        one = self.archive(scene, mode="projection", camera=pose)["data"]
        two = self.archive(scene, mode="projection")["data"]
        view = draw.frame(one)
        self.assertFalse(view["perspective"])
        self.assertEqual(png(one), png(two))
        reference = np.asarray([[r[k+" (Å)"] for k in ("投影 X", "投影 Y", "法向深度")] for r in one["rows"]])
        actual = (view["points"] - [450,300,0])*[1,-1,1]
        scale = np.linalg.norm(actual)/np.linalg.norm(reference)
        np.testing.assert_allclose(actual, reference*scale, atol=1e-10)

    def test_archived_measurement_table_preserves_order_values_and_signed_dihedral(self):
        scene = self.env.run_route(options={"reps": [2,1,1]})
        record = self.env.run_route("archive", **fixtures.grid(scene),
                request_id="ordered-paths", state=dict(scene["state"], picks=[6, 5],
                                                       paths=[[0, 1, 2, 3], [2, 1, 0]]))
        with ZipFile(BytesIO(publication.build(record, "draft", {}))) as package:
            text = package.read("measurement-paths.csv").decode("utf-8-sig")
            paths = list(csv.DictReader(text.splitlines()))
            self.assertIn("measurement-paths.csv", package.read("caption.txt").decode())
        self.assertEqual([p["记录"] for p in paths], ["保留", "保留", "当前"])
        self.assertAlmostEqual(float(paths[0]["A–B–C–D (°)"]), -45.)
        self.assertEqual(paths[1]["D 序号"], "")
        self.assertEqual(paths[2]["A 序号"], "7")
        self.assertEqual(paths[2]["B 标签"], "Si1")
        self.assertEqual(paths[2]["A 独立位点"], "2")
        self.assertEqual(paths[2]["A 对称操作"], "1")
        self.assertEqual(paths[2]["A 晶胞平移 [a b c]"], "[1 0 0]")
        self.assertEqual(paths[0]["A 晶胞平移 [a b c]"], "[0 0 0]")
        self.assertEqual(paths[2]["A–B–C (°)"], "")
        self.assertAlmostEqual(float(paths[2]["A–B (Å)"]), 1.)

    def test_each_visual_choice_changes_figure_not_source_or_measurements(self):
        source = self.env.db.asset(self.owner["project"], self.owner["asset"])["content"]
        self.assertEqual(self.owner["sha256"], sha256(source).hexdigest())
        images = set()
        for options in ({}, {"axes": False}, {"cell": False}, {"bonds": False},
                        {"style": "polyhedra"}, {"style": "spaceFill"}, {"style": "wireframe"},
                        {"camera": dict(self.state["camera"], perspective=False)},
                        {"camera": dict(self.state["camera"], roll=.85)},
                        {"camera": dict(self.state["camera"], yaw=-.65)},
                        {"camera": dict(self.state["camera"], pitch=.55)},
                        {"camera": dict(self.state["camera"], zoom=1.3, pan_y=.12)}):
            with self.subTest(style=options):
                data = self.archive(**options, picks=[0,1])["data"]
                image = sha256(png(data)).digest()
                self.assertNotIn(image, images)
                images.add(image)
                self.assertEqual(data["metrics"]["A–B (Å)"], self.env.run_route(
                    "measure", **self.owner, **fixtures.grid(self.scene), picks=[0,1])["metrics"]["A–B (Å)"])
        self.assertEqual(self.env.db.asset(self.owner["project"], self.owner["asset"])["content"], source)

    def test_transparency_and_separate_legacy_projection(self):
        record = self.archive(style="polyhedra", camera=dict(self.state["camera"], perspective=True))
        with ZipFile(BytesIO(publication.build(record, "draft", dict(width=85, dpi=300,
                transparent=True, mono=True, footnote="晶体结构 · 透视")))) as package:
            self.assertTrue({"figure.svg", "figure.pdf", "figure.png", "section-geometry.json"}
                            .issubset(package.namelist()))
            with Image.open(BytesIO(package.read("figure.png"))) as image:
                self.assertLessEqual(abs(image.width-85*300/25.4), 1.)
                self.assertEqual(image.mode, "RGBA")
                self.assertEqual(image.getpixel((0,0))[3], 0)
                a = np.asarray(image)
                self.assertGreater((a[:,:,3] > 0).sum(), 2000)
                mask = a[:,:,3] > 220
                self.assertEqual(np.max(np.ptp(a[mask,:3], axis=1)), 0)
        old = self.env.db.calculate(self.owner["project"], self.owner["asset"],
                                    "section", {"hkl": [1,1,1], "selected": [1]})
        previous = copy.deepcopy(record["data"])
        previous["section"]["studio"].pop("render")
        atoms = self.archive(mode="atoms")["data"]
        with mock.patch.object(crystal_section, "draw", wraps=crystal_section.draw) as legacy:
            png(old["data"])
            png(previous)
            png(atoms)
            self.assertEqual(legacy.call_count,3)
            png(record["data"])
            self.assertEqual(legacy.call_count,3)

    def test_empty_view_warns_and_refits_only_the_published_camera(self):
        pose = dict(self.state["camera"], zoom=.25, pan_x=-1., pan_y=1.)
        record = self.archive(camera=pose)
        data = record["data"]
        self.assertTrue(draw.frame(data)["refit"])
        self.assertTrue(any("视野中没有原子" in w for w in data["warnings"]))
        self.assertIn("视野中无原子", draw.describe(data["section"]["studio"]))
        self.assertEqual(self.env.run_route(**self.owner, **fixtures.history(record))["state"]["camera"],pose)
        self.assertEqual(data["section"]["studio"]["state"]["camera"],pose)
        self.assertGreater(len(png(data)), 2000)
        for invalid in ([0, 600], [.1, 60], [True, 100], ["2", 180], [170000, 200], [600]):
            with self.assertRaisesRegex(ValueError,"尺寸"):
                self.archive(viewport=invalid)

    def test_restore_direct_lattice_camera_including_axial_singularity(self):
        for direction in ("100","010","001","1 -2 3"):
            for angles in ((0, 0, 0), (11, 35, -81)):
                with self.subTest(direction=direction, angles=angles):
                    camera = dict(zip(("yaw","pitch","roll"), angles), zoom=1.5)
                    record = self.env.db.calculate(self.owner["project"],self.owner["asset"],
                                                   "crystal_view", {"direction": direction, "camera": camera})
                    state = self.env.run_route(**self.owner, **fixtures.history(record))["state"]
                    self.assertEqual(record["data"]["projection"]["depth_order"], "panel-index")
                    pose = state["camera"]
                    self.assertEqual(pose["zoom"],1.5)
                    actual = matrices(pose["yaw"],pose["pitch"],pose["roll"])
                    archived = record["data"]["projection"]["panels"][0]["corners"]
                    expected = np.asarray(archived) @ matrices(*map(math.radians,angles)).T
                    corners = np.asarray(self.scene["geometry"]["cell_corners"])
                    np.testing.assert_allclose((corners-corners.mean(axis=0)) @ actual.T, expected, atol=1e-10)
