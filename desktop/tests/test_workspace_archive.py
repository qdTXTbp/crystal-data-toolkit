from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from server import routes_desktop as routes
from workbench.store import Projects


class WorkspaceArchive(unittest.TestCase):
    def test_identity_and_late_change(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as tmp:
            root = Path(tmp)
            db = Projects(root/"test.db")
            path = root/"same.csv"
            raw = b"X,Y\n1,3\n2,2\n3,1"
            path.write_bytes(raw)
            query = dict(path=path.as_posix())
            project = db.create("sample")["id"]
            other = db.create("other")["id"]
            db.import_file(other,path.name,"raman",raw+b"\n4,0")
            with patch.object(routes,"store",return_value=db), patch.object(routes.settings,"data_root",return_value=root), \
                    patch.dict(routes.STATE,files=[query["path"]],cif=None):
                first = routes.project_identity(query)
                self.assertEqual(first["links"],[])
                request = dict(project=project,kind="raman",paths=[first["path"]],workspace_sha256=first["sha256"])
                path.write_bytes(raw+b"\n4,9")
                self.assertEqual(routes.project_add(request)["added"],[])
                self.assertEqual(db.overview(project)["assets"],[])
                path.write_bytes(raw)
                asset = routes.project_add(request)["added"][0]
                self.assertEqual(routes.project_identity(query)["links"][0]["id"],asset["id"])
                db.import_file(other,"alias.csv","raman",raw)
                self.assertEqual(len(routes.project_identity(query)["links"]),2)
                snapshot = routes._materialize(db,project,asset)
                routes.STATE["files"].append(snapshot)
                self.assertEqual(routes.project_identity({"path":snapshot})["origin"],asset["id"])
                routes.STATE["files"].clear()
                with patch("server.core.cif_path",return_value=None), self.assertRaises(ValueError):
                    routes.project_add(request)
