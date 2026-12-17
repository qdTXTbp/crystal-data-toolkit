"""Restart report generation without trusting cancelled jobs or rendering twice."""
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

import test_workflow_groups as fixtures
from workbench import publication, report_jobs, workflow_groups as groups, outputs
from workbench.store import Projects

# Interrupt a second interpreter before it writes the ZIP central directory.
CRASH = """
import os, sys, json
from pathlib import Path
from workbench import workflow_groups as groups
from workbench.store import Projects
store=Projects(Path(sys.argv[1]))
body=json.loads(sys.argv[2])
def tick(message,*args,**kwargs):
    if message.startswith('生成第 2 '):
        os._exit(63)
groups.report(store,groups.snapshot(store,body),body,Path(sys.argv[3]),tick)
"""


class ReportResume(TestCase):
    def setUp(self):
        f=self.f=fixtures.GroupTests()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.group=f.finish(f.begin())
        self.folder=f.root/"分析结果"
        self.opts=dict(operation="peaks",kind="supplement",formats=["html"])
        self.body=dict(action="export",project=f.p,group=self.group["id"],**self.opts)
        self.body["token"]=self.summary()["token"]

    def summary(self):
        return self.f.act("summary",self.group,**self.opts)

    def run_export(self,progress=lambda *a,**kw: None):
        db=self.f.db
        return groups.report(db,groups.snapshot(db,self.body),self.body,self.folder,progress)

    def fail_second(self):
        def fail(message,*args,**kwargs):
            if message.startswith("生成第 2 "):
                raise OSError("interrupted")
        with self.assertRaises(OSError):
            self.run_export(fail)
        self.assertEqual(self.summary()["resume_candidates"],1)
        self.assertFalse(outputs.history(self.f.db,self.f.p)["items"])

    def test_process_exit_without_central_directory_and_new_background_job(self):
        f=self.f
        proc=subprocess.run([sys.executable,"-B","-c",CRASH,str(f.db.path.resolve()),
            json.dumps(self.body),str(self.folder.resolve())],
            cwd=Path(__file__).resolve().parents[1],timeout=60,check=False)
        self.assertEqual(proc.returncode,63)
        f.db=Projects(f.db.path)
        summary=self.summary()
        self.assertEqual(summary["resume_candidates"],1)
        self.assertFalse(outputs.history(f.db,f.p)["items"])
        with patch.object(publication,"build",wraps=publication.build) as build:
            start=f.act("export_start",self.group,token=summary["token"],**self.opts)
            import time
            until=time.monotonic()+60
            while time.monotonic()<until:
                info=f.act("export_status",job=start["job"])
                if info["status"] in ("done","failed","cancelled"):
                    break
                time.sleep(.05)
            self.assertEqual(info["status"],"done",info)
            self.assertEqual(build.call_count,1)
        result=info["result"]
        self.assertEqual(result["reused"],1)
        self.assertEqual(result["exported"],2)
        with ZipFile(result["path"]) as package:
            self.assertIsNone(package.testzip())
            for i,item in enumerate(self.group["items"],1):
                with ZipFile(BytesIO(package.read(f"{i:04d}.zip"))) as nested:
                    self.assertEqual(json.loads(nested.read("record.json"))["id"],item["results"]["peaks"])
        self.assertEqual(list(self.folder.iterdir()),[Path(result["path"])])
        self.assertNotIn("resume_candidates",self.summary())

    def test_foreign_index_not_removed_when_start_fails(self):
        from workbench import report_recovery
        from uuid import UUID
        uid = UUID(int=1)
        group = groups.snapshot(self.f.db, self.body)
        self.folder.mkdir(exist_ok=True)
        with patch.object(report_recovery, "uuid4", return_value=uid):
            index = report_recovery.Resume(self.f.db, self.folder, group, self.body["token"]).index
            index.write_bytes(b"unrelated")
            with self.assertRaises(FileExistsError):
                self.run_export()
        self.assertEqual(index.read_bytes(), b"unrelated")
        self.assertEqual(list(self.folder.iterdir()), [index])

    def test_replacement_during_registration_survives(self):
        def replace(store, project, kind, path, links, payload):
            other = self.folder/"external"
            other.write_bytes(b"external")
            other.replace(path)
            raise OSError("simulated")
        with patch.object(outputs, "register", side_effect=replace), self.assertRaisesRegex(OSError, "simulated"):
            self.run_export()
        self.assertEqual([p.read_bytes() for p in self.folder.iterdir()], [b"external"])
        self.assertFalse(outputs.history(self.f.db,self.f.p)["items"])

    def test_repeated_failure_retains_only_one_usable_checkpoint(self):
        self.fail_second()
        with patch.object(publication,"build",wraps=publication.build) as build:
            self.fail_second()
            self.assertEqual(build.call_count,0)
        self.assertEqual(len(list(self.folder.glob("*.partial"))),1)
        self.assertEqual(len(list(self.folder.glob("*.index"))),1)
        self.assertEqual(self.run_export()["reused"],1)

    def test_modified_partial_rebuilt(self):
        self.fail_second()
        index=next(self.folder.glob("*.index"))
        _,offset,*_=json.loads(index.read_text(encoding="utf8").splitlines()[1])
        with index.with_suffix(".partial").open("r+b") as file:
            file.seek(offset)
            file.write(b"bad")
        with patch.object(publication,"build",wraps=publication.build) as build:
            self.assertEqual(self.run_export()["reused"],0)
            self.assertEqual(build.call_count,2)

    def test_new_layout_never_reuses_old_bytes_and_cancel_cleans(self):
        self.fail_second()
        self.opts["style"]={"width":160}
        new=self.summary()
        self.assertNotIn("resume_candidates",new)
        self.body.update(self.opts)
        with self.assertRaisesRegex(ValueError,"预览"):
            self.run_export()
        self.body.update(token=new["token"])
        unrelated=self.folder/"other.partial"
        unrelated.write_bytes(b"unrelated")
        def cancel(message,*args,**kwargs):
            if message.startswith("生成第 2 "):
                raise report_jobs.Cancelled()
        with self.assertRaises(report_jobs.Cancelled):
            self.run_export(cancel)
        self.assertEqual(list(self.folder.iterdir()),[unrelated])
        self.assertFalse(outputs.history(self.f.db,self.f.p)["items"])
