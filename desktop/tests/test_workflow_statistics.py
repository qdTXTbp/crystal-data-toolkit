import csv
from copy import deepcopy
from hashlib import sha256
import json
from io import StringIO
from unittest import TestCase
from zipfile import ZipFile

import test_workflow_groups as helpers
import test_report_nodes as reports
from test_workflows import node, spec
from workbench import gemology, tutorial, workflows as wf


def graph(group_by="temperature_c"):
    graph = spec("raman", node("peaks", distance=1))
    graph.update(schema=2, output=[
        node("statistics", "peaks", group_by=group_by, window=[8, 12]),
        node("layout", "statistics", width=90),
        node("report", "layout", kind="comparison"),
        node("export", "report", formats=["html", "pdf", "docx", "tex"])])
    return graph


class WorkflowStatistics(TestCase):
    setUp = helpers.GroupTests.setUp
    curve = helpers.GroupTests.curve
    act = helpers.GroupTests.act
    begin = helpers.GroupTests.begin
    finish = helpers.GroupTests.finish
    restored = helpers.GroupTests.restored

    def save(self, raw):
        self.flow = wf.handle(self.db, dict(action="save", title="统计", spec=raw,
                                           base=self.flow["id"]))
        return self.flow

    def test_constrained_graph_versioning_and_dependencies(self):
        with self.assertRaisesRegex(ValueError, "连接"):
            self.act("statistics", self.begin())
        first = self.save(graph())
        old = first["spec"]
        self.assertEqual(wf.validate(old), old)
        second = self.save(graph("project"))
        self.assertEqual(second["version"], 2)
        for change, stale in [
            (lambda v: v["nodes"][1]["options"].update(distance=2),
             {"peaks", "statistics", "layout", "report", "export"}),
            (lambda v: v["output"][0]["options"].update(window=[9, 12]),
             {"statistics", "layout", "report", "export"}),
            (lambda v: v["output"][1]["options"].update(width=105), {"layout", "report", "export"}),
            (lambda v: v["output"][2]["options"].update(kind="experiment"), {"report", "export"})]:
            raw = deepcopy(old)
            change(raw)
            self.assertEqual(wf.affected(old, wf.validate(raw)), stale)
        for change in [
            lambda v: v[0]["options"].update(confirmed=True),
            lambda v: v[0]["options"].update(group_by="bad"),
            lambda v: v[0]["options"].update(window=None),
            lambda v: v[0]["options"].update(window=[10, 9]),
            lambda v: v[2]["options"].update(window=[0, 2]),
            lambda v: v[1].update({"from": "peaks"}),
            lambda v: v[0].update({"from": "quality"})]:
            raw = graph()
            change(raw["output"])
            with self.assertRaises(ValueError):
                wf.validate(raw)
        run = wf.handle(self.db, dict(action="start", project=self.p, template=first["id"], asset=self.a))
        with self.assertRaisesRegex(ValueError, "多样品任务"):
            self.act("statistics", single=run["id"])
        self.assertEqual(len(wf.validate(reports.recipe())["output"]), 3)

    def test_groups_review_invalidation_and_backup(self):
        self.save(graph())
        g = self.begin()
        empty = self.act("statistics", g, confirmed=True)
        self.assertEqual(empty["groups"][0]["未计入"], 2)
        g = self.finish(g)
        pending = self.act("statistics", g)
        self.assertEqual(pending["n"], 0)
        self.assertEqual(pending["rows"][0]["统计"], "未确认可比")
        for token in (None, empty["statistics_token"], pending["statistics_token"]):
            with self.assertRaisesRegex(ValueError, "重新执行统计"):
                self.act("summary", g, statistics_token=token, confirmed=True)
        with self.assertRaisesRegex(ValueError, "模板"):
            self.act("statistics", g, group_by="project")
        stats = self.act("statistics", g, confirmed=True)
        self.assertEqual(stats["n"], 2)
        self.assertIsNone(stats["mean"])
        values, = stats["groups"]
        self.assertTrue(values["分组"].startswith("温度 °C 0"))
        self.assertAlmostEqual(values["均值"], 10.5)
        self.assertAlmostEqual(values["中位数"], 10.5)
        self.assertAlmostEqual(values["样本标准差"], 2**-.5)
        self.assertEqual(values["计入序号"], "1,2")
        self.assertIn("结果 SHA-256", stats["rows"][0])
        self.restored()
        self.assertEqual(stats, self.act("statistics", g, confirmed=True))
        opts = dict(confirmed=True, statistics_token=stats["statistics_token"])
        report = self.act("summary", g, **opts)
        self.assertNotEqual(report["token"], opts["statistics_token"])
        with self.assertRaisesRegex(ValueError, "重新预览"):
            self.act("export", g, token=opts["statistics_token"], **opts)
        with self.assertRaisesRegex(ValueError, "重新执行统计"):
            self.act("export", g, confirmed=True, token=report["token"])
        with self.assertRaisesRegex(ValueError, "重新执行统计"):
            self.act("summary", self.finish(self.begin()), **opts)

    def test_grouped_reports_and_background_export(self):
        self.save(graph("project"))
        g = self.finish(self.begin())
        stats = self.act("statistics", g, confirmed=True)
        self.assertEqual(len(stats["groups"]), 2)
        self.assertIsNone(stats["groups"][0]["样本标准差"])
        opts = dict(confirmed=True, statistics_token=stats["statistics_token"])
        report = self.act("summary", g, **opts)
        job = self.act("export_start", g, token=report["token"], **opts)
        self.request = lambda action, **kw: self.act(action, **kw)
        result = reports.Reports.wait(self, job["job"])
        self.assertEqual(result["status"], "done", result)
        with ZipFile(result["result"]["path"]) as z:
            manifest = json.loads(z.read("workflow.json"))
            self.assertEqual(manifest["statistics"]["groups"], stats["groups"])
            self.assertEqual(manifest["statistics"]["statistics_token"], opts["statistics_token"])
            payload = z.read("workflow-statistics.csv")
            self.assertEqual(manifest["statistics_csv_sha256"], sha256(payload).hexdigest())
            rows = list(csv.DictReader(StringIO(payload.decode("utf-8-sig"))))
            self.assertEqual(rows[1]["计入序号"], "2")
            self.assertEqual(rows[0]["均值"], str(stats["groups"][0]["均值"]))
            self.assertIn("分组", z.read("batch-summary.csv").decode("utf-8-sig"))
            self.assertIn("分组描述统计", z.read("report.html").decode())
            self.assertIn("分组描述统计", z.read("report.tex").decode())
            self.assertTrue(z.read("report.pdf").startswith(b"%PDF"))
            self.assertTrue(z.read("report.docx").startswith(b"PK"))

    def test_fixed_fit_centers_are_not_independent_observations(self):
        inputs = [tutorial.create(self.db, "raman") for _ in range(2)]
        self.p, self.q = [item["project"] for item in inputs]
        self.a, self.b = [item["asset"] for item in inputs]
        raw = spec("raman", node("fit", lo=440, hi=490, max_peaks=1, shape="gaussian",
                                 background="linear", initial_peaks=[
                                     dict(center=464, height=95, fwhm=9, fixed=True)]))
        raw.update(schema=2, output=graph()["output"])
        raw["output"][0] = node("statistics", "fit", group_by="point", window=[460, 470])
        self.save(raw)
        stats = self.act("statistics", self.finish(self.begin()), confirmed=True)
        self.assertEqual(stats["n"], 0)
        self.assertEqual([r["统计"] for r in stats["rows"]], ["峰位已固定"] * 2)
        self.assertEqual(stats["rows"][0]["峰位"], 464)

    def test_cell_warning_retained_after_review(self):
        inputs = [tutorial.create(self.db, "xrd") for _ in range(2)]
        self.p, self.q = [item["project"] for item in inputs]
        self.a, self.b = [next(a["id"] for a in self.db.overview(p)["assets"] if a["kind"] == "structure")
                          for p in (self.p, self.q)]
        raw = spec("structure", node("cell"))
        raw.update(schema=2, output=graph()["output"])
        raw["output"][0] = node("statistics", "cell", group_by="all")
        self.save(raw)
        group = self.finish(self.begin())
        for item in group["items"]:
            if item["status"] == "review":
                self.act("review", group, item)
        group = self.finish(self.act("status", group))
        stats = self.act("statistics", group, confirmed=True)
        self.assertEqual(stats["completed"], 2)
        self.assertEqual(stats["measure"], "V_Å³")
        self.assertAlmostEqual(stats["rows"][0]["V_Å³"], 5.431**3)
        self.assertEqual(stats["n"], sum(not item["warnings"] for item in group["items"]))

    def test_missing_conditions_and_partial_window(self):
        self.save(graph("direction"))
        g = self.finish(self.begin())
        stats = self.act("statistics", g, confirmed=True)
        self.assertEqual(stats["n"], 0)
        self.assertEqual(stats["rows"][1]["统计"], "缺分组条件")
        raw = graph("all")
        raw["output"][0]["options"]["window"] = [-2, 12]
        self.save(raw)
        stats = self.act("statistics", self.finish(self.begin()), confirmed=True)
        self.assertEqual(stats["n"], 0)
        self.assertEqual(stats["rows"][0]["统计"], "未覆盖全窗")

    def test_gem_method_conflicts_within_groups_only(self):
        raw = spec("gem", node("gem"))
        raw.update(schema=2, output=graph()["output"])
        raw["output"][0] = node("statistics", "gem", group_by="direction", field="相对密度")
        self.save(raw)

        def gem(project, value, direction, method):
            data = gemology.snapshot({"相对密度": value, "密度测法": method, "测量方向": direction})
            return dict(project=project, asset=self.db.import_file(project, method+".json", "gem", data)["id"])
        items = [gem(self.p, 2.6, "X", "A"), gem(self.q, 2.7, "X", "B"), gem(self.q, 3., "Y", "C")]
        self.a = items[0]["asset"]
        stats = self.act("statistics", self.finish(self.act("start", items=items)), confirmed=True)
        self.assertEqual(stats["rows"][0]["统计"], "组内测法不一致")
        self.assertEqual(stats["n"], 1)
        self.assertIsNone(stats["groups"][0]["均值"])
        self.assertEqual(stats["groups"][1]["均值"], 3)
