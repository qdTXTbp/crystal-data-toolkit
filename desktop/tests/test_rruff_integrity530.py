"""Offline-only transfer races, library boundaries and index migration."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
from threading import Barrier
import unittest
import shutil
import subprocess
from unittest.mock import patch

import test_rruff_desk530 as fixture
from server import routes_rruff
from server.export_destination import destination
from workbench import rruff_desk as desk, rruff_library as library, rruff_site as site


class TransferSafety(unittest.TestCase):
    # Use the same isolated picker and synthetic spectra as the public flow.
    setUp = fixture.RruffDesk.setUp
    act = fixture.RruffDesk.act
    search = fixture.RruffDesk.search
    staged = fixture.RruffDesk.staged
    save = fixture.RruffDesk.save

    def feed(self, q, offset=0, limit=10):
        return fixture.desk.handle(self.store, dict(
            action="feed", scope="rruff", query=q, includeFiles=True,
            offset=offset, limit=limit))

    def test_library_and_favorites_use_opaque_ids_and_can_reopen_offline(self):
        original = self.staged()
        receipt = self.save(original, "私人目录名称 另存.txt")
        with patch.object(routes_rruff, "_pack_rows", return_value=[]):
            for query in ["", "堇青石", "R040081-3", "514 nm 45-000 ccw"]:
                [card] = self.feed(query)["items"]
                self.assertEqual(card["id"], "download-" + receipt["item"]["key"])
                self.assertEqual(card["fields"]["方向"], "45-000 ccw")
                self.assertNotIn("私人目录名称", json.dumps(card, ensure_ascii=False))
                self.assertNotIn("handle", card)
            self.assertFalse(self.feed("R040081-30")["items"])
        fixture.desk.handle(self.store, dict(action="mark", item=card, key=card["key"], saved=True))
        [pinned] = fixture.desk.handle(self.store, dict(action="feed",scope="saved"))["items"]
        key = pinned["id"].removeprefix("download-")
        self.assertEqual(self.act("open", key=key)["sha256"], receipt["sha256"])
        with self.assertRaises(ValueError):
            fixture.call(self.other, "open", key=key)

    def test_installed_packages_follow_originals_without_suffix_leaks_or_200_row_cap(self):
        self.save(self.staged())
        rows = [["Cordierite", "R040081", "514", "Raman", fixture.N45.replace("SYN",str(i))]
                for i in range(204)]
        rows.insert(6, ["Cordierite", "R040081", "514", "Raman", fixture.N0.replace("-3","-30")])
        packages = [dict(key="synth", downloaded=True, indexed=True)]
        with patch.object(routes_rruff,"_pack_rows",return_value=packages), \
                patch.object(routes_rruff.J,"_read_index",return_value=rows):
            first = self.feed("R040081-3", limit=1)
            self.assertEqual(first["next"], 1)
            page = self.feed("R040081-3", 1, 14)
            self.assertEqual(page["next"],15)
            self.assertTrue(all(v["fields"]["编号"]=="R040081-3" for v in page["items"]))
            self.assertEqual(len(self.feed("堇青石 514 nm 45-000 ccw", 200, 9)["items"]),5)
            self.assertIsNone(self.feed("R040081-3",200,9)["next"])
            self.assertEqual(len(self.feed("R040081-30")["items"]),1)
            self.assertEqual(len(self.feed("R040081")["items"]),10)

    def test_ima_subset_requires_confirmed_output_and_never_replaces_input(self):
        raw = "Name,Formula,Value\r\nCordierite,Mg2,0.00100\r\nQuartz,SiO2,2.0\r\n".encode()
        item = self.staged("Minerals.csv",raw,dataset="ima",query="Cordierite")
        request = dict(**fixture.ref(item),query="Cordierite",columns=[2,0])
        path = self.folder / "IMA 选列.csv"
        with self.assertRaises(ValueError):
            self.act("columns", **request)
        with destination(path):
            with self.assertRaises(ValueError):
                self.act("columns", **(request | {"sha256":"incorrect"}))
            self.assertFalse(path.exists())
            result=self.act("columns",**request)
        self.assertEqual(path.read_bytes().decode("utf-8-sig"),
                         "Value,Name\r\n0.00100,Cordierite\r\n")
        self.assertEqual(result["source_sha256"],item["sha256"])
        self.assertNotEqual(result["source_sha256"],result["sha256"])
        self.assertFalse(self.index.exists())
        self.assertEqual(Path(self.save(item)["path"]).read_bytes(),raw)

    def test_local_zip_card_reopens_exact_raw_direction_after_bookmark(self):
        self.store.path.parent.mkdir(exist_ok=True)
        engine=routes_rruff.J
        self.enterContext(patch.object(engine, "rruff_dir",return_value=str(self.path)))
        self.enterContext(patch.object(engine, "all_packages",return_value=[dict(key="synth")]))
        src=self.path/"synth.zip"
        raw=fixture.N0.replace("Processed","Raw")
        zero=fixture.SPECTRUM.replace(b"1.0000",b"0.1234")
        files={"raw/"+raw:zero, "processed/"+fixture.N45:fixture.SPECTRUM,
               fixture.N45.replace("-3","-30"):fixture.SPECTRUM}
        src.write_bytes(fixture.archive(files))
        archive_hash=fixture.sha256(src.read_bytes()).hexdigest()
        index=self.path/"synth.index.csv"
        rows=[engine.rruff_archive_row(name,data) for name,data in files.items()]
        index.write_text("".join(engine.rruff_index_line(r) for r in rows),encoding="utf8")
        a,b=self.feed("R040081-3")["items"]
        self.assertTrue(a["id"].startswith("pack-"))
        quick=self.act("quick",query="堇青石 R040081-3")
        self.assertEqual([item["key"] for item in quick["rows"]],[a["id"], b["id"]])
        self.assertNotIn(str(self.path),json.dumps(quick,ensure_ascii=False))
        fixture.desk.handle(self.store,dict(action="mark",item=a,key=a["key"],saved=True))
        [card]=fixture.desk.handle(self.store,dict(action="feed",scope="saved"))["items"]
        opened=self.act("open",key=card["id"])
        self.assertEqual((opened["name"],opened["direction"],opened["processing"]),(raw,"0-000","raw"))
        self.assertEqual(opened["sha256"],fixture.sha256(zero).hexdigest())
        self.assertEqual(Path(self.save(opened)["path"]).read_bytes(),zero)
        self.assertEqual(archive_hash,fixture.sha256(src.read_bytes()).hexdigest())
        self.assertEqual(self.act("open",key=b["id"])["direction"],"45-000 ccw")
        # The older quick import action still targets the local spectrum library.
        self.enterContext(patch.object(engine,"db_dir",return_value=str(self.folder/"derived")))
        out,total=engine.rruff_export_matches("R040081-3", ["synth"])
        self.assertEqual((total,len(set(out))),(2,2))
        self.assertEqual(engine.rruff_export_matches("R040081-3", ["synth"])[0],out)
        self.assertEqual(len(engine.rruff_search("R040081-30", ["synth"])),1)
        self.assertIn("0-000",Path(out[0]).name)
        self.assertIn("45-000",Path(out[1]).name)
        self.assertIn("100.10,0.1234",Path(out[0]).read_text("utf-8-sig"))
        self.assertIn("100.10,1.0000",Path(out[1]).read_text("utf-8-sig"))
        Path(out[0]).write_text("user copy",encoding="utf8")
        self.assertNotEqual(engine.rruff_export_matches("R040081-3", ["synth"])[0][0],out[0])
        self.assertEqual(Path(out[0]).read_text("utf8"),"user copy")
        index.write_text("".join(engine.rruff_index_line(r) for r in reversed(rows)),encoding="utf8")
        with self.assertRaisesRegex(ValueError,"索引已变化"):
            self.act("open",key=card["id"])

    def test_recovery_is_specific_to_the_error_and_selected_page(self):
        web = fixture.web
        page = "/odr/rruff_sample?page=2"
        s = self.search("R040081", html=fixture.links(fixture.N0) +
                        f'<link rel="next" href="{page}">'.encode())
        with patch.object(site, "get", return_value=fixture.links(fixture.N45)):
            nxt = self.act("page", session=s["session"], id=s["next"], confirm=True)
        def get_file():
            return self.act("fetch", session=s["session"], id=nxt["items"][0]["id"], confirm=True)
        for exc, reason in [(web.NetworkUnavailable(), "network"),
                            (web.VerificationRequired(), "verification"), (web.PageNeeded(), "transfer")]:
            with patch.object(site, "get", side_effect=exc):
                reply = get_file()
                self.assertEqual(reply["reason"], reason)
                self.assertTrue(reply["page"].endswith(page))
                self.assertEqual(reply["name"], fixture.N45)
        for exc, error in [(ValueError("证书"), "证书"), (ValueError("不完整"), "不完整"),
                           (web.LinkUnavailable(), "链接已失效"), (web.ProviderBusy("60"), "限流")]:
            with patch.object(site, "get", side_effect=exc), self.assertRaisesRegex(ValueError, error):
                get_file()
        with patch.object(site, "get", side_effect=web.LinkUnavailable()):
            reply = self.act("search", query="堇青石", dataset="samples", term="Cordierite", confirm=True)
            self.assertEqual(reply["access"], "lookup")
            self.assertFalse(reply["direct"])
            self.assertEqual(reply["url"], reply["form"])
        self.assertFalse(self.index.exists())

    def test_zip_hand_off_does_not_spend_a_direct_fetch_first(self):
        archive = "XY_Processed.zip"
        s = self.search("",dataset="packs",html=fixture.links(archive))
        with patch.object(site,"get",side_effect=AssertionError("unexpected transfer")):
            reply = self.act("fetch",session=s["session"],id=s["items"][0]["id"],confirm=True)
        self.assertEqual((reply["access"],reply["name"]), ("browser",archive))
        self.assertFalse(self.index.exists())

    def test_plot_comparison_requires_declared_axis_source_and_wavelength(self):
        def trace(name="Xray_Data_XY_RAW.txt", x="2 theta (deg)", wave="1.54060 Å", other=""):
            data = f"##XUNITS={x}\n##XRAY WAVELENGTH={wave}\n{other}1.25 3.2\n1.50 5.6\n"
            return self.staged(name, data.encode())["details"]
        ex = trace()
        sim = trace("Xray_Data_XY_Processed.txt", wave="0.15406 nm", x="2θ / °")
        self.assertEqual(ex["comparison"], sim["comparison"])
        self.assertEqual(ex["comparison"]["wavelengthA"], "1.5406")
        self.assertNotEqual(ex["comparison"], trace(x="d (Å)")["comparison"])
        for invalid in [trace(x=""),trace(x="2θ"),trace(wave="1.54"),trace(wave="0 nm"),
                        trace("XRD.xy"),trace(other="##WAVELENGTH=1.8 A\n")]:
            self.assertNotIn("comparison", invalid)
        self.assertIn("未标单位",trace(x="")["x"])
        for name in [fixture.N0, fixture.N45]:
            self.assertEqual(self.staged(name)["details"]["comparison"],
                             {"axis":"raman-cm-1","wavelengthA":"5140"})
        incomplete = fixture.SPECTRUM.replace(b"100.10,",b"100.10,,")
        self.assertNotEqual(self.staged(data=incomplete)["details"]["kind"],"spectrum")

    def test_seven_digits_within_an_attachment_digest_are_not_a_structure_code(self):
        name = "Cordierite__R040081-3__41c0000557a6.cif"
        row = self.staged(name, fixture.CIF, query="0000556", dataset="amcsd")
        self.assertEqual(row["amcsd"], "0000556")
        by_number = fixture.site.filter_terms("0000557")
        self.assertFalse(by_number(name))
        self.assertTrue(by_number("AMCSD0000557.cif"))
        self.assertTrue(by_number("Cordierite__0000557.amc"))

    def test_discrete_lists_preserve_original_column_order_and_unknown_values(self):
        for name, data, expected in (
                ("0000556.amc", b"AMCSD #0000556\nAtom  X  Y  Z  Occ\nSi1 0.02(3) 1/2 0 ?\n",
                    ["Si1","0.02(3)","1/2","0","?"]),
                ("0000556.dif", b"2-Theta\tD-spacing\tIntensity\n12.300\t\t5.00\n",
                    ["12.300","","5.00"]),
                ("Crystal__R040081__Powder__Cell_Refinement_Data__SYN.txt",
                    b"l,k,h,I\n-1,2,0,1.2340E-2\n",["-1","2","0","1.2340E-2"])):
            details = self.staged(name, data)["details"]
            self.assertEqual(details["kind"], "text")
            self.assertEqual(details["text"], data.decode())
            self.assertEqual(details["labelledRows"][1], expected)
            self.assertNotIn("points", details)
        self.assertIsNone(self.staged("0000556.dif", b"12 13\n14 15\n")["details"]["labelledRows"])

    def test_preview_uses_original_occupancies_and_cell_uncertainties_before_display_merge(self):
        raw = fixture.CIF.replace(b'length_a 5', b'length_a 5.000(4)')
        def details(source):
            return self.staged("0000556.cif", source, query="0000556", dataset="amcsd")["details"]
        one = details(raw)
        self.assertEqual(one["cellRaw"][0], "5.000(4)")
        self.assertEqual(one["cell"][0], 5.0)
        self.assertIn("partial", one["issues"])
        shared = details(raw+b"N1 N 0.4 0 0 0.6\n")
        self.assertIn("shared", shared["issues"])
        self.assertIn("occupancy_invalid", shared["issues"])
        self.assertEqual(len(shared["siteRows"]), 3)
        missing = details(raw.replace(b"0.5\n",b"?\n"))
        self.assertIn("occupancy_missing", missing["issues"])
        self.assertIn("reader", missing["issues"])
        self.assertEqual(missing["siteRows"][1][-1], "?")
        self.assertTrue(missing["readerNotes"])

    def test_dual_cif_is_retrievable_by_either_exact_identifier(self):
        name="Cordierite__R040081-3__0000556.cif"
        row=self.staged(name, fixture.CIF, query="0000556", dataset="amcsd")
        self.assertEqual((row["record"],row["amcsd"]), ("R040081-3","0000556"))
        key=self.save(row)["item"]["key"]
        for lookup in ("R040081", "R040081-3", "0000556", "0000556 R040081-3"):
            [found]=self.act("list",query=lookup)["items"]
            self.assertEqual(found["key"],key)
        for lookup in ("0000557","R040081-30"):
            self.assertEqual(self.act("list",query=lookup)["items"],[])
            with self.assertRaises(ValueError):
                self.staged(name,fixture.CIF,query=lookup,dataset="amcsd")
        with self.assertRaisesRegex(ValueError,"原始与处理"):
            self.staged(fixture.N45,fixture.SPECTRUM.replace(b"FILETYPE=Raman",b"FILETYPE=Raman Raw"))

    def test_indented_cif_blocks_do_not_inherit_another_record(self):
        first=b"data_lit\n_database_code_amcsd 0000556\n"
        second=b"  "+fixture.CIF.replace(b"0000556",b"0000557")
        row=self.staged("0000556.cif",first+second,query="0000556",dataset="amcsd")
        self.assertEqual(row["details"]["kind"],"collection")
        self.assertEqual(row["details"]["count"],1)
        self.assertEqual(row["details"]["total"],2)
        self.assertFalse(row["record"])
        refs=fixture.ref(row)
        page=self.act("segments",query="0000557",**refs)
        self.assertEqual(page["members"][0]["index"],1)
        other=self.act("segment",index=1,**refs)
        self.assertEqual(other["record"],"0000557")
        self.assertEqual(other["sha256"],fixture.sha256(second).hexdigest())
        with self.assertRaises(ValueError):
            self.staged("0000558.cif",first+second,query="0000558",dataset="amcsd")
        with self.assertRaises(ValueError):
            self.staged("0000556.cif",fixture.CIF+b"\n_database_code_amcsd 0000557\n")

    def test_header_only_and_wrong_excitation_cannot_enter_library(self):
        for data in (b"##RRUFFID=R040081-3\n##NPOINTS=5\n##END=\n",
                     b"##RRUFFID=R040081-3\n##END=\n",
                     "##RAMAN WAVELENGTH=5320 Å\n".encode()+fixture.SPECTRUM):
            with self.assertRaises(ValueError):
                self.staged(data=data)
        self.assertFalse(self.index.exists())

    def test_direct_search_filters_before_cap_and_keeps_public_variants(self):
        name="R040081-3.txt"
        links=(b''.join(f'<a href="/other-{i}.txt">other</a>'.encode() for i in range(10001))+
               b'<a href="/download?kind=raw&ticket=private" download="R040081-3.txt">r</a>'
               b'<a href="/download?kind=processed" download="R040081-3.txt">p</a>')
        s=self.search("R040081-3",html=links)
        self.assertEqual([r["variant"] for r in s["items"]],["kind=raw","kind=processed"])
        self.assertNotIn("private",json.dumps(s))
        args=dict(session=s["session"],id=s["items"][0]["id"],filename=name,confirm=True)
        with self.assertRaisesRegex(ValueError,"原选择"):
            self.act("offer",origin=fixture.BASE+"download?kind=processed",**args)
        good=self.act("offer",origin=fixture.BASE+"download?kind=raw",**args)
        self.act("discard",handle=good["handle"])

    @unittest.skipUnless(shutil.which("node"), "Node required for offline DOM simulation")
    def test_paged_in_app_attachments_recheck_same_name_link_before_collect(self):
        source=(Path(__file__).resolve().parents[1]/"flutter_ui/lib/ui/rruff_site.dart").read_text("utf8")
        script=source.split("r'''",1)[1].split("'''",1)[0]
        js=r"""
