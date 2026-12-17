from io import BytesIO
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from unittest import TestCase
from zipfile import ZipFile
from unittest.mock import patch

from workbench import archive, peak_library, publication
from workbench.store import Projects
from server import routes_desktop


class PeakLibrary(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = Projects(self.root / "demo.sqlite3")
        self.p = self.db.create("demo")["id"]
        self.entry = dict(title="synthetic", kind="raman", positions=[10.5, 10.3, 42],
                          conditions="laser 532 nm", citation="synthetic test")
        self.row = self.act("save", entry=self.entry)
        raw = ("x,y\n"+"".join(f"{x},{max(0, 4-abs(x-10), 4-abs(x-20))}\n" for x in (i/10 for i in range(301)))).encode()
        self.a = self.db.import_file(self.p,"sample.csv","raman",raw)["id"]
        self.pk = self.db.calculate(self.p, self.a, "peaks", dict(distance=2))
        self.opt = dict(library_id=self.row["id"], library_version=1, tolerance=1)

    def act(self, action, **fields):
        return peak_library.handle(self.db, dict(action=action, **fields))

    def test_snapshot_and_api(self):
        with patch.object(routes_desktop, "store", return_value=self.db):
            self.assertEqual(routes_desktop.spectral_library({"query":"532"})["total"],1)
            result = routes_desktop.project_analyze(dict(project=self.p, asset=self.a,
                        parent=self.pk["id"], operation="peak_match", options=self.opt))
            for _ in range(2):
                fresh=routes_desktop.project_analyze(dict(project=self.p,asset=self.a,
                        operation="peak_match",parent=result["id"]))
                self.assertEqual(fresh["data"],result["data"])
                self.assertEqual(fresh["params"]["source_result"],self.pk["id"])
                result=fresh
        rows = result["data"]["rows"]
        self.assertEqual([v["匹配状态"] for v in rows], ["匹配","实测未解释","参考未检出","范围外"])
        self.assertEqual(rows[0]["参考 (cm⁻¹)"], 10.3)
        self.assertAlmostEqual(rows[0]["实测 − 参考 (cm⁻¹)"], -.3)
        ref = dict(id=self.row["id"],version=1)
        self.act("save", **ref, entry={**self.entry,"positions":[20]})
        with self.assertRaisesRegex(ValueError,"版本"):
            self.db.calculate(self.p,self.a,"peak_match",self.opt,self.pk["id"])
        saved = self.db.result(self.p, result["id"])
        self.assertEqual(saved["params"]["library"], self.row)
        self.assertEqual(saved["params"]["provenance"]["reference_library"]["digest"], self.row["digest"])
        with ZipFile(BytesIO(publication.build(saved,"demo",{}))) as z:
            self.assertEqual(json.loads(z.read("peak-reference.json")),self.row)
            self.assertIn("figure.png", z.namelist())

    def test_revisions(self):
        ref = dict(id=self.row["id"],version=1)
        self.assertEqual(self.act("save",**ref,entry=self.entry),self.row)
        self.act("retire",**ref)
        self.assertEqual(self.act("list")["total"],0)
        self.assertEqual(self.act("list",include_retired=True)["total"],1)
        with self.assertRaisesRegex(ValueError,"刷新"):
            self.act("save", **ref, entry=self.entry)
        self.act("restore", id=ref["id"], version=2)
        self.assertEqual([r["version"] for r in self.act("history",id=ref["id"])["items"]],[3,2,1])
        self.assertEqual(self.act("list",kind="raman",query="SYN")["total"],1)

    def test_bad_input(self):
        for options in (dict(positions=[]),dict(positions=[1,1]),dict(positions=[float("nan")]),
                        dict(positions=[True]),dict(positions=[0],kind="uvvis"),dict(conditions=" "),
                        dict(citation=""),dict(kind="xrd")):
            with self.assertRaises(ValueError):
                self.act("save",entry={**self.entry,**options})
        for changes in (dict(tolerance=0),dict(tolerance=True),dict(library_version=True),dict(library_version=2)):
            with self.assertRaises(ValueError):
                self.db.calculate(self.p,self.a,"peak_match",{**self.opt,**changes},self.pk["id"])
        for kind in ("uvvis","ir"):
            item = self.act("save",entry={**self.entry,"kind":kind})
            with self.assertRaisesRegex(ValueError,"技术"):
                self.db.calculate(self.p,self.a,"peak_match",{**self.opt,"library_id":item["id"]},self.pk["id"])
        with self.db.connect() as db:
            db.execute("UPDATE results SET data='{}' WHERE id=?", (self.pk["id"],))
        with self.assertRaisesRegex(ValueError,"校验"):
            self.db.calculate(self.p,self.a,"peak_match",self.opt,self.pk["id"])

    def test_backup_and_migration(self):
        def copy(path):
            return Projects(Path(archive.restore(path,self.root)["path"])/"项目"/"projects.sqlite3")
        latest = Path(archive.backup(self.db,self.root)["path"])
        self.assertEqual(peak_library.handle(copy(latest),{})["items"],[self.row])
        old = self.root/"v3.crystalbackup"
        with ZipFile(latest) as src, ZipFile(old,"w") as dst:
            meta=json.loads(src.read("manifest.json"))
            meta["schema"]=3
            del meta["tables"]["peak_library"]
            dst.writestr("manifest.json",json.dumps(meta))
            for table in meta["tables"]:
                dst.writestr(table+".jsonl", src.read(table+".jsonl"))
        legacy=copy(old)
        self.assertEqual(legacy.list(),self.db.list())
        self.assertEqual(peak_library.handle(legacy,{})["total"],0)
        with legacy.connect() as db:
            db.execute("DROP TABLE peak_library")
        for _ in range(2):
            self.assertEqual(Projects(legacy.path).list(),self.db.list())
        snapshot, = legacy.path.parent.glob("*.bak")
        db=sqlite3.connect(snapshot)
        try:
            self.assertEqual(db.execute("SELECT id FROM projects").fetchone()[0],self.p)
            self.assertFalse(db.execute("SELECT 1 FROM sqlite_master WHERE name='peak_library'").fetchone())
        finally:
            db.close()
