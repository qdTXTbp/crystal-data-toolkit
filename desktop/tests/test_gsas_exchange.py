from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from server import routes_desktop as routes
from workbench import gsas_exchange as adapter, publication, outputs
from workbench.store import Projects

# Synthetic interchange fixture. The older placeholders are a negative Q case.
CSV = Path(__file__).with_name("gsas_powder.csv").read_bytes()


class Exchange(TestCase):
    def setUp(self):
        temp=TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.db=Projects(self.root/"gsas.db")
        for target,k,v in [(routes,"store",self.db),(routes.settings,"data_root",str(self.root))]:
            mock=patch.object(target,k,return_value=v)
            mock.start()
            self.addCleanup(mock.stop)
        self.p=self.db.create("fixture")["id"]
        self.raw=("2theta,counts,sigma\n"+"".join(f"{20+i*.25},{100+i*i},{i+1}\n" for i in range(12))).encode()
        self.a=self.db.import_file(self.p,"raw.csv","xrd",self.raw,conditions={"wavelength_angstrom":1.5406})["id"]
        self.body=dict(project=self.p,asset=self.a)
        self.opt=dict(confirmed=True,wavelength=1.5406,channel=0)

    def table(self,raw):
        return self.db.import_file(self.p,"powder.csv","table",raw)["id"]

    def test_xye_and_version(self):
        def run(**kw):
            return routes.gsas_exchange(dict(self.body,action="export",options={**self.opt,**kw}))
        out=run(weights="counts")
        two=Path(out["path"])
        self.assertEqual(two.suffix,".xye")
        self.assertEqual(two.read_text().splitlines()[2],"20 100")
        three=Path(run(weights="sigma",sigma_channel=1)["path"])
        self.assertNotEqual(two,three)
        self.assertEqual(three.read_text().splitlines()[-1],"22.75 221 12")
        self.assertEqual(len(three.read_text().splitlines()),14)
        self.assertEqual(outputs.inspect(self.db,self.p,out["output"],two.parent)["status"],"verified")
        self.assertEqual(self.db.asset(self.p,self.a)["content"],self.raw)
        for bad in [{},dict(weights="sigma",sigma_channel=0),dict(weights="counts",confirmed=False),
                    dict(weights="counts",wavelength=1.54)]:
            with self.assertRaises(ValueError):
                run(**bad)

    def test_round_trip(self):
        opt=dict(self.opt,table=self.table(CSV))
        preview=routes.gsas_exchange(dict(self.body,action="preview",options=opt))
        self.assertTrue(preview["plot"])
        self.assertFalse(self.db.overview(self.p)["results"])
        body=dict(self.body,operation=adapter.OP)
        rec=routes.project_analyze(dict(body,options=preview["params"]))
        self.assertEqual(rec["data"]["summary"],preview["summary"])
        self.assertEqual(len(rec["params"]["provenance"]["inputs"]),2)
        self.assertEqual(rec["data"]["gsas_profile"][-1][-1],-1)
        self.assertAlmostEqual(rec["data"]["metrics"]["正权重点 RMSE"],(2/3)**.5)
        self.assertEqual(routes.project_analyze(dict(body,parent=rec["id"]))["data"],rec["data"])
        csv=routes.project_csv(dict(id=[self.p],result=[rec["id"]]))
        data=Path(csv["path"]).read_bytes()
        self.assertEqual(len(data.splitlines()),13)
        with ZipFile(BytesIO(publication.build(rec,"test",{}))) as z:
            self.assertIn("figure.svg",z.namelist())
            self.assertEqual(z.read("gsas-profile.csv"),data)

    def test_pdcif_provenance_publication_and_replay(self):
        folder = Path(__file__).parents[1]/"docs"/"示例工程"
        item = self.db.import_file(self.p, "model.cif", "gsas_cif",
                                   (folder/"GSAS-精修示意.cif").read_bytes())
        ref = self.db.asset(self.p, item["id"])
        options = dict(self.opt, table=self.table(CSV), refinement=item["id"],
                       refinement_sha256=ref["sha256"], refinement_block="demo_pwd_0",
                       mass_unit="fraction", same_refinement=True)
        for change in [dict(mass_unit="percent"), dict(refinement_sha256="old"),
                       dict(same_refinement=False), dict(refinement_block="phase_2")]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.db.calculate(self.p, self.a, adapter.OP, {**options, **change})
        preview = routes.gsas_exchange(dict(self.body, action="preview", options=options))
        self.assertEqual(preview["gsas_site_count"], 4)
        self.assertEqual(preview["gsas_phases"][0]["质量分数 (%)"], 62.5)
        self.assertFalse(self.db.overview(self.p)["results"])
        body = dict(self.body, operation=adapter.OP)
        rec = routes.project_analyze(dict(body, options=preview["params"]))
        self.assertEqual(rec["params"]["provenance"]["inputs"][-1]["sha256"], ref["sha256"])
        self.assertEqual(rec["data"]["gsas_sites"], preview["gsas_sites"])
        self.assertEqual(routes.project_analyze(dict(body, parent=rec["id"]))["data"], rec["data"])
        with ZipFile(BytesIO(publication.build(rec, "test", {}))) as z:
            self.assertIn("Model B", z.read("gsas-phases.csv").decode("utf-8-sig"))
            self.assertEqual(len(z.read("gsas-sites.csv").splitlines()), 5)
            self.assertIn("gsas-profile.csv", z.namelist())

    def test_mismatch_and_malformed(self):
        for old,new in [(b"20,100",b"20.01,100"),(b"20,100",b"20,101"),(b"PXC",b"PNT"),
                        (b"1.540600",b"1.541"),(b"1,99",b"-1,99"),(b"1,99",b"1,nan"),
                        (b"y_bkg",b"ycalc"),(b"Lam",b"Lam1")]:
            self.assertIn(old,CSV)
            with self.subTest(change=new),self.assertRaises(ValueError):
                self.db.calculate(self.p,self.a,adapter.OP,dict(self.opt,table=self.table(CSV.replace(old,new,1))))
        for raw in [CSV+CSV, b"\n".join(CSV.splitlines()[:-1])]:
            with self.assertRaises(ValueError):
                self.db.calculate(self.p,self.a,adapter.OP,dict(self.opt,table=self.table(raw)))
        with self.assertRaises(ValueError):
            self.db.calculate(self.p,self.a,adapter.OP,dict(self.opt,table=self.table(CSV),table_sha256="stale"))
        self.assertFalse(self.db.overview(self.p)["results"])

    def test_precision_and_signed_data(self):
        self.assertTrue(adapter.matches(20.1235,20.1234567))
        self.assertFalse(adapter.matches(20.1234,20.1234567))
        for bad in [self.raw.replace(b",100,",b",-5,"),self.raw.replace(b",100,",b",5.3,"),
                    self.raw.replace(b"20.25,",b"20.00001,")]:
            a=self.db.import_file(self.p,"bad.csv","xrd",bad)["id"]
            with self.assertRaises(ValueError):
                adapter.export_xye(self.db.asset(self.p,a),dict(self.opt,weights="counts"))
