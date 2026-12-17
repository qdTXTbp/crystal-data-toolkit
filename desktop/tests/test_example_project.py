"""Import the distributed project and independently exercise first-run generation."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from zipfile import ZipFile

from server import routes_desktop as routes
from workbench import first_run, outputs, workflows
from workbench.store import Projects, input_record

HERE = Path(__file__).parent


class ExampleProject(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=HERE)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.live = self.root/"项目"/"projects.sqlite3"
        original = Projects(self.live)
        original.create("PRIVATE-SENTINEL")
        self.hash = hashlib.sha256(self.live.read_bytes()).hexdigest()
        for module, name, value in [(routes.settings,"data_root",str(self.root)),(routes,"project_path",self.live)]:
            service = patch.object(module,name,return_value=value)
            service.start()
            self.addCleanup(service.stop)

    def verify_package(self, path):
        with ZipFile(path) as package:
            self.assertNotIn(b"PRIVATE-SENTINEL",package.read("projects.jsonl"))
            self.assertEqual(package.read("presets.jsonl"),b"")
        res = routes.project_protection(dict(action="import",path=str(path)))
        self.assertEqual(res["unavailable"],0)
        target = Path(res["path"])
        self.assertEqual(target.parent, self.root/"恢复副本")
        db = Projects(target/"项目"/"projects.sqlite3")
        self.assertEqual(hashlib.sha256(self.live.read_bytes()).hexdigest(),self.hash)
        self.assertEqual(len(db.list()),4)
        seen, asset_count, result_count = set(), 0, 0
        for item in db.list():
            p = item["id"]
            overview = db.overview(p)
            asset_count += len(overview["assets"])
            result_count += len(overview["results"])
            for a in overview["assets"]:
                input_record(db.asset(p,a["id"]))
            for file in outputs.history(db,p)["items"]:
                key = file["results"][0]["result"]
                info = outputs.inspect(db,p,file["id"],target/"分析结果",key)
                self.assertEqual(info["status"],"verified")
                record = db.result(p,key)
                with ZipFile(info["path"]) as z:
                    self.assertEqual(json.loads(z.read("record.json")),record)
                    manifest = json.loads(z.read("manifest.json"))
                    for name, digest in manifest["sha256"].items():
                        self.assertEqual(hashlib.sha256(z.read(name)).hexdigest(),digest)
                if record["operation"]=="peaks":
                    seen.add("raman")
                    self.assertEqual([r["x"] for r in record["data"]["rows"]],[464.,608.])
                    catalog = workflows.handle(db,dict(action="list",project=p))
                    run = workflows.handle(db,dict(action="status",project=p,run=catalog["runs"][0]["id"]))
                    self.assertEqual(set(run["state"]["done"]),{"quality","preprocess","peaks","fit"})
                elif record["data"].get("projection"):
                    seen.add("xrd")
                    self.assertAlmostEqual(record["data"]["rows"][1]["相对首图 ΔV (%)"],1.)
                else:
                    seen.add("gem")
                    self.assertEqual(record["params"]["field"],"相对密度")
        self.assertEqual((asset_count,result_count),(7,13))
        self.assertEqual(seen,{"raman","xrd","gem"})

    def test_distributed_archive(self):
        file = HERE.parent/"docs"/"示例工程"/first_run.example_path(self.root).name
        self.verify_package(file)

    def test_offline_install(self):
        network = Mock()
        installer = first_run.Installer(network)
        installer.handle(dict(action="install",keys=["example"],confirm=True))
        installer.worker.join(60)
        self.assertEqual(installer.handle({"action":"status"})["done"],["example"])
        network.assert_not_called()
        path = routes.project_protection(dict(action="catalog"))["example"]
        self.assertEqual(first_run.example_path(self.root),Path(path))
        self.verify_package(path)
        with self.assertRaises(ValueError):
            installer.handle(dict(action="install",keys=["example"],confirm=True))
