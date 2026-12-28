"""Negative release controls using only synthetic evidence, never a real candidate."""
from contextlib import redirect_stdout
from copy import deepcopy
import csv
from hashlib import sha256
from io import BytesIO, StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZIP_DEFLATED, ZipFile

import verify_release523 as release
import verify_study_paths523 as study
from test_study_paths523 import png, sample_record


class ReleaseControls(unittest.TestCase):
    def setUp(self):
        release.BUILD.mkdir(parents=True, exist_ok=True)
        self.root = Path(self.enterContext(TemporaryDirectory(dir=release.BUILD, prefix="test-gate523-"))).resolve()
        self.manifest = release.digest(b"synthetic candidate manifest only")
        self.enterContext(patch("socket.socket.connect", side_effect=AssertionError("No network")))
        self.enterContext(patch("socket.getaddrinfo", side_effect=AssertionError("No DNS")))
        (self.root / "screen.png").write_bytes(png((960, 540)))

    def row(self, key="path:reference.reader", **fields):
        return dict(dict(key=key, status="pass", version="5.2.3", origin="windows-exe",
                         actual="合成核验结果", expected="合成期望", steps=["打开测试窗口", "返回"],
                         window="隔离测试窗口", screenshots=["screen.png"], manifest=self.manifest), **fields)

    def evidence(self, keys, rows, *, partial=False, papers=None):
        # The Windows labels here exercise the log parser only. No record survives the test.
        (self.root / "walkthrough.jsonl").write_text(
            "\n".join(json.dumps(r) for r in rows), encoding="utf8")
        with redirect_stdout(StringIO()):
            return release.evidence(self.root, dict.fromkeys(keys), papers or {}, self.manifest, partial=partial)

    def test_offline_catalog_and_desktop_routes_are_pinned_before_release(self):
        import build_mcp_catalog523 as build
        from test_packaging_candidate import candidate

        # Asset checks that merely iterate UI_FILES would silently stop testing
        # the catalog if it disappeared from that list in a later release.
        self.assertIn("assets/mcp_catalog.json", candidate.UI_FILES)
        self.assertIn(candidate.INTERNAL + "assets/mcp_catalog.json", candidate.REQUIRED)
        target, flutter = self.root / "catalog.json", self.root / "routes.dart"
        fresh = '{"routes":{"references":["POST"]}}'
        with patch.multiple(build, TARGET=target, FLUTTER=flutter), \
                patch.object(build, "frozen", return_value=fresh), \
                patch.object(release, "registry", side_effect=AssertionError("Accepted stale MCP data")):
            for left, right in ((fresh, build.route_file('{"routes":{}}')), ("{}", build.route_file(fresh))):
                target.write_text(left, encoding="utf8")
                flutter.write_text(right, encoding="utf8")
                with self.assertRaisesRegex(ValueError, "MCP"):
                    release.source()

    def test_reader_and_mcp_need_independent_inventory_and_non_widget_evidence(self):
        keys = ["path:" + k for k in ("reference.feed", "reference.reader", "reference.acquire",
                                      "mcp.catalog", "mcp.access")]
        inventory = self.root / "核对.csv"
        release.inventory({key: (release.EXTRA[key[5:]], "") for key in keys}, inventory)
        with inventory.open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.reader(stream))[1:]
        self.assertEqual([r[0] for r in rows], keys)
        self.assertEqual(len({r[1] for r in rows}), 5)
        self.assertTrue(all(r[3:] == ["待实操", ""] for r in rows))
        with self.assertRaises(FileExistsError):
            release.inventory({}, inventory)
        for key in keys:
            for change in (dict(origin="flutter_tester"), dict(status="documented", reference="合成文献"),
                           dict(manifest="0"*64), dict(version="5.2.2"), dict(steps=["待实操"]),
                           dict(screenshots=[])):
                with self.subTest(key=key, change=change), self.assertRaises(ValueError):
                    self.evidence([key], [self.row(key, **change)])

    def test_last_verdict_requires_explicit_chain_and_partial_is_not_approval(self):
        passed = self.row()
        key = passed["key"]
        blocked = self.row(status="blocked", replaces=1)
        self.assertEqual(self.evidence([key], [passed, blocked], partial=True), [key])
        with self.assertRaises(ValueError):
            self.evidence([key], [passed, blocked])
        for stale in (passed, self.row(replaces=1)):
            with self.assertRaises(ValueError):
                self.evidence([key], [passed, blocked, stale])
        self.assertEqual(self.evidence([key], [passed, blocked, self.row(replaces=2)]), [])
        missing = "path:mcp.access"
        self.assertEqual(self.evidence([key, missing], [passed], partial=True), [missing])

    def test_literature_only_applies_to_old_papers(self):
        documented = dict(status="documented", reference="合成文献摘要")
        self.assertEqual(self.evidence(["paper:1"], [self.row("paper:1", **documented)]), [])
        with self.assertRaises(ValueError):
            self.evidence(["paper:5"], [self.row("paper:5", **documented)], papers={5: {"id": 5}})

    def test_evidence_must_be_relative_to_this_run(self):
        other = self.root / "nest"
        other.mkdir()
        for name in ("../screen.png", r"..\screen.png", "screen.png:stream", str(self.root / "screen.png")):
            for check in (release.artifact, study.checked_file):
                with self.subTest(check=check.__name__, name=name), self.assertRaises(ValueError):
                    check(other, name)

    def snapshot(self):
        # Build a small independent copy in the same order as observe52*.prepare.
        files = {"flutter_ui/pubspec.yaml": b"version: 5.2.3", "flutter_ui/assets/fonts/test.ttf": b"font",
                 "server_main.py": b"server", "workbench/eg.py": b"method", "server/b.py": b"route",
                 "core/v/a.py": b"analysis"}
        stage = self.root / "stage"
        work = self.root / "workspace"
        stamp = sha256()
        for name in sorted(map(Path, files)):
            raw = files[name.as_posix()]
            stamp.update(name.as_posix().encode() + b"\0" + sha256(raw).digest())
        for name in study.CIE:
            files["assets/cie/" + name] = name.encode()
        for base in (work, stage / "python"):
            for name, raw in files.items():
                path = base / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(raw)
        for base in (work, stage):
            path = base / "flutter_ui/lib/main.dart"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"ui")
        (stage / "python/observe_service.py").write_bytes(b"picker\r\n")
        (stage / "flutter_ui/driver.dart").write_bytes(b"driver")
        self.enterContext(patch.object(study, "PICKER_SHA", study.digest(b"picker\n")))
        self.enterContext(patch.object(study, "TESTS", work / "tests"))
        dart = study.digest(f"lib/main.dart {study.digest(b'ui')}\n".encode())
        origin = dict(utc="synthetic", ui=dict(source="workspace", harness_sha256=study.digest(b"driver"),
                                              dart_files=1, tree_sha256=dart),
                      cie={n: study.digest(n.encode()) for n in study.CIE}, files=6,
                      service_tree_sha256=stamp.hexdigest())
        (stage / "origin.json").write_text(json.dumps(origin), encoding="utf8")
        return work, stage, origin

    def test_immutable_history_distinguishes_a_new_worktree_from_tampering(self):
        work, stage, origin = self.snapshot()
        self.assertEqual(study.verify_snapshot(stage, origin)["workspace_match"],
                         dict(ui=True, service=True, cie=True))
        (work / "server_main.py").write_bytes(b"new version")
        (work / "flutter_ui/lib/new.dart").write_bytes(b"new view")
        (stage / "python/workbench/__pycache__").mkdir()
        (stage / "python/workbench/__pycache__/temporary.pyc").write_bytes(b"temporary")
        self.assertEqual(study.verify_snapshot(stage, origin)["workspace_match"],
                         dict(ui=False, service=False, cie=True))
        for name in ("flutter_ui/lib/main.dart", "flutter_ui/driver.dart", "python/observe_service.py",
                     "python/server_main.py", "python/core/v/a.py", "python/flutter_ui/assets/fonts/test.ttf",
                     "python/assets/cie/CIE_xyz_1931_2deg.csv"):
            path = stage / name
            old = path.read_bytes()
            path.write_bytes(old + b"changed")
            with self.subTest(name=name), self.assertRaises(study.EvidenceError):
                study.verify_snapshot(stage, origin)
            path.write_bytes(old)
        (stage / "python/assets/cie/extra.csv").write_bytes(b"new")
        with patch.object(study, "verify_case", side_effect=AssertionError("Invalid stage was trusted")):
            report = study.audit(stage)
        self.assertFalse(report["snapshot"]["verified"])
        self.assertEqual((report["passed"], report["failed"]), (0, 25))

    def test_preview_cannot_substitute_a_different_result_or_parameter_set(self):
        meta, d = sample_record()
        d["params"]["provenance"]["revision"] = "desktop-2"
        params = json.dumps(d["params"], ensure_ascii=False, allow_nan=False,
                            sort_keys=True, separators=(",", ":")).encode()
        result = dict(id=d["id"], project=d["project"], asset=d["asset"], engine=d["engine"], rows=5,
                      created=d["created"], method=d["operation"], version=1, parent=None, inputs=meta["inputs"],
                      parameters_sha256=study.digest(params), sha256=study.packed(d["data"]))
        preview = dict(api="/api/desktop/figures/proof", kind="publication", action="preview",
                       project=d["project"], results=[result])
        study.verify_publication_events([preview], d)
        for key in ("id", "project", "asset", "inputs", "method", "sha256", "parameters_sha256", "rows"):
            changed = dict(preview, results=[dict(result, **{key: "mismatch"})])
            with self.subTest(key=key), self.assertRaises(study.EvidenceError):
                study.verify_publication_events([changed, preview], d)

    def test_out_of_sequence_or_mixed_research_evidence_does_not_pass(self):
        revision = "ab"*32
        name = "synthetic_abababab.zip"
        (self.root / "chosen").mkdir()
        (self.root / "chosen" / name).write_bytes(b"zip")
        prompt = json.dumps(dict(dialog="save", folder=False, suggested=name)) + "\n"
        (self.root / "dialogs.jsonl").write_text(prompt*2, encoding="utf8")
        plan = [{"action": ["tap", a]} for a in ("预览", "更正", "归档", "排版", "取消", "重试", "确认保存")]
        plan[4]["cancelSave"] = True
        events = [dict(operation="op", action="preview", step=1, error="ApiError"),
                  dict(operation="op", action="preview", step=2, count=2),
                  dict(api="/api/desktop/project/analyze", operation="op", step=3),
                  dict(kind="publication", action="preview", revision=revision, step=4),
                  dict(kind="publication", action="choose", error="ExportCancelled", step=5),
                  dict(kind="publication", action="choose", leaf=name, revision=revision, step=6),
                  dict(kind="publication", action="save", revision=revision, sha256=study.digest(b"zip"),
                       step=7, bytes=3, leaf=name)]

        def check(rows):
            return study.verify_flow(self.root, plan, rows, "op", 2)

        self.assertEqual(check(events)[2], [1])
        for i, change in ((0, {"step": 0}), (1, {"error": "ApiError"}), (2, {"operation": "other"}),
                          (4, {"revision": "de"*32}), (6, {"bytes": 4}), (6, {"leaf": "wrong.zip"})):
            modified = deepcopy(events)
            modified[i].update(change)
            with self.subTest(change=change), self.assertRaises(study.EvidenceError):
                check(modified)
        with self.assertRaises(study.EvidenceError):
            check([events[0], events[2], events[1], *events[3:]])
        with self.assertRaises(study.EvidenceError):
            check([*events[:2], dict(events[2], operation="other"), *events[2:]])

    @staticmethod
    def stamped(record):
        trace = record["params"]["provenance"]
        trace.pop("record_sha256", None)
        trace["output_sha256"] = study.packed(record["data"])
        identity = [record[k] for k in ("id", "project", "asset", "operation", "engine", "created")]
        params = {k: v for k, v in record["params"].items() if k != "provenance"}
        trace["record_sha256"] = study.packed([identity, params, trace])
        return release.pack(record).encode()

    def paper(self):
        meta, record = sample_record()
        meta.update(style={"width": 85, "dpi": 300}, rendering={"png_pixels": [1003, 850]}, batch=None)
        record["params"]["provenance"]["revision"] = "desktop-2"
        inputs = record["params"]["provenance"]["inputs"]
        files = {name: b"synthetic" for name in study.CORE}
        files.update({"table.csv": self.table(record["data"]["rows"]), "figure.png": png((1003, 850)),
                      "figure.svg": b'<svg width="240.944882pt" height="204pt"></svg>',
                      "figure.pdf": b"%PDF-1.4\n/MediaBox [0 0 240.944882 204]\n%%EOF",
                      "record.json": self.stamped(record)})
        case = dict(id=5, operation=record["operation"], sample_sha256=inputs[0]["sha256"])
        receipt = self.row("paper:5", reopened=record["id"], raw_sha256=case["sample_sha256"],
                           asset_sha256=case["sample_sha256"], raw_after=case["sample_sha256"],
                           picker="native", cancel_clean=True, boundary="模拟边界", correction="模拟更正",
                           reference="模拟文献", readback="模拟读回", difference="模拟差异")
        return files, meta, case, receipt

    @staticmethod
    def table(rows):
        table = StringIO()
        writer = csv.DictWriter(table, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
        return table.getvalue().encode("utf-8-sig")

    @staticmethod
    def bundle(files, meta):
        # Rehash all members on every mutation so tests exercise semantic bindings.
        archive = BytesIO()
        hashes = {name: study.digest(raw) for name, raw in files.items()}
        with ZipFile(archive, "w", ZIP_DEFLATED) as z:
            for name, raw in files.items():
                z.writestr(name, raw)
            z.writestr("manifest.json", release.pack(dict(meta, sha256=hashes)).encode())
        return archive.getvalue()

    def test_exe_receipt_requires_real_cancel_reopen_and_unchanged_input(self):
        files, meta, case, receipt = self.paper()
        raw = self.bundle(files, meta)
        (self.root / "paper.zip").write_bytes(raw)
        receipt.update(file="paper.zip", file_sha256=study.digest(raw))

        def check(**fields):
            return self.evidence(["paper:5"], [dict(receipt, **fields)], papers={5: case})

        self.assertEqual(check(), [])
        for change in (dict(picker="simulated"), dict(cancel_clean=1), dict(reopened="other"),
                       dict(raw_after="0"*64), dict(asset_sha256="0"*64), dict(screenshots=[]),
                       dict(file_sha256="e"*64), dict(readback="待实操")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                check(**change)

    def test_method_specific_materials_cannot_be_omitted(self):
        files, meta, case, receipt = self.paper()
        case.update(id=133, operation="libs_pca")
        meta.update(method="libs_pca")
        record = json.loads(files["record.json"])
        record["operation"] = record["params"]["provenance"]["method"] = "libs_pca"
        record["data"]["research"].update(operation="libs_pca", papers=[133])
        record["data"]["rows"] = [
            {"样品编号": f"S{i}", "组别": "训练", "PC1": a, "PC2": b, "PC3": c, "归一化除数": 1.0}
            for i, (a, b, c) in enumerate(((3, 2, 1), (3, -2, -1), (-3, 2, -1), (-3, -2, 1)))]
        files["table.csv"] = self.table(record["data"]["rows"])
        files["record.json"] = self.stamped(record)
        files["libs-loadings.csv"] = b"synthetic,1"
        with self.assertRaisesRegex(ValueError, "清单"):
            release.publication(BytesIO(self.bundle(files, meta)), case, receipt)
        files["libs-variance.csv"] = b"synthetic,2"
        loaded = release.publication(BytesIO(self.bundle(files, meta)), case, receipt)
        self.assertEqual(loaded["operation"], "libs_pca")

    def test_rehashed_but_incomplete_or_wrong_publication_is_rejected(self):
        files, meta, case, receipt = self.paper()

        def read(content, manifest=meta, subject=case):
            return release.publication(BytesIO(self.bundle(content, manifest)), subject, receipt)

        self.assertEqual(read(files)["id"], receipt["reopened"])
        for name in ("table.xlsx", "table.csv", "report.html", "tables.tex", "table.tex"):
            with self.subTest(missing=name), self.assertRaises(ValueError):
                read({k: v for k, v in files.items() if k != name})
        with self.assertRaises(ValueError):
            read(files, subject=dict(case, id=6))
        for key, value in (("asset", "other"), ("engine", "5.2.2")):
            record = dict(json.loads(files["record.json"]), **{key: value})
            with self.subTest(key=key), self.assertRaises(ValueError):
                read({**files, "record.json": self.stamped(record)}, dict(meta, engine=record["engine"]))
        for alias in ("../notes.txt", "Figure.PNG", "table.csv:stream"):
            with self.subTest(name=alias), self.assertRaises(ValueError):
                read({**files, alias: b"extra"})
        for changed in (dict(engine="5.2.2"), dict(style=dict(width=180, dpi=300)),
                        dict(rendering=dict(png_pixels=[1003, 400]))):
            with self.subTest(meta=changed), self.assertRaises(ValueError):
                read(files, dict(meta, **changed))
        for member, bad in (("table.csv", files["table.csv"].replace(b"75", b"95")),
                            ("figure.pdf", files["figure.pdf"].replace(b"204", b"200")),
                            ("figure.svg", files["figure.svg"].replace(b"240", b"195"))):
            self.assertNotEqual(files[member], bad)
            with self.subTest(member=member), self.assertRaises(ValueError):
                read({**files, member: bad})


if __name__ == "__main__":
    unittest.main()
