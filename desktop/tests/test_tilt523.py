"""Independent controls for Guo et al. IUCrJ (2019), DOI 10.1107/S2052252519003804.

As and Ap below are from the authors' ISODISTORT output files sup5 (room
temperature, 78 variables) and sup7 (685 °C), not from the projection code.
"""
from dataclasses import replace
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import tempfile
from unittest import TestCase
from zipfile import ZipFile

import numpy as np
from PIL import Image
import structurelib as sl

from workbench import publication, research
from workbench.store import Projects
from workbench.tilt_symmetry import decompose, register
from workbench.tilt_triplet import analyze


_DIR = Path(__file__).resolve().parents[1]/"docs"/"示例工程"/"科研制图"/"模式"
_PARENT, _PC, _P4 = [(next(_DIR.glob(f"{i:02}-*.cif"))).read_bytes() for i in range(1, 4)]


def conventional_b():
    """Write B 1 a 1 independently, by x_B=x_Pc/2-z_Pc, y_B=y_Pc, z_B=x_Pc/2."""
    lines = [
        "data_B1a1", "_cell_length_a 5.46359", "_cell_length_b 5.46359", "_cell_length_c 33.29419",
        "_cell_angle_alpha 90", "_cell_angle_beta 90", "_cell_angle_gamma 90",
        "_space_group_name_H-M_alt 'B 1 a 1'", "_space_group_IT_number 7",
        "loop_", "_space_group_symop_operation_xyz", "x,y,z", "x+1/2,-y,z", "x+1/2,y,z+1/2", "x,-y,z+1/2",
        "loop_", "_atom_site_label", "_atom_site_type_symbol", "_atom_site_fract_x", "_atom_site_fract_y",
        "_atom_site_fract_z"]
    for row in _PC.decode().split("_atom_site_occupancy")[-1].strip().splitlines():
        name, element, x, y, z, _ = row.split()
        lines.append(f"{name} {element} {float(x)/2-float(z)} {y} {float(x)/2}")
    return "\n".join(lines).encode()


class PublishedAmplitudes(TestCase):
    def test_room_temperature_single_arm_78_variables(self):
        data = analyze(_PARENT, _PC, {})
        self.assertEqual(data["selected"], ["x3p", "x1m", "x2p"])
        self.assertEqual(len(data["mapping"]), 76)
        for key, (a, b) in dict(x3p=(1.14160, .80723), x1m=(.68689, .48571),
                                x2p=(.41340, .29232), g1p=(.08761, .06195)).items():
            v = data["modes"][key]
            self.assertAlmostEqual(v["As"], a, delta=1e-5)
            self.assertAlmostEqual(v["Ap"], b, delta=1e-5)
            for arm in v.get("arms", [])[1:]:
                self.assertLess(arm["As"], 1e-10)
        for key, a in dict(Bi1=.05267, Bi2=.19013, O1=.51140, O3=.65563, O4=.52778, O5=.54195,
                           Ti2=.02513).items():
            self.assertAlmostEqual(data["modes"]["x3p"]["sites"][key]["As"], a, delta=1e-5)
        self.assertLess(data["modes"]["m1p"]["As"], 1e-10)
        # Polar and other modes are deliberately left in the residual.
        self.assertGreater(data["modes"]["residual"]["As"], 1.9)

    def test_p4mbm_two_arms_and_opposite_bi_shifts(self):
        data = analyze(_PARENT, _P4, {})
        self.assertEqual(data["selected"], ["m1p"])
        self.assertEqual(data["registration"]["child_copies"], 1)
        for key, (a, b) in dict(x2p=(.98495, .49248), m1p=(.36251, .18126), g1p=(.14275, .07138)).items():
            self.assertAlmostEqual(data["modes"][key]["As"], a, delta=1e-5)
            self.assertAlmostEqual(data["modes"][key]["Ap"], b, delta=1e-5)
        arms = data["modes"]["x2p"]["arms"]
        self.assertAlmostEqual(arms[0]["As"], arms[1]["As"], delta=1e-10)
        self.assertLess(data["modes"]["residual"]["As"], 1e-10)
        self.assertAlmostEqual(data["modes"]["m1p"]["sites"]["Bi1"]["As"], .30841, delta=1e-5)
        # Direct double-difference of independently refined z positions.
        displacement = (.07155 - (.56500-.5)) * 33.29419 / 2
        self.assertAlmostEqual(displacement, .10904, delta=1e-5)
        for j, p in enumerate(data["panels"]):
            self.assertEqual(p["orientation"], ("in", "out")[j])
            self.assertEqual(len(p["side"]["arrows"]), 4)
            for glyph in p["side"]["arrows"]:
                z = glyph["position"][2]
                self.assertAlmostEqual(glyph["vector"][2], (1 if j else -1)*np.sign(z)*displacement)

    def test_approximate_rigid_rotation_is_separate_from_mode_amplitude(self):
        data = analyze(_PARENT, _PC, {})
        m = data["modes"]
        x3 = m["x3p"]["octahedra"]
        self.assertTrue(all(abs(o["rotation_deg"][2]) < 1e-7 for o in x3))
        self.assertTrue(all(abs(o["rotation_deg"][0]) > 4 for o in x3))
        x2 = m["x2p"]["octahedra"]
        for o in x2:
            self.assertAlmostEqual(abs(o["rotation_deg"][2]), 0. if o["level"] else 6.107, delta=.001)
        x1 = m["x1m"]["octahedra"]
        center, low, high = x1[0], x1[2], x1[3]
        self.assertLess(np.linalg.norm(center["rotation_deg"]), 1e-10)
        self.assertGreater(abs(low["rotation_deg"][2]), 5.)
        self.assertAlmostEqual(low["rotation_deg"][2], -high["rotation_deg"][2], delta=1e-7)
        self.assertGreater(low["rms"], 0.)

    def test_b1a1_matches_primitive_pc_and_requires_operations(self):
        b = conventional_b()
        opts = dict(setting="b", origin="−0.25544,−0.24456,−0.5")
        first, second = [analyze(_PARENT, content, p) for content, p in ((_PC, {}), (b, opts))]
        self.assertEqual(second["registration"]["child_copies"], 2)
        for key in first["modes"]:
            np.testing.assert_allclose(first["modes"][key]["vectors"], second["modes"][key]["vectors"], atol=2e-12)
        with self.assertRaisesRegex(ValueError, "B 心"):
            register(_PARENT, b.replace(b"x,-y,z+1/2\n", b""), opts)

    def test_display_scaling_never_changes_measured_results(self):
        original = analyze(_PARENT, _PC, {})
        for scale, expected in (("As", .5), ("Ap", .5*np.sqrt(2))):
            scaled = analyze(_PARENT, _PC, dict(scale=scale, amplitude=.5, all_layers=True, block="0.5"))
            self.assertEqual(original["modes"], scaled["modes"])
            self.assertEqual(original["rows"], scaled["rows"])
            for panel in scaled["panels"]:
                self.assertAlmostEqual(panel["plotted_As"], expected)
                self.assertEqual(len(panel["top"]["points"]), 15)
                self.assertEqual(panel["top"]["block"], .5)


