import json
import math
from pathlib import Path
from unittest import TestCase

import numpy as np

from workbench import analysis,fit_diagnostics
from workbench.fit_profiles import profile,unit_area,voigt_scales


def fit(x,y,**options):
    raw=("x,y\n"+"".join(f"{a},{b}\n" for a,b in zip(x,y))).encode()
    asset=dict(content=raw,kind="raman",suffix=".csv")
    return analysis.spectrum_operation(asset,"fit",dict({"background":"none"},**options))


class Profiles(TestCase):
    def test_limits(self):
        cases=json.loads(Path(__file__).with_name("fit_limits.json").read_bytes())
        self.assertEqual(len(cases),10)
        for c in cases+[dict(bounds=dict(fwhm=[0,8]),valid=False,id="zero_width")]:
            seed=dict(center=20,height=10,fwhm=4,bounds=c["bounds"])
            with self.subTest(case=c["id"]):
                if c["valid"]:
                    result=fit_diagnostics.constraints(dict(initial_peaks=[seed]),0,50,3,"gaussian")
                    self.assertEqual(result["initial_peaks"][0]["bounds"],c["bounds"])
                else:
                    with self.assertRaises(ValueError):
                        fit_diagnostics.constraints(dict(initial_peaks=[seed]),0,50,3,"gaussian")

    def test_voigt_integral(self):
        # Independent quadrature of Gaussian density times shifted Cauchy.
        for fraction in [.1,.4,.8]:
            seed=dict(shape="voigt",height=1,center=0,fwhm=1,lorentz_fraction=fraction)
            sigma,gamma,area=voigt_scales(fraction)
            t=np.linspace(-10*sigma,10*sigma,20001)
            gauss=np.exp(-.5*(t/sigma)**2)/(sigma*math.sqrt(2*math.pi))
            x=np.array([0.,.1,.5,1.3,3.,9.])
            actual=profile(x,seed)
            expected=[sum(gauss*gamma/math.pi/((t-v)**2+gamma**2))*(t[1]-t[0]) for v in x]
            np.testing.assert_allclose(actual/unit_area(seed),expected,rtol=1e-9)
            self.assertAlmostEqual(actual[2],.5,places=10)
            self.assertAlmostEqual(2*gamma/(2*gamma+sigma*math.sqrt(8*math.log(2))),fraction)
            self.assertAlmostEqual(area,1/expected[0],places=9)
        for fraction in [.001,.999]:
            seed=dict(shape="voigt",height=1,center=0,fwhm=1,lorentz_fraction=fraction)
            np.testing.assert_allclose(profile(np.array([0.,.5]),seed),[1.,.5],rtol=1e-9)

    def test_voigt_fit(self):
        x=np.linspace(10,30,131)
        # Synthetic unit-area convolution sigma=1.0, gamma=.55.
        t=np.linspace(-9,9,9001)
        density=np.exp(-t*t/2)/math.sqrt(2*math.pi)
        y=np.array([.002*np.sum(density*.55/math.pi/((t-v+20.2)**2+.55**2)) for v in x])
        _,data=fit(x,y,shape="voigt",max_peaks=1)
        row=data["rows"][0]
        self.assertAlmostEqual(row["sigma"],1,places=5)
        self.assertAlmostEqual(row["gamma"],.55,places=5)
        self.assertAlmostEqual(row["area"],1,places=5)
        self.assertAlmostEqual(row["center"],20.2,places=5)
        self.assertEqual(data["metrics"]["收敛"],"是",data["warnings"])

    def test_ratio_mixed(self):
        x=np.linspace(0,80,401)
        y=9*np.exp(-4*math.log(2)*((x-18)/4)**2)
        area=9*4*math.sqrt(math.pi/(4*math.log(2)))
        y+=.6*area/(math.pi*3)/(1+((x-55)/3)**2)+.001*np.cos(x*2)
        init=[dict(center=54,height=3,fwhm=5,area_ratio=.6,shape="lorentzian"),
              dict(center=18,height=8,fwhm=4,fixed=True,shape="gaussian",bounds={"height":[4,12]})]
        opts,data=fit(x,y,initial_peaks=init)
        a,b=data["rows"]
        self.assertEqual(a["seed_id"],1)
        self.assertEqual(a["center"],18)
        self.assertAlmostEqual(b["center"],55,places=2)
        self.assertAlmostEqual(b["area"]/a["area"],.6,places=13)
        self.assertAlmostEqual(b["area_err"]/a["area_err"],.6,places=6)
        self.assertAlmostEqual(b["fwhm"],6,places=2)
        self.assertEqual(data["fit_diagnostics"]["free"],4)
        self.assertEqual(fit(x,y,**opts)[1],data)
        with self.assertRaisesRegex(ValueError,"基准"):
            fit(x,y,initial_peaks=[init[0]])
        with self.assertRaisesRegex(ValueError,"峰高"):
            fit(x,y,initial_peaks=[dict(init[0],bounds={"height":[1,4]}),init[1]])

    def test_split_bounds(self):
        x=np.linspace(0,50,201)
        y=np.exp(-4*np.log(2)*((x-24)/np.where(x<24,3,7))**2)
        _,data=fit(x,y,shape="split_gaussian",initial_peaks=[dict(center=23,height=1,fwhm=5)])
        p=data["rows"][0]
        self.assertAlmostEqual(p["left_hwhm"],1.5,places=4)
        self.assertAlmostEqual(p["right_hwhm"],3.5,places=4)
        self.assertAlmostEqual(p["center"],24,places=4)
        _,limited=fit(x,y,shape="split_gaussian",initial_peaks=[
            dict(center=22,height=1,fwhm=5,bounds={"center":[21,23]})])
        self.assertEqual(limited["rows"][0]["center"],23)
        self.assertTrue(any(v["parameter"]=="center" for v in limited["boundary"]))
        self.assertIn("unavailable",limited["fit_diagnostics"])
        self.assertIsNone(limited["rows"][0]["area_err"])
