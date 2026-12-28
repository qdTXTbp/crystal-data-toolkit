"""57Fe synthetic truth and independent scipy.optimize.curve_fit references."""
import csv
from pathlib import Path
import unittest

import numpy as np

from workbench import research

SAMPLE = Path(__file__).resolve().parents[1]/"docs"/"示例工程"/"科研制图"/"光谱"/"穆斯堡尔双峰.csv"
# SciPy 1.18.1, curve_fit(method="lm", absolute_sigma=True, ftol=1e-13, xtol=1e-13).
# Fit B0, slope, then (δ, |ΔEQ|, Γ, h) per component. Independent Lorentzian expression below.
PARAMS = [
    99.96018733844, 0.03206811273347, 0.3799912013021, 0.6800341327081, 0.2800240101386,
    2.599900219662, 1.140008274575, 2.339985674963, 0.3400650061579, 4.400029811539,
]
STD = [
    0.002244753039574, 0.0007946157231852, 0.0008418248460916, 0.00170691935401, 0.001697258258472,
    0.01247027848737, 0.000546400394063, 0.001073755474217, 0.001319814457272, 0.009902362823886,
]
AREA = [2.2871877911127423,4.700753039420654]
CHI2 = 412.2468942387445
RMSE = 0.032158407946194865


def fit(rows, **opts):
    headers = list(rows[0])
    options = dict(velocity=headers[0], signal=headers[1], unit="percent",
                   calibrated=True, reference="α-Fe 箔，室温")
    options.update(opts)
    params = research.options_for("mossbauer", options, headers)
    return research.METHODS["mossbauer"].run(research.Context(None, "p", {}, headers, rows, []), params)


def synth(components, n=801):
    v = np.linspace(-4., 4., n)
    transmission = np.full_like(v, 100.)
    for delta, split, width, h in components:
        for sign in (-1, 1):
            transmission -= h * (width/2)**2 / ((v-delta-sign*split/2)**2+(width/2)**2)
    return [dict(v=speed, T=intensity) for speed, intensity in zip(v, transmission)]


def seeds(components):
    return [dict(label=f"组{i+1}", shift=d+.005, split=s+.01, fwhm=w*1.025)
            for i, (d, s, w, _) in enumerate(components)]