class RegistrationAndSymmetry(TestCase):
    def test_one_to_one_with_periodic_shift_and_different_site_names(self):
        for orig in (_PC, _P4):
            head, rest = orig.split(b"_atom_site_occupancy")
            body = [b" ".join([b"zz"+str(i).encode(), *r.split()[1:]]) for i, r in
                    enumerate(reversed(rest.strip().splitlines()))]
            edited = head + b"_atom_site_occupancy\n" + b"\n".join(body)
            r = register(_PARENT, edited, {})
            np.testing.assert_allclose(r.vectors, register(_PARENT, orig, {}).vectors, atol=1e-11)
            target = sl.expand(sl.parse_cif(edited.decode()), merge_disorder=False)
            cells = { (a["label"], a["symmetry_op"]): [a[k] for k in ("fx","fy","fz")] for a in target }
            observed = [np.add(cells[m["child"], m["child_op"]], m["image"]) for m in r.mapping]
            mat = r.info
            # Reconstruct each displacement independently, including the Pc coset.
            delta = (np.array(observed) @ mat["child_to_parent"] + mat["origin"]
                     - r.frac @ mat["common_to_parent"]) * mat["parent_cell"][:3]
            np.testing.assert_allclose(r.vectors, delta, atol=1e-11)

    def test_projectors_are_orthogonal_idempotent_and_complete_with_residual(self):
        base = register(_PARENT, _P4, {})
        rng = np.random.default_rng(524)
        r = replace(base, vectors=rng.normal(size=base.vectors.shape))
        modes = decompose(r)
        slices = np.stack([x["vectors"] for x in modes.values()])
        np.testing.assert_allclose(slices.sum(axis=0), r.vectors, atol=2e-12)
        matrix = slices.reshape(len(slices), -1)
        gram = matrix @ matrix.T
        np.testing.assert_allclose(gram, np.diag(np.diag(gram)), atol=3e-12)
        for key, item in modes.items():
            vectors = np.asarray(item["vectors"])
            projected = decompose(replace(r, vectors=vectors))
            np.testing.assert_allclose(projected[key]["vectors"], vectors, atol=2e-12)

    def test_uniform_translation_cannot_become_a_tilt_or_m1(self):
        r = register(_PARENT, _P4, {})
        shifted = _P4.replace(b"0.07155", b"0.07165")  # sensitivity to a real relative change
        modified = register(_PARENT, shifted, {})
        base = decompose(r)
        self.assertNotEqual(decompose(modified)["m1p"]["As"], base["m1p"]["As"])
        moved = decompose(replace(r, vectors=r.vectors + np.array([.08, .02, -.03])))
        for key in ("x3p", "x2p", "x1m", "m1p"):
            np.testing.assert_allclose(moved[key]["vectors"], base[key]["vectors"], atol=1e-13)

    def test_refuse_ambiguous_or_incomplete_mapping(self):
        cases = [
            (_P4, _PARENT, {}, "母相"),
            (_PARENT, _P4.replace(b"1.00000", b".99999", 1), {}, "满占位"),
            (_PARENT, _P4.replace(b"5.45629", b"7.45629", 1), {}, "晶轴"),
            (_PARENT, _P4.replace(b"O1_2 O ", b"O1_2 F "), {}, "原子数"),
            (_PARENT, _PC, {"setting":"p4"}, "基底|晶轴"),
            (_PARENT, _P4, {"origin":"? ? ?"}, "原点"),
            (_PARENT, _PC, {"setting":"pc"}, "明确原点"),
            (_PARENT, _P4, {"origin":"0.5 0 .5"}, "等距|相差|多个"),
            (_PARENT, _PC, {"max_shift":.2}, "限值"),
            (_PARENT, _P4, {"cutoff":1.25}, "6 个"),
            (_PARENT, _P4, {"mode":"x3p"}, "投影为零"),
            (_PARENT, _P4, {"arrow_element":"Ti"}, "箭头元素"),
            (_PARENT, _P4, {"arrow_gain":120}, "箭头"),
            (_PARENT, _PC, {"scale":"Ap", "amplitude":5.}, "模拟振幅"),
        ]
        for i, (a, b, options, regex) in enumerate(cases):
            with self.subTest(i=i), self.assertRaisesRegex(ValueError, regex):
                analyze(a, b, options)


