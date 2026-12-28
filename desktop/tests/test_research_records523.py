"""Input snapshots, reviewed method parameters, rollback and print density."""
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
import json
from unittest.mock import patch
from zipfile import ZipFile

from test_research523 import ResearchTest
from workbench import archive, publication, project_package, research
from workbench.store import pack, Projects


class ResearchRecords(ResearchTest):
    def setUp(self):
        super().setUp()
        self.root = self.db.path.parent
        self.a = self.asset("钻石磷光.csv")
        self.options = dict(group="体色", category="磷光")
        self.op = "phosphorescence"

    def compute(self):
        return self.db.calculate(self.project, self.a, self.op, self.options)

    def test_source_edited_during_calculation_never_commits(self):
        spec = research.METHODS[self.op]

        def edited(ctx, params):
            result = spec.run(ctx, params)
            with self.db.connect() as db:
                db.execute("UPDATE assets SET metadata=json_set(metadata,'$.conditions.point','new') WHERE id=?",
                           (self.a,))
            return result

        with patch.dict(research.METHODS, {self.op:replace(spec,run=edited)}):
            with self.assertRaisesRegex(ValueError, "发生变化"):
                self.compute()
        self.assertFalse(self.db.overview(self.project)["results"])

    def test_preview_keeps_export_density_and_version(self):
        item = self.compute()
        cfg = publication.style({"width": 70, "dpi": 600})
        spec = research.METHODS[self.op]
        from workbench.result_tables import matrix
        rows = item["data"]
        density = []

        def draw(fig, data, style):
            density.append(style["dpi"])
            return spec.draw(fig,data,style)

        with patch.dict(research.METHODS, {self.op:replace(spec,draw=draw)}):
            publication.render(rows, *matrix(rows), cfg, True)
            publication.render(rows, *matrix(rows), cfg, False)
        self.assertEqual(density,[150,600])
        self.assertEqual(cfg["dpi"],600)
        self.assertEqual(item,self.db.result(self.project,item["id"]))

    def test_detect_damage_before_showing_a_saved_result(self):
        sample = self.compute()
        with self.db.connect() as db:
            db.execute("UPDATE results SET data=json_set(data,'$.summary','changed') WHERE id=?",(sample["id"],))
        with self.assertRaisesRegex(ValueError, "内容与归档摘要"):
            self.db.result(self.project,sample["id"])
        with self.db.connect() as db:
            db.execute("UPDATE results SET data=?,params=json_set(params,'$.normalize','count') WHERE id=?",
                       (pack(sample["data"]),sample["id"]))
        with self.assertRaisesRegex(ValueError, "参数或版本"):
            self.db.result(self.project,sample["id"])

    def test_versions_and_input_set_survive_backup_and_project_package(self):
        result = self.compute()
        revision = self.db.calculate(self.project,self.a,self.op,dict(self.options,normalize="count"),result["id"])
        main = self.asset("分层采样.csv")
        base = self.asset("采样底图.csv")
        geo = self.db.calculate(self.project,main,"sample_map",
            dict(sample="编号",east="经度",north="纬度",input_crs="4326",base=base,credit="自绘"))
        with self.db.connect() as db:
            db.execute("UPDATE assets SET metadata=json_set(metadata,'$.conditions.point','later') WHERE id=?",
                       (self.a,))
        backup = archive.backup(self.db,self.root)
        for kind in (None,self.project,"backup"):
            if kind == "backup":
                saved = archive.restore(Path(backup["path"]),self.root)
            else:
                review = project_package.preview(self.db,self.root,kind)
                bundle = project_package.export(self.db,self.root,
                          dict(project=kind,confirmed=True,review=review["review"]))
                saved = project_package.restore(Path(bundle["path"]),self.root)
            copy = Projects(Path(saved["path"])/"项目/projects.sqlite3")
            for original in (result,revision,geo):
                self.assertEqual(copy.result(self.project,original["id"]),original)
            self.assertEqual(len(copy.overview(self.project)["results"]),3)

    def test_changed_inner_records_rejected_even_when_container_is_rebuilt(self):
        self.compute()
        good = Path(archive.backup(self.db,self.root)["path"])
        with ZipFile(good) as z:
            items = {name:z.read(name) for name in z.namelist()}
        for field in ("params","data","asset","version","id","engine"):
            row = json.loads(items["results.jsonl"])
            if field in ("params","version"):
                model = json.loads(row["params"])
                if field == "params":
                    model["normalize"] = "count"
                else:
                    model["provenance"]["version"] = 12
                row["params"] = pack(model)
            elif field == "data":
                row["data"] = pack(dict(json.loads(row["data"]),summary="untrusted"))
            else:
                row[field] = "a"*32
            raw = (pack(row)+"\n").encode()
            meta = json.loads(items["manifest.json"])
            meta["tables"]["results"]["sha256"] = sha256(raw).hexdigest()
            revised = dict(items, **{"results.jsonl":raw,"manifest.json":pack(meta).encode()})
            bad = self.root/(field+".crystalbackup")
            with ZipFile(bad,"w") as z:
                for name,data in revised.items():
                    z.writestr(name,data)
            with self.assertRaisesRegex(ValueError,"科研图表"):
                archive.restore(bad,self.root)
        self.assertFalse(list((self.root/"恢复副本").rglob("*")))
        self.assertEqual(len(self.db.overview(self.project)["results"]),1)
