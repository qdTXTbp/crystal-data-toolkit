import json
from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from server import routes_desktop as routes
from workbench import documents, extensions, outputs, protection, tables, workflow_groups, workflows
from workbench.store import Projects
from test_workflows import node, spec


class Protection(TestCase):
    def test_first_open_waits_for_the_project_schema_and_still_detects_damage(self):
        from concurrent.futures import ThreadPoolExecutor
        from contextlib import closing
        import sqlite3
        from threading import Event
        from workbench.store import _schema_lock
        path = self.root / "首次启动.sqlite3"
        opened = Event()

        def read():
            opened.set()
            return protection.current_hint(path)

        with ThreadPoolExecutor(max_workers=1) as pool:
            with _schema_lock, closing(sqlite3.connect(path)) as db:
                db.execute("BEGIN IMMEDIATE")
                future = pool.submit(read)
                self.assertTrue(opened.wait(3))
                with self.assertRaises(TimeoutError):
                    future.result(timeout=0.2)
                db.execute("CREATE TABLE projects (id TEXT PRIMARY KEY)")
                db.commit()
            self.assertFalse(future.result(timeout=5)["unreadable"])
        path.write_bytes(b"invalid SQLite header")
        self.assertTrue(protection.current_hint(path)["unreadable"])

    def setUp(self):
        temp=tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.db=Projects(self.root/"项目"/"projects.sqlite3")
        self.p=self.db.create("合成 · A")["id"]
        self.a=self.curve(self.p)
        self.result=self.db.calculate(self.p,self.a,"peaks",{"distance":1})["id"]
        self.folder=self.root/"分析结果"
        self.folder.mkdir()
        self.path=self.folder/"拉曼_001.jsonl"
        self.path.write_bytes(b'{"x":1,"y":2}\n')
        self.out=outputs.register(self.db,self.p,"extension",self.path,[(self.result,None)])
        for hook in (patch.object(routes,"project_path",return_value=self.db.path),
                     patch.object(routes.settings,"data_root",return_value=self.root)):
            hook.start()
            self.addCleanup(hook.stop)

    def curve(self,p):
        raw=("x,y\n"+"".join(f"{x/2},{1+max(0,8-2*abs(x/2-10))}\n" for x in range(41))).encode()
        return self.db.import_file(p,"demo.csv","raman",raw,conditions={"intensity_unit":"a.u.","laser_nm":532})["id"]

    def act(self,action,**kw):
        return routes.project_protection(dict(action=action,**kw))

    def package(self,p):
        preview=self.act("preview",project=p)
        return Path(self.act("export",project=p,confirmed=True,review=preview["review"])["path"])

    def edit(self):
        self.sheet=self.db.import_file(self.p,"draft.csv","table",b"x,y\n1,2")["id"]
        q=dict(project=self.p,asset=self.sheet)
        original=tables.handle(self.db,q)
        tables.handle(self.db,dict(q,action="draft",sha256=original["sha256"],
                      rows=[["x","y"],["1","21"]],header=True,columns=[{"role":"X"},{"role":"Y"}]))
        revision=tables.handle(self.db,dict(q,paged=True))["revision"]
        self.sheet_view=dict(sha256=original["sha256"],revision=revision,rows=2,cols=2,
                             r=1,c=1,endR=0,endC=0,firstRow=0,firstCol=0,chart=True)
        documents.layout(self.db,self.db.overview(self.p),dict(
            tabs=[dict(asset=self.a,result=self.result,view="plot")],active=self.result,ratio=.6,
            sheetViews={self.sheet:self.sheet_view}))

    def check_copy(self,target):
        root=Path(target["path"])
        self.assertNotEqual(root,self.root)
        copy=Projects(root/"项目"/"projects.sqlite3")
        self.assertEqual(copy.result(self.p,self.result),self.db.result(self.p,self.result))
        self.assertEqual(outputs.inspect(copy,self.p,self.out,root/"分析结果")["status"],"verified")
        self.assertEqual(extensions.manage(copy,dict(action="catalog"))["installed"],[])
        draft=tables.handle(copy,dict(project=self.p,asset=self.sheet))["draft"]
        self.assertEqual(draft["rows"][1][1],"21")
        layout=documents.read(copy,copy.overview(self.p))
        self.assertEqual(layout["active"],self.result)
        self.assertEqual(layout["sheetViews"][self.sheet],self.sheet_view)
        restored=tables.handle(copy,dict(project=self.p,asset=self.sheet,paged=True))
        self.assertEqual(restored["revision"],self.sheet_view["revision"])
        return copy

    def test_filename_cases(self):
        cases=json.loads(Path(__file__).with_name("protection_filenames.json").read_text(encoding="utf8"))
        self.assertEqual(len({v["name"] for v in cases}),16)
        for case in cases:
            self.assertEqual(outputs.valid_filename(case["name"]),case["ok"],case)

    def test_package_round_trip_scope(self):
        self.edit()
        other=self.db.create("unrelated")["id"]
        self.curve(other)
        (self.folder/"outside.csv").write_bytes(b"outside")
        path=self.package(self.p)
        with ZipFile(path) as z:
            self.assertNotIn(other.encode(),z.read("projects.jsonl"))
            self.assertNotIn("outside.csv",str(z.namelist()))
            self.assertIn("outputs/"+self.out,z.namelist())
        copy=self.check_copy(self.act("import",path=str(path)))
        self.assertEqual([r["id"] for r in copy.list()],[self.p])
        self.assertEqual(len(self.check_copy(self.act("import",path=str(self.package(None)))).list()),2)
        self.assertEqual(len(self.db.list()),2)

    def test_preset_scope_and_damaged_source(self):
        routes.project_presets(dict(domain="publication",title="blue",value=dict(width=88)))
        limited=self.act("preview",project=self.p)
        self.assertEqual(limited["counts"]["presets"],0)
        full=self.act("preview",project=None)
        self.assertEqual(full["counts"]["presets"],1)
        routes.project_presets(dict(domain="panels",title="two",value={"n":2}))
        with self.assertRaisesRegex(ValueError,"重新预览"):
            self.act("export",project=None,confirmed=True,review=full["review"])
        first=self.act("snapshot")
        self.db.path.write_bytes(b"broken application database")
        self.assertTrue(self.act("catalog")["unreadable"])
        restored=self.act("recover",id=first["id"])
        root=Path(restored["path"])
        with patch.object(routes.settings,"data_root",return_value=root):
            self.assertEqual(routes.project_presets(dict(domain="publication"))["items"][0]["value"]["width"],88)
        self.assertEqual(self.db.path.read_bytes(),b"broken application database")

    def test_group_closure(self):
        q=self.db.create("linked")["id"]
        b=self.curve(q)
        self.db.create("unrelated")
        flow=workflows.handle(self.db,dict(action="save",title="R",spec=spec("raman",node("peaks",distance=1))))
        group=routes.workflow_groups(dict(action="start",project=self.p,template=flow["id"],asset=self.a,
                                          items=[dict(project=self.p,asset=self.a),dict(project=q,asset=b)]))
        for key in (q,self.p):
            result=self.act("import",path=str(self.package(key)))
            copy=Projects(Path(result["path"])/"项目"/"projects.sqlite3")
            self.assertEqual({r["id"] for r in copy.list()},{self.p,q})
            with copy.connect() as db:
                self.assertEqual(len(workflow_groups.read(db,self.p,group["id"])["ids"]),2)

    def test_confirmation_and_omissions(self):
        prev=self.act("preview",project=self.p)
        self.path.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError,"重新预览"):
            self.act("export",project=self.p,confirmed=True,review=prev["review"])
        self.path.unlink()
        prev=self.act("preview",project=self.p)
        self.assertEqual(prev["unavailable"],1)
        with self.assertRaisesRegex(ValueError,"缺失"):
            self.act("export",project=self.p,confirmed=True,review=prev["review"])
        export=self.act("export",project=self.p,confirmed=True,review=prev["review"],allow_missing=True)
        with ZipFile(export["path"]) as z:
            self.assertNotIn("outputs/"+self.out,z.namelist())
        self.assertEqual(self.act("import",path=export["path"])["unavailable"],1)
        self.assertFalse(list((self.root/"项目包").glob("*.partial")))

    def test_reject_bad_package(self):
        self.edit()
        valid=self.package(self.p)
        for member in ("../unsafe","drafts.jsonl","assets.jsonl","outputs/"+self.out):
            bad=valid.with_name("bad.crystalproject")
            with ZipFile(valid) as src,ZipFile(bad,"w") as dst:
                for k in src.namelist():
                    data=src.read(k)
                    if k==member:
                        data=data.replace(b'21',b'22') if k=="drafts.jsonl" else b""
                    dst.writestr(k,data)
                if member.startswith(".."):
                    dst.writestr(member,b"no")
            with self.subTest(member=member),self.assertRaises(ValueError):
                self.act("import",path=str(bad))
        self.assertFalse(list((self.root/"恢复副本").iterdir()))
        self.assertEqual(len(self.db.list()),1)

    def test_wrong_draft_asset_is_rejected_before_publishing_a_copy(self):
        from hashlib import sha256
        self.edit()
        valid=self.package(self.p)
        with ZipFile(valid) as src:
            files={k:src.read(k) for k in src.namelist()}
        wrong="0"*32 if self.sheet!="0"*32 else "1"*32
        drafts=files["drafts.jsonl"].replace(self.sheet.encode(),wrong.encode())
        self.assertNotEqual(drafts,files["drafts.jsonl"])
        files["drafts.jsonl"]=drafts
        for rehashed in (False,True):
            if rehashed:
                meta=json.loads(files["protection.json"])
                meta["extra"]["drafts"]["sha256"]=sha256(drafts).hexdigest()
                files["protection.json"]=json.dumps(meta).encode()
            bad=valid.with_name(f"wrong-{rehashed}.crystalproject")
            with ZipFile(bad,"x") as dst:
                for name,content in files.items():
                    dst.writestr(name,content)
            reason="原库保持不变" if rehashed else "工作台附属数据校验失败"
            with self.subTest(rehashed=rehashed), self.assertRaisesRegex(ValueError,reason):
                self.act("import",path=str(bad))
            self.assertFalse(list((self.root/"恢复副本").iterdir()))
        self.assertEqual(len(self.db.list()),1)

    def test_incremental_versions_and_recovery(self):
        self.edit()
        first=self.act("snapshot")
        self.assertEqual(self.act("catalog")["drafts"],1)
        self.assertEqual(self.act("catalog")["recent"]["id"],self.p)
        self.assertTrue(self.act("tick")["skipped"])
        self.db.calculate(self.p,self.a,"peaks",{"distance":2})
        second=self.act("tick")
        self.assertGreater(second["shared"],0)
        self.assertLess(second["added"],second["logical"])
        self.assertEqual(len(self.check_copy(self.act("recover",id=first["id"])).overview(self.p)["results"]),1)
        self.assertEqual(len(self.check_copy(self.act("recover",id=second["id"])).overview(self.p)["results"]),2)
        self.assertEqual(len(self.db.overview(self.p)["results"]),2)
        self.act("automatic",enabled=False)
        self.db.create("new")
        self.assertTrue(self.act("tick")["skipped"])
        self.assertEqual(len(self.act("catalog")["points"]),2)

    def test_retention_and_damage(self):
        manual=self.act("snapshot")
        with patch.object(protection,"KEEP",2):
            for i in range(4):
                self.db.create("extra"+str(i))
                self.act("tick")
        points=self.act("catalog")["points"]
        self.assertEqual(len(points),3)
        self.assertEqual(points[-1]["id"],manual["id"])
        self.act("recover",id=manual["id"])
        with protection.vault(self.root) as db:
            db.execute("UPDATE blocks SET compressed=?",(b"damaged",))
        with self.assertRaises(ValueError):
            self.act("recover",id=manual["id"])
        self.assertEqual(len(self.db.list()),5)

    def test_chunk_reuse_and_recovery_after_interruption(self):
        payload=b"a"*(1024*1024)+b"b"*(1024*1024)+b"c"*128
        file=self.folder/"rows.tsv"
        file.write_bytes(payload)
        key=outputs.register(self.db,self.p,"extension",file,[(self.result,None)])
        first=self.act("snapshot")
        self.db.create("only a new sample name")
        second=self.act("snapshot")
        self.assertGreaterEqual(second["shared"],len(payload))
        self.assertLess(second["added"],len(payload)//20)
        with patch.object(protection.Incremental,"write",side_effect=OSError("no space")):
            with self.assertRaises(OSError):
                self.act("snapshot")
        self.assertEqual(len(self.act("catalog")["points"]),2)
        file.unlink()
        target=Path(self.act("recover",id=first["id"])["path"])
        self.assertEqual((target/"分析结果"/file.name).read_bytes(),payload)
        copy=Projects(target/"项目"/"projects.sqlite3")
        self.assertEqual(outputs.inspect(copy,self.p,key,target/"分析结果")["status"],"verified")
        self.assertFalse(file.exists())

    def test_verify_recovery_in_scratch_only(self):
        self.edit()
        point=self.act("snapshot")
        self.path.unlink()
        second=self.act("snapshot")
        saved=self.db.path.read_bytes()
        before=self.act("catalog")
        for snapshot,missing in ((point,0),(second,1)):
            result=self.act("verify",id=snapshot["id"])
            self.assertEqual(result,dict(verified=True,id=snapshot["id"],counts=snapshot["counts"],
                                         unavailable=missing))
            self.assertFalse((self.root/"恢复副本").exists())
        self.assertEqual(self.act("catalog"),before)
        self.assertEqual(self.db.path.read_bytes(),saved)
        self.assertFalse(self.path.exists())
        self.assertFalse([p for p in (self.root/"备份"/"增量").iterdir() if p.is_dir()])
        with self.assertRaises(ValueError):
            self.act("verify",id="../not-a-point")

    def test_verify_does_not_trust_summary_or_live_store(self):
        point=self.act("snapshot")
        another=self.act("snapshot")
        with protection.vault(self.root) as db:
            db.execute("UPDATE points SET summary=? WHERE id=?",("broken",point["id"]))
        self.db.path.write_bytes(b"unreadable live database")
        status=self.act("catalog")
        self.assertTrue(status["unreadable"])
        self.assertNotIn("vault_unreadable",status)
        first,other=status["points"]
        self.assertEqual(first["id"],another["id"])
        self.assertTrue(other["summary_unreadable"])
        result=self.act("verify",id=point["id"])
        self.assertEqual(result["counts"],point["counts"])
        self.assertEqual(self.db.path.read_bytes(),b"unreadable live database")
        self.assertFalse((self.root/"恢复副本").exists())

    def test_verify_rejects_corrupt_block_without_partial_restore(self):
        first=self.act("snapshot")
        with protection.vault(self.root) as db:
            db.execute("UPDATE blocks SET compressed=?",(b"bad",))
        with self.assertRaises(ValueError):
            self.act("verify",id=first["id"])
        self.assertFalse((self.root/"恢复副本").exists())
        self.assertFalse([p for p in (self.root/"备份"/"增量").iterdir() if p.is_dir()])
        self.assertEqual(len(self.db.list()),1)

    def test_broken_vault_does_not_block_project_recovery(self):
        self.edit()
        valid=self.package(self.p)
        self.act("snapshot")
        vault=self.root/"备份"/"增量"/"recovery.sqlite3"
        vault.write_bytes(b"damaged vault")
        status=self.act("catalog")
        self.assertTrue(status["vault_unreadable"])
        self.assertTrue(status["unreadable"])
        self.assertFalse(status["live_unreadable"])
        self.assertFalse(status["automatic"])
        self.assertEqual(status["drafts"],1)
        self.check_copy(self.act("import",path=str(valid)))
        self.assertEqual(vault.read_bytes(),b"damaged vault")

    def test_failed_snapshot_atomic(self):
        self.act("snapshot")
        with self.db.connect() as db:
            db.execute("UPDATE assets SET content=? WHERE id=?",(b"corrupt",self.a))
        with self.assertRaisesRegex(ValueError,"原件校验"):
            self.act("snapshot")
        point,=self.act("catalog")["points"]
        restored=self.act("recover",id=point["id"])
        copy=Projects(Path(restored["path"])/"项目"/"projects.sqlite3")
        self.assertNotEqual(copy.asset(self.p,self.a)["content"],b"corrupt")
