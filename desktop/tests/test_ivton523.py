"""Independent coordination checks. All positions below are public or synthetic."""
from itertools import product
import json
import math
from unittest import TestCase

import numpy as np

from workbench import crystal_adp, ivton


# Numeric control from the published fractional-coordinate table (rounded),
# Balić-Žunić, Pamato & Nestola (2020), doi:10.1107/S2056989020005873.
# Only the unit cell and 14 sites needed for the shell checks are used.
VANTHOFFITE = b"""data_rounding_control
_cell_length_a 9.7761
_cell_length_b 9.1998
_cell_length_c 8.204
_cell_angle_alpha 90
_cell_angle_beta 113.518
_cell_angle_gamma 90
_space_group_IT_number 14
loop_
_atom_site_label
_atom_site_fract_x
_atom_site_fract_y
_atom_site_fract_z
S1 0.14002 0.30539 0.22425
S2 0.66143 0.35283 0.34685
Mg1 0 0 0
Na1 0.31120 0.01426 0.46772
Na2 0.44443 0.15141 0.09037
Na3 0.88822 0.13860 0.31627
O1 0.03029 0.18470 0.1553
O2 0.13531 0.39708 0.0752
O3 0.0954 0.39427 0.3441
O4 0.28894 0.24382 0.3187
O5 0.66765 0.19352 0.3593
O6 0.6464 0.4160 0.5023
O7 0.80007 0.40614 0.3324
O8 0.53693 0.39792 0.1825
"""


def analyze(cif=VANTHOFFITE, **params):
    return crystal_adp.analyze(cif, "coordination_ivton", params)


def parameters(points):
    warnings = []
    result = ivton.parameters("Mg", ["O"]*len(points), points,
                              {"bvs_preset": "brese1991"}, warnings.append)
    return result, warnings


class ShapeControls(TestCase):
    def test_regular_polyhedra_analytic_volume_radius_and_zero_distortion(self):
        points = [list(p) for p in product((-1., 1.), repeat=3) if math.prod(p) > 0.]
        result, notes = parameters(points)
        self.assertFalse(notes)
        self.assertAlmostEqual(result["volume"], 8/3)
        self.assertAlmostEqual(result["shape"]["radius"], math.sqrt(3))
        for n in (3, 4, 5):
            # Independent base area (shoelace sum) times total height / 3.
            ring = [[2*math.cos(i*math.tau/n), 2*math.sin(i*math.tau/n), 0.] for i in range(n)]
            points = ring + [[0., 0., 2.], [0., 0., -2.]]
            result, notes = parameters(points)
            with self.subTest(n=n):
                self.assertFalse(notes)
                self.assertEqual(result["cn"], n+2)
                area = sum(a[0]*b[1] - a[1]*b[0] for a,b in zip(ring, ring[1:]+ring[:1])) / 2
                self.assertAlmostEqual(result["volume"], area * 4 / 3, places=11)
                self.assertAlmostEqual(result["mean"], 2.)
                self.assertAlmostEqual(result["bvs"], (n+2)*math.exp((1.693-2)/.37))
                for key in ("asp", "ecc", "vd"):
                    self.assertAlmostEqual(result["shape"][key], 0., places=11)

    def test_shifted_center_is_not_a_shape_distortion(self):
        vertices = np.vstack((np.eye(3), -np.eye(3)))*2
        shift = np.array([.3, .4, 0.])
        result, _ = parameters((vertices + shift).tolist())
        shape = result["shape"]
        np.testing.assert_allclose(shape["centroid"], shift, atol=1e-12)
        self.assertAlmostEqual(shape["ecc"], .25)
        self.assertAlmostEqual(shape["asp"], 0.)
        self.assertAlmostEqual(shape["vd"], 0.)
        self.assertNotAlmostEqual(result["mean"], shape["radius"])

    def test_radially_distorted_octahedron(self):
        points = [[2.,0,0], [-2.,0,0], [0,2.1,0], [0,-2.1,0], [0,0,2.2], [0,0,-2.2]]
        result, _ = parameters(points)
        shape = result["shape"]
        self.assertAlmostEqual(shape["radius"], 2.1)
        self.assertAlmostEqual(shape["asp"], math.sqrt(.04/5) / 2.1)
        self.assertAlmostEqual(shape["vd"], 1. - 2.*2.1*2.2 / 2.1**3)
        self.assertAlmostEqual(shape["ecc"], 0.)

    def test_asymmetric_shell_minimizes_variance_of_squared_radii(self):
        # By symmetry c_y=c_z=0. For the x coordinates 3,-1,0,0,0,0
        # and squared norms 9,1,4,4,4,4, c_x = (26 - 2*26/6) / (2*(10 - 4/6)).
        vertices = [[3.,0,0], [-1.,0,0], [0,2.,0], [0,-2.,0], [0,0,2.], [0,0,-2.]]
        shape = parameters(vertices)[0]["shape"]
        np.testing.assert_allclose(shape["centroid"], [13/14, 0, 0], atol=1e-13)
        r = [29/14, 27/14] + [math.sqrt(953)/14]*4
        self.assertAlmostEqual(shape["radius"], sum(r)/6)
        self.assertAlmostEqual(shape["asp"], np.std(r, ddof=1)/np.mean(r))

    def test_do_not_guess_reference_for_eightfold_coordination(self):
        result, notes = parameters(list(product((-1., 1.), repeat=3)))
        self.assertAlmostEqual(result["volume"], 8.)
        self.assertAlmostEqual(result["shape"]["asp"], 0.)
        self.assertIsNone(result["shape"]["vd"])
        self.assertIn("体积畸变", " ".join(notes))

    def test_coplanar_and_interior_ligands_cannot_define_full_shape(self):
        square = [[2.,0,0], [-2.,0,0], [0,2.,0], [0,-2.,0]]
        result, notes = parameters(square)
        self.assertIsNone(result["volume"])
        self.assertIsNone(result["shape"])
        self.assertTrue(notes)
        result, notes = parameters(square + [[0,0,2.], [0,0,-2.], [.2,0,0]])
        self.assertIsNone(result["shape"])
        self.assertIn("内部", " ".join(notes))


