import math
import random
import unittest

from workbench.analysis import spectrum_operation


def analyze(signal, **options):
    lines = ["shift,intensity"]
    for i in range(241):
        x = 400 + i * .25
        lines.append(f"{x},{signal(x)}")
    asset = dict(kind="raman", suffix=".csv", content="\n".join(lines).encode())
    return spectrum_operation(asset, "fit", dict(max_peaks=1, **options))[1]


class PeakQuality(unittest.TestCase):
    def test_twenty_known_peaks(self):
        errors = []
        for i in range(20):
            rng = random.Random(i)
            width = 3 + .25*(i % 6)
            center = 428.05 + .17*i
            height = 100 + 2*i
            eta = [0., 1., .35, .6][i % 4]
            shape = ["gaussian", "lorentzian", "pseudo_voigt", "pseudo_voigt"][i % 4]
            sigma = width / math.sqrt(8*math.log(2))
            area = height*((1-eta)*sigma*math.sqrt(2*math.pi) + eta*math.pi*width/2)
            def signal(x):
                gaussian = math.exp(-.5*((x-center)/sigma)**2)
                lorentz = (width/2)**2/((x-center)**2 + (width/2)**2)
                return 5 + .03*(x-400) + height*((1-eta)*gaussian + eta*lorentz) + rng.gauss(0, .6)
            result = analyze(signal, shape=shape, background="linear")
            row = result["rows"][0]
            errors.append((abs(row["center"]-center), abs(row["area"]/area-1)))
            self.assertLessEqual(errors[-1][0], .25)
            self.assertLessEqual(errors[-1][1], .05)
            self.assertEqual(result["metrics"]["收敛"], "是", (i, result["warnings"]))
            self.assertGreater(row["area_err"], 0)
            raw, fit, component = result["series"]
            residual = result["residual"]["y"]
            for x, y, m, c, diff in zip(raw["x"], raw["y"], fit["y"], component["y"], residual):
                self.assertAlmostEqual(diff, y-m)
                bg = result["background"]
                self.assertAlmostEqual(m, c+bg["c0"]+x*bg["c1"])
            self.assertAlmostEqual(result["metrics"]["RMSE"], math.sqrt(sum(v*v for v in residual)/241))
        print("max position error, max area fraction:", *map(max, zip(*errors)))

    def test_five_clipped_signals(self):
        for cap in [30, 40, 50, 60, 70]:
            data = analyze(lambda x: min(cap, 100*math.exp(-((x-430)/4)**2)), shape="gaussian")
            self.assertIn("连续平顶，疑似饱和", data["warnings"])
            self.assertIsNone(data["rows"][0]["area_err"])
            self.assertIsNone(data["rows"][0]["center_err"])

    def test_no_peak_and_bad_method(self):
        with self.assertRaisesRegex(Exception, "没有找到峰"):
            analyze(lambda x: 20)
        with self.assertRaisesRegex(ValueError, "峰型"):
            analyze(lambda x: x, shape="unknown")
