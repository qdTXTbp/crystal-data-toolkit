"""Independent geometry, ray-integral, unmixing and complete-grid checks."""
from io import StringIO
from itertools import product
import csv
import math
import unittest

import numpy as np

from workbench import research, volume_analysis, volume_grid, volume_rays, volume_spectra, volume_surface


def table(headers, rows):
    buf = StringIO(newline="")
    csv.writer(buf).writerows([headers, *rows])
    return buf.getvalue().encode()


def run(raw, op, options):
    asset = dict(id="sample", name="合成.csv", kind="table", content=raw, suffix=".csv", metadata="{}")
    return research.prepare(None, "p", asset, op, options, [])[1]


def intensity(points, **changes):
    params = dict(x="h", y="k", z="l", intensity="I", unit="counts", h0=0, k0=3, l0=2)
    params.update(changes)
    return run(table(["h", "k", "l", "I"], points), "reciprocal_volume", params)


class SurfaceTests(unittest.TestCase):
    def test_nonuniform_sheared_level_exact_vertices_outward_normals(self):
        axes = [np.array(v) for v in ([-2., -.3, .7, 1.], [-1., .2, 1.], [-.9, -.7, .2, .55, .92])]
        normal = np.array([1., 2., -.17])
        values = np.stack(np.meshgrid(*axes, indexing="ij"), axis=-1) @ normal
        vertices, faces = volume_surface.mesh(axes, values, .35)
        np.testing.assert_allclose(vertices @ normal, .35, atol=1e-12, rtol=0.)
        a, b, c = np.moveaxis(vertices[faces], 1, 0)
        self.assertTrue(np.all(np.cross(b-a, c-a) @ normal < 0.))
        open_count, junctions = volume_surface.boundary_counts(faces)
        self.assertGreater(open_count, 0)
        self.assertEqual(junctions, 0)

    def test_closed_sphere_volume_euler_and_exact_sample_plane(self):
        axes = [np.linspace(-1., 1., 31)]*3
        x, y, z = np.meshgrid(*axes, indexing="ij")
        vertices, faces = volume_surface.mesh(axes, 1.-x*x-y*y-z*z, 1.-.7**2)
        self.assertEqual(volume_surface.boundary_counts(faces), (0, 0))
        self.assertEqual(len(vertices)-len(faces)//2, 2)
        a, b, c = np.moveaxis(vertices[faces], 1, 0)
        volume = np.sum(a*np.cross(b, c))/6
        self.assertLess(abs(volume/(4/3*math.pi*.7**3)-1.), .015)
        np.testing.assert_allclose(np.linalg.norm(vertices, axis=1), .7, rtol=0., atol=.003)
        vertices, faces = volume_surface.mesh(axes, x, 0.)
        self.assertEqual((len(vertices), len(faces)), (31**2, 2*30**2))
        self.assertTrue(np.all(vertices[:, 0] == 0.))
        self.assertEqual(volume_surface.boundary_counts(faces), (120, 0))

    def test_per_pixel_depth_rather_than_triangle_order(self):
        # Two triangles cross at x=0. At x<0 B is in front, at x>0 A is in front.
        xy = np.array([[-.9, -.9], [.9, -.9], [0., .9]])
        a = np.column_stack((xy, .4*xy[:, 0]))
        b = np.column_stack((xy, -.4*xy[:, 0]))
        vertices = np.vstack((a, b))

        def raster(faces):
            return volume_surface.surface_image(vertices, np.asarray(faces), np.zeros(3), 1., np.eye(3), 101)

        front = raster([[0, 1, 2]])
        back = raster([[3, 4, 5]])
        self.assertGreater(abs(front[50, 40, 2]-back[50, 40, 2]), .05)
        for faces in ([[0, 1, 2], [3, 4, 5]], [[3, 4, 5], [0, 1, 2]]):
            image = raster(faces)
            np.testing.assert_allclose(image[50, 40], back[50, 40])
            np.testing.assert_allclose(image[50, 60], front[50, 60])

    def test_edge_on_plane_preserves_projected_position_and_never_adds_area(self):
        axes = [np.arange(-2., 3.)]*3
        x = np.meshgrid(*axes, indexing="ij")[0]
        vertices, faces = volume_surface.mesh(axes, x, 0.)
        for orientation in ((-90., 90.), (-90., 0.), (90., 0.)):
            camera = volume_rays.basis(*orientation)
            modes = {}
            image = volume_surface.surface_image(vertices, faces, np.zeros(3), 3.1, camera, 201, modes=modes)
            rr, cc = np.where(image[..., 3] > 0.)
            self.assertEqual(modes, {"edges": True})
            self.assertGreater(len(rr), 120)
            self.assertEqual(set(cc.tolist()), {100})
            self.assertAlmostEqual(rr.mean(), 100.)
        modes = {}
        front = volume_surface.surface_image(vertices, faces, np.zeros(3), 3.1,
                                             volume_rays.basis(0., 0.), 201, modes=modes)
        self.assertFalse(modes)
        self.assertGreater(np.count_nonzero(front[..., 3]), 15000)

    def test_offset_coordinates_nearest_reflection_and_threshold(self):
        points = [(x, y, z, 10+x+2*y+z) for x, y, z in product((-1., .25, .9), (-.3, .2), (-1., 0., 1.))]
        data = intensity(points, frame="offset", level_type="absolute", level=10.)
        axes, values = volume_analysis.arrays(data)
        np.testing.assert_allclose(axes[1], [2.7, 3.2])
        np.testing.assert_allclose(axes[2], [1, 2, 3])
        self.assertEqual(data["volume"]["pick"], [1, 1, 1])
        self.assertIn("最近测点", " ".join(data["warnings"]))
        self.assertAlmostEqual(data["rows"][0]["强度 (计数)"], 10.65)
        self.assertEqual(data["scattering"]["level"], 10.)
        self.assertEqual(len(data["scattering"]["angles"]), 3)
        self.assertEqual(values.shape, (3, 2, 3))
        for change in ({"level": 0}, {"level": 100}, {"level_type": "absolute", "level": -5},
                       {"frame": "absolute"}, {"expected_z": 5}, {"pick_z": 5.}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                intensity(points, **dict({"frame": "offset"}, **change))

    def test_duplicates_absences_blanks_and_wrong_units(self):
        rows = [(x, y, z, 10+x+2*y+z) for x, y, z in product((-1., 0., 1.), (2., 3., 4.), (1., 2., 3.))]
        for bad in (rows[1:], [*rows, rows[0]], [rows[1], *rows[1:]],
                    [(*rows[0][:3], ""), *rows[1:]], [(*rows[0][:3], -5.), *rows[1:]],
                    [(*r[:3], 1.) for r in rows], [r for r in rows if r[2] == 2.]):
            with self.subTest(length=len(bad)), self.assertRaises(ValueError):
                intensity(bad)
        options = dict(x="Q (Å⁻¹)", y="k", z="l", intensity="I", unit="relative", h0=0, k0=3, l0=2)
        with self.assertRaisesRegex(ValueError, "倒易"):
            run(table(["Q (Å⁻¹)", "k", "l", "I"], rows), "reciprocal_volume", options)


class RayTests(unittest.TestCase):
    def test_two_layers_forward_reverse_and_oblique_cut(self):
        field = np.zeros((1, 1, 2, 3))
        field[0, 0, 0, 2] = 1.
        field[0, 0, 1, 0] = 1.
        bounds = [np.array([0., 1.]), np.array([0., 1.]), np.array([0., 1., 2.])]
        origin = np.array([[.5, .5, 0.], [1.5, .5, 0.]])
        normal = np.array([1., 0., 1.])/math.sqrt(2)
        point = np.array([.5, .5, 1.5])
        for sign in (1, -1):
            full, cut = volume_rays.integrate(origin, np.array([0., 0., sign]), bounds, field, 2., point, normal)
            t, q = math.exp(-1.), math.exp(-.5)
            expected = [(1-t)*t, 0., 1-t] if sign == 1 else [1-t, 0., t*(1-t)]
            clipped = [(1-q)*t, 0., 1-t] if sign == 1 else [1-q, 0., q*(1-t)]
            np.testing.assert_allclose(full, [expected, [0., 0., 0.]], atol=1e-14)
            np.testing.assert_allclose(cut, [clipped, [0., 0., 0.]], atol=1e-14)

    def test_exact_corner_crossing_irregular_boundaries_and_depth(self):
        bounds = [np.array([-1., -.95, -.45, .3, .9, 1.])]*3
        field = np.ones((5, 5, 5, 3))
        direction = np.array([1., 1., 1.])/math.sqrt(3)
        for tilt in (-1., 1.):
            full, cut = volume_rays.integrate(np.zeros((1, 3)), direction*tilt, bounds, field,
                                              2., np.zeros(3), np.array([0., 0., 1.]))
            np.testing.assert_allclose(full, 1.-math.exp(-2*math.sqrt(3)), atol=1e-13)
            np.testing.assert_allclose(cut, 1.-math.exp(-math.sqrt(3)), atol=1e-13)
        axes = [np.array([-1., 0., 1.])]*3
        field = np.zeros((3, 3, 3, 3))
        field[1, 1, 1] = 1.
        view = volume_rays.basis(-90., 90.)
        np.testing.assert_allclose(view, np.eye(3), atol=1e-15)
        full, _ = volume_rays.volume_images(axes, field, view, 3., np.zeros(3), view[2], 101)
        np.testing.assert_allclose(full[50, 50], 1.-math.exp(-1.), atol=1e-14)
        self.assertTrue(np.all(full[0, 0] == 0.))

    def test_one_subpixel_voxel_keeps_exact_position_and_optical_path(self):
        camera = volume_rays.basis(-50., 28.)
        for length in (1000, 4096):
            axes = [np.arange(float(length)), np.arange(2.), np.arange(2.)]
            field = np.zeros((length, 2, 2, 3))
            field[-1, -1, -1, 0] = 1.
            point = np.array([length-1., 1., 1.])
            full, cut = volume_rays.volume_images(axes, field, camera, 6., point, camera[2], 120)
            radius = .51*math.sqrt(length**2+8)
            expected_pixel = np.floor((camera[:2] @ (point/2)/radius + 1.)*60).astype(int)
            self.assertEqual(np.count_nonzero(full), 1)
            self.assertEqual(np.count_nonzero(cut), 1)
            ix, iy = expected_pixel
            # An actual ray through this voxel centre crosses the shortest face
            # at +/- 0.5/max(|direction|). The cutting plane halves the path.
            path = 1./max(abs(camera[2]))
            self.assertAlmostEqual(full[iy, ix, 0], 1.-math.exp(-6.*path/length), places=14)
            self.assertAlmostEqual(cut[iy, ix, 0], 1.-math.exp(-3.*path/length), places=14)

    def test_physical_position_rotates_with_camera(self):
        axes = [np.array([-1., 0., 1.])]*3
        field = np.zeros((3, 3, 3, 3))
        field[2, 1, 1, 0] = 1.
        for azimuth, elevation, right in ((-90, 90, True), (90, 90, False), (-90, 0, True)):
            camera = volume_rays.basis(azimuth, elevation)
            full, _ = volume_rays.volume_images(axes, field, camera, 3., np.zeros(3), camera[2], 101)
            y, x = np.nonzero(full[:, :, 0])
            self.assertAlmostEqual(y.mean(), 50.)
            self.assertEqual(x.mean() > 50, right)


class SpectrumVolumeTests(unittest.TestCase):
    def test_affine_spectral_integral_partial_interval_and_baseline(self):
        x = np.array([400., 405., 406., 408., 420., 429., 430.])
        y = 13.+.27*x
        lo, hi = 401.5, 428.4
        weights = volume_spectra.integral_weights(x, lo, hi)
        self.assertAlmostEqual(y@weights, 13.*(hi-lo)+.135*(hi**2-lo**2))
        corrected = volume_spectra.integral_weights(x, lo, hi, linear=True)
        self.assertAlmostEqual(y@corrected, 0.)
        y[3] += 23.
        self.assertAlmostEqual(y@corrected, 23.*(420.-406.)/2)
        with self.assertRaises(ValueError):
            volume_spectra.integral_weights(x, 390., 430.)

    def test_active_set_recovery_and_identifiability(self):
        basis = np.array([[1., .2, .1], [.5, 1., .3], [.2, .4, .5], [0., .2, 1.]])
        expected = np.array(list(product((0., 1., 3.), repeat=3)))
        channels, rmse, condition = volume_spectra.nnls3(expected@basis.T, basis)
        np.testing.assert_allclose(channels, expected, atol=1e-12)
        np.testing.assert_allclose(rmse, 0., atol=1e-12)
        self.assertLess(condition, 10)
        result, _, _ = volume_spectra.nnls3(np.array([[2., -1., 3.]]), np.eye(3))
        np.testing.assert_allclose(result, [[2., 0., 3.]])
        with self.assertRaisesRegex(ValueError, "线性相关"):
            volume_spectra.nnls3(np.ones((3, 4)), np.ones((4, 3)))

    def test_irregular_wide_long_equivalent_picked_spectrum_and_zero_plane(self):
        lam = [410, 429, 450, 490, 503, 550, 650, 700, 750]
        axes = [[1., 2., 6.], [-1., 0., 2.], [0., 2., 3.]]
        signals = {(x, y, z): [0. if z == 0. else 100.*x + 10.*y + z + w for w in lam]
                   for x, y, z in product(*axes)}
        wide_names = [str(n)+" nm" for n in lam[::-1]]
        wide = table(["X", "Y", "Z", *wide_names], [(*ijk, *s[::-1]) for ijk, s in signals.items()])
        records = [(*ijk, nm, v) for ijk, s in signals.items() for nm, v in zip(lam, s)]
        long = table(["X", "Y", "Z", "波长", "I"], records[::-1])
        base = dict(x="X", y="Y", z="Z", position_unit="um", unit="counts",
                    pick_x=4.1, pick_y=-.05, pick_z=2.51, expected_z=3)
        a = run(wide, "spectral_volume", dict(base, spectra=wide_names))
        b = run(long, "spectral_volume", dict(base, format="long", intensity="I", wavelength="波长"))
        self.assertEqual(a["pl_volume"], b["pl_volume"])
        self.assertEqual(a["volume"], b["volume"])
        self.assertEqual(a["volume"]["pick"], [2, 1, 2])
        self.assertEqual(a["pl_volume"]["raw"], signals[(6., 0., 3.)])
        self.assertIn("非等间距", " ".join(a["warnings"]))
        self.assertIn("全零层", " ".join(a["warnings"]))
        for bad in (records[:-1], [records[1], *records[1:]], [r for r in records if r[2] != 2.]):
            with self.assertRaises(ValueError):
                run(table(["X", "Y", "Z", "波长", "I"], bad), "spectral_volume",
                    dict(base, format="long", intensity="I", wavelength="波长"))
        for opts in (dict(spectra=wide_names, g_min=440), dict(spectra=wide_names, b_min=400),
                     dict(spectra=wide_names, r_max=690), dict(spectra=wide_names, decomposition="reference"),
                     dict(spectra=wide_names, position_unit="none")):
            with self.assertRaises(ValueError):
                run(wide, "spectral_volume", dict(base, **opts))

    def test_streamed_wide_table_beyond_dictionary_row_cap(self):
        names = [str(n)+" nm" for n in range(400, 958)]
        head = (",".join(["X", "Y", "Z", *names])+"\n").encode()
        # 4,595,712 cells. The very last voxel must be read and included.
        body = bytearray(head)
        for x, y, z in product(range(16), range(16), range(32)):
            value = b",7" if (x, y, z) == (15, 15, 31) else b",1"
            body.extend(f"{x},{y},{z}".encode()+value*len(names)+b"\n")
        data = run(bytes(body), "spectral_volume", dict(x="X", y="Y", z="Z", unit="counts",
                                                       position_unit="um", spectra=names))
        self.assertEqual(data["volume"]["pick"], [15, 15, 31])
        self.assertEqual(data["pl_volume"]["raw"], [7.]*len(names))
        np.testing.assert_allclose(data["pl_volume"]["scale"], [700.]*3)

    def test_checked_archive_dimensions(self):
        encoded = volume_grid.encode([1., 2., 3.])
        np.testing.assert_array_equal(volume_grid.decode(encoded, (3,), 3), [1., 2., 3.])
        for text, size, max_count in ((encoded, 3, 2), (encoded, 2, 5), ("~"*len(encoded), 3, 3)):
            with self.assertRaises(ValueError):
                volume_grid.decode(text, (size,), max_count)


if __name__ == "__main__":
    unittest.main()
