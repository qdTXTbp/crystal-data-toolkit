"""Independent reference regeneration, with no imports from the application.

Run with --independent in a scientific Python containing NumPy and SciPy.
Ordinary test discovery only needs NumPy. The printed values can be compared
to the saved constants and to the CSVs inside a Crystal publication package.
"""
import json
from pathlib import Path
import sys
import unittest

import numpy as np


SOURCE = Path(__file__).resolve().parents[1] / "docs" / "示例工程" / "科研制图" / "高压"


def readings(name):
    return np.loadtxt(SOURCE / name, delimiter=",", encoding="utf-8-sig", skiprows=1).T


def independent():
    from scipy.optimize import least_squares
    from scipy.stats import chi2, f
    from scipy.linalg import eigh

    p, v, sigma = readings("pressure-volume.csv")
    result = {}
    for name, mask in (("low", p <= 16), ("high", p > 16), ("all", p >= 0)):
        def error(variables):
            v0, k0, kp = variables
            strain = ((v0/v[mask])**(2/3)-1)/2
            y = 3*k0*strain*(1+2*strain)**2.5*(1+1.5*(kp-4)*strain)
            return (y-p[mask])/sigma[mask]

        # The application instead solves a linear polynomial in another basis.
        fit = least_squares(error, [139., 140., 4.], jac="cs",
                            ftol=1e-13, xtol=1e-13, gtol=1e-13)
        assert fit.success
        covariance = np.linalg.inv(fit.jac.T @ fit.jac)
        lengths = np.sqrt(chi2.ppf(.95, 2)*eigh(covariance[1:, 1:], eigvals_only=True)[::-1])
        dof = int(mask.sum()-3)
        result[name] = dict(params=fit.x.tolist(), covariance=covariance.tolist(),
                            axes=lengths.tolist(), relative_radius2=2*f.ppf(.95, 2, dof),
                            rms=float(np.sqrt(np.mean((fit.fun*sigma[mask])**2))))

    t, p, *columns = readings("strain-cells.csv")
    cells = np.column_stack(columns)
    for name, keep, control, target, increment, sign in (
        ("240K", p == 0, t, 240., .001, 1),
        ("0GPa", t == 240, p, 0., .0001, -1),
        ("0.9GPa", t == 240, p, .9, .0001, -1),
    ):
        coeff = [np.polyfit(control[keep]-target, cells[keep, j], 2 if j < 2 else 1)
                 for j in range(6)]

        def basis(delta):
            a, b, c, alpha, beta, gamma = [np.polyval(poly, delta) for poly in coeff]
            alpha, beta, gamma = np.radians([alpha, beta, gamma])
            ca, cb, cg = np.cos([alpha, beta, gamma])
            sa, sb = np.sin([alpha, beta])
            # IRE frame from projections alone. X is normal to the b,c plane.
            ay = a*(cg-ca*cb)/sa
            ax = np.sqrt((a*sb)**2-ay**2)
            return np.array([[ax, 0, 0], [ay, b*sa, 0], [a*cb, b*ca, c]])

        deformation = ((basis(increment)-basis(-increment))/(2*increment)) @ np.linalg.inv(basis(0.))
        response = sign*(deformation+deformation.T)/2
        result[name] = dict(matrix=response.tolist(),
                            values=eigh(response, eigvals_only=True)[::-1].tolist(),
                            volume=float(sign*(np.linalg.det(basis(increment))-np.linalg.det(basis(-increment)))
                                         /(2*increment*np.linalg.det(basis(0.)))))
    return result


if __name__ == "__main__" and "--independent" in sys.argv:
    print(json.dumps(independent(), allow_nan=False))
    raise SystemExit(0)


