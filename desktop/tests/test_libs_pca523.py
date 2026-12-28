"""LIBS orientation, rank, preprocessing and scikit-learn full SVD reference."""
import csv
from itertools import product
from pathlib import Path
import unittest

import numpy as np

from workbench import research

SAMPLE = Path(__file__).resolve().parents[1]/"docs"/"示例工程"/"科研制图"/"光谱"/"LIBS光谱.csv"
# scikit-learn 1.9.0: PCA(n_components=3, svd_solver="full").fit(X), X = sample columns 3–12.
VARIANCE_PERCENT = [78.75714228569234,17.589585987915694,2.191747162366314]
COMPONENTS = [
    [-0.2713020726164, 0.4133492367068, 0.4380001738648, -0.2130057879202, -0.2610843793444, 0.3804325077516, 0.37507835075, 0.3825520835474, -0.1333051035548, 0.02505819948744],
    [-0.06224411114057, -0.0540893184071, 0.1219242521307, -0.2019458461308, 0.8126351489619, 0.2462303264828, 0.167252109401, 0.05945648065525, 0.4103106397975, -0.1291663536116],
    [-0.5413734714351, 0.2357070751974, 0.2301953804947, 0.5438862817291, 0.2284469911422, -0.1091421258919, -0.4522799807272, 0.09196827825807, -0.01778907361713, 0.158502084388],
]
SCORES = [
    [1041.623792602, -2144.200780168, 2029.646878668],
    [1029.708807155, -2138.88295583, 2212.080154225],
    [1138.713304947, -1985.357896685, 2400.704746694],
    [1244.240769348, -2023.829418172, 2612.525944774],
    [-7418.262081225, 6065.364051476, -36.29694558483],
    [-7562.013072146, 6218.951648042, 129.1843145321],
    [-7711.519875129, 6578.648419757, 280.6174934798],
    [-7792.013152214, 6770.887202443, 420.0921702504],
    [-5506.470739114, -2848.275549315, -714.5685746925],
    [-5528.158611411, -2908.325193021, -585.3591163788],
    [-5679.243722221, -2809.276572608, -448.0063200283],
    [-5702.69694999, -2784.909526521, -353.889543981],
    [10500.19248311, 1167.992874444, -61.16731762675],
    [10906.56646878, 1241.192977736, 19.61070315865],
    [11119.60848236, 1346.596242281, 164.0445653627],
    [11480.46730655, 1491.795029507, 252.7375489134],
    [-5723.0307026, -3163.91077923, -795.5707084868],
    [-5697.059279713, -3128.846293751, -807.0345483728],
    [-5840.045232291, -3211.511333792, -696.0518233229],
    [-5862.255628545, -3169.040399044, -626.4483141265],
    [6527.952387319, 228.4884342738, -1350.58509458],
    [6791.608109565, 401.5682072549, -1429.504171561],
    [6992.318679252, 355.1138126302, -1344.806530039],
    [7249.768455602, 449.7677982915, -1271.955511278],
]


def pca(records, **opts):
    headers = list(records[0])
    options = dict(sample=headers[0], group=headers[1], features=headers[2:], unit="counts")
    options.update(opts)
    params = research.options_for("libs_pca", options, headers)
    return research.METHODS["libs_pca"].run(research.Context(None, "p", {}, headers, records, []), params)


def scores(data):
    return np.array([[row[k] for k in ("PC1", "PC2", "PC3")] for row in data["rows"]])


def box():
    return [dict(id=f"S{n}", group=f"G{n % 2}", a=10+3*x, b=20+2*y, c=30+z, d=5.)
            for n, (x, y, z) in enumerate(product((-1, 1), repeat=3))]