class MossbauerTests(unittest.TestCase):
    def test_independent_weighted_least_squares_and_uncertainty(self):
        with SAMPLE.open(encoding="utf-8-sig", newline="") as f:
            sample = list(csv.DictReader(f))
        data = fit(sample, weight="sigma", sigma="标准不确定度 (%)")
        result = data["mossbauer"]
        self.assertEqual(result["degrees"], 391)
        np.testing.assert_allclose(result["params"], PARAMS, atol=1e-6, rtol=0.)
        np.testing.assert_allclose(result["std"], STD, atol=1e-7, rtol=0.)
        np.testing.assert_allclose([r["面积 (%·mm/s)"] for r in data["rows"]], AREA, atol=1e-6, rtol=0.)
        self.assertAlmostEqual(result["chi2"], CHI2, places=5)
        self.assertAlmostEqual(result["rmse"], RMSE, places=8)
        np.testing.assert_allclose(np.add(result["predicted"], result["residual"]), result["measurement"])
        np.testing.assert_allclose(result["baseline"]-np.sum(result["absorption"], axis=0), result["predicted"])
        cov = np.array(result["covariance"])
        np.testing.assert_allclose(cov, cov.T, atol=1e-14)
        np.testing.assert_allclose(cov.diagonal(), np.square(result["std"]))
        self.assertTrue(np.all(np.linalg.eigvalsh(cov) > 0))
        self.assertAlmostEqual(sum(r["面积占比 (%)"] for r in data["rows"]), 100.)
        self.assertAlmostEqual(*(r["u(占比) (百分点)"] for r in data["rows"]))
        # Doubled absolute σ leaves optimum and areas unchanged and doubles all standard uncertainties.
        doubled = [dict(r, **{"标准不确定度 (%)": 2*float(r["标准不确定度 (%)"])}) for r in sample]
        more = fit(doubled, weight="sigma", sigma="标准不确定度 (%)")
        np.testing.assert_allclose(more["mossbauer"]["params"], PARAMS, atol=1e-6)
        np.testing.assert_allclose(more["mossbauer"]["std"], np.multiply(STD, 2), atol=1e-7)
        for i in (0, 1):
            for key in ("u(面积)", "u(占比) (百分点)"):
                self.assertAlmostEqual(more["rows"][i][key], 2*data["rows"][i][key], places=6)

    def test_five_doublets_truth_no_automatic_assignment(self):
        components = [(.35, .72, .21, 2.), (1.22, 2.6, .25, 1.6), (.91, 1.12, .20, 1.35),
                      (.98, 3.4, .20, 1.8), (1.38, 1.62, .25, 1.3)]
        data = fit(synth(components), doublets=seeds(components), background="constant")
        result = data["mossbauer"]
        self.assertEqual(result["labels"], [f"组{i+1}" for i in range(5)])
        np.testing.assert_allclose(np.reshape(result["params"][1:], (-1, 4)), components, atol=1e-5, rtol=0.)
        self.assertLess(result["rmse"], 1e-7)
        self.assertIsNone(result["chi2"])
        self.assertIn("铁价态丰度", " ".join(data["warnings"]))

    def test_descending_channel_axis_sign_counts_and_fractions(self):
        component = [(.42, .71, .34, 3.)]
        sample = synth(component, 401)
        options = dict(background="constant", doublets=seeds(component), zero=200, factor=-.02)
        counts = [dict(channel=i, T=round(r["T"]*10000)) for i, r in enumerate(sample[::-1])]
        data = fit(counts, unit="counts", weight="poisson", **options)
        np.testing.assert_allclose(data["mossbauer"]["velocity"], [r["v"] for r in sample], atol=1e-12)
        np.testing.assert_allclose(data["mossbauer"]["params"][1:4], component[0][:3], atol=1e-5)
        self.assertEqual(data["rows"][0]["面积占比 (%)"], 100.)
        self.assertAlmostEqual(data["rows"][0]["u(占比) (百分点)"], 0.)
        fraction = [dict(channel=i, T=r["T"]/100) for i, r in enumerate(sample[::-1])]
        data = fit(fraction, unit="fraction", **options)
        np.testing.assert_allclose(data["mossbauer"]["params"], [1., .42, .71, .34, .03], atol=1e-7)

    def test_invalid_calibration_units_and_unidentifiable_components(self):
        sample = synth([(.42, .71, .34, 3.)])
        one = dict(label="1", shift=.42, split=.71, fwhm=.34)
        invalid = (
            {"calibrated": False}, {"reference": ""}, {"reference": "未测"}, {"factor": 0},
            {"weight": "poisson"}, {"unit": "counts", "weight": "poisson"}, {"unit": "fraction"},
            {"weight": "sigma"}, {"signal": "v"}, {"doublets": []},
            {"doublets": [one, dict(one, label="2")]},
            {"doublets": [one, dict(one, shift=.2)]},
            {"doublets": [dict(one, label=3)]}, {"doublets": [dict(one, extra=42)]},
            {"doublets": [dict(one, fwhm=0)]}, {"doublets": [dict(one, shift=True)]},
            {"doublets": [dict(one, shift="0.4")]}, {"doublets": [dict(one, shift=float("nan"))]},
            {"doublets": [dict(one, split=-.71)]}, {"doublets": [dict(one, split=7.9)]},
            {"doublets": [one] * 6},
        )
        for i, options in enumerate(invalid):
            with self.subTest(i=i), self.assertRaises(ValueError):
                fit(sample, **options)
        for rows in (sample[:10], [dict(r, T=100.) for r in sample], [sample[0], *sample]):
            with self.assertRaises(ValueError):
                fit(rows)
        with self.assertRaisesRegex(ValueError, "标准不确定度"):
            fit([dict(r, sigma=0) for r in sample], weight="sigma", sigma="sigma")
        with self.assertRaisesRegex(ValueError, "单位"):
            fit([{"v": r["v"], "透射率 (%)": r["T"]} for r in sample], unit="counts")


if __name__ == "__main__":
    unittest.main()
