"""Synthetic-only evidence for the range and version contract. No installed library or picker."""
import csv
from hashlib import sha256
from io import StringIO
import json
import math
import os
from pathlib import Path
import tempfile
from threading import Event, Thread
import unittest
from unittest.mock import patch
from uuid import uuid4
import xml.etree.ElementTree as ET

from core import settings
from workbench import analysis, batches, outputs, spectrum_jobs as jobs, spectrum_output
from workbench import spectrum_workspace as workspace
from workbench.store import Projects, pack


PATH = "/api/desktop/spectroscopy/workspace"


def gaussian(x, center, w=14):
    return math.exp(-4 * math.log(2) * ((x - center) / w) ** 2)


def five(x, shift=0):
    return sum(amp * gaussian(x, center + shift) for center, amp in
               ((340, 5), (450, 12), (550, 8), (660, 5), (760, 6)))


def synthetic(shift=0, reverse=False):
    grid = range(800, 299, -1) if reverse else range(300, 801)
    return ("Wavelength (nm),A (counts),B (counts)\n" +
            "".join(f"{x},{2+five(x, shift)},{3+five(x, shift+10)}\n" for x in grid)).encode()


def recipe(response):
    return {k: response[k] for k in ("range", "options", "review_sha256")}


def curves(result):
    return {c["role"]: c for c in result["series"]}


class WorkspaceCase(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(dir=Path(__file__).parent)))
        self.db = Projects(self.root / "临时合成.sqlite3")
        self.enterContext(patch.dict(os.environ, CRYSTAL_DATA_ROOT=str(self.root),
                                     CRYSTAL_PROJECT_DB=str(self.db.path), CRYSTAL_DESKTOP_LANG="zh"))
        self.enterContext(patch.object(settings, "_settings_path", return_value=str(self.root / "合成.ini")))
        from server import routes_desktop as routes
        self.enterContext(patch.object(routes, "store", return_value=self.db))
        self.enterContext(patch.object(routes.settings, "data_root", return_value=self.root))
        self.routes = routes
        self.project = self.db.create("甲·合成")["id"]
        self.original = synthetic()
        self.asset = self.db.import_file(self.project, "甲.csv", "uvvis", self.original)["id"]
        self.raw = self.call("read")
        self.source = self.raw["source"]

    def call(self, action, **kw):
        owner = dict(project=self.project, asset=self.asset, request_id=uuid4().hex)
        body = {**owner, "action": action, **kw}
        result = self.routes.ROUTES["POST", PATH](body)
        for key in owner:
            self.assertEqual(result[key], body[key])
        return json.loads(pack(result))  # Native JSON wire types, including strict non-finite rejection.

    def preview(self, operation, limits, options=None, **kw):
        return self.call("preview", operation=operation, range=limits, options=options or {},
                         **{"source": self.source, **kw})

    def archive(self, trial, **kw):
        body = {k: trial[k] for k in ("source", "operation", "range", "options", "preparation",
                                      "review_sha256") if k in trial}
        return self.call("archive", **{**body, **kw})

    def export(self, trial, fmt, **kw):
        body = dict(source=trial["source"], result=trial.get("result"), range=trial["range"], format=fmt)
        return self.call("export", **{**body, **kw})


