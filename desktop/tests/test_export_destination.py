"""Exercise the real desktop HTTP boundary with only the local chooser mocked."""
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock

from server import app, export_prompt, routes_desktop
from server.core import STATE
from server.export_destination import delivery, destination, export_target, run_interactive
from workbench import outputs


class DesktopExport(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory(dir=Path(__file__).parent))).resolve()
        self.data, self.folder = self.root/"工具数据", self.root/"用户 另存"
        self.folder.mkdir()
        self.data.mkdir()
        self.enterContext(mock.patch.dict(os.environ, CRYSTAL_DATA_ROOT=str(self.data),
                                        CRYSTAL_PROJECT_DB=str(self.data/"test.sqlite3")))
        # The live server pins a data root at startup. Isolate that cache
        # as well as the environment for each test, not just the database.
        self.enterContext(mock.patch("core.settings._DATA_ROOT_CACHE", [str(self.data)]))
        self.cif = next((Path(__file__).parent/"cordierite_refs").glob("*1527410.cif"))
        self.source = self.root/"原谱.csv"
        self.source.write_text("x,intensity\n1,1\n2,9\n3,1\n4,2\n", encoding="utf-8")
        self.enterContext(mock.patch.dict(STATE, files=[str(self.source)], active=str(self.source),
                                         cif=str(self.cif), edit_model=None))
        self.ask = self.enterContext(mock.patch.object(export_prompt, "ask"))
        self.http, self.port = app.serve(0, "isolated-test")
        self.addCleanup(self.http.server_close)
        self.addCleanup(self.http.shutdown)

    def request(self, path, payload=None, *, interactive=True, code=200):
        headers = {"X-Crystal-Desktop": "isolated-test"}
        if interactive:
            headers["X-Crystal-Export"] = "choose"
        connection = HTTPConnection("127.0.0.1", self.port, timeout=30)
        try:
            post = payload is not None
            connection.request("POST" if post else "GET", path,
                               body=json.dumps(payload).encode() if post else None, headers=headers)
            response = connection.getresponse()
            content = json.loads(response.read())
            self.assertEqual(response.status, code, str(content)[:190])
            return content
        finally:
            connection.close()

    def test_cancel_before_cif_processing_and_before_batch(self):
        self.ask.return_value = None
        for path, payload in (("/api/structure/export?fmt=cif&save=1", None),
                              ("/api/batch/start", {"out": str(self.folder/"other")}),
                              ("/api/desktop/workflows/groups", {"action":"export_start"}),
                              ("/api/desktop/spectroscopy/window", {"action":"export","background":True}),
                              ("/api/desktop/project/report?id=none", None)):
            self.assertEqual(self.request(path, payload, code=409), {"cancelled": "export"})
        self.assertEqual(self.ask.call_count, 5)
        self.assertIsNone(STATE["edit_model"])
        self.assertFalse(list(self.folder.iterdir()))
        self.assertFalse(list(self.data.iterdir()))

    def test_cif_geometry_preview_skips_prompt_then_exports_current_file(self):
        before = self.cif.read_bytes()
        geometry = self.request("/api/structure/geometry")
        self.assertEqual(len(geometry["atoms"]), 120)
        self.ask.assert_not_called()
        target = self.folder/"新的 晶胞.cif"
        self.ask.return_value = target
        result = self.request("/api/structure/export?fmt=cif&save=1&name=edited")
        self.assertEqual(result["saved"], str(target))
        self.assertIn("1527410", self.ask.call_args.args[0].name)
        self.assertIn("_atom_site_fract_z", target.read_text(encoding="utf-8"))
        self.assertFalse((self.data/"导出").exists())
        self.assertEqual(self.cif.read_bytes(), before)
        self.ask.reset_mock()
        self.request("/api/structure/export?fmt=cif&save=0")
        self.ask.assert_not_called()

    def test_existing_file_and_new_collision_never_overwritten(self):
        before = self.source.read_bytes()
        self.ask.return_value = self.source
        self.request("/api/export?fmt=csv&save=1", code=400)
        self.assertEqual(self.source.read_bytes(),before)
        other = self.folder/"reserved.csv"
        with self.assertRaises(FileExistsError), destination(other):
            with export_target(self.data,"sheet.csv") as (temp, _):
                temp.write_bytes(b"ours")
                other.write_bytes(b"theirs")
        self.assertEqual(other.read_bytes(),b"theirs")
        self.assertEqual(list(self.folder.iterdir()),[other])

    def test_interactive_choice_is_per_request_and_legacy_requests_still_work(self):
        first, second = self.folder/"曲线 1.csv", self.folder/"图 2.svg"
        self.ask.side_effect = lambda plan: first if plan.name.endswith(".csv") else second
        with ThreadPoolExecutor(max_workers=2) as pool:
            tasks=[pool.submit(self.request,f"/api/export?fmt={fmt}&save=1") for fmt in ("csv","svg")]
            self.assertEqual([t.result()["path"] for t in tasks],[str(first),str(second)])
        self.assertIn("9", first.read_text(encoding="utf-8-sig"))
        self.assertIn("<svg", second.read_text(encoding="utf-8"))
        self.assertFalse((self.data/"导出").exists())
        result=self.request("/api/export?fmt=csv&save=1", interactive=False)
        self.assertEqual(Path(result["path"]).parent,self.data/"导出")
        self.assertEqual(self.ask.call_count,2)

    def test_switch_during_picker_cannot_export_a_different_cif(self):
        def switch(_):
            STATE["cif"]=str(next(self.cif.parent.glob("*9001410.cif")))
            return self.folder/"changed.cif"
        self.ask.side_effect=switch
        self.assertIn("更改",self.request("/api/structure/export?fmt=cif&save=1", code=400)["error"])
        self.assertFalse(list(self.folder.iterdir()))

    def test_registered_report_keeps_verified_archive_but_returns_custom_name(self):
        db = routes_desktop.store()
        project = db.create("合成报告")["id"]
        path = self.folder/"验证副本.html"
        self.ask.return_value = path
        record = self.request("/api/desktop/project/report?id="+project)
        self.assertEqual(record["path"], str(path))
        self.assertTrue(path.is_file())
        items = list((self.data/"分析结果").glob("*.html"))
        self.assertEqual(len(items), 1)
        self.assertEqual(path.read_bytes(),items[0].read_bytes())
        def check():
            return self.request("/api/desktop/project/outputs", {
                "action": "verify", "project": project, "output": record["output"]})
        self.assertEqual(check()["external_status"], "present")
        path.write_bytes(b"modified")
        self.assertEqual(check()["external_status"], "changed")
        path.unlink()
        status = check()
        self.assertEqual((status["external_status"], status["status"]), ("missing", "verified"))
        self.assertNotIn(str(self.folder), str(status))
        result = outputs.inspect(db, project, record["output"], self.data/"分析结果")
        self.assertEqual(result["status"], "verified")

    def test_handbook_and_manual_backup_have_no_internal_duplicate(self):
        routes_desktop.store().create("备份核对")
        for route, action, filename, internal in (
                ("learning","export","手册.html","学习资料"),
                ("project/archive","backup","样品.crystalbackup","备份"),
                ("project/archive","diagnostics","诊断.json","诊断")):
            target = self.folder/filename
            self.ask.return_value=target
            out=self.request("/api/desktop/"+route,{"action":action})
            self.assertEqual(out["path"],str(target))
            self.assertGreater(target.stat().st_size,0)
            self.assertFalse((self.data/internal).exists())

    def test_callback_captures_folder_and_never_adopts_external_sources(self):
        original = self.data/"报告.zip"
        original.write_bytes(b"internal proof")
        (self.folder/"报告.zip").write_bytes(b"older")
        with destination(self.folder,folder=True):
            send=delivery(self.data)
        self.assertIsNone(delivery(self.data))
        with ThreadPoolExecutor(max_workers=1) as pool:
            result=pool.submit(send,dict(path=str(original),output="abc")).result()
        self.assertEqual(result["output"],"abc")
        self.assertEqual(Path(result["path"]),self.folder/"报告_v2.zip")
        self.assertEqual((self.folder/"报告.zip").read_bytes(),b"older")
        self.assertEqual(Path(result["path"]).read_bytes(),original.read_bytes())
        with self.assertRaises(ValueError):
            send(dict(path=str(self.source)))

    def test_extension_prompt_uses_saved_type_only(self):
        body = dict(action="materialize",project="p",result="r",kind="export")
        with mock.patch.object(routes_desktop,"store") as store:
            store.return_value.result.return_value={"params":{"kind":"parser"}}
            result=run_interactive("POST","/api/desktop/extensions",lambda _:{"asset":"a"},body)
            self.assertEqual(result,{"asset":"a"})
            self.ask.assert_not_called()
            raw=self.data/"data.tsv"
            raw.write_bytes(b"a\tb")
            store.return_value.result.return_value={"params":{"kind":"export","config":{"format":"tsv"}}}
            self.ask.return_value=self.folder/"数据.tsv"
            result=run_interactive("POST","/api/desktop/extensions",lambda _:{"path":str(raw)},
                                   dict(body,kind="parser"))
            self.assertEqual(Path(result["path"]),self.ask.return_value)
            self.assertEqual(self.ask.return_value.read_bytes(),raw.read_bytes())