class EditorIntegration(TestCase):
    def test_real_preview_review_archive_and_publication(self):
        # Temporary project only, with separate hashes for the two sources.
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as root:
            db = Projects(Path(root)/"samples.db")
            project = db.create("层状氧化物测试")["id"]
            parent = db.import_file(project, "母相.cif", "structure", _PARENT)["id"]
            child = db.import_file(project, "子相.cif", "structure", _P4)["id"]
            args = dict(project=project, asset=child, operation="tilt_modes", options={"parent_asset":parent})
            fields = research.route(db, dict(**args, action="fields"))
            self.assertEqual(fields["fields"][0]["kind"], "structure")
            self.assertEqual(fields["fields"][0]["type"], "source")
            with self.assertRaisesRegex(ValueError, "不同"):
                db.calculate(project, child, "tilt_modes", {"parent_asset":child})
            preview = research.route(db, dict(**args, action="preview"))
            self.assertEqual(preview["count"], 76)
            self.assertEqual([a["sha256"] for a in preview["inputs"]], [sha256(v).hexdigest() for v in (_P4, _PARENT)])
            with self.assertRaises(ValueError):
                db.calculate(project, child, "tilt_modes", dict(preview["options"], mode="x2p"),
                             review_sha256=preview["review_sha256"])
            record = db.calculate(project, child, "tilt_modes", preview["options"],
                                  review_sha256=preview["review_sha256"])
            saved = db.result(project, record["id"])
            self.assertEqual(saved["data"], record["data"])
            packet = publication.build(saved, "合成项目", dict(width=85, dpi=300, mono=True, transparent=True))
            with ZipFile(BytesIO(packet)) as z:
                payload = json.loads(z.read("mode-components.json"))
                self.assertEqual(payload["registration"]["origin"], [0., 0., .5])
                self.assertEqual(len(z.read("mode-amplitudes.csv").splitlines()), 7)
                self.assertEqual(len(z.read("octahedron-rotations.csv").splitlines()), 37)
                self.assertIn("mode-components.json", json.loads(z.read("manifest.json"))["sha256"])
                self.assertTrue(z.read("figure.pdf").startswith(b"%PDF"))
                self.assertIn(b"<svg", z.read("figure.svg"))
                with Image.open(BytesIO(z.read("figure.png"))) as im:
                    self.assertAlmostEqual(im.width, 85*300/25.4, delta=1.)
                    self.assertEqual(im.getextrema()[-1], (0, 255))
                    a = np.asarray(im)
                    self.assertGreater(int((a[:,:,3]>0).sum()), 1000)
                    np.testing.assert_array_equal(a[:,:,0], a[:,:,2])
            self.assertEqual(db.asset(project, child)["content"], _P4)
            self.assertEqual(db.asset(project, parent)["content"], _PARENT)
