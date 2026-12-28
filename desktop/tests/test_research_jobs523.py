"""Local task lifecycle checks, with a separate opt-in real refinement test."""
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import json
import os
import sqlite3
import time
import unittest

from workbench.store import Projects
from workbench import research_jobs as svc
from workbench import gsas_refine
from workbench.components523 import ComponentManager

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs" / "示例工程" / "科研制图" / "精修"


def wait(fn, until, seconds=60):
    timeout = time.monotonic()+seconds
    while time.monotonic()<timeout:
        row=fn()
        if row["status"] in until:
            return row
        if row["status"] not in svc._RUNNING:
            raise AssertionError(row)
        time.sleep(.05)
    raise TimeoutError("local test did not reach required state")


class LocalEngine:
    """A lifecycle-test stub. Its output is not refinement evidence."""
    def __init__(self, root):
        self.root=root
    def status(self):
        return {"ready":True}
    def computation(self):
        from contextlib import nullcontext
        return nullcontext({"root":"","python":""})


class JobTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory(dir=ROOT/"tests")
        self.addCleanup(tmp.cleanup)
        self.folder=Path(tmp.name)
        self.db=Projects(self.folder/"test.sqlite3")
        self.backend=LocalEngine(self.folder)
        self.project=self.db.create("A")["id"]
        self.other=self.db.create("B")["id"]
        def read(name, kind):
            return self.db.import_file(self.project, name, kind, (SOURCE/name).read_bytes())["id"]
        self.asset=read("raw.csv","xrd")
        self.phases=[read(name,"structure") for name in ("Al.cif","Ni.cif")]
        self.body=dict(project=self.project,asset=self.asset,options=dict(
            phases=self.phases,confirmed=True,channel=0,sigma_channel=1,weights="sigma",wavelength=1.5406,
            excluded_ranges=[[30.,32.]],instrument_confirmed=True,instrument={
                "Zero":.036,"Polariz.":.7,"U":2.,"V":-2.,"W":5.,"X":.5,"Y":.4,"Z":0.,"SH/L":.002},
            stages=["background","scale","cell","zero"],cycles=5,background_terms=3))
        self.job=None

    def req(self,action,**kw):
        return svc.handle(self.db,self.backend,dict({"action":action,"project":self.project,
                           "asset":self.asset,"id":self.job},**kw))

    def start(self):
        self.job=svc.start(self.db,self.backend,self.body)["id"]

    def test_no_paths_or_implicit_installs(self):
        with self.assertRaises(ValueError):
            svc.component(self.backend,dict(action="install"))
        with self.assertRaises(ValueError):
            svc.component(self.backend,dict(action="install",confirmed=True,url="http://example.invalid"))
        self.body["options"]["python"]="untrusted.exe"
        with self.assertRaises(ValueError):
            self.start()
        self.assertEqual([],self.req("list")["jobs"])

    def test_cancel_retry_review_requires_same_source(self):
        def active(*args,cancel,**kwargs):
            if not cancel.wait(5):
                raise AssertionError("not cancelled")
            return {}, {"summary":"late"}
        with patch.object(gsas_refine,"run",active):
            self.start()
            wait(lambda:self.req("status"),{"running"})
            self.req("cancel")
            wait(lambda:self.req("status"),{"cancelled"})
        failures=self.job
        with patch.object(gsas_refine,"run",return_value=({},{"summary":"example","rows":[{"value":1}]})):
            self.job=self.req("retry")["id"]
            self.assertNotEqual(failures,self.job)
            row=wait(lambda:self.req("status"),{"review"})
            self.assertEqual(row["retry_of"], failures)
        with self.assertRaises(ValueError):
            self.req("status",project=self.other)
        with self.assertRaises(ValueError):
            self.req("archive",review_sha256="expired")
        with self.assertRaises(ValueError):
            self.start()
        with self.db.connect() as db:
            digest=db.execute("SELECT digest FROM local_research_jobs WHERE id=?",(self.job,)).fetchone()[0]
            db.execute("UPDATE assets SET metadata=? WHERE id=?",(json.dumps({"conditions":{"wave":2}}), self.asset))
        self.assertEqual(self.req("archive",review_sha256=digest)["status"], "stale")
        for p in (self.project, self.other):
            self.assertFalse(self.db.overview(p)["results"])

    def test_schema_migration_and_interruption(self):
        with self.db.connect() as db:
            db.execute("DROP TABLE local_research_jobs")
        self.db=Projects(self.db.path)
        backups=list(self.folder.glob("*.bak"))
        self.assertEqual(len(backups),1)
        self.assertIn(".pre-v523-",backups[0].name)
        with closing(sqlite3.connect(backups[0])) as b:
            self.assertEqual(b.execute("SELECT COUNT(*) FROM assets").fetchone()[0],3)
        with patch.object(gsas_refine,"run",side_effect=ValueError("计算失败")):
            self.start()
            wait(lambda:self.req("status"),{"failed"})
        with self.db.connect() as db:
            db.execute("UPDATE local_research_jobs SET status='running' WHERE id=?",(self.job,))
        self.assertEqual(self.req("status")["status"], "interrupted")
        self.assertFalse(self.db.overview(self.project)["results"])

    @unittest.skipUnless(os.environ.get("CRYSTAL_VERIFY_GSAS_LAB")=="1","explicit local GSAS-II lab")
    def test_real_local_review_and_idempotent_archive(self):
        self.backend=ComponentManager(self.folder/"临时组件",allow_lab=True)
        def component(action,**kw):
            return svc.component(self.backend,dict(action=action,**kw))
        candidate = next(x for x in component("status")["candidates"] if "gsas-lab-" in x["path"])
        linked=component("link",candidate=candidate["id"],confirmed=True)
        wait(lambda:component("progress",job=linked["id"]),{"done"},120)
        self.start()
        wait(lambda:self.req("status"),{"review"},300)
        self.db=Projects(self.db.path)
        preview=self.req("review")
        self.assertTrue(preview["figure"].startswith("iVBOR"))
        self.assertFalse(self.db.overview(self.project)["results"])
        saved=self.req("archive",review_sha256=preview["review_sha256"])
        self.assertEqual(saved["result"],self.req("archive",review_sha256=preview["review_sha256"])["result"])
        r=self.db.result(self.project,saved["result"])
        self.assertEqual(len(r["data"]["gsas_profile"]),2201)
        self.assertEqual(len(r["data"]["gsas_reflections"]),13)
        self.assertEqual(r["params"]["provenance"]["job"],self.job)
        self.assertEqual(len(self.db.overview(self.project)["results"]),1)
        self.assertFalse(self.db.overview(self.other)["results"])
        for entry in r["params"]["provenance"]["inputs"]:
            self.assertEqual(entry["sha256"],sha256((SOURCE/entry["name"]).read_bytes()).hexdigest())
        self.assertNotIn(str(self.folder),json.dumps(r,ensure_ascii=False))
