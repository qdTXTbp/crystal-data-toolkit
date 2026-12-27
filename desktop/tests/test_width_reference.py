"""Independent XRD width checks. No instrument profile is supplied to users."""
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import numpy as np

from workbench import line_width as lw
from workbench.store import Projects


# DOI 10.1039/D5TC01746G, SI section S4, Table S6, LaB6 K-alpha-1.
# Source columns are 2theta (degree), FWHM (degree).
LAB6 = [(21.360,.0351),(30.388,.0350),(37.446,.0374),(43.511,.0370),(48.962,.0377),
        (53.993,.0378),(63.224,.0414),(67.551,.0410),(71.750,.0413),(75.847,.0440)]

# ARL-TR-2909, Table 2, printed p.11. Each Fe peak is paired with a
# neighbouring-angle LaB6 standard peak, not with the preceding SI dataset.
# 2theta, Fe width, standard angle, standard width, linear beta, quadratic beta,
# published Scherrer and Warren estimates (nm).
FE = [(44.75,.393,43.53,.089,.005,.007,28,22),
      (65.09,.499,63.24,.085,.007,.009,23,19),
      (82.38,.585,83.86,.094,.009,.010,21,18),
      (98.98,.716,99.65,.099,.011,.012,20,17)]


class WidthReference(TestCase):
    def setUp(self):
        folder = TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(folder.cleanup)
        self.db = Projects(Path(folder.name)/"test.sqlite3")
        self.p = self.db.create("offline")["id"]

    def table(self, heading, rows):
        raw = (heading + "\n" + "".join(",".join(map(str,r))+"\n" for r in rows)).encode()
        return self.db.import_file(self.p,"reference.csv","table",raw)["id"]

    def test_lab6_profile(self):
        asset = self.table("2θ (°),FWHM (deg)", LAB6)
        options = dict(instrument="Anton Paar / SI S4", standard="LaB6 Table S6",
                       unit="deg", shape="gaussian", wavelength=1.5406)
        result = self.db.calculate(self.p, asset, lw.CALIBRATE, options)
        profile = result["data"]["line_width"]
        t = np.tan(np.radians(np.asarray(LAB6)[:,0])/2)
        design = np.vander(t,3)
        width = np.asarray(LAB6)[:,1]
        # Independent direct SVD least squares. The publication did not
        # supply Caglioti coefficients; it used a different extrapolation.
        expected = np.linalg.lstsq(design, width**2, rcond=None)[0]
        np.testing.assert_allclose(profile["uvw"],expected,rtol=1e-9,atol=1e-14)
        residuals = width - np.sqrt(design@expected)
        self.assertAlmostEqual(profile["rmse"],float(np.sqrt(np.mean(residuals**2))),places=12)
        self.assertEqual(result["params"]["column_labels"], ["2θ (°)","FWHM (deg)"])
        self.assertLess(profile["max_relative_error"],.10)
        self.assertTrue(profile["usable"])
        np.testing.assert_allclose([row["残差 (°)"] for row in result["data"]["rows"]],
                                   residuals,atol=1e-12)
        # The low-angle extrapolation discussed in the paper is not allowed.
        sample = self.table("2θ (°),FWHM (deg)",[(12,.08),(75.9,.08)])
        opts = dict(options, mode="reference", confirmed=True, k=.9,
                    reference=dict(project=self.p,id=result["id"]))
        out = self.db.calculate(self.p,sample,lw.MEASURE,opts)["data"]
        self.assertEqual(out["metrics"]["有效峰"],0)
        self.assertTrue(all(r["Scherrer D (nm)"] is None for r in out["rows"]))

    def test_published_neighbour_pairs(self):
        for unit, convert in (("deg",float),("rad",math.radians)):
            asset = self.table(f"2theta deg,obs FWHM {unit},standard 2theta deg,inst FWHM {unit}",
                               [(a,convert(b),t,convert(i)) for a,b,t,i,*_ in FE])
            for shape, offset in (("lorentzian",0),("gaussian",1)):
                opts = dict(instrument="APD-1700",standard="LaB6 ARL-TR-2909 Table 2",
                            shape=shape, unit=unit, columns=[1,2,4], mode="column",
                            wavelength=1.5406,k=.9,confirmed=True)
                out = self.db.calculate(self.p,asset,lw.MEASURE,opts)["data"]
                self.assertEqual(out["metrics"]["有效峰"],4)
                for row, truth in zip(out["rows"],FE,strict=True):
                    self.assertAlmostEqual(row["β (rad)"],truth[4+offset],delta=.0005)
                    self.assertAlmostEqual(row["Scherrer D (nm)"],truth[6+offset],delta=1)

    def test_conflicting_units_and_widths(self):
        for name in ("半高宽", "半高全宽"):
            lw.check_headings(["2θ (°)", f"{name} (2θ, °)"], "deg")
        for axis in ("2θ (rad)", "Theta (°)", "θ", "d (Å)", "Q [1/nm]", "intensity", "FWHM", "半高宽", "半高全宽"):
            with self.subTest(axis=axis), self.assertRaisesRegex(ValueError,"峰位列"):
                lw.check_headings([axis,"FWHM"],"deg")
        for width in ("σ (°)", "HWHM", "Integral breadth", "FWHM²", "sigma",
                      "半高半宽", "积分宽度", "FWHM(mrad)", "2θ (°)", "Intensity", "面积"):
            with self.subTest(width=width), self.assertRaisesRegex(ValueError,"峰宽列"):
                lw.check_headings(["2θ (°)",width],"deg")
        for label in ("观测宽度 (rad)", "FWHM_rad", "弧度"):
            with self.assertRaisesRegex(ValueError,"单位冲突"):
                lw.check_headings(["2theta", "FWHM [deg]", label],"deg")
        for label in ("FWHM (°)", "仪器宽度（度）", "FWHM_deg", "FWHM [degrees]"):
            with self.assertRaisesRegex(ValueError,"单位冲突"):
                lw.check_headings(["two theta", label],"rad")
        lw.check_headings(["2-Theta [deg]", "FWHM (2θ, rad)", "仪器宽度"],"rad")
        lw.check_headings(["角度", "std FWHM (° 2θ)"],"deg")
        asset = self.table("2theta,FWHM (rad)", LAB6)
        with self.assertRaisesRegex(ValueError,"单位冲突"):
            self.db.calculate(self.p,asset,lw.CALIBRATE,dict(instrument="test",standard="test",
                               shape="gaussian",wavelength=1.5406,unit="deg"))
        self.assertFalse(self.db.overview(self.p)["results"])
