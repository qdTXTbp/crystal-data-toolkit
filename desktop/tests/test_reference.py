"""Synthetic RRUFF package and CSV, isolated from the user's library."""
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from workbench.reference import evidence, legacy, pair, wavelength_status
from workbench.store import Projects


class Reference(unittest.TestCase):
    def test_pairing(self):
        cases = json.loads(Path(__file__).with_name("reference_pairs.json").read_text())
        self.assertEqual(len(cases), 6)
        for case in cases:
            with self.subTest(case=case["id"]):
                self.assertEqual(pair(case["obs"], case["ref"], case["tol"]),
                                 (case["pairs"], case["unmatched"]))

    def test_wavelength(self):
        self.assertEqual(wavelength_status(532, "532.0 nm"), "一致")
        self.assertEqual(wavelength_status(532, "785"), "不同")
        for label in ("", "532/785", "0.532 µm"):
            self.assertEqual(wavelength_status(532, label), "未知")
        self.assertEqual(wavelength_status(None, "532"), "未知")

    def test_local_index(self):
        def spectrum(*positions):
            return "\n".join(f"{x},{sum(max(0, 6-abs(x-p)) for p in positions)}"
                             for x in range(100, 301))

        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as root, \
                patch.object(legacy, "rruff_dir", return_value=root):
            db = Projects(Path(root) / "sample.sqlite3")
            project = db.create("synthetic")["id"]
            raw = ("X,Y\n" + spectrum(150, 205, 260)).encode()
            asset = db.import_file(project, "s.csv", "raman", raw, conditions={"laser_nm": 532})
            result = db.calculate(project, asset["id"], "peaks", {})
            request = dict(project=project, result=result["id"], query="test", tolerance=3)
            with self.assertRaisesRegex(ValueError, "数据包"):
                evidence(db, request)
            key = legacy.RRUFF_PACKAGES[0]["key"]
            with zipfile.ZipFile(legacy.rruff_zip_path(key), "w") as package:
                for rid, wave, positions in [("A", 785, [150]), ("B", 532, [152, 203])]:
                    package.writestr(rid+".txt", f"##NAMES=Test\n##RRUFFID={rid}\n"
                                     f"##RAMAN WAVELENGTH={wave} nm\n"+spectrum(*positions))
            from server import routes_desktop
            endpoint = routes_desktop.ROUTES["POST", "/api/desktop/project/reference"]
            with patch.object(routes_desktop, "store", return_value=db):
                reply = endpoint(request)
            self.assertEqual(reply["total"], 2)
            first, second = reply["candidates"]
            self.assertEqual(first["pairs"], [[150, 152], [205, 203]])
            self.assertEqual(first["unmatched"], [260])
            self.assertEqual(first["condition"], "一致")
            self.assertEqual(second["condition"], "不同")
            self.assertEqual(evidence(db, dict(request, query="B"))["candidates"], [first])
            self.assertEqual(evidence(db, dict(request, query="missing"))["total"], 0)
            fit = db.calculate(project, asset["id"], "fit",
                               dict(lo=180, hi=230, max_peaks=1, shape="gaussian"))
            window = evidence(db, dict(request, result=fit["id"]))
            self.assertEqual(window["window"], [180, 230])
            self.assertEqual(window["total"], 1)
            self.assertEqual(window["candidates"][0]["reference_count"], 1)
            self.assertEqual(window["candidates"][0]["pairs"][0][1], 203)
            for t in [0, 51, float("nan")]:
                with self.assertRaises(ValueError):
                    evidence(db, dict(request, tolerance=t))
            ir = db.import_file(project, "s.csv", "ir", raw)
            other = db.calculate(project, ir["id"], "peaks", {})
            with self.assertRaisesRegex(ValueError, "拉曼"):
                evidence(db, dict(request, result=other["id"]))
