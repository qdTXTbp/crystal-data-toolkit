"""Volume-specific limits, exclusion semantics, interruption and temporary file lifetime."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import csv
from hashlib import sha256
from io import StringIO
from itertools import product
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

from workbench import research, volume_analysis as va, volume_grid as vg, volume_rays, volume_spectra, volume_surface


def text(headers, rows):
    stream = StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(headers)
    writer.writerows(rows)
    return stream.getvalue().encode()


def asset(raw, key="main", metadata="{}"):
    return dict(id=key, name=key+".csv", kind="table", content=raw, suffix=".csv", metadata=metadata,
                sha256=sha256(raw).hexdigest())


def calculate(raw, options, store=None):
    method = "spectral_volume" if "position_unit" in options else "reciprocal_volume"
    return research.prepare(store, "p", asset(raw), method, options, [])[1]


REC = dict(x="h", y="k", z="l", intensity="I", unit="counts", h0=0, k0=3, l0=2)
WAVE = ("410", "430", "450", "490", "520", "550", "650", "690", "750")
SPEC = dict(x="X", y="Y", z="Z", unit="counts", position_unit="um", spectra=list(WAVE))
LONG = {**SPEC, "spectra": None, "format": "long", "intensity": "I", "wavelength": "nm"}
SITES = list(product((0, 2), (0, 1), (0, 1, 2)))
HKL = list(product(range(-1, 3), range(2, 6), range(1, 5)))


def wide(masked=False):
    fields = ["X", "Y", "Z", *WAVE]
    rows = []
    for x, y, z in SITES:
        excluded = z == 0 or (x, y, z) == (2, 1, 2)
        value = x+y+1 if z == 2 else 0
        row = [x, y, z] + (["?"] if masked and excluded else [value])*len(WAVE)
        rows.append(row+[int(excluded)] if masked else row)
    return text(fields+["Mask"] if masked else fields, rows)


class MaskTests(unittest.TestCase):
    def test_invalid_voxels_omitted_from_spectra_means_maxima_and_export(self):
        p = dict(SPEC, mask="Mask")
        data = calculate(wide(True), p)
        view = data["volume"]
        self.assertEqual(view["excluded"], 5)
        self.assertEqual(view["pick"], [1, 0, 2])
        self.assertEqual(data["pl_volume"]["raw"], [3.]*9)
        self.assertIn("层已全部屏蔽", " ".join(data["warnings"]))
        self.assertIn("全零层", " ".join(data["warnings"]))
        _, values = va.arrays(data)
        self.assertTrue(np.ma.isMaskedArray(values))
        self.assertEqual(values.count(), 7*3)
        self.assertAlmostEqual(data["rows"][0]["均值 (计数·nm)"], 600/7)
        self.assertAlmostEqual(data["rows"][0]["最大值 (计数·nm)"], 300.)
        emitted = va.spectral_files(data)["spectral-voxels.csv"]
        rows = list(csv.reader(StringIO(emitted.decode("utf-8-sig"))))
        self.assertEqual(rows[0][-1], "掩码 (1=排除)")
        self.assertEqual(len(rows), 13)
        self.assertEqual(sum(r[3:] == ["", "", "", "1"] for r in rows[1:]), 5)
        self.assertEqual(sum(r[3:] == ["0.0", "0.0", "0.0", "0"] for r in rows[1:]), 4)
        with self.assertRaisesRegex(ValueError, "所选测点已被掩码排除"):
            calculate(wide(True), dict(p, pick_z=0))
        for update in ({"excluded": 6}, {"mask": "~"*4}, {"pick": [0, 0, 0]},
                       {"excluded": True}, {"pick": [1, 0, 3]}):
            with self.subTest(update=update), self.assertRaises(ValueError):
                va.arrays(dict(data, volume={**view, **update}))

    def test_long_mask_must_cover_entire_voxel_and_requires_coordinates(self):
        fields = ["X", "Y", "Z", "nm", "I", "Mask"]
        rows = []
        for x, y, z in SITES:
            excluded = z == 0 or (x, y, z) == (2, 1, 2)
            value = x+y+1 if z == 2 else 0
            for w in WAVE:
                rows.append([x, y, z, w, -999 if excluded else value, int(excluded)])
        p = dict(LONG, mask="Mask")
        data = calculate(text(fields, reversed(rows)), p)
        self.assertEqual(data["volume"], calculate(wide(True), dict(SPEC, mask="Mask"))["volume"])
        for flag in (2, -1, "", "?", .8):
            with self.subTest(flag=flag), self.assertRaisesRegex(ValueError, "掩码"):
                calculate(text(fields, [[*rows[0][:-1], flag], *rows[1:]]), p)
        with self.assertRaisesRegex(ValueError, "同一体素"):
            calculate(text(fields, [[*rows[0][:4], 9, 0], *rows[1:]]), p)
        with self.assertRaisesRegex(ValueError, "完整网格"):
            calculate(text(fields, rows[1:]), p)
        with self.assertRaisesRegex(ValueError, "全部体素"):
            calculate(text(fields, ([*r[:-1], 1] for r in rows)), p)
        for label in ("Mask", "掩膜", "mask_flag", "是否排除", "valid"):
            with self.subTest(label=label), self.assertRaisesRegex(ValueError, "掩码|有效标志"):
                calculate(text(fields[:-1]+[label], rows), LONG)

    def test_excluded_bragg_target_and_surface_cannot_cross_mask(self):
        points = [(x, y, z, 99999 if (x, y, z) == (0, 3, 2) else 10+x+2*y+z,
                   int((x, y, z) == (0, 3, 2))) for x, y, z in HKL]
        data = calculate(text(["h", "k", "l", "I", "排除"], points), dict(REC, mask="排除"))
        self.assertEqual(data["scattering"]["maximum"], 26.)
        self.assertEqual(data["scattering"]["minimum"], 14.)
        self.assertNotEqual(data["volume"]["pick"], [1, 1, 1])
        self.assertIn("最近网格点已屏蔽", " ".join(data["warnings"]))
        files = va.reciprocal_files(data)
        self.assertEqual(json.loads(files["reciprocal-surface.json"])["excluded"], 1)
        slices = list(csv.reader(StringIO(files["reciprocal-slices.csv"].decode("utf-8-sig"))))
        self.assertEqual(sum(r[-2:] == ["", "1"] for r in slices[1:]), 2)
        axes = [np.arange(-2., 3.)]*3
        x = np.meshgrid(*axes, indexing="ij")[0]
        with self.assertRaisesRegex(ValueError, "掩码"):
            volume_surface.mesh(axes, np.ma.array(x, mask=(x == 0)), 0.)

    def test_conflicting_coordinates_and_declared_quantities(self):
        for name in ("X (cm)", "X (Å)", "X (μm⁻¹)", "X (px)", "X (r.l.u.)", "X (mm)", "Y (μm)"):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "不一致"):
                calculate(wide().replace(b"X,", (name+",").encode(), 1), dict(SPEC, x=name))
        for label in ("X (μm)", "X（微米）", "X_um"):
            data = calculate(wide().replace(b"X,", (label+",").encode(), 1), dict(SPEC, x=label))
            self.assertEqual(data["volume"]["position_unit"], "μm")
        for label in ("λ (Å)", "λ (um)", "nm⁻¹", "能量 (eV)", "波数", "Wavelength (cm)"):
            with self.subTest(name=label), self.assertRaisesRegex(ValueError, "波长轴"):
                calculate(text(["X", "Y", "Z", label, "I"], [[1]*5]), dict(LONG, wavelength=label))
        for name in ("h (1/A)", "h (Å⁻¹)", "h (nm^-1)", "h (cm)", "2 theta", "k (r.l.u.)"):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "不一致|倒易"):
                calculate(text([name, "k", "l", "I"], [[1]*4]), dict(REC, x=name))
        for label in ("I (counts/s)", "I (cps)", "I (s⁻¹)", "相对强度", "I (a.u.)"):
            with self.subTest(name=label), self.assertRaisesRegex(ValueError, "强度单位"):
                calculate(text(["h", "k", "l", label], [[1]*4]), dict(REC, intensity=label))


class LifetimeTests(unittest.TestCase):
    def setUp(self):
        sandbox = TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(sandbox.cleanup)
        self.folder = Path(sandbox.name)
        self.store = SimpleNamespace(path=self.folder/"synthetic.sqlite")
        self.handles = []
        self.maps = []
        def tracked(bucket, original):
            def create(*args, **kwargs):
                obj = original(*args, **kwargs)
                bucket.append(obj)
                return obj
            return create
        self.enterContext(patch.object(vg, "TemporaryFile", tracked(self.handles, vg.TemporaryFile)))
        self.enterContext(patch.object(vg.mmap, "mmap", tracked(self.maps, vg.mmap.mmap)))

    def check_closed(self):
        self.assertTrue(all(m.closed for m in self.maps))
        self.assertTrue(all(f.closed for f in self.handles))
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_actual_mapped_matrix_and_last_row(self):
        wave = [str(i) for i in range(400, 912)]
        body = bytearray(("X,Y,Z,"+",".join(wave)+"\n").encode())
        for x, y, z in product(range(16), range(16), range(17)):
            item = b",7" if (x, y, z) == (15, 15, 16) else b",1"
            body.extend(f"{x},{y},{z}".encode()+item*len(wave)+b"\n")
        result = calculate(bytes(body), dict(SPEC, spectra=wave), self.store)
        self.assertEqual(len(self.maps), 1)
        self.check_closed()
        self.assertEqual(result["volume"]["pick"], [15, 15, 16])
        self.assertEqual(result["pl_volume"]["raw"], [7.]*len(wave))
        self.assertEqual(result["pl_volume"]["scale"], [700.]*3)

    def test_full_16_million_signals_in_33_blocks(self):
        # Construct only the requested CSV, retaining no in-memory list of the 33 files.
        wave = [str(i) for i in range(400, 2400)]
        head = ("X,Y,Z,"+",".join(wave)+"\n").encode()
        sites = list(product(range(20), repeat=3))
        loads = []

        def load(project, key):
            n = int(key)
            loads.append(n)
            records = sites[len(sites)*n//33:len(sites)*(n+1)//33]
            raw = head+b"".join(f"{x},{y},{z}".encode()+(b",7" if (x,y,z)==(19,19,19) else b",1")*2000+b"\n"
                               for x, y, z in records)
            return asset(raw, key)

        self.store.asset = load
        opts = dict(SPEC, spectra=wave, blocks=[str(i) for i in range(1, 33)])
        _, result = research.prepare(self.store, "p", load("p", "0"), "spectral_volume", opts, [])
        self.assertEqual(loads, [0]+list(range(1, 33))*2)
        self.assertEqual(len(self.maps), 1)
        self.check_closed()
        self.assertEqual(result["volume"]["pick"], [19]*3)
        self.assertEqual(result["pl_volume"]["raw"], [7.]*2000)
        self.assertEqual(result["pl_volume"]["scale"], [700.]*3)
        with self.assertRaisesRegex(ValueError, "32"):
            research.options_for("spectral_volume", dict(opts, blocks=[str(i) for i in range(33)]))

    def test_long_columns_split_across_files_and_reference_limit(self):
        head = ["X", "Y", "Z", "nm", "I", "掩码"]
        a = text(head, ((*xyz, w, 1, int(xyz[2] == 0)) for xyz in SITES for w in WAVE[:4]))
        b = text(head, ((*xyz, w, 2, int(xyz[2] == 0)) for xyz in reversed(SITES) for w in WAVE[4:]))
        opts = dict(LONG, mask="掩码", blocks=["b"])
        assets = {"b": asset(b, "b", '{"conditions":{"temperature_c":32}}')}
        self.store.asset = lambda project, key: assets[key]
        with patch.object(vg, "_RAM_LIMIT", 1):
            main = asset(a, "main", '{"conditions":{"temperature_c":25}}')
            _, data = research.prepare(self.store, "p", main, "spectral_volume", opts, [])
            self.assertEqual(data["pl_volume"]["raw"], [1.]*4+[2.]*5)
            self.assertIn("温度不同", " ".join(data["warnings"]))
            self.assertEqual(data["volume"]["excluded"], 4)
            wrong = text(["nm", "R", "G", "B"], ((w, 1, 2, 3) for w in [*WAVE, "751"]))
            assets["basis"] = asset(wrong, "basis")
            with self.assertRaisesRegex(ValueError, "超出波长网格"):
                calculate(a, dict(opts, reference="basis", decomposition="reference"), self.store)
            assets["b"] = asset(b.replace(b",2,1\r\n", b",2,0\r\n", 1), "b")
            with self.assertRaisesRegex(ValueError, "同一体素"):
                calculate(a, opts, self.store)
        self.check_closed()

    def test_interrupt_after_mapping_and_event_not_leaked(self):
        event = SimpleNamespace(is_set=lambda: bool(self.maps))
        with patch.object(vg, "_RAM_LIMIT", 1), self.assertRaises(vg.VolumeCancelled), vg.cancellable(event):
            calculate(wide(), SPEC, self.store)
        self.assertEqual(len(self.maps), 1)
        self.check_closed()
        vg.check_cancel()
        outer = Event()
        with vg.cancellable(outer), vg.cancellable(Event()):
            outer.set()
            with self.assertRaises(vg.VolumeCancelled):
                vg.check_cancel()
            with ThreadPoolExecutor(1) as pool:
                pool.submit(vg.check_cancel).result()
        vg.check_cancel()

    def test_keyboard_interrupt_out_of_memory_and_disk_failure(self):
        with patch.object(vg, "_RAM_LIMIT", 1):
            for exc, expected in ((KeyboardInterrupt, KeyboardInterrupt), (MemoryError, ValueError)):
                with patch.object(volume_spectra, "decompose", side_effect=exc), self.assertRaises(expected):
                    calculate(wide(), SPEC, self.store)
                self.check_closed()
            with patch.object(vg.shutil, "disk_usage", return_value=SimpleNamespace(free=0)):
                with self.assertRaisesRegex(ValueError, "剩余空间不足"):
                    calculate(wide(), SPEC, self.store)
            with patch.object(vg.mmap, "mmap", side_effect=OSError("no space")):
                with self.assertRaisesRegex(ValueError, "临时文件"):
                    calculate(wide(), SPEC, self.store)
        self.assertEqual(len(self.maps), 2)
        self.assertEqual(len(self.handles), 3)
        self.check_closed()

    def test_limits_and_sparse_cartesian_blowup_rejected_before_allocation(self):
        header = ["h", "k", "l", "I"]
        cases = [(REC, text(header, ((i, i, i, 1) for i in range(2011))), "网格上限"),
                 (REC, text(header, ((i, i, i, 1) for i in range(4097))), "坐标过多"),
                 (LONG, text(["X", "Y", "Z", "nm", "I"], ((0, 1, 0, i+1, 1) for i in range(16385))), "坐标过多"),
                 (SPEC, text(["X", "Y", "Z", *WAVE], ((i, i, i%2, *WAVE) for i in range(256))), "网格上限")]
        with patch.object(vg, "_allocate", side_effect=AssertionError("unsafe allocation")):
            for p, source, issue in cases:
                with self.subTest(issue=issue), self.assertRaisesRegex(ValueError, issue):
                    calculate(source, p, self.store)
            with patch.object(vg, "MAX_INTENSITIES", 10), self.assertRaisesRegex(ValueError, "上限"):
                calculate(wide(), SPEC, self.store)
        self.check_closed()

    def test_reject_change_between_scans_and_abort_before_results(self):
        header = ["h", "k", "l", "I"]
        rows = [[x, y, z, 10+x+2*y+z] for x, y, z in HKL]
        primary, additional = text(header, rows[:24]), text(header, rows[24:])
        for changed in (asset(additional+b"\n", "block"), asset(additional, "block", '{"conditions":{"t":300}}')):
            linked = iter((asset(additional, "block"), changed))
            self.store.asset = lambda project, key: next(linked)
            with self.assertRaisesRegex(ValueError, "发生变化"):
                calculate(primary, dict(REC, blocks=["block"]), self.store)
        result = calculate(text(header, rows), REC, self.store)
        event = Event()
        with vg.cancellable(event):
            event.set()
            for function, args in ((va.reciprocal_files, (result,)), (volume_surface.mesh, (None, None, 1.)),
                                   (volume_rays.integrate, (None,)*7), (volume_spectra.nnls3, (None, None))):
                with self.subTest(function=function.__name__), self.assertRaises(vg.VolumeCancelled):
                    function(*args)


if __name__ == "__main__":
    unittest.main()
