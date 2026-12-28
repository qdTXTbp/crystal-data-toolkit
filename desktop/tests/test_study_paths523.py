"""Isolated negative controls for the study-path evidence reader, no app launch."""
import base64
import contextlib
from copy import deepcopy
from io import BytesIO, StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from PIL import Image

import verify_study_paths523 as audit


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf8")


def png(size):
    out = BytesIO()
    Image.new("RGB", size, "white").save(out, "PNG")
    return out.getvalue()


def sample_record():
    rows = [
        {"体色": "无色", "磷光": "蓝色", "频数": 3, "组内百分比 (%)": 75, "未测数": 1},
        {"体色": "无色", "磷光": "橙色", "频数": 1, "组内百分比 (%)": 25, "未测数": 1},
        {"体色": "浅黄", "磷光": "蓝色", "频数": 2, "组内百分比 (%)": 66.67, "未测数": 0},
        {"体色": "浅黄", "磷光": "橙色", "频数": 1, "组内百分比 (%)": 33.33, "未测数": 0},
        {"体色": "灰色", "磷光": "未测", "频数": 0, "组内百分比 (%)": None, "未测数": 2},
    ]
    op = "phosphorescence"
    data = dict(rows=rows, research=dict(operation=op, revision=1, papers=[5]))
    inputs = [dict(id="source", name="test.csv", sha256="a"*64)]
    trace = dict(inputs=inputs, version=1, method=op, parent=None, output_sha256=audit.packed(data))
    identity = ["id", "project", "source", op, "5.2.3", "time"]
    trace["record_sha256"] = audit.packed([identity, {"count": 1}, trace])
    record = dict(id="id", project="project", asset="source", operation=op, engine="5.2.3", created="time",
                  params=dict(count=1, provenance=trace), data=data)
    manifest = dict(result="id", project="project", inputs=inputs, version=1, parent=None,
                    method=op, engine="5.2.3")
    return manifest, record


