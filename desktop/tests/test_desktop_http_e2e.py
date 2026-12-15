"""HTTP end-to-end checks against the current desktop server and synthetic inputs."""

import hashlib
import json
import math
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from urllib import error, parse, request
from zipfile import ZipFile


DESKTOP = Path(__file__).resolve().parents[1]
TOKEN = "synthetic-e2e-token"


class DesktopHttpEndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix=".e2e-", dir=Path(__file__).parent)
        cls.root = Path(cls.tmp.name).resolve()
        env = dict(os.environ, CRYSTAL_DATA_ROOT=str(cls.root),
                   CRYSTAL_PROJECT_DB=str(cls.root / "projects.sqlite3"),
                   CRYSTAL_DESKTOP_TOKEN=TOKEN)
        env["PYTHONPATH"] = str(DESKTOP)
        cls.proc = subprocess.Popen(
            [sys.executable, "-B", "server_main.py", "--port", "0", "--watch-parent"],
            cwd=DESKTOP, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        line = cls.proc.stdout.readline().strip()
        if not line.startswith("PORT "):
            rest = cls.proc.stdout.read()
            cls.proc.kill()
            cls.tmp.cleanup()
            raise RuntimeError("desktop server did not start: " + (line + "\n" + rest)[:1500])
        cls.base = "http://127.0.0.1:" + line.split()[1]

    @classmethod
    def tearDownClass(cls):
        try:
            if cls.proc.stdin:
                cls.proc.stdin.close()
            try:
                cls.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                cls.proc.kill()
                cls.proc.wait(timeout=10)
        finally:
            if cls.proc.stdout:
                cls.proc.stdout.close()
            cls.tmp.cleanup()

    @classmethod
    def call(cls, method, route, body=None, *, token=True, raw=False, timeout=180):
        headers = {}
        if token:
            headers["X-Crystal-Desktop"] = TOKEN
        data = None
        if body is not None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = request.Request(cls.base + route, data=data, headers=headers, method=method)
        try:
            with request.urlopen(req, timeout=timeout) as response:
                status, payload = response.status, response.read()
        except error.HTTPError as exc:
            try:
                status, payload = exc.code, exc.read()
            finally:
                exc.close()
        if raw:
            return status, payload
        try:
            return status, json.loads(payload.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return status, payload.decode("utf-8", "replace")

    @classmethod
    def ok(cls, method, route, body=None, **kwargs):
        status, payload = cls.call(method, route, body, **kwargs)
        if status != 200:
            raise AssertionError(f"{method} {route} -> HTTP {status}: {str(payload)[:1200]}")
        return payload

    @classmethod
    def error(cls, method, route, body=None):
        status, payload = cls.call(method, route, body)
        if status != 400 or not isinstance(payload, dict) or "error" not in payload:
            raise AssertionError(f"expected HTTP 400 error, got {status}: {payload}")
        return payload["error"]

    @classmethod
    def query(cls, route, **params):
        return route + "?" + parse.urlencode(params)

    def _spectra(self):
        paths = []
        for index in range(3):
            path = self.root / f"raman-synthetic-{index}.csv"
            rows = ["Raman shift,Intensity"]
            for x in range(200, 801, 2):
                y = (10 + .01 * (x - 200)
                     + (120 + index * 12) * math.exp(-((x - 464 - index) / 8) ** 2)
                     + 70 * math.exp(-((x - 610) / 12) ** 2))
                rows.append(f"{x},{y:.8f}")
            path.write_text("\n".join(rows) + "\n", encoding="utf-8")
            paths.append(path)
        return paths

    def test_01_import_analysis_publication_batch_archive(self):
        status, _ = self.call("GET", "/api/desktop/projects", token=False)
        self.assertEqual(status, 403)
        info = self.ok("GET", "/api/desktop/data")
        self.assertEqual(Path(info["path"]).resolve(), self.root)
        self.assertTrue(info["override"])

        name = "E2E合成样品"
        project = self.ok("POST", "/api/desktop/project/create", {"name": name})["id"]
        self.assertEqual(self.ok("GET", "/api/desktop/projects")["projects"][0]["id"], project)
        samples = self._spectra()
        checked = self.ok("POST", "/api/desktop/project/check",
                          {"path": str(samples[0]), "kind": "raman"})
        self.assertNotIn("error", checked)
        self.assertEqual(checked["quality"]["points"], 301)
        self.assertEqual(len(checked["rows"]), 20)

        invalid = self.root / "synthetic-missing.csv"
        invalid.write_text("Raman shift,Intensity\n200,10\n202,\n204,12\n", encoding="utf-8")
        issue = self.ok("POST", "/api/desktop/project/check",
                        {"path": str(invalid), "kind": "raman"})
        self.assertEqual(issue["issue"]["code"], "missing")
        self.assertEqual(issue["issue"]["line"], 3)
        self.assertTrue(issue["issue"]["hint"])
        exported_issue = self.ok("POST", "/api/desktop/project/issues",
                                 {"path": str(invalid), "kind": "raman",
                                  "sha256": issue["sha256"]})
        self.assertEqual(exported_issue["count"], 1)
        self.assertTrue(Path(exported_issue["path"]).is_file())

        mapping = checked["mapping"]
        imported = self.ok("POST", "/api/desktop/project/import", {
            "project": project, "kind": "raman", "paths": [str(p) for p in samples],
            "checked_path": str(samples[0]), "sha256": checked["sha256"],
            "mapping": mapping,
            "conditions": {"inline_test": True, "point": "P1", "intensity_unit": "a.u.",
                           "laser_nm": 532}})
        self.assertEqual(len(imported["added"]), 3)
        self.assertEqual(imported["errors"], [])
        asset = imported["added"][0]["id"]
        opened = self.ok("POST", "/api/desktop/project/open",
                         {"project": project, "asset": asset})
        self.assertEqual(hashlib.sha256(Path(opened["active"]).read_bytes()).hexdigest(),
                         checked["sha256"])
        status, png = self.call("GET", "/api/preview?w=500&h=320", raw=True)
        self.assertEqual(status, 200)
        self.assertTrue(png.startswith(b"\x89PNG"))

        source = self.ok("POST", "/api/desktop/project/source",
                         {"project": project, "asset": asset, "offset": 0})
        self.assertEqual(source["sha256"], checked["sha256"])
        self.assertGreater(len(source["rows"]), 0)
        self.assertEqual(source["rows"][0][0], 1)

        presets = self.ok("POST", "/api/desktop/project/presets", {
            "domain": "instrument", "title": "合成拉曼映射",
            "value": {"mapping": mapping}})
        self.assertTrue(any(item["title"] == "合成拉曼映射" and
                            item["value"]["mapping"] == mapping for item in presets["items"]))

        peaks = self.ok("POST", "/api/desktop/project/analyze",
                        {"project": project, "asset": asset, "operation": "peaks"})
        self.assertGreaterEqual(len(peaks["data"]["rows"]), 2)
        trace = peaks["params"]["provenance"]
        self.assertEqual(trace["inputs"][0]["sha256"], checked["sha256"])
        self.assertEqual(trace["inputs"][0]["conditions"]["laser_nm"], 532)
        repeated = self.ok("POST", "/api/desktop/project/analyze", {
            "project": project, "asset": asset, "operation": "peaks", "parent": peaks["id"]})
        again = repeated["params"]["provenance"]
        self.assertEqual(again["version"], 2)
        self.assertEqual(again["parent"], peaks["id"])
        self.assertEqual(again["output_sha256"], trace["output_sha256"])

        fit = self.ok("POST", "/api/desktop/project/analyze", {
            "project": project, "asset": asset, "operation": "fit",
            "options": {"lo": 435, "hi": 505, "max_peaks": 1}})
        self.assertEqual(len(fit["data"]["rows"]), 1)
        self.assertGreater(len(fit["data"]["residual"]["x"]), 10)
        fitsource = self.ok("POST", "/api/desktop/project/fit-source", {
            "project": project, "asset": asset, "channel": 0})
        self.assertEqual(len(fitsource["samples"]), 301)
        self.assertIn("拉曼", fitsource["axis"])
        baselines = self.ok("POST", "/api/desktop/project/analyze", {
            "project": project, "asset": asset, "operation": "baselines",
            "parent": peaks["id"], "options": {}})
        self.assertGreaterEqual(baselines["data"]["baseline_counts"]["linear"], 2)

        got = self.ok("GET", self.query("/api/desktop/project/result",
                                         id=project, result=peaks["id"]))
        self.assertEqual(got["asset"], asset)
        self.assertEqual(got["label"], "找峰")

        csv_out = self.ok("GET", self.query("/api/desktop/project/csv",
                                             id=project, result=peaks["id"]))
        json_out = self.ok("GET", self.query("/api/desktop/project/json",
                                              id=project, result=peaks["id"]))
        self.assertTrue(Path(csv_out["path"]).is_file())
        self.assertEqual(json.loads(Path(json_out["path"]).read_text(encoding="utf-8"))["id"],
                         peaks["id"])
        report = self.ok("GET", self.query("/api/desktop/project/report", id=project))
        self.assertIn("SHA-256", Path(report["path"]).read_text(encoding="utf-8"))

        status, publication_png = self.call("GET", self.query(
            "/api/desktop/project/publication", id=project, result=peaks["id"],
            preview=1, width=85, dpi=300), raw=True)
        self.assertEqual(status, 200)
        self.assertTrue(publication_png.startswith(b"\x89PNG"))
        publication = self.ok("GET", self.query(
            "/api/desktop/project/publication", id=project, result=peaks["id"]))
        with ZipFile(publication["path"]) as package:
            names = set(package.namelist())
            self.assertTrue({"figure.png", "figure.svg", "figure.pdf", "report.html",
                             "caption.txt", "record.json", "manifest.json"} <= names)
            manifest = json.loads(package.read("manifest.json"))
            self.assertEqual(manifest["result"], peaks["id"])
            self.assertEqual(manifest["inputs"][0]["sha256"], checked["sha256"])
            self.assertIsNone(package.testzip())

        history = self.ok("POST", "/api/desktop/project/outputs",
                          {"action": "list", "project": project})
        kinds = {item["kind"] for item in history["items"]}
        self.assertTrue({"csv", "json", "publication", "report"} <= kinds)
        pub_item = next(item for item in history["items"] if item["kind"] == "publication")
        verified = self.ok("POST", "/api/desktop/project/outputs", {
            "action": "verify", "project": project, "output": pub_item["id"],
            "result": peaks["id"]})
        self.assertEqual(verified["status"], "verified")
        self.assertTrue(verified.get("image"))

        batch_route = "/api/desktop/project/batch"
        template = self.ok("POST", batch_route, {
            "action": "save", "project": project, "title": "合成找峰模板",
            "result": peaks["id"], "publication": {"width": 85, "dpi": 300}})
        preview = self.ok("POST", batch_route, {
            "action": "preview", "project": project, "template": template["id"]})
        ids = [item["id"] for item in imported["added"]]
        self.assertTrue(all(not item["reason"] for item in preview["items"] if item["id"] in ids))
        job = self.ok("POST", batch_route, {
            "action": "create", "project": project, "template": template["id"], "assets": ids})
        state = job
        for _ in range(10):
            state = self.ok("POST", batch_route, {
                "action": "step", "project": project, "job": job["id"]})
            if not any(item["status"] == "pending" for item in state["items"]):
                break
        self.assertTrue(all(item["status"] == "done" for item in state["items"]))
        exported = self.ok("POST", batch_route, {
            "action": "export", "project": project, "job": job["id"]})
        self.assertEqual(exported["exported"], 3)
        self.assertEqual(exported["skipped"], 0)
        self.assertTrue(Path(exported["path"]).is_file())

        archive_route = "/api/desktop/project/archive"
        backup = self.ok("POST", archive_route, {"action": "backup"})
        restored = self.ok("POST", archive_route, {"action": "restore", "path": backup["path"]})
        self.assertEqual(backup["counts"], restored["counts"])
        self.assertTrue((Path(restored["path"]) / "项目" / "projects.sqlite3").is_file())
        diagnostics = self.ok("POST", archive_route, {"action": "diagnostics"})
        diagnostic_text = Path(diagnostics["path"]).read_text(encoding="utf-8")
        self.assertNotIn(name, diagnostic_text)
        self.assertNotIn(str(self.root), diagnostic_text)

    def test_02_xrd_tutorial_and_explicit_difference(self):
        guide = self.ok("POST", "/api/desktop/project/tutorial",
                        {"kind": "xrd", "action": "create"})
        project = guide["project"]
        compare_id = guide["result"]
        crystal = guide["asset"]
        self.assertEqual((guide["kind"], guide["step"], guide["exported"]),
                         ("xrd", 1, False))
        resumed = self.ok("POST", "/api/desktop/project/tutorial",
                          {"kind": "xrd", "action": "start"})
        self.assertEqual(resumed["project"], project)
        for step in (2, 3):
            changed = self.ok("POST", "/api/desktop/project/tutorial",
                              {"kind": "xrd", "action": "step", "project": project,
                               "step": step})
            self.assertEqual(changed["step"], step)
        self.error("POST", "/api/desktop/project/tutorial",
                   {"kind": "xrd", "action": "step", "project": project, "step": 4})
        overview = self.ok("GET", self.query("/api/desktop/project", id=project))
        self.assertEqual(overview["tutorial"]["step"], 3)
        self.assertFalse(overview["tutorial"]["exported"])

        cell = self.ok("POST", "/api/desktop/project/analyze", {
            "project": project, "asset": crystal, "operation": "cell"})
        sites = self.ok("POST", "/api/desktop/project/analyze", {
            "project": project, "asset": crystal, "operation": "sites"})
        self.assertTrue(cell["data"]["rows"][0]["V_Å³"] > 0)
        self.assertGreaterEqual(len(sites["data"]["rows"]), 1)

        compare = self.ok("GET", self.query("/api/desktop/project/result",
                                             id=project, result=compare_id))
        self.assertEqual(compare["operation"], "compare")
        self.assertIn("alignment_shift", compare["params"])
        self.assertIn("alignment_scale", compare["params"])
        self.assertGreater(compare["data"]["metrics"]["r"], .9)

        # A preview must not mark the tutorial as exported.
        status, _ = self.call("GET", self.query(
            "/api/desktop/project/publication", id=project, result=compare_id,
            preview=1), raw=True)
        self.assertEqual(status, 200)
        overview = self.ok("GET", self.query("/api/desktop/project", id=project))
        self.assertFalse(overview["tutorial"]["exported"])

        before = len(overview["results"])
        self.error("POST", "/api/desktop/project/analyze", {
            "project": project, "asset": crystal, "parent": compare_id,
            "operation": "difference", "options": {}})
        overview = self.ok("GET", self.query("/api/desktop/project", id=project))
        self.assertEqual(len(overview["results"]), before)

        options = {"grid": "uniform", "grid_step": .05, "scale_mode": "least_squares",
                   "background": "linear_endpoints"}
        diff = self.ok("POST", "/api/desktop/project/analyze", {
            "project": project, "asset": crystal, "parent": compare_id,
            "operation": "difference", "options": options})
        self.assertEqual(diff["operation"], "difference")
        self.assertEqual(diff["data"]["difference"]["source_result"], compare_id)
        self.assertEqual(diff["params"]["provenance"]["parent_method"], "compare")
        self.assertIn("不是精修", diff["data"]["summary"])
        self.assertEqual(diff["data"]["residual"]["label"], "差值 · 实测 − 模拟")
        self.assertGreater(len(diff["data"]["rows"]), 0)

        replay = self.ok("POST", "/api/desktop/project/analyze", {
            "project": project, "asset": crystal, "parent": diff["id"],
            "operation": "difference", "options": {}})
        self.assertEqual(replay["params"]["provenance"]["parent"], diff["id"])
        self.assertEqual(replay["params"]["provenance"]["parent_method"], "difference")
        self.assertEqual(replay["data"]["difference"]["source_result"], compare_id)
        got = self.ok("GET", self.query("/api/desktop/project/result",
                                         id=project, result=diff["id"]))
        self.assertEqual(got["label"], "XRD 差值图")

        package = self.ok("GET", self.query(
            "/api/desktop/project/publication", id=project, result=diff["id"],
            width=85, dpi=300))
        with ZipFile(package["path"]) as archive:
            self.assertEqual(json.loads(archive.read("manifest.json"))["method"], "difference")
            caption = archive.read("caption.txt").decode("utf-8")
            self.assertIn("不是精修", caption)
            self.assertIn("grid", caption)
            self.assertIn("alignment_shift", caption)
        overview = self.ok("GET", self.query("/api/desktop/project", id=project))
        self.assertFalse(overview["tutorial"]["exported"])

        # Exporting the tutorial's own compare result marks the guide as exported.
        self.ok("GET", self.query(
            "/api/desktop/project/publication", id=project, result=compare_id))
        overview = self.ok("GET", self.query("/api/desktop/project", id=project))
        self.assertTrue(overview["tutorial"]["exported"])

    def test_03_gem_observations_statistics_and_absorption(self):
        guide = self.ok("POST", "/api/desktop/project/tutorial",
                        {"kind": "gem", "action": "start"})
        stats = guide.get("result")
        # start may resume an earlier gem guide created in another test; use its project.
        project = guide["project"]
        result = self.ok("GET", self.query("/api/desktop/project/result",
                                            id=project, result=stats))
        self.assertEqual(result["operation"], "contrast")
        row = result["data"]["statistics"][0]
        self.assertEqual(row["有效 n"], 3)
        self.assertAlmostEqual(row["均值"], 2.65, places=8)
        self.assertAlmostEqual(row["样本标准差"], .01, places=8)

        gem_project = self.ok("POST", "/api/desktop/project/create",
                              {"name": "E2E宝石观察"})["id"]
        observations = []
        for index, value in enumerate((2.65, 2.64, 2.66), 1):
            observed = self.ok("POST", "/api/desktop/project/observe", {
                "project": gem_project,
                "fields": {"观察者": "合成测试", "测点": "P1", "测次": str(index),
                           "相对密度": str(value), "密度测法": "模拟读数",
                           "备注": "合成数据，不用于鉴定"}})
            self.assertEqual(observed["operation"], "gem")
            observations.append(observed)
        catalog = self.ok("GET", "/api/desktop/project/catalog")
        self.assertTrue(any(item["id"] == observations[0]["asset"] for item in catalog["items"]))
        contrast = self.ok("POST", "/api/desktop/project/analyze", {
            "project": gem_project, "asset": observations[0]["asset"],
            "operation": "contrast",
            "options": {"items": [{"id": item["asset"], "project": gem_project}
                                    for item in observations], "field": "相对密度"}})
        stat = contrast["data"]["statistics"][0]
        self.assertEqual(stat["有效 n"], 3)
        self.assertAlmostEqual(stat["样本标准差"], .01, places=8)

        uv_path = self.root / "synthetic-uvvis.csv"
        uv_path.write_text("Wavelength (nm),Transmission (%)\n400,50\n500,10\n600,1\n",
                           encoding="utf-8")
        checked = self.ok("POST", "/api/desktop/project/check",
                          {"path": str(uv_path), "kind": "uvvis"})
        self.assertNotIn("error", checked)
        imported = self.ok("POST", "/api/desktop/project/import", {
            "project": gem_project, "kind": "uvvis", "paths": [str(uv_path)],
            "checked_path": str(uv_path), "sha256": checked["sha256"],
            "mapping": checked["mapping"], "conditions": {"intensity_unit": "%T"}})
        uv = imported["added"][0]["id"]
        absorption = self.ok("POST", "/api/desktop/project/analyze", {
            "project": gem_project, "asset": uv, "operation": "absorption",
            "options": {"unit": "percent"}})
        self.assertAlmostEqual(absorption["data"]["rows"][0]["absorbance"], .30103, places=5)
        self.assertAlmostEqual(absorption["data"]["rows"][1]["absorbance"], 1.0, places=6)


if __name__ == "__main__":
    unittest.main()
