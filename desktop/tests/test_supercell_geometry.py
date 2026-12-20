"""Editing a periodic model changes its lattice, not the source or just the view."""
from copy import deepcopy
from itertools import product
import math
import unittest
from unittest.mock import patch

import structedit as edit
import structurelib as sl


def synthetic(mixed=True):
    def site(symbol, x, y, z, occ=1.):
        return dict(label=symbol, element=symbol, fx=x, fy=y, fz=z, occ=occ,
                    u=.012, moment=[1., -2., 3.], source_values={"label": symbol})

    sites = [site("Si", .95, .05, .72, .6 if mixed else 1.),
             site("O", .10, .90, .72), site("O", .85, .20, .70, .75)]
    if mixed:
        sites.append(site("Al", .95, .05, .72, .4))
    source = dict(cell=(5.2, 6.1, 7.4, 79., 103., 112.), sites=sites, source="synthetic.cif",
                  sg_name="P 1", it_number=1, ops=[(((1, 0, 0), (0, 1, 0), (0, 0, 1)), (0, 0, 0))])
    model = sl.build_model(source)
    model["_powder_source"] = source
    return model


class SupercellGeometry(unittest.TestCase):
    def check_geometry(self, model):
        for atom in model["atoms"]:
            frac = tuple(atom[k] for k in ("fx", "fy", "fz"))
            self.assertTrue(all(0 <= f < 1 for f in frac))
            self.assertLess(math.dist(sl.to_cart(model["cell"], frac), atom["cart"]), 1.e-11)
        for edge in model["bonds"]:
            self.assertLess(edge["i"], edge["j"])
            left, right = [model["atoms"][edge[key]]["cart"] for key in ("i", "j")]
            self.assertEqual(edge["image"], any(edge["shift"]))
            translated = [x + d for x, d in zip(right, sl.to_cart(model["cell"], edge["shift"]))]
            self.assertAlmostEqual(math.dist(left, translated), edge["d"], places=11)
            if not edge["image"]:
                self.assertLess(math.dist(left, right), 2.)

    def test_oblique_cell_site_order_disorder_and_provenance(self):
        base = synthetic()
        base.update(sg_name="P -1", it_number=2)  # Source labels only.
        original = deepcopy(base)
        with (patch.object(sl, "build_model", side_effect=AssertionError),
              patch.object(edit, "recompute_bonds", side_effect=AssertionError)):
            big = edit.supercell(base, (2, 3, 2))
        self.assertEqual(len(big["atoms"]), 36)
        self.assertEqual(big["cell"][:3], (5.2 * 2, 6.1 * 3, 7.4 * 2))
        self.assertEqual(big["cell"][3:], base["cell"][3:])
        self.assertAlmostEqual(big["volume"], 12 * base["volume"], places=10)
        for v, old, factor in zip(big["cell_matrix"], base["cell_matrix"], (2, 3, 2)):
            self.assertEqual(v, tuple(factor * x for x in old))
        for block, tile in enumerate(product(range(2), range(3), range(2))):
            offset = sl.to_cart(base["cell"], tile)
            for index, atom in enumerate(base["atoms"]):
                replica = big["atoms"][block * 3 + index]
                for key in ("element", "label", "occ", "alts", "moment", "u", "source_site",
                            "source_values", "symmetry_op"):
                    self.assertEqual(replica[key], atom[key])
                point = [x + dx for x, dx in zip(atom["cart"], offset)]
                self.assertLess(math.dist(point, replica["cart"]), 1.e-11)
        self.assertEqual(big["chemistry"], {"Si": 7.2, "Al": 4.8, "O": 21.})
        self.assertEqual(len({site["frac"] for site in big["mixed"]}), 12)
        self.assertNotIn("_powder_source", big)
        for key in ("sg_name", "it_number", "source"):
            self.assertEqual(big[key], base[key])
        self.check_geometry(big)
        big["atoms"][0]["alts"].clear()
        big["atoms"][0]["moment"].clear()
        big["atoms"][0]["source_values"].clear()
        self.assertEqual(big["atoms"][3]["alts"], base["atoms"][0]["alts"])
        self.assertEqual(base, original)

    def test_signed_images_become_internal_without_changing_coordination(self):
        base = synthetic()
        self.assertEqual([b["shift"] for b in base["bonds"]], [(1, -1, 0), (0, 0, 0)])
        big = edit.supercell(base, (2, 3, 2))
        self.assertEqual(len(big["bonds"]), 24)
        # Twelve within-tile bonds, plus four internal copies of the diagonal edge.
        self.assertEqual(sum(not b["image"] for b in big["bonds"]), 16)
        self.check_geometry(big)
        self.assertEqual(sl.coordination(big)["per_atom"], sl.coordination(base)["per_atom"] * 12)
        expected = sl.bond_angles(base)["by_element"]["Si"]["mean"]
        for row in sl.bond_angles(big)["per_atom"]:
            self.assertAlmostEqual(row["mean"], expected, places=10)

    def test_repeated_expansion_and_p1_round_trip(self):
        base = synthetic(False)
        big = edit.supercell(edit.supercell(base, (2, 1, 1)), (2, 1, 3))
        once = edit.supercell(base, (4, 1, 3))
        self.assertEqual(big["repeat"], (4, 1, 3))
        self.assertEqual(big["cell"], once["cell"])
        self.assertEqual(big["chemistry"], once["chemistry"])
        self.check_geometry(big)
        restored = sl.build_model(sl.parse_cif(edit.to_cif(big)))
        self.assertEqual(restored["it_number"], 1)
        self.assertEqual(len(restored["atoms"]), 36)
        for a, b in zip(restored["cell"], big["cell"]):
            self.assertAlmostEqual(a, b)
        for atom, expected in zip(restored["atoms"], big["atoms"]):
            self.assertLess(math.dist(atom["cart"], expected["cart"]), 2.e-5)
            self.assertEqual(atom["occ"], expected["occ"])

    def test_boundary_representative_and_reversed_rebond(self):
        base = synthetic()
        base["bonds"][0]["shift"] = (-1, 1, 0)
        self.check_geometry(edit.supercell(base, (2, 3, 1)))
        # Re-express the oxygen in its image. This is now an internal bond
        # until coordinates are folded back into a canonical source tile.
        oxygen = base["atoms"][1]
        oxygen.update(fx=1.1, fy=-.1, cart=sl.to_cart(base["cell"], (1.1, -.1, .72)))
        base["bonds"][0].update(shift=(0, 0, 0), image=False)
        self.check_geometry(edit.supercell(base, (2, 2, 1)))
        base["bonds"][0].update(image=True)
        with self.assertRaisesRegex(ValueError, "平移"):
            edit.supercell(base)

    def test_unit_repeat_is_independent_and_large_models_are_not_truncated(self):
        base = synthetic()
        single = edit.supercell(base, (1, 1, 1))
        self.assertIsNot(single, base)
        self.assertEqual(single["chemistry"], base["chemistry"])
        big = edit.supercell(edit.supercell(base, (4, 4, 4)), (4, 4, 1))
        self.assertEqual(len(big["atoms"]), 3072)
        self.assertEqual(len(big["bonds"]), 2048)
        self.assertEqual(len(big["mixed"]), 1024)
