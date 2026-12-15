from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from server import routes_desktop as routes
from workbench import analysis, publication
from workbench.store import Projects


class BaselineComparison(unittest.TestCase):
    def test_saved_comparison(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as tmp:
            db = Projects(Path(tmp)/"demo.db")
            project = db.create("synthetic")["id"]
            raw = ("X,A,B\n"+"\n".join(f"{x},2,{x/50+max(0,10-abs(x-60))}" for x in range(120,0,-1))).encode()
            asset = db.import_file(project,"sample.csv","raman",raw)["id"]
            source = db.calculate(project,asset,"peaks",dict(channel=1,distance=6,threshold=8))
            with patch.object(routes,"store",return_value=db):
                comparison = routes.project_analyze(dict(project=project,asset=asset,operation="baselines",parent=source["id"]))
                chosen = routes.project_analyze(dict(project=project,asset=asset,operation="peaks",
                    parent=comparison["id"],options={"baseline":"linear"}))
            data = comparison["data"]
            self.assertEqual(len(data["series"]),4)
            self.assertEqual(set(data["baseline_counts"]),set(analysis.BASELINES))
            self.assertEqual(chosen["params"]["channel"],1)
            self.assertEqual(chosen["params"]["distance"],6)
            self.assertEqual(chosen["params"]["provenance"]["parent_method"],"baselines")
            self.assertEqual(chosen["params"]["provenance"]["version"],2)
            self.assertEqual(data["series"][1]["y"],chosen["data"]["series"][-1]["y"])
            self.assertEqual([r for r in data["rows"] if r["基线"]=="线性基线"],
                             [{"基线":"线性基线",**r} for r in chosen["data"]["rows"]])
            self.assertTrue(chosen["data"]["rows"])
            self.assertEqual(db.result(project,source["id"]),source)
            self.assertTrue(publication.build(comparison,"test",{},True).startswith(b"\x89PNG"))

    def test_short(self):
        asset=dict(content=b"x,y\n1,5\n2,15\n3,5",suffix=".csv",kind="raman")
        _,data=analysis.spectrum_operation(asset,"baselines",{})
        self.assertEqual(set(data["baseline_counts"]),{"none","linear"})
        self.assertEqual(len(data["warnings"]),2)
        with self.assertRaisesRegex(ValueError,"SNIP"):
            analysis.spectrum_operation(asset,"peaks",{"baseline":"snip"})