# NumPy 2.2.6 + SciPy 1.18.1, obtained using --independent above.
REFERENCE = {
    "low": {
        "params": [139.202758268, 134.843729921, 4.37308008957],
        "covariance": [[0.000179639308252, -0.00682377491231, 0.000753153837736],
                       [-0.00682377491231, 0.365462632058, -0.04766086992],
                       [0.000753153837736, -0.04766086992, 0.00675603428675]],
        "axes": [1.49229722214, 0.0564264474382],
        "relative_radius2": 7.47778366488,
        "rms": 0.00568007979266,
    },
    "high": {
        "params": [137.650899251, 159.190321447, 3.95360283104],
        "covariance": [[0.0288193868115, -0.61263086624, 0.0263251696415],
                       [-0.61263086624, 13.0838032401, -0.565201703138],
                       [0.0263251696415, -0.565201703138, 0.0245716195845]],
        "axes": [8.86213473451, 0.0305153963631],
        "relative_radius2": 7.61113050596,
        "rms": 0.00920507082582,
    },
    "all": {
        "params": [139.291234141, 128.375438502, 5.40456409221],
        "covariance": [[0.000134625419295, -0.00306852420561, 0.000214252171363],
                       [-0.00306852420561, 0.0871458036081, -0.00694664640496],
                       [0.000214252171363, -0.00694664640496, 0.000598166561163]],
        "axes": [0.724879557404, 0.016263878675],
        "relative_radius2": 6.63165900203,
        "rms": 0.0543106653676,
    },
    "240K": {
        "matrix": [[0.0000270299595265, -0.00000256054671502, 5.95667013244e-7],
                       [-0.00000256054671502, 0.0000579959248964, -0.00000266859008502],
                       [5.95667013244e-7, -0.00000266859008502, 0.00000514216575484]],
        "values": [0.0000583441157767, 0.0000268260824308, 0.00000499785197022],
        "volume": 0.0000901680498846,
    },
    "0GPa": {
        "matrix": [[0.0136537866508, -0.00888410424635, -0.00265796844136],
                       [-0.00888410424635, 0.0254622459001, 0.008468360696],
                       [-0.00265796844136, 0.008468360696, 0.00562613430039]],
        "values": [0.033012784343, 0.00926928968901, 0.00246009281933],
        "volume": 0.0447421668532,
    },
    "0.9GPa": {
        "matrix": [[0.0119495684736, -0.00799167547314, -0.00264518094858],
                       [-0.00799167547314, 0.0197978372121, 0.00826010126311],
                       [-0.00264518094858, 0.00826010126311, 0.0056547673328]],
        "values": [0.0279758825685, 0.00769908906636, 0.00172720138356],
        "volume": 0.0374021730226,
    },
}


class PressureReference(unittest.TestCase):

    def test_scipy_nonlinear_fit_and_joint_region(self):
        from workbench import pressure_eos
        p, v, sigma = readings("pressure-volume.csv")
        for name, mask in (("low", p <= 16), ("high", p > 16), ("all", p >= 0)):
            with self.subTest(name=name):
                ref = REFERENCE[name]
                fit = pressure_eos.fit(v[mask], p[mask], sigma[mask], absolute=True)
                np.testing.assert_allclose([fit[k] for k in ("v0","k0","kp")], ref["params"], rtol=2e-8)
                np.testing.assert_allclose(fit["covariance"], ref["covariance"], rtol=2e-8)
                np.testing.assert_allclose(fit["ellipse"]["semi_axes"], ref["axes"], rtol=2e-8)
                self.assertAlmostEqual(fit["rms"], ref["rms"], delta=1e-9)
                self.assertAlmostEqual(fit["ellipse"]["radius2"], 5.99146454711, places=9)
                relative = pressure_eos.fit(v[mask], p[mask], sigma[mask])
                self.assertAlmostEqual(relative["ellipse"]["radius2"], ref["relative_radius2"], places=9)
                cov = np.array(ref["covariance"])*fit["weighted_rss"]/fit["dof"]
                np.testing.assert_allclose(relative["covariance"], cov, rtol=2e-8)
                for out in (fit, relative):
                    contour = out["ellipse"]
                    inverse = np.linalg.inv(np.array(out["covariance"])[1:,1:])
                    distance = np.array(contour["points"]) - contour["center"]
                    np.testing.assert_allclose(np.einsum("ni,ij,nj->n",distance,inverse,distance),
                                               contour["radius2"], atol=1e-9, rtol=1e-10)

    def test_finite_deformation_and_independent_volume(self):
        from workbench import pressure_tensor
        t, p, *columns = readings("strain-cells.csv")
        cells = np.column_stack(columns)
        for mode, control, mask, conditions in (
            ("thermal", t, p==0, [("240K",240.)]),
            ("pressure", p, t==240, [("0GPa",0.),("0.9GPa",.9)]),
        ):
            run = pressure_tensor.series(control[mask], cells[mask], [v for _,v in conditions], mode, "ab2")
            for (name,_), surface in zip(conditions, run["surfaces"], strict=True):
                with self.subTest(name=name):
                    ref = REFERENCE[name]
                    np.testing.assert_allclose(surface["matrix"],ref["matrix"],rtol=1e-8,atol=4e-12)
                    np.testing.assert_allclose([q["value"] for q in surface["axes"]],ref["values"],
                                               rtol=1e-8,atol=4e-12)
                    self.assertAlmostEqual(surface["trace"], ref["volume"], delta=1e-10)
                    for axis in surface["axes"]:
                        d = np.array(axis["direction"])
                        np.testing.assert_allclose(ref["matrix"] @ d, axis["value"]*d, atol=1e-11)
                        cart = np.array(surface["frame"]) @ axis["fractional"]
                        np.testing.assert_allclose(cart/np.linalg.norm(cart),d,atol=1e-12)


if __name__ == "__main__":
    unittest.main()
