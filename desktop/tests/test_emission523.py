"""Self-luminous CIE integration checked against published loci and Colour 0.4.7."""
import csv
from pathlib import Path
import unittest

import numpy as np

from workbench import colorimetry, research

REFERENCE = Path(__file__).resolve().parent / "cie_reference"


def emission(x, signals, **opts):
    name = opts.pop("wavelength", "nm")
    columns = {name: x, **signals}
    headers = list(columns)
    rows = [dict(zip(headers, values)) for values in zip(*columns.values(), strict=True)]
    options = dict(wavelength=name, spectra=list(signals), observer="2", quantity="relative", corrected=True)
    options.update(opts)
    params = research.options_for("emission_cie", options, headers)
    return research.METHODS["emission_cie"].run(research.Context(None, "p", {}, headers, rows, []), params)


class EmissionTests(unittest.TestCase):
    def test_independent_loci(self):
        x = np.arange(360., 831.)
        for observer, fname in (("2", "CIE_cc_1931_2deg.csv"), ("10", "CIE_cc_1964_10deg.csv")):
            with self.subTest(observer=observer):
                ref = np.loadtxt(REFERENCE / fname, delimiter=",")
                data = emission(x, {"line": (x == 555.).astype(float)},
                                observer=observer)
                locus = data["emission_cie"]["locus"]
                np.testing.assert_array_equal(x, ref[:, 0])
                np.testing.assert_allclose(locus, ref[:, 1:3], rtol=0, atol=2e-5)
                np.testing.assert_allclose(list(data["rows"][0].values())[1:3], locus[555-360], atol=1e-15)

    def test_594_independent_spectral_distributions(self):
        # Form the emitted SPD explicitly. The emission method adds no illuminant.
        factors = np.loadtxt(REFERENCE / "CIE_srf_cfi_1nm.csv", delimiter=",")
        with (REFERENCE / "colour_047.csv").open(encoding="utf8", newline="") as f:
            reference = {(r["observer"], r["illuminant"], int(r["sample"])): r
                         for r in csv.DictReader(f)}
        checked = 0
        for lamp in ("D65", "D50", "A"):
            spd = colorimetry.reference(lamp)[0][20:421, 0]
            for observer in ("2", "10"):
                actual, expected = [], []
                for start in range(1, 100, 20):
                    signals = {str(i): factors[:, i] * spd for i in range(start, min(100, start+20))}
                    data = emission(factors[:, 0], signals, observer=observer, band="visible")
                    for row in data["rows"]:
                        r = reference[observer, lamp, int(row["样品"])]
                        xyz = np.array([float(r[k]) for k in "XYZ"])
                        actual.append(list(row.values())[1:])
                        expected.append([float(r["x"]), float(r["y"]), *xyz * 100 / xyz[1]])
                        checked += 1
                with self.subTest(observer=observer, lamp=lamp):
                    np.testing.assert_allclose(np.asarray(actual)[:, :2], np.asarray(expected)[:, :2],
                                               rtol=0., atol=1e-9)
                    np.testing.assert_allclose(actual, expected, rtol=0., atol=2e-7)
        self.assertEqual(checked, 594)

    def test_flux_conversion_decreasing_axis_and_integration_audit(self):
        x = np.arange(360., 831.)
        watts = np.exp(-((x-450)/9)**2) + .5*np.exp(-((x-642)/10)**2)
        photons = watts * x * 1e-9 / (6.62607015e-34 * 299792458)
        p = emission(x[::-1], {"光子通量": photons[::-1]}, quantity="photons")
        w = emission(x, {"W/nm": watts}, quantity="power")
        np.testing.assert_allclose(list(p["rows"][0].values())[1:], list(w["rows"][0].values())[1:])
        audit = p["emission_cie"]
        np.testing.assert_allclose(audit["spectra"][0], watts, atol=1e-14)
        xyz = np.asarray(audit["spectra"][0]) @ audit["xyz_weights"]
        np.testing.assert_allclose(100 * xyz / xyz[1], list(p["rows"][0].values())[3:])
        uncorrected = emission(x, {"谱 1": photons})
        self.assertGreater(abs(uncorrected["rows"][0]["x 色品坐标"] - w["rows"][0]["x 色品坐标"]), .01)

    def test_nonuniform_subnanometre_line_and_incomplete_ranges(self):
        x = [610, 611, 611.1, 611.2, 611.3, 612, 614]
        y = [0, 0, 0, 1, 0, 0, 0]
        data = emission(x, {"峰 1": y, "峰 2": y}, band="measured")
        audit = data["emission_cie"]
        self.assertIn(611.2, audit["grid"])
        self.assertAlmostEqual(sum(audit["weights_nm"]), 4.)
        self.assertAlmostEqual(np.dot(audit["weights_nm"], audit["spectra"][0]), .1)
        for fragment in ("带限", "大于 1 nm", "重合"):
            self.assertIn(fragment, " ".join(data["warnings"]))
        with self.assertRaisesRegex(ValueError, "未覆盖"):
            emission(x, {"谱": y})

    def test_bad_inputs_are_rejected(self):
        x = np.arange(360., 831.)
        signal = np.ones_like(x)
        for axis, spectra, options in (
            (x, {"样品": signal}, {"corrected": False}),
            (x, {"样品": signal}, {"observer": "?"}),
            (x, {"样品": signal}, {"wavelength": "波数 (cm⁻¹)"}),
            (x, {"透射率": signal}, {}), (x, {"raw counts": signal}, {}),
            (x, {"光子通量": signal}, {}), (x, {"W/nm": signal}, {"quantity": "photons"}),
            (x, {"谱": -signal}, {}), (x, {"谱": signal*0}, {}),
            (x, {"谱": signal}, {"spectra": ["谱", "nm"]}),
            ([411, 412, 412], {"谱": [3, 3, 3]}, {"band": "measured"}),
            ([411, 414, 413], {"谱": [3, 3, 3]}, {"band": "measured"}),
            ([411, 420], {"谱": [2, 3]}, {"band": "measured"}),
            ([1000, 1001], {"谱": [2, 3]}, {"band": "measured"}),
            (x, {f"样品{i}": signal for i in range(25)}, {}),
        ):
            with self.subTest(columns=list(spectra), options=options), self.assertRaises(ValueError):
                emission(axis, spectra, **options)


if __name__ == "__main__":
    unittest.main()
