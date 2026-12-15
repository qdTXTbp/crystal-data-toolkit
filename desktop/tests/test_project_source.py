from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from server import routes_desktop
from workbench.store import Projects


class ProjectSource(unittest.TestCase):
    def test_unmodified_source_pages(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as folder:
            db = Projects(Path(folder)/"demo.db")
            project = db.create("Demo")["id"]
            raw = ("# demo\nX,Y\n"+"\n".join(f"{x},{x if x!=59 else ''}" for x in range(60,0,-1))).encode()
            asset = db.import_file(project,"demo.csv","ir",raw,dict(missing_policy="interpolate"))
            query = dict(project=project,asset=asset["id"])
            with patch.object(routes_desktop,"store",return_value=db):
                page = routes_desktop.project_source(query)
                self.assertTrue(page["more"])
                self.assertEqual(page["rows"][2],[4,["59",""]])
                last = routes_desktop.project_source(dict(query,offset=50))
                self.assertFalse(last["more"])
                self.assertEqual(last["rows"][-1],[62,["1","1"]])
                with self.assertRaises(LookupError):
                    routes_desktop.project_source(dict(query,project=db.create("Other")["id"]))
