"""Worked examples in the offline method guide. Synthetic inputs only."""
import hashlib
import math
import unittest

import numpy as np

from workbench import (analysis, colorimetry, fit_diagnostics, fit_profiles, lattice,
                       line_width, microscopy, preprocessing, spectral_bands, spectral_statistics)


def curve(x, y, kind="raman"):
    content = ("x,y\n" + "".join(f"{a},{b}\n" for a,b in zip(x,y,strict=True))).encode()
    return dict(id="example",name="teaching.csv",kind=kind,suffix=".csv",metadata="{}",content=content,
                sha256=hashlib.sha256(content).hexdigest())


class Examples(unittest.TestCase):
    def test_axis(self):
        _,xs,channels = analysis.normalize_series("raman","x",[3,2,1],[("y",[30,20,10])])
        self.assertEqual(list(zip(xs,channels[0][1])),[(1,10),(2,20),(3,30)])

    def test_signed_and_absolute(self):
        x,y = [0,1,2],[-1,1,-1]
        _,out = preprocessing.calculate(curve(x,y),dict(spikes="none",normalize="area"))
        self.assertEqual(out["preprocessing"]["scales"],[2])
        self.assertEqual(spectral_bands.measure(x,y,0,2,"none","positive")["area"],0)

    def test_trough(self):
        m = spectral_bands.measure([500,510,520],[80,60,80],500,520,"linear","negative")
        self.assertEqual((m["height"],m["area"]),(20,200))

    def test_lorentz(self):
        pk = dict(shape="lorentzian",height=2,center=10,fwhm=4)
        np.testing.assert_allclose(fit_profiles.profile(np.array([8,12]),pk),[1,1])
        self.assertAlmostEqual(pk["height"]*pk["fwhm"]*fit_profiles.unit_area(pk),4*math.pi)

    def test_criteria(self):
        stats,terms = fit_diagnostics.describe(dict(n=20,p=3),[.5]*20,{},["示例仅核算信息准则"])
        self.assertAlmostEqual(math.sqrt(stats["rss"]/20),.5)
        self.assertAlmostEqual(terms["AICc"]-terms["AIC"],40/15)

    def test_offset(self):
        selected = [dict(x=[1,2,3],y=y,unit="counts",row=i)
                    for i,y in enumerate(([1,2,3],[3,4,5]))]
        info,_ = spectral_statistics.pca(selected,{},[{},{}],[])
        self.assertAlmostEqual(info["correlation"][0][1],1)
        self.assertLess(info["cosine"][0][1],1)

    def cubic(self,a):
        return lattice.calculate(dict(system="cubic",cell=[a,a,a,90,90,90],hkl=[2,0,0],
                                      uvw=[0,1,0],wavelength=2))[1]["lattice"]

    def test_cell(self):
        info = self.cubic(5)
        self.assertAlmostEqual(info["volume"],125)
        self.assertAlmostEqual(info["spacing"],2.5)
        self.assertEqual(info["zone"],0)

    def test_bragg(self):
        self.assertAlmostEqual(self.cubic(4)["two_theta"]+.05,60.05)

    def test_width(self):
        self.assertAlmostEqual(line_width.corrected(.5,.3,"gaussian",0),.4)
        self.assertAlmostEqual(line_width.corrected(.5,.3,"lorentzian",0),.2)

    def test_calibration(self):
        factor = 50/100
        self.assertEqual(microscopy.geometry("length",[(0,0),(20,0)])*factor,10)
        self.assertEqual(microscopy.geometry("area",[(0,0),(20,0),(20,10),(0,10)])*factor**2,50)

    def test_transmission(self):
        asset = curve(range(360,831),[.5]*471,"uvvis")
        _,data = colorimetry.calculate(asset,dict(observer="2",illuminant="D65",path_mm=1,
                                                unit="fraction",range="full",confirmed=True))
        result = data["colorimetry"]
        self.assertAlmostEqual(result["xyz"][1],50)
        np.testing.assert_allclose(result["xy"],result["white_xy"])
