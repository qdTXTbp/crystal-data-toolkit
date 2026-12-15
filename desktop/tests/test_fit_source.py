import math
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from server import routes_desktop as routes
from workbench.store import Projects


class FitSource(unittest.TestCase):
    def test_interval_and_version(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as temp:
            db = Projects(Path(temp) / "test.db")
            project = db.create("synthetic")["id"]
            raw = "x,A,B\n" + "".join(
                f"{i},{i},{1+100*math.exp(-((i-150)/12)**2)}\n"
                for i in range(6000,-1,-1))
            asset = db.import_file(project, "test.csv", "raman", raw.encode())["id"]
            key = dict(project=project, asset=asset)
            with patch.object(routes, "store", return_value=db):
                source = routes.project_fit_source(dict(**key, channel=1))
                self.assertEqual(source["samples"], list(range(6001)))
                self.assertLess(len(source["series"][0]["x"]), 6001)
                self.assertEqual(max(source["series"][0]["y"]), 101)
                with self.assertRaises(ValueError):
                    routes.project_fit_source(dict(**key, channel=2))
                request = dict(**key, operation="fit")
                for hi in (8, 5000):
                    with self.assertRaises(ValueError):
                        routes.project_analyze(dict(**request, options={"lo":0, "hi":hi}))
                self.assertEqual(db.overview(project)["results"], [])
                first = routes.project_analyze(dict(**request, options={
                    "lo":50, "hi":250, "channel":1, "shape":"gaussian", "max_peaks":1}))
                second = routes.project_analyze(dict(**request, parent=first["id"],
                    options={"lo":100, "hi":200}))
                self.assertEqual(second["params"]["provenance"]["parent"],first["id"])
                self.assertEqual(second["params"]["channel"],1)
                self.assertEqual(second["params"]["shape"],"gaussian")
                self.assertEqual(second["data"]["residual"]["x"],list(range(100,201)))
                original = db.result(project,first["id"])
                self.assertEqual(original["data"]["residual"]["x"],list(range(50,251)))
                self.assertEqual(len(db.overview(project)["results"]),2)