class StudyControls(unittest.TestCase):
    def setUp(self):
        build = Path(__file__).resolve().parents[1] / "flutter_ui/build"
        build.mkdir(parents=True, exist_ok=True)
        self.tmp = TemporaryDirectory(dir=build, prefix="check-study-")
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name).resolve()

    def test_catalog_and_scripts_are_complete(self):
        catalog = audit.catalog()
        self.assertEqual(len(catalog), 25)
        for name, sample in [*catalog.items(), ("auto005", catalog["p005"])]:
            with self.subTest(case=name):
                self.assertTrue((audit.EXAMPLES / sample).is_file())
                steps = audit.load(audit.SCRIPTS / f"{name}.json")
                self.assertIn(sample.name, [f for step in steps for f in step.get("files", [])])
                self.assertEqual(sum(bool(row.get("cancelSave")) for row in steps), 1)
                self.assertEqual(steps[-1]["action"], ["tap", "确认保存"])

    def test_gestures_require_clicks_labels_and_screenshots(self):
        f = self.folder
        rows = [{"action": ["home", 12, 12]}, {"action": ["point", 2, 3], "expect": "目标"}]
        write(f / "steps.json", rows)
        (f / "complete").write_text("2")
        events = []
        for i, row in enumerate(rows):
            tag = f"{i:03d}"
            status = dict(id=tag, action=row["action"])
            write(f / f"{tag}.done", status)
            (f / f"{tag}.txt").write_text("目标", encoding="utf8")
            (f / f"{tag}.png").write_bytes(png((12, 12)))
            events.append(dict(status, fixture=None, step=i+1, ms=3*i))
            if i:
                events.append(dict(step=2, ms=4, tap=[2, 3]))
            events.append(dict(status, step=i+1, ms=3*i+2))
        events.append(dict(close="exit", step=2))

        def check():
            (f / "events.jsonl").write_text("\n".join(map(json.dumps, events)), encoding="utf8")
            return audit.verify_steps(f, rows)

        self.assertEqual(check()[1]["steps"], 2)
        events[3]["tap"] = [3, 2]
        self.assertRaisesRegex(audit.EvidenceError, "点击", check)
        events[3]["tap"] = [2, 3]
        (f / "001.txt").write_text("")
        self.assertRaisesRegex(audit.EvidenceError, "预期文字", check)
        (f / "001.txt").write_text("目标", encoding="utf8")
        (f / "001.png").write_bytes(png((10, 10)))
        self.assertRaisesRegex(audit.EvidenceError, "截图尺寸", check)

    def test_cancel_retry_requires_only_one_committed_output(self):
        f = self.folder
        name, revision = "test_abababab.zip", "ab"*32
        (f / "chosen").mkdir()
        (f / "chosen" / name).write_bytes(b"output")
        (f / "dialogs.jsonl").write_text((json.dumps(dict(dialog="save", folder=False, suggested=name)) + "\n")*2)
        plan = [{"action": ["tap", action]} for action in ("预览", "归档", "排版", "导出", "导出", "确认保存")]
        plan[3]["cancelSave"] = True
        events = [
            dict(operation="method", action="preview", step=1, count=2),
            dict(api="/api/desktop/project/analyze", operation="method", step=2),
            dict(kind="publication", action="preview", revision=revision, step=3),
            dict(kind="publication", action="choose", error="ExportCancelled", step=4),
            dict(kind="publication", action="choose", leaf=name, revision=revision, step=5),
            dict(kind="publication", action="save", revision=revision, sha256=audit.digest(b"output"), step=6),
        ]
        check = lambda: audit.verify_flow(f, plan, events, "method", 2)
        self.assertEqual(check()[0].name, name)
        events[3]["error"] = "UnexpectedError"
        self.assertRaisesRegex(audit.EvidenceError, "取消", check)
        events[3]["error"] = "ExportCancelled"
        events[-1]["revision"] = "cd"*32
        self.assertRaisesRegex(audit.EvidenceError, "版本摘要", check)
        events[-1]["revision"] = revision
        (f / "chosen" / "extra.zip").write_bytes(b"x")
        self.assertRaisesRegex(audit.EvidenceError, "不唯一", check)

    def test_stamp_binds_version_parameters_inputs_and_rows(self):
        m, d = sample_record()
        audit.verify_record(5, m, d)
        for path, value in ((("params", "count"), 2), (("asset",), "another"),
                            (("params", "provenance", "version"), 2), (("data", "rows", 0, "频数"), 2)):
            target = copy = deepcopy(d)
            for k in path[:-1]:
                target = target[k]
            target[path[-1]] = value
            self.assertRaises(audit.EvidenceError, audit.verify_record, 5, m, copy)

    def test_science_control_rejects_treating_missing_as_zero(self):
        _, d = sample_record()
        audit.checkpoint(5, None, d)
        d["data"]["rows"][-1]["组内百分比 (%)"] = 0
        self.assertRaisesRegex(audit.EvidenceError, "未测", audit.checkpoint, 5, None, d)

    def test_same_size_different_image_is_not_the_original(self):
        original = png((10, 8))
        photo = dict(width=10, height=8, image=base64.b64encode(original).decode(),
                     photo_sha256=audit.digest(original))
        record = dict(asset="photo", data=dict(sketch=dict(source=photo)))
        audit.verify_images(92, record, {"photo": original})
        other = BytesIO()
        Image.new("RGB", (10, 8), "black").save(other, "PNG")
        photo["image"] = base64.b64encode(other.getvalue()).decode()
        self.assertRaisesRegex(audit.EvidenceError, "像素", audit.verify_images,
                               92, record, {"photo": original})

    def test_package_hash_and_table_must_both_match(self):
        m, d = sample_record()
        files = dict.fromkeys(audit.CORE, b"file")
        files["record.json"] = json.dumps(d).encode()
        files["table.csv"] = "no,match\n1,2\n".encode()
        m["sha256"] = {k: audit.digest(v) for k, v in files.items()}

        def check():
            out = BytesIO()
            with ZipFile(out, "w") as z:
                z.writestr("manifest.json", json.dumps(m))
                for k, v in files.items():
                    z.writestr(k, v)
            with ZipFile(out) as z:
                audit.verify_package(z, 5)

        self.assertRaisesRegex(audit.EvidenceError, "导出表格", check)
        files["table.csv"] = b"new"
        self.assertRaisesRegex(audit.EvidenceError, "ZIP 成员摘要", check)

    def test_single_double_column_dimensions(self):
        for width, pixels, action in [(85, 1003, "单栏 85"), (180, 2125, "双栏 180")]:
            with self.subTest(width=width):
                manifest = dict(style=dict(width=width, dpi=300), rendering=dict(png_pixels=[pixels, 300]))
                buf = BytesIO()
                with ZipFile(buf, "w") as z:
                    z.writestr("figure.png", png((pixels, 300)))
                    z.writestr("figure.svg", f'<svg width="{width * 72/25.4}pt" height="72pt">')
                    z.writestr("figure.pdf", f'/MediaBox [0 0 {width * 72/25.4} 72]')
                with ZipFile(buf) as z:
                    plan = [{"action": ["tap", action]}]
                    self.assertEqual(audit.verify_size(z, plan, manifest)["pixels"], [pixels, 300])
                    manifest["rendering"]["png_pixels"][0] += 2
                    self.assertRaisesRegex(audit.EvidenceError, "像素", audit.verify_size, z, plan, manifest)

    def test_all_missing_never_reported_as_success_or_overwrite(self):
        root = self.folder
        (root / "flutter_ui").mkdir()
        (root / "flutter_ui/driver.dart").write_bytes(b"fixture")
        write(root / "origin.json", dict(utc="unit", service_tree_sha256="a"*64,
              ui=dict(source="workspace", tree_sha256="b"*64, harness_sha256=audit.digest(b"fixture"))))
        output = root / "receipt.json"
        cmd = [str(root), "--all", "--report", str(output)]
        with contextlib.redirect_stdout(StringIO()), contextlib.redirect_stderr(StringIO()):
            self.assertEqual(audit.main(cmd), 1)
            receipt = audit.load(output)
            self.assertEqual((receipt["passed"], receipt["failed"]), (0, 25))
            self.assertEqual(audit.main(cmd), 2)
            self.assertEqual(receipt, audit.load(output))
            self.assertRaises(audit.EvidenceError, audit.audit, root, ["../escape"])
            self.assertRaises(audit.EvidenceError, audit.audit, root, ["p005", "p005"])


if __name__ == "__main__":
    unittest.main()
