"""Display offsets are independent of curve measurements and group statistics."""
from copy import deepcopy
from unittest import TestCase

from workbench.spectral_views import layout, stack, stack_note


class SpectralStack(TestCase):
    def setUp(self):
        curves = [dict(number=i, group_id=i%2, x=[1,2,3], y=[0,i,0]) for i in (1,2,3,4)]
        self.data = dict(series=curves, spectral_view=layout(curves, {"facets":True}), summary="",
                         ylabel="counts", rows=[{} for i in range(5)])

    def test_reverse_order_excluded_curve_and_facets(self):
        expected = deepcopy(self.data["series"])
        stack(self.data, dict(step=-2, order=[5,4,3,2,1]), False)
        offsets = [(r["number"], r["offset"]) for r in self.data["display_offsets"]]
        self.assertEqual(offsets, [(3,0),(1,-2),(4,0),(2,-2)])
        self.assertEqual(self.data["series"], expected)
        self.assertIn("counts",stack_note(self.data))

    def test_invalid_stack(self):
        for options in (dict(step=0),dict(step=float("nan")),dict(step=2,order=[1,1,2,3,4])):
            with self.assertRaises(ValueError):
                stack(self.data,options,True)
        self.data["ylabel"]="未知"
        with self.assertRaises(ValueError):
            stack(self.data,dict(step=2),False)
