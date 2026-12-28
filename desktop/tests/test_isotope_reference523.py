"""Regenerate via --independent using only NumPy, SciPy and the practice tables.

The independent solver optimizes one latent coordinate for EVERY spot plus
the intercept and slope, with a Cholesky-whitened two-component residual per
spot. No call goes through Crystal's profile-direction objective.
"""
import csv
import json
import math
from pathlib import Path
import sys
import unittest

import numpy as np


BASE = Path(__file__).resolve().parents[1]/"docs"/"示例工程"/"科研制图"/"同位素"


def readings(tw):
    path = BASE/("tw-zirconolite.csv" if tw else "luhf-garnet.csv")
    with path.open(encoding="utf-8-sig",newline="") as f:
        table = list(csv.reader(f))
    return np.array([[r[i] for i in (2,4,3,5,6)] for r in table[1:] if r[7]=="1"],dtype=float).T


def independent():
    from scipy.optimize import brentq,least_squares
    from scipy.stats import chi2
    out = {}
    for label,tw,fixed in (("tw",True,None),("common",True,.84),("garnet",False,None)):
        x,y,sx,sy,rho = readings(tw)
        m = 2 if fixed is None else 1
        covariance = np.array([[sx*sx,rho*sx*sy],[rho*sx*sy,sy*sy]]).transpose(2,0,1)
        factors = np.linalg.inv(np.linalg.cholesky(covariance))

        def fit(anchor):
            def unpack(vector):
                a = vector[0] if anchor is None else anchor
                return a,vector[m-1],x+vector[m:]*sx

            def components(vector):
                a,b,truth = unpack(vector)
                pair = np.column_stack((truth-x,a+b*truth-y))
                return np.einsum("ijk,ik->ij",factors,pair).ravel()

            b0,a0 = np.polyfit(x,y,1)
            start = np.r_[[a0,b0] if anchor is None else [b0], np.zeros(len(x))]
            fit = least_squares(components,start,jac="cs",method="trf",ftol=1e-14,xtol=1e-14,gtol=1e-14)
            assert fit.success
            cov = np.linalg.inv(fit.jac.T@fit.jac)[:m,:m]
            a,b,_ = unpack(fit.x)
            return np.array([a,b]),cov,2*fit.cost

        ab,cov,chisq = fit(fixed)
        if fixed is not None:
            # Independently propagate the external initial ratio by perturbing
            # it in two constrained latent fits and differencing their slopes.
            h = .0001
            d = (fit(fixed+h)[0]-fit(fixed-h)[0])/(2*h)
            cov = np.diag([0,cov[0,0]]) + np.outer(d,d)*.05**2

        def age(a,b):
            if tw:
                def difference(t):
                    x = 1/math.expm1(.000155125*t)
                    y = x*math.expm1(.00098485*t)/137.818
                    return y-a-b*x
                return brentq(difference,5.,80.,xtol=1e-13)
            return math.log(1+b)/.00001867

        gradient = np.array([(age(*(ab+h))-age(*(ab-h)))/(2*h.sum())
                             for h in np.diag([1e-6,1e-8])])
        out[label] = dict(intercept=ab[0],slope=ab[1],n=len(x),age=age(*ab),
                          sigma=math.sqrt(gradient@cov@gradient),covariance=cov.tolist(),
                          mswd=chisq/(len(x)-m),p=chi2.sf(chisq,len(x)-m))
    return out


if __name__=="__main__" and "--independent" in sys.argv:
    print(json.dumps(independent(),allow_nan=False))
    raise SystemExit(0)


# Independent NumPy 2.2.6 + SciPy 1.18.1, generated as described above.
EXPECTED = {
    "tw": {
        "intercept": 0.852095233396,
        "slope": -0.00438661233148,
        "n": 17,
        "age": 35.0171880175,
        "sigma": 0.0370327562776,
        "covariance": [[0.00038364632004, -0.00000216673463591],
                       [-0.00000216673463591, 1.22432684204e-8]],
        "mswd": 1.02090205743,
        "p": 0.429077691437,
    },
    "common": {
        "intercept": 0.84,
        "slope": -0.0043183004579,
        "n": 17,
        "age": 34.9975201852,
        "sigma": 0.0848648826364,
        "covariance": [[0.0025, -0.0000141194664177],
                       [-0.0000141194664177, 7.97497165144e-8]],
        "mswd": 0.981380616005,
        "p": 0.473939101512,
    },
    "garnet": {
        "intercept": 0.281683496293,
        "slope": 0.0341247187707,
        "n": 52,
        "age": 1797.28905084,
        "sigma": 16.4967807793,
        "covariance": [[3.40426811076e-8, -5.22677661954e-8],
                       [-5.22677661954e-8, 1.01445523141e-7]],
        "mswd": 0.987726810055,
        "p": 0.497933901953,
    },
}


class ExternalReference(unittest.TestCase):

    def test_latent_solver_and_external_anchor_propagation(self):
        from workbench import isotope_ages, isotope_line
        for label,ref in EXPECTED.items():
            with self.subTest(method=label):
                tw = label!="garnet"
                a = {"anchor":.84,"sigma_anchor":.05} if label=="common" else {}
                line = isotope_line.fit(*readings(tw),**a)
                for k in ("intercept","slope","mswd","n","p","covariance"):
                    np.testing.assert_allclose(line[k],ref[k],rtol=1e-7,atol=1e-14)
                if tw:
                    ages,notes = isotope_ages.intersections(line,dict(lambda238=.000155125,
                                                            lambda235=.00098485,u_ratio=137.818),4600)
                else:
                    ages,notes = isotope_ages.luhf(line,dict(lambda176=.00001867),4600)
                self.assertEqual(notes,[])
                self.assertEqual(len(ages),1)
                self.assertAlmostEqual(ages[0]["age_ma"],ref["age"],delta=1e-6)
                self.assertAlmostEqual(ages[0]["sigma_ma"],ref["sigma"],delta=1e-6)


if __name__=="__main__":
    unittest.main()
