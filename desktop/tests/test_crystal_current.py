"""Regression cases for the current-CIF viewer (not the empty lattice editor)."""
from hashlib import sha256
from pathlib import Path
from unittest import TestCase, mock

import structurelib as sl
from server import routes_structure as structure, routes_struct_pick as pick, routes_struct_edit as ruler
from server.core import STATE

# Synthetic Cartesian references checked independently against dot products.
CASES = (
    ("right", [[2, 0, 0], [0, 0, 0], [0, 3, 0]], 2, 3, 90),
    ("obtuse", [[2, 1, 0], [1, 0, 0], [0, 0, 1]], 1.414, 1.414, 120),
    ("acute", [[3, 3, 0], [0, 0, 0], [3, 0, 3]], 4.243, 4.243, 60),
    ("straight", [[0, 0, 0], [1, 0, 0], [3, 0, 0]], 1, 2, 180),
    ("coincide", [[1, 1, 1], [1, 1, 1], [1, 1, 3]], 0, 2, None),
    ("negative", [[-3, -2, -1], [-1, -1, -2], [-2, -3, -4]], 2.449, 3, 74.21),
)


def values(indices, view=None):
    query = {k: [str(i)] for k, i in zip("ijkl", indices)}
    if view:
        query["view"] = [view]
    return ruler.measure(query)


class CurrentCrystal(TestCase):
    def test_known_cartesian_measurements(self):
        for label, xyz, d12, d23, angle in CASES:
            with self.subTest(label=label), mock.patch.dict(STATE, edit_model={
                    "atoms": [{"element": "Si", "cart": p} for p in xyz]}):
                result = values([0, 1, 2])
                self.assertEqual((result["d12"], result["d23"], result.get("angle")),
                                 (d12, d23, angle))

    def test_cordierite_geometry_and_selection_match(self):
        path = next((Path(__file__).parent/"cordierite_refs").glob("*1527410.cif"))
        original = sha256(path.read_bytes()).digest()
        with mock.patch.dict(STATE, cif=str(path), edit_model=None):
            data = structure.geometry({})
            self.assertEqual(data["source_path"], str(path))
            self.assertEqual(data["summary"]["symmetry"]["it"], 66)
            self.assertEqual(len(data["atoms"]), 120)
            self.assertEqual(len(data["bonds"]), 152)
            self.assertEqual(data["summary"]["source_formula"], "Al4 H1.5 Mg2 O18.75 Si5")
            self.assertAlmostEqual(data["summary"]["cell"]["volume"], 1552.91696, places=4)
            self.assertEqual([a["index"] for a in data["atoms"]], list(range(120)))
            origin = data["cell_corners"][0]
            for index, axis in zip((4, 2, 1), data["cell_axes"]):
                for start, stop, length in zip(origin, data["cell_corners"][index], axis):
                    self.assertAlmostEqual(stop - start, length, places=8)
            view = data["view_id"]
            a = pick.pick({"index": ["0"], "view": [view]})
            self.assertEqual(a["frac"], data["atoms"][0]["frac"])
            b = data["bonds"][0]
            self.assertEqual(values([b["i"], b["j"]], view)["d12"], round(b["d"], 3))
            # A late reply for the old positions must not measure the new model.
            STATE["edit_model"]["atoms"][0]["cart"] = (1., 1., 1.)
            with self.assertRaisesRegex(ValueError, "当前晶体已更改"):
                values([0, 1], view)
            with self.assertRaisesRegex(ValueError, "当前晶体已更改"):
                pick.pick({"index": ["0"], "view": [view]})
        self.assertEqual(sha256(path.read_bytes()).digest(), original)

    def test_oblique_axes_are_not_orthogonal(self):
        import math
        from server.structure_display import view_geometry
        path = next((Path(__file__).parent/"crystal_refs").rglob("*xxvi.cif"))
        model = sl.build_model(sl.parse_structure(str(path)))
        data = view_geometry(model, path.name)
        origin = data["cell_corners"][0]
        vectors = [[q - p for p, q in zip(origin, data["cell_corners"][i])]
                   for i in (4, 2, 1)]
        for v, n in zip(vectors, data["cell"][:3]):
            self.assertAlmostEqual(math.hypot(*v), n, places=8)
        for (i, j), angle in zip(((1, 2), (0, 2), (0, 1)), data["cell"][3:]):
            dot = sum(a*b for a, b in zip(vectors[i], vectors[j]))
            self.assertAlmostEqual(math.degrees(math.acos(
                dot / (data["cell"][i] * data["cell"][j]))), angle, places=6)
