from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from server import routes_desktop as routes
from workbench import archive,cif_index
from workbench.store import Projects
from test_crystal_views import cif


class CifIndex(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.db=Projects(self.root/"samples.sqlite3")
        self.p=self.db.create("Test")["id"]
        self.items=[]
        for i in range(18):
            raw=cif(i+4).replace(b"data_test",b"data_test\n_chemical_formula_sum 'Si O'\n_space_group_IT_number 1")
            a=self.db.import_file(self.p,f"s{i}.cif","structure",raw)
            self.items.append(dict(project=self.p,id=a["id"]))

    def test_step_search_restore(self):
        with patch.object(routes,"store",return_value=self.db):
            def ask(**kwargs):
                return routes.cif_search(dict(action="search",**kwargs))
            self.assertEqual(routes.cif_search({"action":"index"})["remaining"],2)
            self.assertEqual(routes.cif_search({"action":"index"})["remaining"],0)
            self.assertEqual(routes.cif_search({"action":"index"})["processed"],0)
            data=ask(group="p1",elements="si,O",formula="SiO",ranges={"a":[4,6],"volume":[None,288.1]})
            self.assertEqual(data["total"],3)
            self.assertEqual(data["items"][0]["origin"],"CIF")
            self.assertEqual(ask(group="1",elements="S")["total"],0)
            self.assertEqual(ask(group="1",query="s11")["total"],1)
            with self.assertRaises(ValueError):
                ask(ranges={"c":[6,2]})
            backup=Path(archive.backup(self.db,self.root)["path"])
            copy=Projects(Path(archive.restore(backup,self.root)["path"])/"项目"/"projects.sqlite3")
            self.assertEqual(cif_index.index(copy,{})["remaining"],2)

    def test_integrity_and_diffs(self):
        c=self.db.calculate(self.p,self.items[0]["id"],"contrast",dict(items=self.items[:2]))
        self.assertEqual(c["data"]["rows"][1]["Δa (Å)"],1)
        self.assertAlmostEqual(c["data"]["rows"][1]["相对首图 ΔV (%)"],25)
        with self.db.connect() as db:
            db.execute("UPDATE assets SET content=? WHERE id=?",(b"bad",self.items[0]["id"]))
        cif_index.index(self.db,{"rebuild":True})
        result=cif_index.search(self.db,{})
        self.assertEqual(result["failed"],1)
        self.assertEqual(result["total"],15)
