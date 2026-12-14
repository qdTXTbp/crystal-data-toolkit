"""Independent metric-tensor checks. The inputs are synthetic, not mineral standards."""
import math
import unittest

import numpy as np

import structurelib as engine
from workbench import analysis

CELLS = [
    (4.3, 5.1, 6.7, 78, 85, 102), (5.3, 6, 7, 90, 112, 90),
    (4.1, 5.2, 6.3, 90, 90, 90), (5, 5, 7.2, 90, 90, 90),
    (5, 5, 5, 77, 77, 77), (4.91, 4.91, 5.4, 90, 90, 120),
    (5.431, 5.431, 5.431, 90, 90, 90), (4, 4, 4, 90, 90, 90),
    (5.4, 6, 5, 105, 97, 81), (6, 6, 8, 90, 90, 120),
    (4.8, 5, 6, 90, 93, 90), (4.2, 4.2, 8.6, 90, 90, 90),
]


def asset(cell=CELLS[0], sites="Si1 0 0 0 1"):
    text = """data_test
_cell_length_a %s
_cell_length_b %s
_cell_length_c %s
_cell_angle_alpha %s
_cell_angle_beta %s
_cell_angle_gamma %s
_space_group_name_H-M_alt 'P 1'
_space_group_symop_operation_xyz 'x,y,z'
loop_
_atom_site_label
_atom_site_fract_x
_atom_site_fract_y
_atom_site_fract_z
_atom_site_occupancy
""" % cell
    return dict(content=(text+sites+"\n").encode(), suffix=".cif", kind="structure")


class CrystalTables(unittest.TestCase):
    def test_metric_tensor(self):
        count = 0
        for cell in CELLS:
            a,b,c = cell[:3]
            al,be,ga = np.cos(np.radians(cell[3:]))
            gram = np.array([[a*a,a*b*ga,a*c*be],[a*b*ga,b*b,b*c*al],[a*c*be,b*c*al,c*c]])
            volume = np.sqrt(np.linalg.det(gram))
            item = asset(cell)
            actual = analysis.crystal_table(item, "cell")[1]["rows"][0]["V_Å³"]
            self.assertLess(abs(actual/volume-1), .0001)
            reflections = analysis.diffraction(item, {"wavelength":1.5406})[1]["rows"]
            lookup = {(v["h"], v["k"], v["l"]):v for v in reflections}
            for hkl in [(1,0,0), (1,-1,1), (1,1,0)]:
                row = lookup[hkl]
                d = 1 / math.sqrt(np.dot(hkl, np.linalg.solve(gram,hkl)))
                tt = 2 * math.degrees(math.asin(1.5406/(2*d)))
                self.assertAlmostEqual(row["d"], d, places=8)
                self.assertLess(abs(row["two_theta"]-tt), .02)
                count += 1
        self.assertEqual(count, 36)

    def test_tokens_and_partial_occupancy(self):
        item = asset(("5.431(2)", *CELLS[6][1:]), "Si1 0.125(4) 0 0 0.40(2)\nGe1 0.125 0 0 0.6")
        self.assertEqual(analysis.crystal_table(item, "cell")[1]["rows"][0]["a_Å"], "5.431(2)")
        site = analysis.crystal_table(item, "sites")[1]["rows"][0]
        self.assertEqual((site["x"],site["occupancy"]), ("0.125(4)", "0.40(2)"))
        self.assertTrue(analysis.diffraction(item, {})[1]["rows"])
        model = engine.build_model(analysis.read_structure(item))
        with self.assertRaisesRegex(ValueError, "混占"):
            engine.powder_pattern(model)
        with self.assertRaisesRegex(ValueError, "超过"):
            analysis.diffraction(asset(sites="Si1 0 0 0 0.6\nGe1 0 0 0 0.5"), {})

    def test_invalid_occupancy_and_cell(self):
        for token in ["?", ".", "-0.2", "1.5", "nan"]:
            item = asset(sites="Si1 0 0 0 "+token)
            record = analysis.crystal_table(item, "sites")[1]
            self.assertEqual(record["rows"][0]["occupancy"], token)
            self.assertTrue(record["warnings"])
            with self.assertRaisesRegex(ValueError, "占位率"):
                analysis.diffraction(item, {})
        with self.assertRaises(engine.StructureError):
            analysis.read_structure(asset((4,4,4,90,90,180)))

    def test_ten_site_picks(self):
        from server import routes_struct_pick
        from server.core import STATE
        from unittest.mock import patch
        sites = "\n".join(f"Si{i} 0.{i} 0.125 0.25 1" for i in range(1, 6))
        item = asset(sites=sites)
        item["content"] = item["content"].replace(b"_space_group_symop_operation_xyz 'x,y,z'",
            b"loop_\n_space_group_symop_operation_xyz\n'x,y,z'\n'-x,-y,-z'")
        model = engine.build_model(analysis.read_structure(item))
        self.assertEqual(len(model["atoms"]), 10)
        with patch.dict(STATE, edit_model=model):
            for i in range(10):
                hit = routes_struct_pick.pick({"index": [str(i)]})
                self.assertEqual(hit["index"], i)
                self.assertEqual(hit["source_site"], i//2+1)
                self.assertEqual(hit["label"], f"Si{i//2+1}")
                self.assertEqual(hit["symmetry_op"], i%2+1)
                self.assertAlmostEqual(hit["frac"][1], .875 if i%2 else .125)
