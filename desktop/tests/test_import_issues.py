import csv
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from server import routes_desktop as routes


class Issues(unittest.TestCase):
    def test_locations(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as folder, \
                patch.object(routes.settings, "data_root", return_value=folder):
            path = Path(folder)/"sample.csv"
            query = dict(path=str(path),kind="raman")
            prefix = ("X,Y\n"+"".join(f"{i},1\n" for i in range(1,31))).encode()
            for suffix,code,column in [(b"31,\n","missing",2),(b"30,1\n","duplicate",1),
                                       (b"29,1\n","order",1),(b"31,1,3\n","width",3),
                                       (b"31,\xff\n","encoding",4)]:
                path.write_bytes(prefix+suffix)
                reply = routes.project_check(query)
                issue = reply["issue"]
                self.assertEqual((issue["code"],issue["line"],issue["column"]),(code,32,column))
                if code=="missing":
                    self.assertEqual(issue["cells"][-1],[2,""])
                report = routes.project_issues(dict(query,sha256=reply["sha256"]))
                with Path(report["path"]).open(encoding="utf-8-sig") as f:
                    row = next(csv.DictReader(f))
                    self.assertEqual(row["质检码"],code)
                    self.assertEqual(row["文件名"],path.name)
            path.write_bytes(b"nm,Y\n1,2\n2,3\n3,4")
            self.assertEqual(routes.project_check(query)["issue"]["code"],"unit")
            with self.assertRaisesRegex(ValueError,"变化"):
                routes.project_issues(dict(query,sha256=reply["sha256"]))
            path.write_bytes(prefix+b"31,\n32,\n33,9")
            query["mapping"]={"missing_policy":"interpolate"}
            check=routes.project_check(query)
            self.assertEqual(routes.project_issues(dict(query,sha256=check["sha256"]))["count"],2)