const assert=require("node:assert/strict");
const location=new URL('https://www.rruff.net/Cordierite');
const clicked=[];
const getComputedStyle=()=>({visibility:'visible'});
function link(i) {
  return {href:location.origin+'/download?file_id='+i+'&ticket=private',
      origin:location.origin,protocol:'https:',download:'R040081-3.txt',
      getClientRects:()=>[{}],getAttribute(){return this.href;}};
}
const links=Array.from({length:358},(_,i)=>link(i));
const document={title:'RRUFF',body:{innerText:'',appendChild(){}},contentType:'text/html',
    querySelector:()=>null,querySelectorAll:s=>s==='a[href]'?links:[],
    createElement(){return {click(){clicked.push(this.href);},remove(){}};}};
const page=options=>{""" + script + r""";
let offset=0, revision=null, files=[];
do {
  const r=page({op:'files',offset,revision});
  assert.ok(r.files.length<=64);
  assert.ok(!JSON.stringify(r).includes('private'));
  files=files.concat(r.files);
  offset=r.next;
  revision=r.revision;
} while(offset!=null);
assert.equal(files.length,358);
const chosen=files[300];
assert.equal(chosen.variant,'file_id=300');
const action={op:'collect',index:chosen.index,filename:chosen.name,revision};
[links[300],links[301]]=[links[301],links[300]];
assert.ok(page(action).changed);
assert.equal(clicked.length,0);
[links[300],links[301]]=[links[301],links[300]];
assert.ok(page(action).requested);
assert.deepEqual(clicked,[links[300].href]);
document.title='Verify you are a human';
assert.ok(page({op:'files'}).verification);
"""
        result=subprocess.run([shutil.which("node"),"-"], input=js, text=True, encoding="utf-8",
                              capture_output=True,timeout=12)
        self.assertEqual(result.returncode,0,result.stderr[:580])


    @property
    def index(self):
        return self.store.path.with_suffix(".rruff.sqlite3")

    def test_offer_rechecks_original_result_and_direction(self):
        s = self.search("R040081-3")
        file_id = s["items"][1]["id"]
        args = dict(id=file_id, session=s["session"], filename=fixture.N45,
                    origin=fixture.BASE+"test/"+fixture.N45, confirm=True)
        for change in (dict(id=s["items"][0]["id"]),
                       dict(id=self.search()["items"][1]["id"]),
                       dict(origin=fixture.BASE+"other/"+fixture.N45),
                       dict(origin=args["origin"]+"?version=2"),
                       dict(filename=fixture.N0)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.act("offer", **(args | change))
        slot = self.act("offer", **args)
        with self.assertRaises(ValueError):
            self.act("offer", **(args | dict(session=slot["handle"])))
        Path(slot["stage"]).write_bytes(fixture.SPECTRUM)
        record = self.act("finish", handle=slot["handle"], size=len(fixture.SPECTRUM))
        self.assertEqual(record["direction"], "45-000 ccw")
        self.assertFalse(self.index.exists())
        with destination(self.folder/"wrong.txt"), self.assertRaises(ValueError):
            self.act("save", **(fixture.ref(record) | dict(name=fixture.N0)))
        self.assertFalse(list(self.folder.iterdir()))

    def test_two_windows_saving_identical_bytes_publish_once(self):
        records = [self.staged(), self.staged()]
        barrier = Barrier(2, timeout=10)
        def worker(i):
            with destination(self.folder/f"并发 {i}.txt"):
                barrier.wait()
                return self.act("save", **fixture.ref(records[i]))
        with ThreadPoolExecutor(max_workers=2) as pool:
            a, b = list(pool.map(worker, [0, 1]))
        self.assertEqual(a["item"]["key"], b["item"]["key"])
        self.assertEqual(a["path"], b["path"])
        self.assertEqual(len(list(self.folder.iterdir())), 1)
        self.assertEqual(len(self.act("list")["items"]), 1)
        self.act("remove", key=a["item"]["key"], sha256=a["sha256"])
        with self.assertRaisesRegex(ValueError, "关联被移除"):
            self.act("retry", **fixture.ref(records[0]))
        self.assertFalse(self.act("list")["items"])
        self.assertEqual(Path(a["path"]).read_bytes(), fixture.SPECTRUM)

    def _old_library(self):
        record = self.staged()
        original = self.folder/"旧谱.txt"
        original.write_bytes(fixture.SPECTRUM)
        self.index.parent.mkdir(parents=True, exist_ok=True)
        info = desk._get(self.store, record).info
        with closing(sqlite3.connect(self.index)) as db, db:
            db.execute("""CREATE TABLE files(
                key TEXT PRIMARY KEY, created TEXT NOT NULL,
                path TEXT NOT NULL, size INTEGER NOT NULL, digest TEXT NOT NULL,
                identity TEXT NOT NULL, summary TEXT NOT NULL,
                UNIQUE(identity,digest))""")
            db.execute("INSERT INTO files VALUES (?,?,?,?,?,?,?)",
                       ("a"*32, "old", str(original), len(fixture.SPECTRUM), info["sha256"],
                        library.identity(info, legacy=True), json.dumps(info)))
        return original

    def test_first_write_backs_up_legacy_only_once_and_keeps_complete_ids(self):
        original = self._old_library()
        def rows(q):
            return self.act("list", query=q)["items"]
        self.assertEqual(rows("R040081-3")[0]["savedAt"], "old")
        self.assertFalse(list(self.index.parent.glob("*.bak")))
        self.assertEqual(self.staged()["existing"]["key"], "a"*32)
        other = self.staged(fixture.N0)
        self.assertTrue(self.save(other)["registered"])
        self.assertEqual(len(rows("R040081")), 2)
        self.assertEqual(len(rows("R040081-3")), 2)
        self.assertFalse(rows("R040081-30"))
        library.register(self.store, original, rows("45-000")[0])
        self.assertEqual(rows("45-000")[0]["key"], "a"*32)
        [backup] = self.index.parent.glob("*.bak")
        with closing(sqlite3.connect(backup)) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 0)
            self.assertEqual(db.execute("SELECT key FROM files").fetchall(), [("a"*32,)])
        self.assertEqual(original.read_bytes(), fixture.SPECTRUM)
        self.assertFalse(self.store.path.exists())

    def test_backup_failure_keeps_old_database_readable_and_receipt_retryable(self):
        self._old_library()
        other = self.staged(fixture.N0)
        with patch.object(library, "_snapshot", side_effect=OSError("full")):
            receipt = self.save(other)
        self.assertFalse(receipt["registered"])
        self.assertEqual(Path(receipt["path"]).read_bytes(), fixture.SPECTRUM)
        self.assertEqual(len(self.act("list")["items"]), 1)
        with closing(sqlite3.connect(self.index)) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 0)
            self.assertEqual(len(db.execute("PRAGMA table_info(files)").fetchall()), 7)
        self.assertTrue(self.act("retry", **fixture.ref(other))["registered"])
        self.assertEqual(len(self.act("list")["items"]), 2)
        self.assertEqual(len(list(self.folder.iterdir())), 2)

    def test_unrelated_database_is_never_taken_over(self):
        self.index.parent.mkdir(parents=True)
        with closing(sqlite3.connect(self.index)) as db, db:
            db.execute("CREATE TABLE other(value TEXT)")
        before = self.index.read_bytes()
        original = self.staged()
        self.assertFalse(self.save(original)["registered"])
        self.assertEqual(self.index.read_bytes(), before)
        self.assertFalse(list(self.index.parent.glob("*.bak")))
        self.assertFalse(self.store.path.exists())

    def test_hard_linked_index_is_not_modified(self):
        self._old_library()
        before = self.index.read_bytes()
        alias = self.index.parent/"linked.sqlite3"
        try:
            os.link(self.index, alias)
        except OSError:
            self.skipTest("Hard links unavailable on this volume")
        with self.assertRaisesRegex(ValueError, "共享链接"):
            self.act("list")
        self.assertEqual(self.index.read_bytes(), before)
        self.assertEqual(alias.read_bytes(), before)

    def test_late_page_response_cannot_repopulate_discarded_session(self):
        page = fixture.links(fixture.N0) + b'<a rel="next" href="/page/2">Next</a>'
        result = self.search(html=page)
        def cancel(_url):
            self.act("discard", handle=result["session"])
            return fixture.links(fixture.N45)
        with patch.object(site, "get", side_effect=cancel), self.assertRaisesRegex(ValueError, "取消"):
            self.act("page", session=result["session"], id=result["next"], confirm=True)
        self.assertNotIn(result["session"], desk._leases)
        self.assertFalse(self.index.exists())
