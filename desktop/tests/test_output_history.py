import base64
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from server import routes_desktop as routes
from workbench import archive, outputs
from workbench.store import Projects


class History(unittest.TestCase):
    def test_export_links(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as tmp:
            root = Path(tmp)
            db = Projects(root/"samples.db")
            project = db.create("Demo")["id"]
            asset = db.import_file(project,"s.csv","raman",b"X,Y\n1,2\n2,4\n3,2")["id"]
            first = db.calculate(project,asset,"peaks",{})["id"]
            with patch.object(routes,"store",return_value=db):
                child = routes.project_analyze(dict(project=project,asset=asset,operation="peaks",
                                                    parent=first,options={"baseline":"linear"}))
            result = child["id"]
            self.assertEqual(child["params"]["provenance"]["changes"],{"baseline":["none","linear"]})
            self.assertEqual(child["params"]["provenance"]["parent_version"],1)
            self.assertEqual(db.result(project,first)["params"]["baseline"],"none")
            query = {"id":[project],"result":[result]}
            folder = root/"分析结果"
            with patch.object(routes,"store",return_value=db), patch.object(routes.settings,"data_root",return_value=root):
                routes.project_publication(dict(query,preview=["1"]))
                self.assertEqual(outputs.history(db,project)["items"],[])
                saved = routes.project_publication(query)
                routes.project_csv(query)
                routes.project_json(query)
                routes.project_report(query)
                info = routes.project_outputs(dict(action="verify",project=project,
                                                   output=saved["output"],result=result))
                self.assertEqual(info["status"],"verified")
                with ZipFile(saved["path"]) as z:
                    self.assertEqual(base64.b64decode(info["image"]),z.read("figure.png"))
                history = routes.project_outputs(dict(action="list",project=project))
            self.assertEqual([r["kind"] for r in history["items"]],["report","json","csv","publication"])
            self.assertEqual(len(history["items"][0]["results"]),2)
            self.assertEqual(history["items"][-1]["results"][0]["parent"],first)
            with self.assertRaises(LookupError):
                outputs.inspect(db,project,saved["output"],folder,first)
            with self.assertRaises(LookupError):
                outputs.inspect(db,db.create("other")["id"],saved["output"],folder)
            backup = archive.backup(db,root)
            target = Path(archive.restore(Path(backup["path"]),root)["path"])
            copy = Projects(target/"项目"/"projects.sqlite3")
            self.assertEqual(outputs.history(copy,project),history)
            self.assertEqual(outputs.inspect(copy,project,saved["output"],target/"分析结果")["status"],"missing")
            Path(saved["path"]).write_bytes(b"changed")
            changed = outputs.inspect(db,project,saved["output"],folder,result)
            self.assertEqual(changed["status"],"changed")
            self.assertNotIn("image",changed)
            legacy = root/"old.crystalbackup"
            with ZipFile(backup["path"]) as src, ZipFile(legacy,"x") as dest:
                meta = json.loads(src.read("manifest.json"))
                meta["schema"] = 1
                meta["tables"] = {t:meta["tables"][t] for t in archive.BASE_TABLES}
                for table in meta["tables"]:
                    dest.writestr(table+".jsonl",src.read(table+".jsonl"))
                dest.writestr("manifest.json",json.dumps(meta))
            old = Path(archive.restore(legacy,root)["path"])
            self.assertEqual(outputs.history(Projects(old/"项目"/"projects.sqlite3"),project)["items"],[])
