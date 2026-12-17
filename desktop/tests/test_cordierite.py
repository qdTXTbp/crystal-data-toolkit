"""Published COD site sums independently expanded by Gemmi. Never use formula totals as site data."""
import copy
import hashlib
import json
from pathlib import Path
import unittest

import structurelib as sl
from workbench.analysis import powder_model

HERE = Path(__file__).resolve().parent / 'cordierite_refs'
REF = json.loads((HERE / 'reference.json').read_text('utf8'))


class Cordierite(unittest.TestCase):
    def structures(self):
        paths = sorted(HERE.glob("*.cif"))
        self.assertEqual([p.stem.split('_')[-1] for p in sorted(paths, key=lambda p: p.stem[-7:])],
                         ['1527410', '9001410', '9002408', '9005784'])
        for path in paths:
            ref = REF[path.stem.split('_')[-1]]
            data = path.read_bytes().replace(b'\r\n', b'\n')
            self.assertEqual(hashlib.sha256(data).hexdigest(), ref['sha256'])
            yield path.name, sl.parse_cif(data.decode('utf8')), ref

    def check_model(self, model, expected):
        self.assertEqual(model['chemistry'], expected['chemistry'])
        self.assertEqual(len(model['atoms']), expected['positions'])
        self.assertEqual(len(model['mixed']), expected['mixed'])
        self.assertEqual(len(model['atoms']) + sum(len(a.get('alts', [])) for a in model['atoms']),
                         expected['sites'])
        for a in model['atoms']:
            xyz = sl.to_cart(model['cell'], (a['fx'], a['fy'], a['fz']))
            for x, y in zip(xyz, a['cart']):
                self.assertAlmostEqual(x, y, places=7)

    def test_occupied_crystal_and_slice(self):
        for name, st, ref in self.structures():
            with self.subTest(cif=name):
                model = sl.build_model(st)
                self.assertLess(abs(model['volume'] / ref['volume'] - 1), .0001)
                self.check_model(model, ref['cell'])
                before = copy.deepcopy(model)
                sliced = sl.slab_001(model, layers=2, vacuum=15)
                self.check_model(sliced, ref['slab_001'])
                self.assertEqual(before, model)
                independent = sl.slab_001(sl.build_model(st, merge_disorder=False),
                                          layers=2, vacuum=15)
                self.assertEqual(independent['chemistry'], sliced['chemistry'])

    def test_diffraction_rejects_excess_occupancy(self):
        for name, st, ref in self.structures():
            with self.subTest(cif=name):
                if ref['cell']['max_occupancy'] > 1:
                    self.assertIn('9005784', name)
                    with self.assertRaisesRegex(ValueError, '占位率之和超过'):
                        powder_model(st, 1.5406, 20)
                else:
                    self.assertEqual(len(powder_model(st, 1.5406, 20)['atoms']),
                                     ref['cell']['sites'])

    def test_legacy_powder_source(self):
        from unittest.mock import patch
        from server import routes_structure as routes
        for name, st, ref in self.structures():
            with self.subTest(cif=name):
                view = sl.build_model(st)
                view["_powder_source"] = st
                with patch.dict(routes.STATE, edit_undo=[]):
                    if ref["cell"]["max_occupancy"] > 1:
                        with self.assertRaisesRegex(ValueError, "超过"):
                            routes._powder_input(view, 30)
                    else:
                        source = routes._powder_input(view, 30)
                        self.assertEqual(len(source["atoms"]), ref["cell"]["sites"])
                with patch.dict(routes.STATE, edit_undo=[view]):
                    with self.assertRaisesRegex(ValueError, "编辑"):
                        routes._powder_input(view, 30)
