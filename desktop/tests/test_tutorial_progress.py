import json
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from workbench import archive, outputs, tutorial
from workbench.store import Projects


class TutorialProgress(unittest.TestCase):
    def test_resume_and_restore(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as folder:
            root = Path(folder)
            db = Projects(root/"demo.db")
            for index,kind in enumerate(("raman","gem","xrd"),1):
                request = {"kind":kind,"action":"start"}
                demo = tutorial.handle(db,request)
                self.assertEqual(demo["step"],1)
                project = demo["project"]
                change = {"action":"step","project":project}
                updated = tutorial.handle(db,dict(change,step=index))
                self.assertEqual(updated["step"],index)
                self.assertEqual(tutorial.handle(Projects(db.path),request),updated)
                for invalid in (None,0,4,True,"1"):
                    with self.assertRaises(ValueError):
                        tutorial.handle(db,dict(change,step=invalid))
            self.assertEqual(len(db.list()),3)
            other = next(r for r in db.overview(project)["results"] if r["id"]!=demo["result"])
            path = root/"demo.zip"
            path.write_bytes(b"mock")
            outputs.register(db,project,"publication",path,[(other["id"],None)])
            self.assertFalse(tutorial.progress(db,project)["exported"])
            outputs.register(db,project,"publication",path,[(demo["result"],None)])
            self.assertTrue(tutorial.progress(db,project)["exported"])
            backup = Path(archive.backup(db,root)["path"])
            def restore(path):
                return Projects(Path(archive.restore(path,root)["path"])/"项目"/"projects.sqlite3")
            copy = restore(backup)
            for sample in db.list():
                key = sample["id"]
                self.assertEqual(tutorial.progress(copy,key),tutorial.progress(db,key))
            v2 = root/"old.crystalbackup"
            with ZipFile(backup) as src, ZipFile(v2,"w") as out:
                meta=json.loads(src.read("manifest.json"))
                meta["schema"]=2
                del meta["tables"]["tutorials"]
                out.writestr("manifest.json",json.dumps(meta))
                for table in meta["tables"]:
                    name=table+".jsonl"
                    out.writestr(name,src.read(name))
            old=restore(v2)
            self.assertIsNone(tutorial.progress(old,project))
            self.assertEqual(old.list(),db.list())
            fresh=tutorial.handle(db,{"action":"create","kind":"raman"})
            self.assertEqual(tutorial.handle(db,{"action":"start","kind":"raman"}),fresh)
            self.assertEqual(len(db.list()),4)
