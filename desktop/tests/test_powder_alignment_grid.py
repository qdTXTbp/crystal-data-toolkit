"""Full-resolution powder matching, with a small independent interpolation oracle."""
import math
from random import Random
from unittest import TestCase
from unittest.mock import patch

import structurelib as crystal
from workbench import analysis, spectrum_output


def medians(values, width):
    half = width // 2
    out = []
    for i in range(len(values)):
        block = sorted(values[max(0, i-half):i+half+1])
        out.append(block[len(block)//2])
    return out


def interpolate(xs, ys, x):
    if not xs or x < xs[0] or x > xs[-1]:
        return None
    if len(xs) == 1:
        return ys[0]
    i = next((j for j in range(1,len(xs)-1) if xs[j] > x), len(xs)-1)
    span = xs[i] - xs[i-1]
    if span <= 0:
        return ys[i-1]
    return ys[i-1] + (ys[i]-ys[i-1])*((x-xs[i-1])/span)


class PowderGrid(TestCase):
    def test_clipped_edges_plateaus_duplicate_angles_and_endpoints(self):
        rng = Random(2026)
        for n in (3, 7, 56, 421):
            data = [rng.randrange(7) for _ in range(n)]
            for width in (3, 4, 7, 101, 2049):
                self.assertEqual(crystal._rolling_median(data,width), medians(data,width))
        for xs in ([],[2],[1,3],[1,1,2,2,3,5,5],[1,1.4,2.5,3,5]):
            ys = [rng.random() for _ in xs]
            for x in [*xs,0,1.25,1.999,2.75,3.001,4.999,8]:
                self.assertEqual(crystal._interp(xs,ys,x),interpolate(xs,ys,x))

    def test_shift_and_matches_equal_reference(self):
        xs = [15+i*.04 for i in range(240)]
        ys = [sum(100*math.exp(-((x-p)/.1)**2) for p in (16,18,21,23)) for x in xs]
        sim = dict(two_theta=xs,intensity=ys,reflections=[
            dict(h=i,k=1,l=0,rel=100,two_theta=p) for i,p in enumerate((16,18,21,23))])
        measured = dict(two_theta=[x+.12 for x in xs],intensity=[v+8 for v in ys])
        opts = dict(shift_range=(-.2,.2),scale_range=(.999,1.001))
        result = crystal.match_powder(sim,measured,**opts)
        with patch.object(crystal,"_interp",interpolate),patch.object(crystal,"_rolling_median",medians):
            self.assertEqual(result,crystal.match_powder(sim,measured,**opts))
        self.assertEqual((result["hit"],result["shift"],result["scale"]),(4,.12,1))

    def test_display_decimation_never_subsamples_alignment_input(self):
        xs = [5+i*.01 for i in range(6201)]
        ys = [100 if i==3101 else 1 for i in range(len(xs))]
        sim = dict(two_theta=xs,intensity=ys)
        real = crystal.match_powder
        def match(source,measured,tol):
            self.assertEqual(source["intensity"][3101],100)
            return real(source,measured,tol,shift_range=(0,0),scale_range=(1,1))
        with (patch.object(analysis,"read_structure",return_value={"warnings":[]}),
              patch.object(analysis,"powder_model",return_value={}),
              patch.object(analysis,"selected_series",return_value=(xs,ys,"counts",0)),
              patch.object(crystal,"powder_pattern",return_value=sim),
              patch.object(crystal,"match_powder",side_effect=match)):
            params,data=analysis.diffraction({}, {}, {"id":"synthetic"})
        self.assertEqual((params["simulated_points"],params["alignment_points"]),(6201,6201))
        self.assertEqual(data["metrics"]["r"],1)
        self.assertLess(len(data["series"][1]["x"]),3001)
        full = spectrum_output.publication_data(dict(operation="compare", params=params, data=data))
        self.assertEqual(len(full["series"]), 3)
        for curve in full["series"]:
            self.assertEqual(curve["x"], xs)
            self.assertEqual(curve["y"], ys)