class PublishedControls(TestCase):
    def test_table_one_cation_rows(self):
        # Table 1. Use five units in the fourth decimal of <d>, half a
        # printed digit in V, and one unit in the last place of shape data.
        # Rounding the printed O coordinates affects BVS at 0.001–0.002 v.u.
        reference = [
            ("S1", 4, 1.474, 6.002, 1.643, .0003, 0., .0115),
            ("S2", 4, 1.473, 6.027, 1.637, .0006, 0., .0124),
            ("Mg1", 6, 2.083, 2.094, 11.99, .0046, .0060, 0.),
            ("Na1", 6, 2.408, 1.177, 17.18, .0716, .0119, .0392),
        ]
        params, data = analyze(center="S1,S2,Mg1,Na1", element="O", radius=3., bvs_preset="brese1991")
        self.assertEqual((params, data), analyze(**params))
        json.dumps(data, allow_nan=False)
        self.assertEqual(len(data["rows"]), len(reference))
        for row, expected in zip(data["rows"], reference):
            with self.subTest(label=row["位点"]):
                self.assertEqual((row["位点"], row["配位数"]), expected[:2])
                for value, target, tolerance in zip(list(row.values())[2:], expected[2:],
                                                     (.0005, .002, .0005 if expected[1] == 4 else .005,
                                                      .0001, .0001, .0001)):
                    self.assertAlmostEqual(value, target, delta=tolerance)

    def test_seven_neighbors_not_reassigned_by_table_order(self):
        # The final two printed columns agree in transposed order only.
        # Check the individual site identities by an independent direct fit
        # to |x|² = 2 x.c + h, retaining the site and every periodic image.
        _, data = analyze(center="Na3,Na2", element="O", radius=3., bvs_preset="brese1991")
        printed = [("Na3", 2.524, 1.071, 22.76, .0957, .0602, .1492),
                   ("Na2", 2.561, 1.074, 24.64, .0674, .0586, .0480)]
        for j, (row, reference) in enumerate(zip(data["rows"], printed)):
            self.assertEqual(row["位点"], reference[0])
            self.assertEqual(row["配位数"], 7)
            self.assertAlmostEqual(row["平均键长 (Å)"], reference[1], delta=.0005)
            self.assertAlmostEqual(row["键价和 (v.u.)"], reference[2], delta=.002)
            self.assertAlmostEqual(row["体积 (Å³)"], reference[3], delta=.005)
            self.assertAlmostEqual(row["体积畸变"], reference[4], delta=.00005)
            x = np.array([r["vector"] for r in data["neighbors"] if r["center"] == reference[0]])
            fit = np.linalg.lstsq(np.column_stack((2*x, np.ones(7))), (x*x).sum(axis=1), rcond=None)[0]
            radii = np.linalg.norm(x - fit[:3], axis=1)
            self.assertAlmostEqual(row["非球形度"], radii.std(ddof=1)/radii.mean(), places=11)
            self.assertAlmostEqual(row["偏心率"], np.linalg.norm(fit[:3])/radii.mean(), places=11)
            for column, ix in (("非球形度", 5), ("偏心率", 6)):
                self.assertGreater(abs(row[column] - reference[ix]), .001)
                self.assertAlmostEqual(row[column], printed[1-j][ix], delta=.00005)

    def test_explicit_neighbor_ids_and_stale_image_detection(self):
        params, data = analyze(center="Mg1", element="O", radius=2.5, neighbors="1, 3，4,5,6")
        self.assertEqual(params["neighbors"], [1, 3, 4, 5, 6])
        self.assertEqual(data["rows"][0]["配位数"], 5)
        self.assertEqual(len(data["neighbors"]), 6)
        self.assertFalse(data["neighbors"][1]["selected"])
        self.assertTrue(any(any(r["shift"]) for r in data["neighbors"]))
        self.assertEqual(analyze(**params), (params, data))
        params["neighbor_keys"][0][1] = "other"
        with self.assertRaisesRegex(ValueError, "重新确认"):
            analyze(**params)

    def test_require_a_valid_source_and_pair_for_each_bond_sum(self):
        _, absent = analyze(center="Mg1", element="O", radius=2.5)
        self.assertIsNone(absent["rows"][0]["键价和 (v.u.)"])
        self.assertTrue(any("未指定" in w for w in absent["warnings"]))
        _, manual = analyze(center="Mg1", element="O", radius=2.5, r0=1.693, b=.37, source="Mg²⁺–O²⁻ 1991")
        self.assertAlmostEqual(manual["rows"][0]["键价和 (v.u.)"], 2.094, delta=.001)
        _, unsupported = analyze(crystal_adp.example_cif(), center="Si1", element="O", bvs_preset="brese1991")
        self.assertIsNone(unsupported["rows"][0]["键价和 (v.u.)"])
        for options in (dict(r0=1.693), dict(bvs_preset="manual"), dict(bvs_preset="other"),
                        dict(r0=1.693,b=.37,source=" "), dict(r0=1.,b=0.,source="manual"),
                        dict(r0=1.,b=.4,source="manual",bvs_preset="brese1991")):
            with self.subTest(options=options), self.assertRaises(ValueError):
                analyze(center="Mg1", **options)

    def test_do_not_count_ambiguous_or_partial_positions(self):
        marked = VANTHOFFITE.replace(b"_atom_site_fract_z\n", b"_atom_site_fract_z\n_atom_site_occupancy\n")
        start, sep, body = marked.partition(b"_atom_site_occupancy\n")
        marked = start + sep + b"\n".join(row + (b" 0.5" if row.startswith(b"O1 ") else b" 1.")
                                        for row in body.splitlines() if row.strip())
        with self.assertRaisesRegex(ValueError, "占位"):
            analyze(marked, center="Mg1", radius=2.5, element="O")
        duplicate = VANTHOFFITE + b"\nO9 0.03029 0.18470 0.1553\n"
        with self.assertRaisesRegex(ValueError, "重合"):
            analyze(duplicate, center="Mg1", radius=2.5, element="O")

    def test_reject_empty_wrong_or_ambiguous_shell(self):
        for options in (dict(center="missing"), dict(center="S1,S1"), dict(radius=0.),
                        dict(radius=math.inf), dict(radius=.1), dict(element="Ne"),
                        dict(neighbors=[1,1]), dict(neighbors=[False]), dict(neighbors=[200]),
                        dict(center="S1,Mg1", neighbors=[1])):
            with self.subTest(options=options), self.assertRaises(ValueError):
                analyze(**options)
