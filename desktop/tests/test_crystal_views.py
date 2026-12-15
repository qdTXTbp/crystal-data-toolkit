import io
import json
import math
import tempfile
import unittest
import zipfile
from pathlib import Path

from workbench import comparison, publication
from workbench.crystal_views import projector
from workbench.store import Projects


def cif(a):
    return f"""data_test
_cell_length_a {a}
_cell_length_b 6
_cell_length_c 8
_cell_angle_alpha 90
_cell_angle_beta 90
_cell_angle_gamma 90
_space_group_name_H-M_alt 'P 1'
loop_
_atom_site_label
_atom_site_type_symbol
_atom_site_fract_x
_atom_site_fract_y
_atom_site_fract_z
Si1 Si 0.2 0.3 0.4
O1 O 0.7 0.8 0.9
""".encode()


class CrystalViews(unittest.TestCase):
    def test_projection(self):
        cases = json.loads(Path(__file__).with_name("axis_cases.json").read_text())
        self.assertEqual(len(cases), 6)
        for c in cases:
            project = projector(c["lengths"]+[90]*3, "".join(map(str, c["uvw"])))
            self.assertAlmostEqual(math.hypot(*project(c["frac"])[:2]), c["expected"], places=8)
        project = projector([4,5,6,80,95,120], "110")
        self.assertAlmostEqual(math.hypot(*project([1,1,0])[:2]), 0)
        self.assertAlmostEqual(project([0,0,1])[0], 0)
        self.assertGreater(project([0,0,1])[1], 0)

    def test_saved_projection(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as root:
            db = Projects(Path(root)/"samples.db")
            items = []
            for i in range(6):
                project = db.create(f"S{i}")["id"]
                asset = db.import_file(project, "cell.cif", "structure", cif(4+i))
                items.append(dict(project=project, id=asset["id"]))
            self.assertEqual(len(comparison.catalog(db)["items"]), 6)
            args = (items[0]["project"], items[0]["id"], "contrast")
            options = dict(items=items, direction="001", palette="accessible")
            result = db.calculate(*args, options)
            saved = Projects(db.path).result(args[0], result["id"])
            self.assertEqual(saved, result)
            view = saved["data"]["projection"]
            self.assertEqual(len(view["panels"]), 6)
            self.assertEqual(view["legend"].keys(), {"O","Si"})
            self.assertEqual(len(saved["params"]["provenance"]["inputs"]), 6)
            self.assertEqual([r["样品"] for r in saved["data"]["rows"]], [f"S{i}" for i in range(6)])
            for i, panel in enumerate(view["panels"]):
                xs = [p[0] for p in panel["corners"]]
                self.assertAlmostEqual(max(xs)-min(xs), 4+i)
                self.assertLess(max(xs), view["span"]/2)
            self.assertLessEqual(view["bar"], view["span"]/4)
            self.assertEqual(publication.build(saved, "S0", {"width":180}, True),
                             publication.build(result, "S0", {"width":180}, True))
            with zipfile.ZipFile(io.BytesIO(publication.build(saved, "S0", {"width":180}))) as z:
                self.assertIn(b"[001]", z.read("figure.svg"))
                self.assertTrue(z.read("figure.pdf").startswith(b"%PDF"))
                self.assertEqual(json.loads(z.read("record.json"))["data"]["projection"], view)
            for palette in ("mono", "element"):
                other = db.calculate(*args, dict(items=items[:2], direction="110", palette=palette))
                legend = other["data"]["projection"]["legend"]
                self.assertNotEqual(legend["O"][1], legend["Si"][1])
                if palette == "mono":
                    self.assertEqual(legend["O"][0], legend["Si"][0])
                self.assertTrue(publication.build(other, "S0", {"width":85}, True).startswith(b"\x89PNG"))
            for change in [dict(direction="000"),dict(palette="x"),dict(items=items*2),
                           dict(items=items[:1]*2),dict(items=items[:1])]:
                with self.assertRaises(ValueError):
                    db.calculate(*args, {**options, **change})

