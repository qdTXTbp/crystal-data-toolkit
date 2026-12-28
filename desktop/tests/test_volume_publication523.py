"""Rendered pixel picking, source provenance, archive playback and external PL checks."""
from base64 import b64decode
from hashlib import sha256
from io import BytesIO, StringIO
from itertools import product
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import numpy as np
from PIL import Image

from workbench import publication, research, volume_analysis, volume_grid
from workbench.store import Projects

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT/"docs"/"示例工程"/"科研制图"/"体数据"
# SciPy 1.18.1. Inputs are the published teaching CSVs in X/Y/Z order.
# For each row integrate.trapezoid on R/G/B intervals, then optimize.nnls against
# the three independently peak-normalized reference columns. Hash at 1e-6 resolution.
BANDS = "8f165ae4128df9e2c8e80476257e1aacbad9bc3513809f9de0cd1d41090b0703"
COEFFICIENTS = "ab3daade7286361e01faaaa03bf70076c9820a89586d4e6e84b93a7148a13ac7"
RMS_ERROR = "3a1620a12941fb8e17a113afa2aff0026a84ca3a0f9359df54aa9afd968b207e"


def fingerprint(values):
    return sha256(np.rint(np.asarray(values)*1e6).astype("<i8").tobytes()).hexdigest()


def position(panel, x, y):
    left, top, right, bottom = panel["bounds"]
    xmin, xmax = panel["xLimits"]
    ymin, ymax = panel["yLimits"]
    return left + (right-left)*(x-xmin)/(xmax-xmin), bottom - (bottom-top)*(y-ymin)/(ymax-ymin)


def hit(interaction, x, y):
    # Same normalized PNG contract as research_figure.dart, including y inversion.
    for panel in interaction["panels"]:
        left, top, right, bottom = panel["bounds"]
        if left <= x <= right and top <= y <= bottom:
            point = dict(interaction["current"])
            for key, dim, fraction in (("x", panel["horizontal"], (x-left)/(right-left)),
                                       ("y", panel["vertical"], (bottom-y)/(bottom-top))):
                lo, hi = panel[key+"Limits"]
                target = lo+fraction*(hi-lo)
                point[dim] = min(panel[key+"Values"], key=lambda v: abs(v-target))
            return {"pick_"+dim: v for dim, v in point.items()}
    return None