class LibsTests(unittest.TestCase):
    def test_crosscheck_against_sklearn(self):
        with SAMPLE.open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        data = pca(rows)
        p = data["libs_pca"]
        self.assertEqual(len(p["groups"]), 6)
        np.testing.assert_allclose(p["explained"], VARIANCE_PERCENT, rtol=1e-11)
        np.testing.assert_allclose(p["loadings"], COMPONENTS, rtol=0., atol=1e-11)
        np.testing.assert_allclose(scores(data), SCORES, rtol=0., atol=1e-7)
        grouped = [dict(r, 组别="统一标记") for r in rows[::-1]]
        changed = pca(grouped, azimuth=10, elevation=60)
        np.testing.assert_allclose(scores(changed)[::-1], SCORES, rtol=0., atol=1e-7)
        self.assertEqual(changed["libs_pca"]["groups"], ["统一标记"])

    def test_known_orthogonal_design_and_inert_lines(self):
        data = pca(box())
        report = data["libs_pca"]
        self.assertEqual(report["rank"], 3)
        self.assertEqual(report["active"], [True, True, True, False])
        np.testing.assert_allclose(report["explained"], np.array([9., 4., 1.])*100/14)
        np.testing.assert_allclose(report["eigenvalues"], np.array([9., 4., 1.])*8/7)
        np.testing.assert_allclose(report["loadings"], np.eye(3, 4), atol=1e-12)
        np.testing.assert_allclose(scores(data), [[r["a"]-10, r["b"]-20, r["c"]-30] for r in box()])
        self.assertIn("恒定", " ".join(data["warnings"]))
        tied = pca(box(), scale="zscore")["libs_pca"]
        self.assertTrue(tied["tied"])
        np.testing.assert_allclose(tied["eigenvalues"], [1., 1., 1.])

    def test_six_group_legend_print_order_and_marker_binding(self):
        from matplotlib import rc_context
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        from matplotlib.figure import Figure
        from workbench import libs_pca, publication

        with SAMPLE.open(encoding="utf-8-sig", newline="") as f:
            data = pca(list(csv.DictReader(f)))
        groups = data["libs_pca"]["groups"]
        before = scores(data)
        for width, columns in ((70, 2), (85, 2), (180, 3), (220, 6)):
            with self.subTest(width=width):
                cfg = publication.style(dict(width=width, font=9, mono=width == 85))
                with rc_context(publication.print_settings(cfg)):
                    fig = Figure(figsize=(width/25.4, libs_pca.height(data, width)/25.4), dpi=150)
                    canvas = FigureCanvasAgg(fig)
                    libs_pca.draw(fig, data, cfg)
                    canvas.draw()
                    ax = fig.axes[0]
                    legend = ax.get_legend()
                    renderer = canvas.get_renderer()
                    boxes = []
                    reading_order = []
                    for text, handle in zip(legend.get_texts(), legend.legend_handles, strict=True):
                        box = text.get_window_extent(renderer)
                        self.assertTrue(fig.bbox.contains(*box.p0) and fig.bbox.contains(*box.p1))
                        self.assertFalse(any(box.overlaps(other) for other in boxes))
                        boxes.append(box)
                        label = text.get_text()
                        reading_order.append((-round(box.y0), box.x0, label))
                        scatter = ax.collections[groups.index(label)]
                        np.testing.assert_allclose(handle.get_facecolor()[0], scatter.get_facecolor()[0])
                        np.testing.assert_allclose(handle.get_paths()[0].vertices, scatter.get_paths()[0].vertices)
                    rows = [y for y, _, _ in reading_order]
                    self.assertEqual([rows.count(y) for y in set(rows)], [columns] * (6 // columns))
                    self.assertEqual([name for _, _, name in sorted(reading_order)], groups)
                    fig.clear()
        np.testing.assert_array_equal(scores(data), before)

    def test_replay_normalisation_and_loading_transform(self):
        matrix = np.array([[r[k] for k in "abcd"] for r in box()])
        for normalization, divisor in (("total", matrix.sum(axis=1)), ("l2", np.sqrt((matrix**2).sum(axis=1)))):
            with self.subTest(normalization=normalization):
                data = pca(box(), normalize=normalization, scale="zscore")
                np.testing.assert_allclose([r["归一化除数"] for r in data["rows"]], divisor)
                values = matrix/divisor[:, None]
                report = data["libs_pca"]
                np.testing.assert_allclose(report["mean"], values.mean(axis=0))
                np.testing.assert_allclose(report["factors"], values.std(axis=0, ddof=1))
                expected = (values-report["mean"]) / report["factors"] @ np.asarray(report["loadings"]).T
                np.testing.assert_allclose(scores(data), expected, atol=1e-11)

    def test_invalid_spectrum_columns_ids_and_effective_rank(self):
        rows = box()
        tests = (
            (rows[:3], {}), (rows, {"features": ["a", "b"]}),
            (rows, {"features": ["a", "a", "b"]}), (rows, {"features": ["id", "a", "b"]}),
            (rows, {"features": ["a", "b", "group"]}), (rows, {"group": "id"}),
            (rows, {"features": ["a", "b", "c"], "normalize": "total"}),
            ([dict(r, c=r["a"]+r["b"]) for r in rows], {}),
            ([dict(r, c=1e-10*r["c"]) for r in rows], {}),
            ([dict(r, id="重复") for r in rows], {}), ([dict(r, group="未测") for r in rows], {}),
            ([dict(rows[0], a=0, b=0, c=0, d=0), *rows[1:]], {}),
            ([dict(rows[0], a=float("inf")), *rows[1:]], {}),
            ([dict(rows[0], a=-1), *rows[1:]], {}),
            ([dict(rows[0], a=-1), *rows[1:]], {"unit": "relative", "normalize": "total"}),
        )
        for i, (records, opts) in enumerate(tests):
            with self.subTest(i=i), self.assertRaises(ValueError):
                pca(records, **opts)


if __name__ == "__main__":
    unittest.main()
