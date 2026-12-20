"""Synthetic periodic site comparisons with explicit matched settings."""
from io import BytesIO
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from zipfile import ZipFile

from workbench import publication
from workbench.store import Projects


def raw(sites, gamma=90, a=5, group="P 1"):
    return f"""data_sites
_cell_length_a {a}
_cell_length_b 5
_cell_length_c 7
_cell_angle_alpha 90
_cell_angle_beta 90
_cell_angle_gamma {gamma}
_space_group_name_H-M_alt '{group}'
loop_
_atom_site_label
_atom_site_type_symbol
_atom_site_fract_x
_atom_site_fract_y
_atom_site_fract_z
_atom_site_occupancy
{sites}
""".encode()


class SiteNumbers(TestCase):
    def test_uncertainty_on_either_side_of_exponent(self):
        import structurelib
        for text in ("1.081(2)e0", "1.081e0(2)", "1081(2)E-3", ".1081(2)e+1"):
            self.assertEqual(structurelib._num(text), 1.081)
        for text in ("1.081(2)e0(2)", ".", "?", "1.081(2)e"):
            self.assertIsNone(structurelib._num(text))


class SiteDifferences(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(tmp.cleanup)
        self.db = Projects(Path(tmp.name)/"compare.db")

    def compare(self, *files, **opts):
        items = []
        for i,content in enumerate(files):
            project = self.db.create(f"Demo {i}")["id"]
            item = self.db.import_file(project, "structure.cif", "structure", content)
            items.append(dict(project=project,id=item["id"]))
        return self.db.calculate(items[0]["project"],items[0]["id"],"contrast",dict(items=items,**opts))

    def test_inert_by_default_and_after_wrap(self):
        first = raw("Si1 Si .98 .4 0 1\nO1 O .3 .2 .1 .83(3)")
        second = raw("O1 O .3 .2 .1 .77(2)\nSi1 Si .02 .4 0 ?", a=6)
        self.assertNotIn("site_differences", self.compare(first,second)["data"])
        result = self.compare(first,second,compare_sites=True)
        si, o = result["data"]["site_differences"]
        self.assertEqual(si["平移"], "1 0 0")
        self.assertAlmostEqual(si["位移 (Å)"],.2)
        self.assertIsNone(si["Δ占位"])
        self.assertAlmostEqual(o["Δ占位"],-.06)
        self.assertEqual(o["位移 (Å)"],0)
        self.assertAlmostEqual(result["data"]["rows"][1]["位移 RMS (Å)"],.2/math.sqrt(2))
        with ZipFile(BytesIO(publication.build(result,"demo",{}))) as z:
            rows = z.read("site-differences.csv").decode("utf-8-sig").splitlines()
            self.assertEqual(len(rows),3)
            self.assertIn("Si1",rows[1])

    def test_oblique_cell_not_component_rounding(self):
        first = raw("O1 O 0 0 0 1",gamma=60)
        second = raw("O1 O .49 .45 0 1",gamma=60)
        result = self.compare(first,second,compare_sites=True)
        entry, = result["data"]["site_differences"]
        self.assertEqual(entry["平移"],"-1 0 0")
        self.assertAlmostEqual(entry["位移 (Å)"],5*math.sqrt(.51**2+.45**2-.51*.45))

    def test_ties_and_mismatches_are_not_invented(self):
        first = raw("Si1 Si 0 0 0 1\nA O .4 0 0 .8\nO2 O .2 .2 .2 1")
        second = raw("Si1 Si .5 0 0 1\nA Fe .1 0 0 .7\nO3 O .2 .2 .2 1")
        result = self.compare(first,second,compare_sites=True)
        si, changed, removed, added = result["data"]["site_differences"]
        self.assertAlmostEqual(si["位移 (Å)"],2.5)
        self.assertIsNone(si["Δx"])
        for r in (changed,removed,added):
            self.assertIsNone(r["位移 (Å)"])
            self.assertIsNone(r["Δ占位"])
        self.assertEqual(result["data"]["rows"][1]["未匹配数"],3)

    def test_confirmation_identity_and_labels(self):
        good = raw("Si1 Si 0 0 0 1")
        for invalid in (raw("Si1 Si .1 0 0 1",group="P -1"),raw("O1 O .1 0 0 1"),
                        raw("Si1 Si 0 0 0 1\nSi1 Si .1 .1 .1 1")):
            with self.assertRaises(ValueError):
                self.compare(good,invalid,compare_sites=True)
        with self.assertRaises(ValueError):
            self.compare(good,good,compare_sites="yes")
