"""End-to-end local route checks, including frozen Gemmi values and explicit periodic images."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

import numpy as np
import structurelib as sl

from server import routes_desktop as routes
from test_crystal_section import CIF
from test_independent_crystals import CASES, source
from workbench import crystal_workspace as crystal, publication
from workbench.store import Projects, pack


CORDIERITE = Path(__file__).with_name("cordierite_refs")
STUDY = CIF.split(b"Si1 Si")[0] + b"""Si1 Si 0 .25 0 1
O1 O 0 0 0 1
O2 O .25 0 0 1
O3 O .25 .25 .25 1
O4 O .5 0 0 1
"""


def history(record):
    return dict(result=record["id"], output_sha256=record["params"]["provenance"]["output_sha256"])


def grid(scene):
    return {k: scene[k] for k in ("options", "view_id")}


class CrystalWorkspace(TestCase):
    def setUp(self):
        folder = TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(folder.cleanup)
        self.db = Projects(Path(folder.name) / "crystal.sqlite3")
        self.project = self.db.create("晶体几何")["id"]
        self.owner = self.add("study.cif", STUDY)
        self.route = routes.ROUTES["POST", "/api/desktop/crystallography/workspace"]
        store = patch.object(routes, "store", return_value=self.db)
        store.start()
        self.addCleanup(store.stop)

    def add(self, name, raw):
        asset = self.db.import_file(self.project, name, "structure", raw)
        return dict(project=self.project, asset=asset["id"], sha256=sha256(raw).hexdigest())

    def run_route(self, action="read", **kw):
        # JSON round trips catch nonfinite/non-native numbers, accidental tuple keys, etc.
        body = {**self.owner, "action": action, **kw}
        return json.loads(pack(self.route(json.loads(pack(body)))))

    def test_four_cordierites_and_disordered_001_layers(self):
        refs = json.loads((CORDIERITE/"reference.json").read_text(encoding="utf-8"))
        self.assertEqual(len(refs), 4)
        for code, ref in refs.items():
            with self.subTest(code=code):
                path, = CORDIERITE.glob(f"*{code}.cif")
                raw = path.read_bytes()
                self.assertEqual(sha256(raw.replace(b"\r\n", b"\n")).hexdigest(), ref["sha256"])
                owner = self.add(path.name, raw)
                scene = self.run_route(**owner)
                cell = scene["geometry"]
                self.assertAlmostEqual(cell["summary"]["cell_volume"], ref["volume"])
                self.assertTrue(cell["polys"])
                # The interactive model uses explicit images. Each hull vertex
                # must use the exact Cartesian position of a displayed ligand.
                for poly in cell["polys"]:
                    neighbours = {tuple(cell["atoms"][i][axis] for axis in "xyz")
                                  for i in poly["neighbours"]}
                    for face in poly["faces"]:
                        for vertex in face:
                            self.assertIn(tuple(vertex), neighbours)
                self.assertIn("shared", cell["summary"]["issues"])
                self.assertEqual("occupancy_invalid" in cell["summary"]["issues"], code == "9005784")
                self.assertEqual(list(range(ref["cell"]["sites"])), [a["index"] for a in cell["atoms"]])
                self.assertTrue(all(1 <= a["symmetry_op"] <= len(cell["summary"]["operations"])
                                    for a in cell["atoms"]))
                # The independent reference uses the first two unique z layers,
                # rounding fractional z to 3 decimals as documented in reference.py.
                levels = sorted({round(a["frac"][2] % 1, 3) for a in cell["atoms"]})
                z0 = -.5 * cell["cell"][2] - 1e-5
                z1 = ((levels[1] + levels[2]) / 2 - .5) * cell["cell"][2]
                slab = self.run_route(**owner, options={"offset": (z1+z0)/2,
                    "thickness": z1-z0, "hkl": [0, 0, 1]})["geometry"]
                for key, model in (("cell", cell), ("slab_001", slab)):
                    expected, summary = ref[key], model["summary"]
                    self.assertEqual(len(model["atoms"]), expected["sites"])
                    for k in ("mixed", "positions", "max_occupancy"):
                        self.assertAlmostEqual(summary[k], expected[k])
                    self.assertEqual(set(summary["chemistry"]), set(expected["chemistry"]))
                    for symbol, total in expected["chemistry"].items():
                        self.assertAlmostEqual(summary["chemistry"][symbol], total)
                self.assertEqual(path.read_bytes(), raw)
                self.assertEqual(self.db.asset(self.project, owner["asset"])["content"], raw)
        self.assertEqual(self.db.overview(self.project)["results"], [])

    def test_fifteen_reference_crystals_unwrapped_distances_angles_and_torsions(self):
        for ref in CASES:
            with self.subTest(file=ref["file"]):
                owner = self.add(Path(ref["file"]).name, source(ref)["content"])
                geo = ref["geometry"]
                first = self.run_route(**owner)["geometry"]
                self.assertEqual(len(first["atoms"]), geo["sites"])
                # Align the four Gemmi reference images by a common translation.
                lower = np.floor(np.array([pick["frac"] for pick in geo["picks"]]) + 1e-6).min(axis=0)
                targets = np.array([pick["frac"] for pick in geo["picks"]]) - lower
                reps = (np.maximum(0, np.floor(targets+1e-6).max(axis=0)).astype(int)+1).tolist()
                hkl = ref["lines"][0]["hkl"]
                view = self.run_route(**owner, options=dict(reps=reps, hkl=hkl))
                model = view["geometry"]
                self.assertAlmostEqual(model["summary"]["d_spacing"], ref["lines"][0]["d"], delta=1e-8)
                chosen = []
                for pick, target in zip(geo["picks"], targets):
                    index, = [a["index"] for a in model["atoms"] if a["label"] == pick["label"]
                              and max(abs(target-np.asarray(a["frac"]))) < 2e-5]
                    chosen.append(index)
                m = self.run_route("measure", **owner, **grid(view), picks=chosen)["metrics"]
                for key, value in zip(("A–B", "B–C", "C–D"), geo["distances"]):
                    self.assertAlmostEqual(m[key+" (Å)"], value, delta=.0002)
                for key, value in zip(("A–B–C", "B–C–D"), geo["angles"]):
                    self.assertAlmostEqual(m[key+" (°)"], value, delta=.02)
                # Gemmi fixture uses the historical section sign. The live viewer
                # is opposite. A modulo comparison includes ±180°.
                difference = (m[crystal.TORSION] + geo["torsion"] + 180) % 360 - 180
                self.assertLessEqual(abs(difference), .02)

    def test_supercell_explicit_images_and_reject_stale_grid(self):
        raw = CIF.split(b"Si1 Si")[0].replace(b"length_a 4", b"length_a 10")
        raw += b"Si1 Si .05 0 0 1\nO1 O .95 0 0 1\n"
        owner = self.add("images.cif", raw)
        single = self.run_route(**owner)
        double = self.run_route(**owner, options=dict(reps=[2, 1, 1], hkl=[1, -1, 0]))
        self.assertNotEqual(single["view_id"], double["view_id"])
        self.assertEqual(double["geometry"]["atoms"][2]["shift"], [1, 0, 0])
        self.assertAlmostEqual(double["geometry"]["atoms"][2]["x"], 10.5)
        axes = np.asarray(double["geometry"]["summary"]["axes"])
        np.testing.assert_allclose(axes @ axes.T, np.eye(3), atol=1e-10)
        self.assertAlmostEqual(np.linalg.det(axes), 1)
        with patch.object(crystal, "_geometry", side_effect=AssertionError("unexpected rebuild")):
            m1 = self.run_route("measure", **owner, **grid(single), picks=[0, 1])
            m2 = self.run_route("measure", **owner, **grid(double), picks=[1, 2])
        self.assertAlmostEqual(m1["metrics"]["A–B (Å)"], 9)
        self.assertAlmostEqual(m2["metrics"]["A–B (Å)"], 1)
        with self.assertRaises(ValueError):
            self.run_route("measure", **owner, view_id=single["view_id"],
                           options=double["options"], picks=[1, 2])
        with self.assertRaises(ValueError):
            self.run_route("measure", **grid(single), picks=[0, 1])

    def test_three_and_four_points_and_invalid_picks(self):
        scene = self.run_route()
        for n in range(2, 5):
            m = self.run_route("measure", **grid(scene), picks=list(range(n)))["metrics"]
            self.assertAlmostEqual(m["A–B (Å)"], 1)
            if n >= 3:
                self.assertAlmostEqual(m["A–B–C (°)"], 90)
            if n == 4:
                self.assertAlmostEqual(m["B–C–D (°)"], 90)
                self.assertAlmostEqual(m[crystal.TORSION], -45)
        for order in ([1, 2, 4, 3], [3, 3], [False, 1], [-1, 0], [0, 5], [0, 1, 2, 3, 4], None):
            with self.subTest(order=order), self.assertRaises(ValueError):
                self.run_route("measure", **grid(scene), picks=order)
        overlap = self.add("shared.cif", STUDY+b"Al1 Al 0 .25 0 .25\n")
        s = self.run_route(**overlap)
        with self.assertRaisesRegex(ValueError, "重合"):
            self.run_route("measure", **grid(s), **overlap, picks=[0, 5])

    def test_perspective_is_a_view_setting_only_and_legacy_poses_round_trip(self):
        scene = self.run_route()
        self.assertIs(scene["state"]["camera"]["perspective"], True)
        old = dict(scene["state"], picks=[0, 1, 2, 3])
        old["camera"] = {k: v for k, v in old["camera"].items() if k != "perspective"}
        saved = self.run_route(**grid(scene), state=old)
        self.assertEqual(saved["state"], old)
        for value in (False, True):
            state = dict(old, camera=dict(old["camera"], perspective=value, roll=1.5707963267948966))
            result = self.run_route(**grid(scene), state=state)
            self.assertEqual(result["state"], state)
            self.assertEqual(result["metrics"], saved["metrics"])
            self.assertEqual(result["geometry"], saved["geometry"])
        for extra in ({"perspective": 1}, {"perspective": "true"}, {"perspective": None},
                      {"orthographic": True}, {"pitch": True, "perspective": True},
                      {"roll": False}, {"roll": 3.15}, {"roll": "0"}, {"roll": None}):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                self.run_route(**grid(scene), state=dict(old, camera={**old["camera"], **extra}))

    def test_paused_measurement_keeps_its_tool_without_changing_geometry_or_metrics(self):
        scene = self.run_route()
        legacy = dict(scene["state"], tool="pan", picks=[0, 1])
        original = self.run_route(**grid(scene), state=legacy)
        self.assertEqual(original["state"], legacy)
        self.assertNotIn("paused_tool", original["state"])
        for navigation in ("select", "pan", "rotate"):
            for paused in ("distance", "angle", "dihedral"):
                state = dict(legacy, tool=navigation, paused_tool=paused)
                restored = self.run_route(**grid(scene), state=state)
                self.assertEqual(restored["state"], state)
                self.assertEqual(restored["geometry"], original["geometry"])
                self.assertEqual(restored["metrics"], original["metrics"])

        state = dict(legacy, paused_tool="dihedral", picks=[0, 1, 2], paths=[[1, 2]])
        first = self.run_route("archive", **grid(scene), state=state, request_id="pause-1")
        reopened = self.run_route(**history(first))
        self.assertEqual(reopened["state"], state)
        self.assertAlmostEqual(reopened["metrics"]["A–B–C (°)"], 90)
        self.assertNotIn(crystal.TORSION, reopened["metrics"])
        resumed = dict(state, tool="dihedral", picks=[0, 1, 2, 3])
        del resumed["paused_tool"]
        second = self.run_route("archive", **history(first), **grid(reopened),
                                state=resumed, request_id="pause-2")
        after = self.run_route(**history(second))
        self.assertEqual(after["state"], resumed)
        self.assertEqual(after["saved_metrics"], reopened["saved_metrics"])
        self.assertAlmostEqual(after["metrics"][crystal.TORSION], -45)

    def test_paused_tool_checks_navigation_and_point_count_before_saving(self):
        scene = self.run_route()
        for name, maximum in (("distance", 2), ("angle", 3), ("dihedral", 4)):
            for count in range(1, maximum + 1):
                state = dict(scene["state"], tool="select", paused_tool=name, picks=list(range(count)))
                self.assertEqual(crystal._settings(state, 5), state)
        partial = dict(scene["state"], tool="pan", paused_tool="angle", picks=[0, 1])
        for changes in ({"paused_tool": None}, {"paused_tool": 1}, {"paused_tool": []},
                        {"paused_tool": ""}, {"paused_tool": "select"}, {"paused_tool": "torsion"},
                        {"tool": "distance"}, {"tool": "angle"}, {"tool": "dihedral"},
                        {"picks": []}, {"picks": [0, 1, 2, 3]},
                        {"picks": [0, 1, 2], "paused_tool": "distance"}):
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, "暂停的测量工具"):
                self.run_route(**grid(scene), state={**partial, **changes})
        with self.assertRaisesRegex(ValueError, "暂停的测量工具"):
            self.run_route("archive", **grid(scene), state=dict(partial, tool="angle"),
                           request_id="invalid-pause")
        self.assertEqual(self.db.overview(self.project)["results"], [])

    def test_draft_coordinate_proof_archive_publication_and_new_version(self):
        scene = self.run_route(options=dict(hkl=[1, 0, -1], reps=[2, 1, 1]))
        pose = dict(yaw=1.2, pitch=-.4, zoom=2.5, pan_x=-.75, pan_y=.35)
        state = dict(scene["state"], picks=[0, 1, 2, 3], paths=[[0, 1], [1, 2, 3]],
                     camera=pose, mode="projection", tool="dihedral", axes=False)
        restored = self.run_route(**grid(scene), state=state)
        self.assertEqual(restored["state"], state)
        self.assertEqual(len(restored["saved_metrics"]), 2)
        self.assertEqual(self.db.overview(self.project)["results"], [])
        args = dict(**grid(scene), state=state, request_id="archive-1")
        first = self.run_route("archive", **args)
        trace = first["params"]["provenance"]
        self.assertEqual(trace["version"], 1)
        self.assertEqual(trace["inputs"][0]["sha256"], self.owner["sha256"])
        self.assertEqual(sha256(pack(first["data"]).encode()).hexdigest(), trace["output_sha256"])
        self.assertEqual(first["data"]["section"]["selected"], [1, 2, 3, 4])
        self.assertEqual(first["params"]["selected"], [1, 2, 3, 4])
        self.assertEqual([r["选中"] for r in first["data"]["rows"]][:4], list("ABCD"))
        with self.assertRaisesRegex(ValueError, "已经归档"):
            self.run_route("archive", **args)
        with ZipFile(BytesIO(publication.build(first, "draft", {}))) as archive:
            section = json.loads(archive.read("section-geometry.json"))
            self.assertEqual(section["studio"]["state"], state)
            self.assertEqual(section["studio"]["measurements"][0]["atoms"], [1, 2])
            self.assertAlmostEqual(section["studio"]["measurements"][0]["metrics"]["A–B (Å)"], 1)
        reopened = self.run_route(**history(first))
        self.assertEqual(reopened["state"], state)
        self.assertEqual(reopened["metrics"], restored["metrics"])
        self.assertEqual(reopened["saved_metrics"], restored["saved_metrics"])
        second = self.run_route("archive", **history(first), **grid(reopened),
            state=dict(state, picks=[2, 1, 0], tool="angle"), request_id="archive-2")
        after = second["params"]["provenance"]
        self.assertEqual((after["parent"], after["parent_version"], after["version"]), (first["id"], 1, 2))
        self.assertEqual(after["parent_sha256"], trace["output_sha256"])
        self.assertEqual(self.db.result(self.project, first["id"]), first)
        self.assertEqual(self.db.asset(self.project, self.owner["asset"])["content"], STUDY)
        self.assertEqual(self.db.overview(self.project)["results"][0]["id"], second["id"])
        with self.assertRaisesRegex(ValueError, "三维选点"):
            self.db.calculate(self.project, self.owner["asset"], "section", first["params"])

    def test_legacy_restore_and_signed_angle_convention(self):
        for method in ("cell", "sites", "section", "crystal_view"):
            with self.subTest(method=method):
                options = dict(hkl=[0, 0, 1], selected=[1, 2, 3, 4]) if method == "section" else {}
                old = self.db.calculate(self.project, self.owner["asset"], method, options)
                scene = self.run_route(**history(old))
                if method == "section":
                    self.assertEqual(scene["state"]["picks"], [0, 1, 2, 3])
                    self.assertEqual(scene["state"]["mode"], "slice")
                    self.assertAlmostEqual(scene["historical_metrics"][crystal.TORSION], 45)
                    self.assertAlmostEqual(scene["metrics"][crystal.TORSION], -45)
                    self.assertEqual(self.run_route(**history(old), options={})["state"]["picks"], [])
                elif method == "sites":
                    self.assertEqual(scene["state"]["mode"], "atoms")
                self.assertEqual(old, self.db.result(self.project, old["id"]))

    def test_reject_invalid_geometry_and_camera_settings(self):
        scene = self.run_route()
        for options in (dict(hkl=[0, 0, 0]), dict(hkl=[0, 0, 1000]), dict(reps=[0, 1, 1]),
                        dict(reps=[2.2, 1, 1]), dict(offset=.1), dict(thickness=0),
                        dict(offset=100, thickness=1), dict(radius=.5)):
            with self.subTest(options=options), self.assertRaises(ValueError):
                self.run_route(options=options)
        for changes in (dict(picks=[0, 0]), dict(paths=[[1]]), dict(paths=[[0, 1]]*257),
                        dict(camera=dict(scene["state"]["camera"], zoom=10)), dict(style="wrong"),
                        dict(cell=1), dict(camera={}), dict(tool="wrong"), dict(code="bad")):
            with self.subTest(change=changes), self.assertRaises(ValueError):
                self.run_route("archive", **grid(scene), state=changes, request_id="reject")
        many = self.add("max.cif", STUDY+b"".join(f"Si{i+2} Si .2 .25 .45 1\n".encode() for i in range(31)))
        with self.assertRaisesRegex(ValueError, "60000"):
            self.run_route(**many, options=dict(reps=[12, 12, 12]))
        self.assertEqual(self.db.overview(self.project)["results"], [])

    def test_wrong_project_asset_sha_version_and_tampered_parameters(self):
        scene = self.run_route()
        first = self.run_route("archive", **grid(scene), state=scene["state"], request_id="tamper")
        other = self.add("other.cif", CIF)
        for wrong in [dict(project=self.db.create("不同样品")["id"]), dict(sha256="0"*64),
                      dict(**other, **history(first)), dict(output_sha256="0"*64),
                      {**history(first), "output_sha256": "0"*64}]:
            with self.subTest(wrong=wrong), self.assertRaises((ValueError, LookupError)):
                self.run_route(**wrong)
        params = first["params"]
        params["studio"]["picks"] = [0, 1, 3]
        with self.db.connect() as conn:
            conn.execute("UPDATE results SET params=? WHERE id=?", (pack(params), first["id"]))
        with self.assertRaisesRegex(ValueError, "校验"):
            self.run_route(**history(first))
        with self.db.connect() as conn:
            conn.execute("UPDATE assets SET content=? WHERE id=?", (CIF, self.owner["asset"]))
        with self.assertRaises(ValueError):
            self.run_route("measure", **grid(scene), picks=[0, 1])

    def test_unknown_group_bad_operations_and_occupancies(self):
        unknown = STUDY.split(b"_space_group_name_")[0] + b"loop_\n_atom_site_label" + STUDY.split(b"_atom_site_label")[1]
        unknown = unknown.replace(b".25 0 1\n", b".25 0 ?\n").replace(b"O1 O 0 0 0 1", b"O1 O 0 0 0 1.2")
        summary = self.run_route(**self.add("unknown.cif", unknown))["geometry"]["summary"]
        self.assertTrue({"identity_only", "group_unknown", "occupancy_missing", "occupancy_invalid"}
                        .issubset(summary["issues"]))
        self.assertEqual(summary["invalid"], 1)
        self.assertEqual(summary["missing"], 1)
        self.assertNotIn("Si", summary["chemistry"])
        invalid = STUDY.replace(b"number 1", b"number 999").replace(b"'x,y,z'", b"'x,y,z'\n'bad'")
        summary = self.run_route(**self.add("bad.cif", invalid))["geometry"]["summary"]
        self.assertTrue({"bad_symop", "group_conflict"}.issubset(summary["issues"]))
        with self.assertRaisesRegex(sl.StructureError, "invalid_cell"):
            self.add("flat.cif", STUDY.replace(b"gamma 90", b"gamma 0"))

