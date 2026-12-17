"""Generate an independent, offline numeric reference. Does not import the application.

Run in a disposable environment with colour-science==0.4.7.
The default compares with the checked-in reference. --emit writes CSV to stdout.
"""
import csv
from pathlib import Path
import sys

import colour
import numpy as np

HERE = Path(__file__).resolve().parent
LAMPS = {"A": "CIE_std_illum_A_1nm", "D50": "CIE_std_illum_D50", "D65": "CIE_std_illum_D65"}
OBSERVERS = {"2": "CIE 1931 2 Degree Standard Observer", "10": "CIE 1964 10 Degree Standard Observer"}
HEADER = ("observer", "illuminant", "sample", "X", "Y", "Z", "x", "y", "L*", "a*", "b*")


def rows():
    if colour.__version__ != "0.4.7":
        raise RuntimeError("Expected colour-science==0.4.7")
    samples = np.loadtxt(HERE / "CIE_srf_cfi_1nm.csv", delimiter=",")
    shape = colour.SpectralShape(380, 780, 1)
    np.testing.assert_array_equal(samples[:, 0], shape.wavelengths)
    factors = np.vstack((np.ones(401), samples[:, 1:].T))
    for key, name in OBSERVERS.items():
        cmfs = colour.MSDS_CMFS[name].copy().trim(shape)
        np.testing.assert_array_equal(cmfs.wavelengths, shape.wavelengths)
        for lamp, stem in LAMPS.items():
            raw = np.loadtxt(HERE.parents[1] / "assets" / "cie" / (stem + ".csv"), delimiter=",")
            spd = colour.SpectralDistribution(raw[:, 1], raw[:, 0]).trim(shape)
            np.testing.assert_array_equal(spd.wavelengths, shape.wavelengths)
            xyz = colour.colorimetry.msds_to_XYZ_integration(
                factors, cmfs=cmfs, illuminant=spd, shape=shape
            )
            xy = colour.XYZ_to_xy(xyz)
            lab = colour.XYZ_to_Lab(xyz / 100, illuminant=xy[0])
            for i in range(1, 100):
                yield (key, lamp, str(i), *[f"{v:.10f}" for v in (*xyz[i], *xy[i], *lab[i])])


if __name__ == "__main__":
    if sys.argv[1:] == ["--emit"]:
        out = csv.writer(sys.stdout, lineterminator="\n")
        out.writerow(HEADER)
        out.writerows(rows())
    elif not sys.argv[1:]:
        with (HERE / "colour_047.csv").open(encoding="ascii", newline="") as stream:
            reader = csv.reader(stream)
            if tuple(next(reader)) != HEADER:
                raise ValueError("Unexpected columns")
            for actual, expected in zip(rows(), reader, strict=True):
                if actual[:3] != tuple(expected[:3]):
                    raise ValueError("Unexpected case")
                np.testing.assert_allclose(np.asarray(actual[3:], float), np.asarray(expected[3:], float),
                                           atol=1e-9, rtol=0)
        print("Verified 594 observer, illuminant and sample combinations.")
    else:
        raise SystemExit("Use --emit to print reference CSV, or no options to check it.")