class VolumeWorkflowTests(unittest.TestCase):
    def setUp(self):
        sandbox = TemporaryDirectory(dir=ROOT/"tests")
        self.addCleanup(sandbox.cleanup)
        self.db = Projects(Path(sandbox.name)/"教学.sqlite3")
        self.project = self.db.create("体数据核对")["id"]

    def asset(self, name, raw=None):
        return self.db.import_file(self.project, name, "table",
                                   raw if raw is not None else (SAMPLES/name).read_bytes())["id"]

    def preview(self, key, op, options):
        body = dict(project=self.project, asset=key, operation=op, action="preview", options=options)
        reply = research.route(self.db, body)
        interaction = reply["interaction"]
        self.assertEqual(interaction["kind"], "voxel")
        self.assertEqual([(p["horizontal"], p["vertical"], p["fixed"]) for p in interaction["panels"]],
                         [("x", "y", "z"), ("x", "z", "y"), ("y", "z", "x")])
        self.assertIsNone(hit(interaction, .02, .02))
        for panel in interaction["panels"]:
            l, t, r, b = panel["bounds"]
            self.assertTrue(0. <= l < r <= 1. and 0. <= t < b <= 1.)
            self.assertGreater(panel["xLimits"][1], max(panel["xValues"]))
            self.assertLess(panel["yLimits"][0], min(panel["yValues"]))
        return reply

    def save(self, key, op, preview):
        result = self.db.calculate(self.project, key, op, preview["options"], review_sha256=preview["review_sha256"])
        self.assertEqual(result, self.db.result(self.project, result["id"]))
        self.assertNotIn("interaction", result["data"])
        self.assertNotIn("_interactive_preview", result["data"])
        self.assertEqual(result["params"]["provenance"]["inputs"], preview["inputs"])
        return result

    def export(self, result, paths):
        with ZipFile(BytesIO(publication.build(result, "教学", {"width": 85}))) as z:
            manifest = json.loads(z.read("manifest.json"))
            self.assertEqual(manifest["inputs"], result["params"]["provenance"]["inputs"])
            self.assertEqual(manifest["result"], result["id"])
            for name in ("figure.png", "figure.svg", "figure.pdf", "table.csv", *paths):
                self.assertEqual(sha256(z.read(name)).hexdigest(), manifest["sha256"][name])
            with Image.open(BytesIO(z.read("figure.png"))) as image:
                self.assertLessEqual(abs(image.width - 85*300/25.4), 1.)
            return {key: z.read(key) for key in paths}

    def spectral(self, **changes):
        with (SAMPLES/"光谱体.csv").open(encoding="utf8", newline="") as f:
            spectra = next(csv.reader(f))[3:]
        params = dict(x="X (μm)", y="Y (μm)", z="Z (μm)", position_unit="um", unit="counts",
                      spectra=spectra, corrected=True, excitation_nm=405)
        return dict(params, **changes)

    def test_reciprocal_projection_slice_hit_and_geometry_replay(self):
        key = self.asset("倒易强度.csv")
        op = "reciprocal_volume"
        options = dict(x="h", y="k", z="l", intensity="I", unit="counts", h0=0, k0=3, l0=2)
        first = self.preview(key, op, options)
        interaction = first["interaction"]
        self.assertEqual(interaction["current"], dict(x=0., y=3., z=2.))
        panel = interaction["panels"][1]
        selected = hit(interaction, *position(panel, -.0064, 2.013))
        self.assertEqual(selected, dict(pick_x=-.006, pick_y=3., pick_z=2.012))
        changed = dict(options, **selected, azimuth=30., elevation=68.)
        with self.assertRaisesRegex(ValueError, "预览"):
            self.db.calculate(self.project, key, op, changed, review_sha256=first["review_sha256"])
        preview = self.preview(key, op, changed)
        result = self.save(key, op, preview)
        data = result["data"]
        self.assertEqual(data["scattering"]["open_edges"], 0)
        self.assertEqual(data["volume"]["pick"], [7, 8, 10])
        self.assertEqual(data["scattering"]["angles"][0], [30., 68.])
        emitted = self.export(result, ("reciprocal-surface.json", "reciprocal-slices.csv"))
        mesh = json.loads(emitted["reciprocal-surface.json"])
        self.assertEqual(len(mesh["triangles"]), 728)
        self.assertEqual(len(mesh["vertices"]), data["scattering"]["vertices"])
        self.assertEqual(mesh["surface"]["reference"], [0, 3, 2])
        self.assertEqual(np.max(mesh["triangles"]), len(mesh["vertices"])-1)
        slices = list(csv.reader(emitted["reciprocal-slices.csv"].decode("utf-8-sig").splitlines()))[1:]
        self.assertEqual(len(slices), 3*17*17)
        for plane, h, k, l, _ in slices:
            self.assertEqual({"hk": float(l), "hl": float(k), "kl": float(h)}[plane],
                             {"hk": 2.012, "hl": 3., "kl": -.006}[plane])

    def test_pixel_geometry_all_planes_whole_cube_and_selected_spectrum(self):
        key = self.asset("光谱体.csv")
        op = "spectral_volume"
        options = self.spectral()
        preview = self.preview(key, op, options)
        original = self.save(key, op, preview)
        axes, channels = volume_analysis.arrays(original["data"])
        self.assertEqual(fingerprint(channels), BANDS)
        colors = channels / original["data"]["pl_volume"]["scale"]
        interaction = preview["interaction"]
        with Image.open(BytesIO(b64decode(preview["figure"]))) as image:
            pixels = np.asarray(image.convert("RGB"))
            for panel in interaction["panels"]:
                for direction in (-1, 1):
                    a = panel["xValues"][len(panel["xValues"])//2+2]
                    b = panel["yValues"][len(panel["yValues"])//2+direction*2]
                    u, v = position(panel, a, b)
                    px, py = int(u*image.width), int(v*image.height)
                    hit_point = hit(interaction, (px+.5)/image.width, (py+.5)/image.height)
                    self.assertEqual(hit_point["pick_"+panel["horizontal"]], a)
                    self.assertEqual(hit_point["pick_"+panel["vertical"]], b)
                    ijk = tuple(list(axis).index(hit_point["pick_"+k]) for axis, k in zip(axes, "xyz"))
                    np.testing.assert_allclose(pixels[py, px], 255*colors[ijk], atol=1., rtol=0.)
        # Keep the hidden dimension from the preceding selection, not the initial maximum.
        for index, a, b in ((0, 48., -24.), (1, 24., -25.), (2, 48., 50.)):
            panel = interaction["panels"][index]
            options.update(hit(interaction, *position(panel, a, b)))
            preview = self.preview(key, op, options)
            interaction = preview["interaction"]
        self.assertEqual(interaction["current"], {"x": 24., "y": 48., "z": 50.})
        selected = self.save(key, op, preview)
        sample = np.loadtxt(SAMPLES/"光谱体.csv", delimiter=",", skiprows=1, encoding="utf8")
        raw = sample[np.all(sample[:, :3] == [24., 48., 50.], axis=1), 3:][0]
        np.testing.assert_array_equal(selected["data"]["pl_volume"]["raw"], raw)
        self.assertEqual(fingerprint(volume_analysis.arrays(selected["data"])[1]), BANDS)
        self.assertEqual(self.db.result(self.project, original["id"]), original)

    def test_blocked_reference_unmixing_scipy_all_values_and_export(self):
        lines = (SAMPLES/"光谱体.csv").read_bytes().splitlines(keepends=True)
        main = self.asset("第一块.csv", b"".join(lines[:573]))
        block = self.asset("第二块.csv", lines[0]+b"".join(lines[573:]))
        reference = self.asset("光谱体参考谱.csv")
        options = self.spectral(blocks=[block], reference=reference, decomposition="reference")
        op = "spectral_volume"
        before = self.preview(main, op, options)
        self.assertEqual([r["id"] for r in before["inputs"]], [main, block, reference])
        saved = self.save(main, op, before)
        data = saved["data"]
        _, coefficients = volume_analysis.arrays(data)
        self.assertEqual(fingerprint(coefficients), COEFFICIENTS)
        self.assertEqual(fingerprint(volume_grid.decode(data["pl_volume"]["rmse"], (11, 11, 9), 1089)), RMS_ERROR)
        np.testing.assert_allclose(coefficients[5, 5, 4], [463.84127156444174,40.072448436126415,1247.9283558786453], atol=1e-8, rtol=0.)
        emitted = self.export(saved, ("spectral-voxels.csv", "spectral-selected.csv"))
        points = np.loadtxt(BytesIO(emitted["spectral-voxels.csv"]), delimiter=",", skiprows=1, encoding="utf-8-sig")
        self.assertEqual(points.shape, (1089, 7))
        self.assertEqual(fingerprint(points[:, 3:6]), COEFFICIENTS)
        self.assertEqual(fingerprint(points[:, 6]), RMS_ERROR)
        signal = np.loadtxt(BytesIO(emitted["spectral-selected.csv"]), delimiter=",", skiprows=1, encoding="utf-8-sig")
        self.assertEqual(signal.shape, (39, 7))
        np.testing.assert_allclose(signal[:, 1]-signal[:, 2], signal[:, 3], atol=1e-10)
        np.testing.assert_allclose(signal[:, 4:] @ coefficients[5, 5, 4], signal[:, 2], atol=1e-10)

    def test_masked_voxel_preview_export_and_replay(self):
        for name, operation, options, point, output in (
            ("倒易强度.csv", "reciprocal_volume",
             dict(x="h", y="k", z="l", intensity="I", unit="counts", h0=0, k0=3, l0=2),
             (.018, 3.012, 2.), "reciprocal-slices.csv"),
            ("光谱体.csv", "spectral_volume",
             self.spectral(reference=self.asset("光谱体参考谱.csv"), decomposition="reference",
                           pick_x=0., pick_y=0., pick_z=0.),
             (48., -48., 0.), "spectral-voxels.csv"),
        ):
            with self.subTest(operation=operation):
                raw = StringIO(newline="")
                writer = csv.writer(raw)
                with (SAMPLES/name).open(encoding="utf8") as stream:
                    rows = csv.reader(stream)
                    writer.writerow([*next(rows), "Mask"])
                    for row in rows:
                        hidden = tuple(map(float, row[:3])) == point
                        writer.writerow([*row[:3], *(["?"]*(len(row)-3) if hidden else row[3:]), int(hidden)])
                key = self.asset("掩码"+name, raw.getvalue().encode())
                settings = dict(options, mask="Mask")
                preview = self.preview(key, operation, settings)
                panel = preview["interaction"]["panels"][0]
                u, v = position(panel, *point[:2])
                with Image.open(BytesIO(b64decode(preview["figure"]))) as image:
                    actual = image.convert("RGB").getpixel((int(image.width*u), int(image.height*v)))
                    np.testing.assert_allclose(actual, [214]*3, atol=1)
                picked = hit(preview["interaction"], u, v)
                with self.assertRaisesRegex(ValueError, "已被掩码排除"):
                    self.preview(key, operation, dict(settings, **picked))
                result = self.save(key, operation, preview)
                self.assertEqual(result["data"]["volume"]["excluded"], 1)
                files = self.export(result, (output,))
                rows = list(csv.reader(StringIO(files[output].decode("utf-8-sig"))))
                self.assertEqual(rows[0][-1], "掩码 (1=排除)")
                excluded = [row for row in rows[1:] if row[-1] == "1"]
                self.assertEqual(len(excluded), 1)
                if operation == "spectral_volume":
                    self.assertEqual(excluded[0][3:-1], [""]*4)
                else:
                    self.assertEqual(excluded[0][-2], "")

    def test_thin_sections_retain_span_and_exactly_one_short_axis_tick(self):
        wavelengths = ["410", "430", "450", "490", "520", "550", "650", "690", "750"]
        for op in ("reciprocal_volume", "spectral_volume"):
            with self.subTest(operation=op):
                source = StringIO(newline="")
                writer = csv.writer(source)
                if op == "reciprocal_volume":
                    writer.writerow(["h", "k", "l", "I"])
                    for h, k, l in product(range(-2, 3), (-397, -197, 3, 203, 403), range(5)):
                        writer.writerow([h, k, l, h+2])
                    options = dict(x="h", y="k", z="l", intensity="I", unit="counts", h0=0, k0=3, l0=2,
                                   level_type="absolute", level=2)
                    intervals = ["h [-2, 2]", "ℓ [0, 4]"]
                else:
                    writer.writerow(["X", "Y", "Z", *wavelengths])
                    for xyz in product(range(1000), range(2), range(2)):
                        writer.writerow([*xyz, *([int(xyz == (999, 1, 1))]*len(wavelengths))])
                    options = dict(x="X", y="Y", z="Z", unit="counts", position_unit="um", spectra=wavelengths)
                    intervals = ["Y [0, 1]", "Z [0, 1]"]
                key = self.asset(op+".csv", source.getvalue().encode())
                encode = publication.encode_figure
                observed = {}

                def observe(fig, cfg, preview):
                    for axis in fig.axes:
                        if axis.get_title():
                            observed[axis.get_title()] = len(axis.get_xticks()), len(axis.get_yticks())
                    return encode(fig, cfg, preview)

                with patch.object(publication, "encode_figure", observe):
                    preview = self.preview(key, op, options)
                self.assertIn("短轴只标出选点刻度", " ".join(preview["warnings"]))
                for interval in intervals:
                    ticks = [counts for title, counts in observed.items() if interval in title]
                    self.assertEqual(len(ticks), 1)
                    self.assertEqual(min(ticks[0]), 1)
                if op == "reciprocal_volume":
                    self.assertEqual(sum("边线" in title for title in observed), 2)

    def test_long_nonuniform_axis_click_and_wrong_sources(self):
        text = StringIO(newline="")
        writer = csv.writer(text)
        writer.writerow(["X", "Y", "Z", "波长", "I"])
        wave = [410, 429, 450, 490, 503, 550, 650, 700, 750]
        for x, y, z, nm in product((-5., .4, 8.), (-4., -3., 5.), (-12., -2., 0., 7.), wave):
            writer.writerow([x, y, z, nm, 30.+x+y+z+nm])
        key = self.asset("长表.csv", text.getvalue().encode())
        options = dict(x="X", y="Y", z="Z", intensity="I", wavelength="波长", unit="counts",
                       format="long", position_unit="um")
        op = "spectral_volume"
        preview = self.preview(key, op, options)
        link = preview["interaction"]
        panel = link["panels"][1]
        self.assertEqual(panel["yLimits"], [-17., 10.5])
        picked = hit(link, *position(panel, .42, -.8))
        self.assertEqual(picked, dict(pick_x=.4, pick_y=5., pick_z=0.))
        record = self.save(key, op, self.preview(key, op, dict(options, **picked)))
        np.testing.assert_allclose(record["data"]["pl_volume"]["raw"], np.asarray(wave)+35.4)
        other = self.asset("光谱体参考谱.csv")
        for changes in ({"blocks": [other]}, {"blocks": [key]}, {"blocks": [other, other]},
                        {"decomposition": "reference", "reference": other}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.preview(key, op, dict(options, **changes))


if __name__ == "__main__":
    unittest.main()
