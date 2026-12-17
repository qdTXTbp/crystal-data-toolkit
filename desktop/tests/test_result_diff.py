from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from server import routes_desktop as routes
from workbench import tutorial
from workbench.store import Projects, pack


class ResultDiff(TestCase):
    def setUp(self):
        temp=TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(temp.cleanup)
        self.db=Projects(Path(temp.name)/"合成.db")
        guide=tutorial.create(self.db,"raman")
        self.p,self.a,self.old=guide["project"],guide["asset"],guide["result"]
        self.new=self.db.calculate(self.p,self.a,"peaks",dict(threshold=12),self.old)["id"]
        hook=patch.object(routes,"store",return_value=self.db)
        hook.start()
        self.addCleanup(hook.stop)

    def diff(self,current=None,baseline=None):
        return routes.project_log(dict(id=[self.p],result=[current or self.new],compare=[baseline or self.old]))

    def test_pair_query_read_only_and_old_contract(self):
        before=self.db.overview(self.p)
        content=self.db.asset(self.p,self.a)["content"]
        with patch.object(self.db,"overview",side_effect=AssertionError),patch.object(
                self.db,"result",wraps=self.db.result) as read:
            data=self.diff()
            self.assertEqual(read.call_count,2)
        self.assertEqual((data["baseline"]["version"],data["current"]["version"]),(1,2))
        threshold=next(row for row in data["rows"] if row["path"]==["threshold"])
        self.assertEqual((threshold["change"],threshold["current"]),("changed",12))
        reverse=next(row for row in self.diff(self.old,self.new)["rows"] if row["path"]==["threshold"])
        self.assertEqual(reverse["current"],threshold["baseline"])
        self.assertEqual(reverse["baseline"],12)
        self.assertEqual({r["group"] for r in data["rows"]},{"参数","条件","来源","摘要","指标"})
        self.assertNotIn('"series"',pack(data))
        self.assertEqual(before,self.db.overview(self.p))
        self.assertEqual(content,self.db.asset(self.p,self.a)["content"])
        self.assertIn("label",routes.project_log(dict(id=[self.p],result=[self.new])))

    def test_real_fit_metrics_and_peak_table(self):
        def fit(hi):
            return self.db.calculate(self.p,self.a,"fit",dict(lo=450,hi=hi,max_peaks=1,shape="gaussian"))["id"]
        old,new=fit(480),fit(481)
        data=self.diff(new,old)
        metrics={tuple(row["path"]):row for row in data["rows"] if row["group"]=="指标"}
        self.assertEqual(metrics[("RMSE",)]["current"],self.db.result(self.p,new)["data"]["metrics"]["RMSE"])
        self.assertTrue(any(path[0].startswith("峰表") and path[-1]=="center" for path in metrics))
        self.assertNotIn('"residual"',pack(data))

    def test_absent_null_zero_types_and_bounded_lists(self):
        for key,values in [(self.old,dict(temperature_c=None,a=0,b=False)),(self.new,dict(temperature_c=0,b=0,c=None))]:
            params=self.db.result(self.p,key)["params"]
            params["provenance"]["inputs"][0]["conditions"]=values
            params["large"]=list(range(1024))
            with self.db.connect() as db:
                db.execute("UPDATE results SET params=? WHERE id=?",(pack(params),key))
        data=self.diff()
        rows={r["path"][-1]:r for r in data["rows"] if r["group"]=="条件"}
        self.assertNotIn("current",rows["a"])
        self.assertEqual(rows["a"]["change"],"removed")
        self.assertNotIn("baseline",rows["c"])
        self.assertIsNone(rows["c"]["current"])
        self.assertEqual(rows["c"]["change"],"added")
        self.assertEqual(rows["b"]["change"],"changed")
        self.assertIsNone(rows["temperature_c"]["baseline"])
        self.assertEqual(rows["temperature_c"]["current"],0)
        self.assertEqual(sum(r["path"][0]=="large" for r in data["rows"]),1)

    def test_reject_other_project_asset_operation_or_same_record(self):
        other=tutorial.create(self.db,"raman")["result"]
        asset=self.db.import_file(self.p,"第二份.csv","raman",self.db.asset(self.p,self.a)["content"]+b"\n")
        different=self.db.calculate(self.p,asset["id"],"peaks",{})["id"]
        other_op=self.db.calculate(self.p,self.a,"fit",dict(lo=450,hi=480,max_peaks=1))["id"]
        for key in (other,different,other_op,self.new):
            with self.subTest(key=key),self.assertRaises(ValueError):
                self.diff(baseline=key)

    def test_reject_changed_source_or_result_and_legacy_unverified(self):
        original=self.db.asset(self.p,self.a)["content"]
        with self.db.connect() as db:
            db.execute("UPDATE assets SET content=? WHERE id=?",(b'changed',self.a))
        with self.assertRaises(ValueError):
            self.diff()
        with self.db.connect() as db:
            db.execute("UPDATE assets SET content=? WHERE id=?",(original,self.a))
            db.execute("UPDATE results SET params='{}' WHERE id=?",(self.old,))
        with self.assertRaises(ValueError):
            self.diff()
        fixed=self.db.calculate(self.p,self.a,"peaks",{})["id"]
        with self.db.connect() as db:
            db.execute("UPDATE results SET data='{}' WHERE id=?",(self.new,))
        with self.assertRaises(ValueError):
            self.diff(baseline=fixed)
