"""CIE spectral loci and independently calculated colour samples, offline."""
import csv
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from unittest import TestCase

import numpy as np

from workbench import colorimetry as cie

ROOT = Path(__file__).parent / "cie_reference"
TABLES = {
    "2": ("CIE_cc_1931_2deg.csv", "5a3f0582ea0907867c7a2718051bbdc04f39e758d8c09e628930efc62386e399"),
    "10": ("CIE_cc_1964_10deg.csv", "7485d416ac4d6c30269b4267d739aec208d9110a94711537b95c48716890e98c"),
    "samples": ("CIE_srf_cfi_1nm.csv", "32327de84b4bb8715a2b2f1bce3f5d2eca6276a44bde19c93c6f0aad5742db63"),
}


def table(key):
    name, digest = TABLES[key]
    raw = (ROOT / name).read_bytes()
    if sha256(raw).hexdigest() != digest:
        raise ValueError(f"Official CIE data mismatch: {name}")
    return np.loadtxt(BytesIO(raw), delimiter=",")


def sample(values):
    # A numerical surrogate for the spectral multiplier only. No specimen
    # identity, measured optical path or substance is attributed to the data.
    raw = ("nm,T\n" + "".join(f"{w},{v}\n" for w, v in enumerate(values, 380))).encode()
    return dict(id="numeric", name="numeric.csv", kind="uvvis", suffix=".csv",
                metadata="{}", content=raw, sha256=sha256(raw).hexdigest())


def result(asset, observer, lamp):
    params = dict(observer=observer, illuminant=lamp, range="visible", unit="fraction",
                  path_mm=1, confirmed=True)
    return cie.calculate(asset, params)[1]["colorimetry"]


class ReferenceColour(TestCase):
    def test_locus_against_published_chromaticities(self):
        for observer in ("2", "10"):
            with self.subTest(observer=observer):
                ref = table(observer)
                np.testing.assert_array_equal(ref[:, 0], np.arange(360, 831))
                locus = result(sample(np.ones(401)), observer, "D65")["locus"]
                # Independently rounded CIE tables. See docs/色度参考验证.md.
                np.testing.assert_allclose(locus, ref[:, 1:3], rtol=0, atol=2e-5)

    def test_colour_047(self):
        raw = table("samples")
        self.assertEqual(raw.shape, (401, 100))
        np.testing.assert_array_equal(raw[:, 0], np.arange(380, 781))
        assets = {i: sample(raw[:, i]) for i in range(1, 100)}
        remaining = {(o, lamp, i) for o in ("2", "10") for lamp in ("A", "D50", "D65") for i in assets}
        with (ROOT / "colour_047.csv").open(encoding="ascii", newline="") as stream:
            reader = csv.reader(stream)
            self.assertEqual(next(reader), "observer,illuminant,sample,X,Y,Z,x,y,L*,a*,b*".split(","))
            for observer, lamp, number, *expected in reader:
                key = observer, lamp, int(number)
                self.assertIn(key, remaining)
                remaining.remove(key)
                v = result(assets[key[2]], observer, lamp)
                actual = [*v["xyz"], *v["xy"], *v["lab"]]
                np.testing.assert_allclose(actual, np.asarray(expected, float), atol=1e-8, rtol=0,
                                           err_msg=f"observer, lamp, sample: {key}")
        self.assertFalse(remaining)