class Workspace(WorkspaceCase):
    def test_acknowledgement_loss_does_not_duplicate_parent_or_result(self):
        prep = self.preview("preprocess", [385,625], dict(normalize="max"))
        trial = self.preview("peaks", [405,607], preparation=recipe(prep))
        token = trial["request_id"]
        first = self.archive(trial, submission_id=token)
        again = self.archive(trial, submission_id=token)
        self.assertTrue(again["reused"])
        for key in ("result", "version", "output_sha256", "review_sha256", "rows", "series", "range"):
            self.assertEqual(first[key], again[key], key)
        self.assertEqual(len(self.db.overview(self.project)["results"]), 2)
        self.assertNotEqual(first["request_id"],again["request_id"])
        self.assertEqual(first["source"]["parent"],again["source"]["parent"])
        different = self.preview("peaks",[415,590])
        with self.assertRaisesRegex(ValueError, "提交标识"):
            self.archive(different, submission_id=token)
        self.assertEqual(len(self.db.overview(self.project)["results"]), 2)
        # A separate, explicitly applied preview may create a new version.
        later = self.archive(trial, submission_id="new-review")
        self.assertNotEqual(later["result"], first["result"])
        self.assertEqual(len(self.db.overview(self.project)["results"]), 4)
        self.assertEqual(self.db.asset(self.project,self.asset)["content"],self.original)

    def test_retry_revalidates_stored_results(self):
        trial = self.preview("peaks",[400,650])
        receipt = self.archive(trial,submission_id="reviewed")
        with self.db.connect() as conn:
            conn.execute("UPDATE results SET data=json_set(data,'$.summary','modified') WHERE id=?",
                         (receipt["result"],))
        with self.assertRaisesRegex(ValueError, "校验"):
            self.archive(trial,submission_id="reviewed")
        self.assertEqual(len(self.db.overview(self.project)["results"]),1)

    def test_two_samples_twenty_switches_separate_channels_and_only_two_archived(self):
        second = self.db.create("乙·合成")["id"]
        other = self.db.import_file(second, "甲.csv", "uvvis", synthetic(20, True))["id"]
        untouched = self.db.import_file(self.project, "第三份.csv", "uvvis", synthetic(30))["id"]
        self.assertEqual(self.source["x_unit"], "nm")
        self.assertEqual(self.source["y_unit"], "counts")
        selected = {}
        for i in range(20):
            project, asset = (self.project, self.asset) if i % 2 == 0 else (second, other)
            raw = self.call("read", project=project, asset=asset, channel=i % 2)
            identity = raw["source"]
            self.assertEqual(identity["direction"], "descending" if i % 2 else "ascending")
            trace = raw["series"][0]
            self.assertEqual(trace["x"], list(range(300, 801)))
            self.assertEqual(trace["x"][trace["y"].index(max(trace["y"]))], 480 if i % 2 else 450)
            selected[project] = asset, identity
        for project, (asset, identity) in selected.items():
            trial = self.preview("peaks", [400, 600], source=identity, project=project, asset=asset)
            self.assertEqual([v["x"] for v in trial["rows"]], [450, 550] if project == self.project else [480, 580])
            self.archive(trial, project=project, asset=asset)
        with self.db.connect() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM results").fetchone()[0], 2)
            self.assertFalse(conn.execute("SELECT 1 FROM results WHERE asset=?", (untouched,)).fetchone())
        with self.assertRaises(ValueError):
            self.preview("peaks", [400, 600], project=second, asset=other)

    def test_five_peak_interval_native_csv_svg_and_fit(self):
        trial = self.preview("peaks", [400, 600])
        self.assertEqual([v["x"] for v in trial["rows"]], [450, 550])
        self.assertEqual(trial["points"], 201)
        self.assertFalse(self.db.overview(self.project)["results"])
        record = self.archive(trial)
        restored = self.call("restore", result=record["result"])
        self.assertFalse(restored["legacy"])
        self.assertEqual(restored["series"], trial["series"])
        self.assertEqual(restored["rows"], trial["rows"])
        saved = self.db.result(self.project, record["result"])
        self.assertEqual(saved["params"]["workspace"]["range"], [400, 600])
        self.assertEqual(saved["params"]["provenance"]["output_sha256"], record["output_sha256"])
        self.assertFalse(spectrum_output.desktop_view(saved)["data"]["warnings"])
        for fmt in ("csv", "svg"):
            output = self.export(record, fmt)
            path = Path(output["path"])
            self.assertEqual(output["sampled_range"], [400, 600])
            self.assertEqual(output["peak_positions"], [450, 550])
            self.assertEqual(output["points"], 201)
            self.assertEqual(outputs.inspect(self.db, self.project, output["output"], path.parent,
                                             record["result"])["status"], "verified")
            self.assertEqual(output["sha256"], sha256(path.read_bytes()).hexdigest())
            if fmt == "csv":
                head, *rows = csv.reader(StringIO(path.read_text(encoding="utf-8-sig")))
                self.assertEqual(head[0], "波长 (nm)")
                self.assertEqual(len(rows), 201)
                self.assertEqual([float(row[0]) for row in rows], list(range(400, 601)))
                meta = json.loads(rows[0][-1])
                _, xs, series = analysis.parse_curve(path.read_bytes()).values()
                self.assertEqual(len(series), 1)
                self.assertEqual(xs, trial["series"][0]["x"])
                self.assertEqual(series[0][1], trial["series"][0]["y"])
            else:
                svg = ET.parse(path)
                meta = json.loads(svg.find("{*}metadata").text)
                chart = svg.find(".//{*}svg")
                self.assertEqual([float(chart.get("viewBox").split()[i]) for i in (0, 2)], [400, 200])
                pairs = svg.find(".//{*}polyline").get("points").split()
                self.assertEqual([float(p.split(",")[0]) for p in pairs], list(range(400, 601)))
                self.assertEqual([float(p.split(",")[1]) for p in pairs], trial["series"][0]["y"])
            self.assertEqual(meta["source"]["sha256"], sha256(self.original).hexdigest())
            self.assertEqual(meta["result"], record["result"])
            self.assertEqual(meta["range"], [400, 600])
            self.assertEqual(meta["params_sha256"], saved["params"]["workspace"]["params_sha256"])
            self.assertEqual(meta["options_sha256"], workspace.digest(trial["options"]))
            self.assertNotIn(str(self.root), pack(meta))
        result = self.preview("fit", [420, 490], dict(shape="gaussian", max_peaks=1))
        self.assertAlmostEqual(result["rows"][0]["center"], 450, places=5)
        self.assertAlmostEqual(result["rows"][0]["fwhm"], 14, places=4)
        self.assertEqual(result["fit_diagnostics"]["n"], 71)
        self.assertIn("收敛", result["metrics"])
        traces = curves(result)
        self.assertEqual(set(traces), {"input", "fit", "baseline", "component", "residual"})
        for c in traces.values():
            self.assertEqual(c["x"], list(range(420, 491)))
        for i, expected in enumerate(traces["input"]["y"]):
            total = traces["baseline"]["y"][i] + traces["component"]["y"][i]
            self.assertAlmostEqual(total, traces["fit"]["y"][i], places=9)
            self.assertAlmostEqual(total + traces["residual"]["y"][i], expected, places=9)
        self.assertEqual(sha256(self.db.asset(self.project, self.asset)["content"]).hexdigest(),
                         sha256(self.original).hexdigest())

    def test_manual_anchors_apply_draft_atomic_commit_and_cache(self):
        options = dict(baseline="anchors", anchors=[[400, 2], [510, 2], [600, 2]],
                       smooth="sg", window=5, normalize="max", spikes="none")
        with patch.object(jobs, "_compute", wraps=jobs._compute) as engine:
            prep = self.preview("preprocess", [400, 600], options)
            signals = curves(prep)
            self.assertEqual(signals["baseline"]["y"], [2] * 201)
            self.assertEqual(signals["processed"]["unit"], "1")
            self.assertEqual(signals["difference"]["unit"], "counts")
            self.assertAlmostEqual(max(signals["processed"]["y"]), 1)
            for _ in range(3):
                self.assertEqual(self.preview("preprocess", [400, 600], options)["review_sha256"],
                                 prep["review_sha256"])
            self.assertEqual(engine.call_count, 1)
            peaks = self.preview("peaks", [420, 490], preparation=recipe(prep))
            self.assertEqual(peaks["series"][0]["y"], signals["processed"]["y"][20:91])
            self.assertEqual(peaks["input_unit"], "1")
            self.assertFalse(self.db.overview(self.project)["results"])
            item = self.archive(peaks)
            self.assertEqual(engine.call_count, 2)
        parent = item["source"]["parent"]
        self.assertTrue(parent)
        self.assertEqual(item["source"]["parent_version"], 1)
        self.assertEqual(len(self.db.overview(self.project)["results"]), 2)
        direct = self.call("read", parent=parent)
        self.assertEqual(direct["source"], item["source"])
        self.assertEqual(direct["series"][0]["y"], signals["processed"]["y"])
        restored = self.call("restore", result=item["result"])
        self.assertEqual(restored["rows"], peaks["rows"])
        self.assertEqual(restored["source"], direct["source"])
        self.assertEqual(self.call("restore", result=parent)["series"], prep["series"])
        seed = dict(center=450, height=1, fwhm=13, fixed=True, bounds={"height": [.5, 1.5]})
        fit = self.preview("fit", [420, 490], dict(shape="gaussian", initial_peaks=[seed],
                                                  background="none"), source=direct["source"])
        self.assertEqual(fit["rows"][0]["center"], 450)
        self.assertEqual(fit["series"][0]["y"], peaks["series"][0]["y"])
        record = self.archive(fit)
        self.assertEqual(record["source"]["parent"], parent)
        self.assertEqual(len(self.db.overview(self.project)["results"]), 3)
        self.assertEqual(self.db.result(self.project, record["result"])["params"]["preparation"]["anchors"],
                         options["anchors"])
        with self.assertRaisesRegex(ValueError, "工作区"):
            self.routes.project_analyze(dict(project=self.project, asset=self.asset,
                                             operation="fit", parent=record["result"]))
        with self.assertRaisesRegex(ValueError, "工作区"):
            batches.save(self.db, dict(project=self.project, result=item["result"], title="禁止缩小区间后整谱重算"))


    def test_reject_mismatches_range_constraints_and_stale_draft(self):
        for field, value in dict(project="foo", asset="bar", channel=True, channel_name="C", kind="ir",
                                 sha256="0"*64, x_unit="μm", y_unit="abs", axis="wrong",
                                 direction="descending", algorithm="0", parent_version=1).items():
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.preview("peaks", [400, 600], source={**self.source, field: value})
        for limits in ([400], [600, 400], [299, 600], [400, 802], [420, 420], [True, 490], [400, math.nan],
                       [400, 408], None):
            with self.subTest(limits=limits), self.assertRaises(ValueError):
                self.preview("peaks", limits)
        for options in (dict(distance=True), dict(baseline="invalid"), dict(threshold="7"),
                        dict(channel=1), dict(lo=400), dict(ignored_option=42)):
            with self.subTest(options=options), self.assertRaises(ValueError):
                self.preview("peaks", [400, 600], options)
        for anchors in ([[400, 2]], [[410, 2], [600, 2]], [[400, 2], [400, 2]],
                        [[400, 2], [600, math.nan]], [[390, 2], [600, 2]]):
            with self.subTest(anchors=anchors), self.assertRaises(ValueError):
                self.preview("preprocess", [400, 600], dict(baseline="anchors", anchors=anchors))
        trial = self.preview("peaks", [400, 600])
        with self.assertRaises(ValueError):
            self.archive(trial, options=dict(threshold=6))
        with self.assertRaises(ValueError):
            self.archive(trial, range=[401, 600])
        with self.assertRaises(ValueError):
            self.archive(trial, review_sha256="0"*64)
        with self.assertRaises(ValueError):
            self.call("archive", source=self.source, operation="peaks", range=[400, 600])
        prep = self.preview("preprocess", [400, 600])
        for bad in (dict(recipe(prep), range=[410, 600]), dict(recipe(prep), options={"normalize": "max"}),
                    dict(recipe(prep), review_sha256="0"*64)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.preview("peaks", [420, 490], preparation=bad)
        with self.assertRaisesRegex(ValueError, "再次扣底"):
            self.preview("peaks", [420, 490], dict(baseline="linear"), preparation=recipe(prep))
        self.assertFalse(self.db.overview(self.project)["results"])
        item = self.archive(trial, request_id="already-archived")
        with self.assertRaisesRegex(ValueError, "已.*归档"):
            self.archive(trial, request_id="already-archived")
        with self.assertRaises(ValueError):
            self.export(item, "csv", range=[390, 600])
        with self.assertRaises(ValueError):
            self.export(item, "csv", path=str(self.root / "forbidden.csv"))
        self.assertEqual(len(self.db.overview(self.project)["results"]), 1)
        with self.db.connect() as conn:
            conn.execute("UPDATE assets SET content=? WHERE id=?", (self.original + b"0", self.asset))
        with self.assertRaisesRegex(ValueError, "校验"):
            self.call("restore", result=item["result"])
        with self.assertRaisesRegex(ValueError, "校验"):
            self.call("read")

    def test_tampered_parent_and_channel_rejected(self):
        prep = self.archive(self.preview("preprocess", [385, 625], dict(normalize="max")))
        parent = prep["result"]
        scan = self.call("read", parent=parent)
        with self.assertRaisesRegex(ValueError, "通道"):
            self.call("read", parent=parent, channel=1)
        peaks = self.archive(self.preview("peaks", [400, 600], source=scan["source"]))
        with self.assertRaisesRegex(ValueError, "预处理"):
            self.call("read", parent=peaks["result"])
        with self.assertRaises(ValueError):
            self.export(peaks, "csv", source=self.source)
        with self.db.connect() as conn:
            conn.execute("UPDATE results SET params=json_set(params,'$.normalize','area') WHERE id=?", (parent,))
        for action, args in (("read", dict(parent=parent)), ("restore", dict(result=peaks["result"]))):
            with self.subTest(action=action), self.assertRaisesRegex(ValueError, "校验"):
                self.call(action, **args)

    def test_second_insert_failure_rolls_back_both_records(self):
        prep = self.preview("preprocess", [380, 630])
        trial = self.preview("peaks", [400, 600], preparation=recipe(prep))
        insert = self.db.insert_result

        def fail(db, record, params):
            if record["operation"] == "peaks":
                raise OSError("模拟第二份记录写入失败")
            insert(db, record, params)

        with patch.object(self.db, "insert_result", side_effect=fail), self.assertRaises(OSError):
            self.archive(trial)
        self.assertFalse(self.db.overview(self.project)["results"])
        saved = self.archive(trial)
        self.assertEqual(saved["version"], 1)
        self.assertEqual(saved["source"]["parent_version"], 1)

    def test_v51_parent_archive_and_inline_legacy_restore(self):
        origin = self.db.calculate(self.project, self.asset, "preprocess",
                                   dict(baseline="linear", smooth="mean", window=5))
        parent = self.call("read", parent=origin["id"])
        self.assertEqual(len(parent["series"][0]["x"]), 501)
        self.assertTrue(self.call("restore", result=origin["id"])["legacy"])
        previous = self.db.calculate(self.project, self.asset, "peaks", {}, origin["id"])
        self.assertEqual(self.call("restore", result=previous["id"])["source"], parent["source"])
        inline = self.db.calculate(self.project, self.asset, "peaks", dict(preparation={"normalize": "max"}))
        restored = self.call("restore", result=inline["id"])
        self.assertTrue(restored["read_only"])
        self.assertEqual(restored["input_unit"], "1")
        with self.assertRaises(ValueError):
            self.preview("peaks", [400, 600], source=restored["source"])
        with patch.object(analysis, "spectrum_operation", side_effect=AssertionError("no replay")):
            self.assertEqual(self.call("restore", result=previous["id"])["rows"], previous["data"]["rows"])
        new = self.archive(self.preview("peaks", [400, 600], source=parent["source"]))
        self.assertEqual(new["source"]["parent"], origin["id"])
        self.assertEqual(self.db.result(self.project, origin["id"]), origin)

    def test_fractional_range_resampling_and_exact_svg_axis(self):
        result = self.preview("fit", [420.25, 489.75], dict(shape="gaussian", max_peaks=1))
        self.assertEqual(result["points"], 69)
        row = self.archive(result)
        out = self.export(row, "svg")
        self.assertEqual(out["range"], [420.25, 489.75])
        self.assertEqual(out["sampled_range"], [421, 489])
        svg = ET.parse(out["path"])
        self.assertEqual(float(svg.find(".//{*}svg").get("viewBox").split()[0]), 420.25)
        self.assertTrue(all(len(p.get("points").split()) == 69 for p in svg.findall(".//{*}polyline")))
        prep = self.preview("preprocess", [420.25, 489.75], dict(step=.5, normalize="area"))
        self.assertEqual(prep["source_points"], 69)
        self.assertEqual(prep["points"], 137)
        self.assertEqual(prep["output_unit"], "1/(nm)")
        self.assertEqual(curves(prep)["processed"]["x"], [421 + i*.5 for i in range(137)])
        with self.assertRaises(ValueError):
            self.preview("fit", [420, 480], preparation=recipe(prep))
        derivative = self.preview("preprocess", [420, 490], dict(derivative=1))
        with self.assertRaisesRegex(ValueError, "导数"):
            self.preview("peaks", [420, 490], preparation=recipe(derivative))

    def test_descending_chinese_note_and_error_columns(self):
        text = ("波长 (nm),甲,误差,备注\n" + "".join(
            f"{x},{gaussian(x,450)},{x/1000},行{x}\n" for x in range(600, 349, -1))).encode()
        item = self.db.import_file(self.project, "降序.csv", "uvvis", text,
                                   mapping=dict(y_columns=[2], error_columns={"2": 3}, note_columns=[4]))
        raw = self.call("read", asset=item["id"])
        self.assertEqual(raw["source"]["y_unit"], "")
        self.assertTrue(raw["warnings"])
        result = self.preview("peaks", [400, 520], source=raw["source"], asset=item["id"])
        row = result["rows"][0]
        self.assertEqual((row["x"], row["raw_y_error"], row["备注列4"]), (450, .45, "行450"))

    def test_xrd_peaks_and_no_generic_preprocessing(self):
        content = ("2theta,counts\n" + "".join(
            f"{x/10},{gaussian(x,300,12)}\n" for x in range(100, 601))).encode()
        item = self.db.import_file(self.project, "粉末.csv", "xrd", content)
        raw = self.call("read", asset=item["id"])
        self.assertEqual(raw["source"]["x_unit"], "°")
        trial = self.preview("peaks", [20, 40], source=raw["source"], asset=item["id"])
        self.assertEqual(trial["options"]["distance"], .15)
        self.assertEqual(trial["rows"][0]["x"], 30)
        self.assertEqual(self.export(raw, "csv", asset=item["id"], range=[20, 40])["points"], 201)
        with self.assertRaisesRegex(ValueError, "XRD"):
            self.preview("preprocess", [20, 40], source=raw["source"], asset=item["id"])


    def test_large_scan_and_unreduced_native_peaks(self):
        content = ("Raman shift (cm-1),counts\n" + "".join(
            f"{x},{10 if x==120002 else 1}\n" for x in range(150001, 0, -1))).encode()
        key = self.db.import_file(self.project, "长谱.csv", "raman", content)["id"]
        raw = self.call("read", asset=key)
        self.assertEqual(raw["points"], 150001)
        self.assertEqual(raw["source"]["x_unit"], "cm⁻¹")
        self.assertEqual(raw["source"]["direction"], "descending")
        with self.assertRaisesRegex(ValueError, "150,000"):
            self.preview("peaks", raw["range"], asset=key, source=raw["source"])
        trial = self.preview("peaks", [115000, 123000], asset=key, source=raw["source"])
        self.assertEqual(trial["points"], 8001)
        self.assertEqual(trial["rows"][0]["x"], 120002)
        item = self.archive(trial, asset=key)
        internal = self.db.result(self.project, item["result"])
        self.assertEqual(internal["data"]["series"][0]["native_points"], 8001)
        history = self.call("restore", result=item["result"], asset=key)
        self.assertEqual(history["series"], trial["series"])
        export = self.export(history, "csv", asset=key)
        self.assertEqual(len(Path(export["path"]).read_text(encoding="utf-8-sig").splitlines()), 8002)
        self.assertEqual(export["points"], 8001)

    def test_native_picker_cancel_no_write_then_versioned_delivery(self):
        from server import export_destination, export_prompt
        body = dict(project=self.project, asset=self.asset, action="export", format="svg",
                    request_id=uuid4().hex, source=self.source, range=[400, 600])
        self.assertIsNone(export_prompt.plan_for("POST", PATH, dict(body, action="preview")))
        self.assertTrue(export_prompt.plan_for("POST", PATH, body).name.endswith(".svg"))
        handler = self.routes.ROUTES["POST", PATH]
        with patch.object(export_prompt, "ask", return_value=None), self.assertRaises(export_destination.ExportCancelled):
            export_destination.run_interactive("POST", PATH, handler, body)
        self.assertFalse(outputs.history(self.db, self.project)["items"])
        selected = self.root / "用户确认的选区.svg"
        with patch.object(export_prompt, "ask", return_value=selected):
            delivered = export_destination.run_interactive("POST", PATH, handler, body)
            before = selected.read_bytes()
            with self.assertRaises(FileExistsError):
                export_destination.run_interactive("POST", PATH, handler, body)
        self.assertEqual(delivered["path"], str(selected))
        self.assertEqual(sha256(before).hexdigest(), delivered["sha256"])
        self.assertEqual(before, selected.read_bytes())
        self.assertEqual(export_destination.external_status(self.root, delivered["output"]), "present")
        history = outputs.history(self.db, self.project)["items"]
        self.assertEqual(len(history), 1)
        self.assertNotIn(selected.name, pack(history))
        self.assertTrue((self.root / "分析结果" / history[0]["filename"]).is_file())

    def test_cancel_in_worker_and_before_atomic_commit(self):
        for stage in ("_exchange", "committing"):
            ready, leave = Event(), Event()
            owner = jobs if stage == "_exchange" else jobs.Job
            original = getattr(owner, stage)
            target = uuid4().hex
            result, errors = [], []
            if stage == "committing":
                prep = self.preview("preprocess", [400, 600])
                trial = self.preview("fit", [420, 490], dict(shape="gaussian"), preparation=recipe(prep))

            def stop_here(*args, **kw):
                ready.set()
                self.assertTrue(leave.wait(20))
                return original(*args, **kw)

            def run():
                try:
                    result.append(self.preview("peaks", [401, 597], request_id=target) if stage == "_exchange" else
                                  self.archive(trial, request_id=target))
                except Exception as exc:
                    errors.append(exc)

            with patch.object(owner, stage, stop_here):
                thread = Thread(target=run)
                thread.start()
                try:
                    self.assertTrue(ready.wait(20))
                    self.assertEqual(self.call("status", target_id=target)["state"], "running")
                    wrong = self.call("cancel", target_id=target, project=uuid4().hex)
                    self.assertFalse(wrong["cancelled"])
                    self.assertTrue(self.call("cancel", target_id=target)["cancelled"])
                finally:
                    leave.set()
                    thread.join(20)
                self.assertFalse(thread.is_alive())
            self.assertFalse(errors, errors)
            self.assertTrue(result[0]["cancelled"])
            self.assertFalse(self.db.overview(self.project)["results"])
            self.assertEqual(self.call("status", target_id=target)["state"], "finished")
        self.assertEqual(self.preview("peaks", [400, 600])["points"], 201)


if __name__ == "__main__":
    unittest.main()
