"""Physical text annotations from sealed CSV to publication."""
import hashlib
from io import BytesIO
import json
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from workbench import plot_marks, publication, tables
from workbench.store import Projects


class TextNotes(unittest.TestCase):
    def test_schema(self):
        cases = json.loads(Path(__file__).with_name("plot_text_cases.json").read_bytes())
        self.assertEqual((len(cases),sum(c["valid"] for c in cases)), (12,5))
        for case in cases:
            mark = case["mark"]
            with self.subTest(mark=mark):
                if case["valid"]:
                    self.assertEqual(plot_marks.parse([mark]), [mark])
                else:
                    with self.assertRaises(ValueError):
                        plot_marks.parse([mark])
        base = dict(kind="text",x=1,y=1,label="晶"*40)
        plot_marks.parse([base])
        for bad in [dict(y=True),dict(size=True),dict(color=False),dict(size=19),
                    dict(size=5),dict(color=6),dict(color=-1),dict(x=float("inf")),
                    dict(label="a\nb"),dict(label="\u200b"),dict(corner="tl")]:
            with self.assertRaises(ValueError):
                plot_marks.parse([dict(base,**bad)])

    def test_domains(self):
        curves = [dict(x=[1,2,3,4,5],y=[1,2,3,4,5]),
                  dict(side="right",x=[1,2,3,4,5],y=[-8,-7,100,-5,-2])]
        cut = dict(kind="break",x=2,end=4)
        note = dict(kind="text",side="right",label="R",x=2,y=-6)
        plot_marks.validate([cut,note],curves,dict(yLog=True))
        for bad,visible,axes in [
            (note,curves[:1],{}), (note,curves,dict(y2Log=True)),
            (dict(note,x=3),curves,{}), (dict(note,y=80),curves,{}),
            (dict(note,side="left"),curves,{}), (dict(note,x=6),curves,{})]:
            with self.assertRaises(ValueError):
                plot_marks.validate([cut,bad],visible,axes)

    def test_sealed_plot(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as tmp:
            db = Projects(Path(tmp)/"notes.db")
            project = db.create("synthetic")["id"]
            raw = b"nm,I,T\n1,2,10\n2,4,20\n4,6,40\n8,7,80\n16,9,160"
            asset = db.import_file(project,"notes.csv","table",raw)
            key = dict(project=project,asset=asset["id"])
            sheet = tables.handle(db,key)
            marks = [dict(kind="break",x=2,end=8),
                     dict(kind="text",x=8,y=20,side="right",label="R 20%",anchor="right",size=11,color=4),
                     dict(kind="text",x=1,y=9,label="L $I$")]
            cols = [dict(role="X",marks=marks,axes=dict(xLog=True,xReverse=True,y2Log=True,y2Reverse=True)),
                    dict(role="Y"),dict(role="右Y")]
            body = dict(**key,columns=cols,rows=sheet["rows"],sha256=sheet["sha256"],header=True)
            tables.handle(db,dict(body,action="draft"))
            self.assertEqual(tables.handle(db,key)["draft"]["columns"][0]["marks"],marks)
            saved = tables.handle(db,dict(body,action="save"))
            result = db.calculate(project,saved["id"],"sheet_plot",{})
            data = result["data"]
            self.assertEqual(data["marks"],marks)
            self.assertEqual(db.calculate(project,saved["id"],"sheet_plot",{})["data"]["marks"],marks)
            self.assertEqual(hashlib.sha256(db.asset(project,asset["id"])["content"]).hexdigest(),
                             hashlib.sha256(raw).hexdigest())
            gap = plot_marks.Gap(data)
            for mono in (True,False):
                fig = Figure(figsize=(6,4))
                FigureCanvasAgg(fig)
                publication.render(data,[],[],publication.style(dict(width=140,reverse=True,mono=mono)),target=fig)
                fig.canvas.draw()
                left,right = fig.axes
                self.assertTrue(right.yaxis_inverted())
                for mark,axis in zip(marks[1:],(right,left)):
                    text = next(t for t in right.texts if t.get_text()==mark["label"])
                    actual = text.get_transform().transform(text.get_position())
                    desired = axis.transData.transform((gap.position(mark["x"]),mark["y"]))
                    for a,b in zip(actual,desired):
                        self.assertAlmostEqual(a,b)
                    self.assertEqual(text.get_fontsize(),mark.get("size",9))
                    self.assertEqual(text.get_color(),"#222" if mono else plot_marks.PALETTE[mark.get("color",0)])
                    self.assertFalse(text.get_parse_math())
            with ZipFile(BytesIO(publication.build(result,"notes",dict(width=145)))) as bundle:
                svg = bundle.read("figure.svg").decode()
                for mark in marks[1:]:
                    self.assertIn(mark["label"],svg)
                self.assertIn(b"40",bundle.read("table.csv"))
