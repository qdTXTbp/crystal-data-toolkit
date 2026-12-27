"""Display offsets are independent of curve measurements and group statistics."""
from copy import deepcopy
from unittest import TestCase

from workbench.spectral_views import _stack_sources, layout, stack, stack_note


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

    def test_repeated_sample_uses_source_stems_without_paths(self):
        curves = self.data["series"]
        for curve in curves:
            curve["sample"] = "repeat"
        self.data["rows"] = [
            {"曲线号": i, "来源": f"sample/angle-{i}.csv"} for i in (1, 2, 3, 4)
        ]
        self.assertEqual(_stack_sources(self.data), {i: f"angle-{i}" for i in (1, 2, 3, 4)})
        curves[0]["sample"] = "other"
        self.assertEqual(_stack_sources(self.data), {})
        curves[0]["sample"] = "repeat"
        for row in self.data["rows"]:
            row["来源"] = "same.csv"
        self.assertEqual(_stack_sources(self.data), {})

    def test_caption_rounds_display_only(self):
        self.data["spectral_view"] = layout(self.data["series"], {})
        stack(self.data, dict(step=1.1), True)
        self.assertTrue(stack_note(self.data).endswith("曲线 4 ΔY=+3.3"))
        self.assertEqual(self.data["display_offsets"][-1]["offset"], 1.1 * 3)

    def test_invalid_stack(self):
        for options in (dict(step=0),dict(step=float("nan")),dict(step=2,order=[1,1,2,3,4])):
            with self.assertRaises(ValueError):
                stack(self.data,options,True)
        self.data["ylabel"]="未知"
        with self.assertRaises(ValueError):
            stack(self.data,dict(step=2),False)
