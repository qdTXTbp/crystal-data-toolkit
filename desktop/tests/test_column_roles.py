from pathlib import Path
import tempfile
import unittest

from core.curve_import import parse, CurveError
from server.routes_desktop import project_check
from workbench import analysis, batches
from workbench.store import Projects

MAPPING = dict(x_column=1,y_columns=[2],error_columns={"2":3},note_columns=[4])


class ColumnRoles(unittest.TestCase):
    def test_descending_peak(self):
        raw = ("X,Y,sigma,note\n"+"\n".join(
            f"{x},{max(0,10-abs(x-120))},{x/1000},point-{x}" for x in range(160,89,-1))).encode()
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as folder:
            path = Path(folder)/"test.csv"
            path.write_bytes(raw)
            check = project_check(dict(path=str(path),kind="ir",mapping=MAPPING))
            self.assertEqual(check["quality"]["error_columns"],{"2":3})
            db = Projects(path.with_suffix(".db"))
            project = db.create("test")["id"]
            asset = db.import_file(project,path.name,"ir",raw,check["mapping"])
            result = db.calculate(project,asset["id"],"peaks",{})
            peak = result["data"]["rows"][0]
            self.assertEqual(peak["raw_y_error"],.12)
            self.assertEqual(peak["备注列4"],"point-120")
            spec = batches.save(db,dict(project=project,result=result["id"],title="roles"))
            db.import_file(project,"other.csv","ir",raw,dict(y_columns=[2]))
            items = batches.describe(db,project,spec["id"])["items"]
            self.assertEqual(items[0]["reason"],"")
            self.assertIn("误差",items[1]["reason"])
            self.assertEqual(db.asset(project,asset["id"])["content"],raw)

    def test_missing(self):
        raw = b"X,Y,E,N\n1,2,0,a\n2,,4,b\n3,6,,c\n4,8,2,d"
        masked = parse(raw,mapping=dict(MAPPING,missing_policy="mask"))
        self.assertEqual(masked.auxiliary,{3:[0,None,2],4:["a","c","d"]})
        filled = parse(raw,mapping=dict(MAPPING,missing_policy="interpolate"))
        self.assertEqual(filled.columns[0],[2,4,6,8])
        self.assertEqual(filled.auxiliary[3],[0,None,None,2])

    def test_invalid(self):
        raw = b"X,Y,E,N\n1,2,0,a\n2,4,-1,b\n3,6,1,c"
        with self.assertRaises(CurveError) as err:
            parse(raw,mapping=MAPPING)
        self.assertEqual((err.exception.line,err.exception.column),(3,3))
        for override in [dict(note_columns=[3]),dict(error_columns={"4":3}),dict(note_columns=[2])]:
            with self.assertRaises(CurveError) as error:
                parse(raw,mapping={**MAPPING,**override})
            self.assertEqual(error.exception.code,"mapping")
