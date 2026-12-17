from io import BytesIO
from pathlib import Path
import json
import tempfile
import unittest
from zipfile import ZipFile

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from workbench import figures, plot_marks, publication, tables
from workbench.store import Projects


class PlotMarks(unittest.TestCase):
    def test_rules(self):
        cases = json.loads(Path(__file__).with_name("plot_mark_cases.json").read_bytes())
        self.assertEqual(len(cases),10)
        xs = [2**i for i in range(8)]
        for case in cases:
            with self.subTest(id=case["id"]):
                def check():
                    return plot_marks.validate(case["marks"],[dict(x=xs,y=xs)],dict(xLog=True,yLog=True))
                if case["valid"]:
                    self.assertEqual(check(),(1,128))
                else:
                    with self.assertRaises(ValueError):
                        check()
        for bad in [None, [{}], [dict(kind="line",x=True)], [dict(kind="arrow",x=1,y=float("nan"))],
                    [dict(kind="line",x=1,label="a\nb")], [dict(kind="line",x=1)]*13]:
            with self.assertRaises(ValueError):
                plot_marks.parse(bad)

    def test_reversed(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as tmp:
            db = Projects(Path(tmp)/"marks.db")
            project = db.create("demo")["id"]
            raw = b"nm,mV\n1,1\n2,2\n4,4\n8,8\n16,16\n32,32\n64,64\n128,128"
            asset = db.import_file(project,"s.csv","table",raw)
            key = dict(project=project,asset=asset["id"])
            sheet = tables.handle(db,key)
            marks = [dict(kind="break",x=8,end=32),
                     dict(kind="inset",x=1,end=4,y=1,top=4,label="低值区",corner="tl"),
                     dict(kind="arrow",x=64,y=64,label="峰位"),
                     dict(kind="line",x=32,label="参照"),
                     dict(kind="band",x=2,end=4,label="区间")]
            cols=[dict(role="X",axes=dict(xLog=True,yLog=True,xReverse=True,yReverse=True),
                       marks=marks),dict(role="Y",markers=True)]
            body=dict(**key,header=True,sha256=sheet["sha256"],rows=sheet["rows"],columns=cols)
            tables.handle(db,dict(body,action="draft"))
            self.assertEqual(tables.handle(db,key)["draft"]["columns"][0]["marks"],marks)
            saved=tables.handle(db,dict(body,action="save"))
            result=db.calculate(project,saved["id"],"sheet_plot",{})
            data=result["data"]
            self.assertEqual(data["series"][0]["x"],[1,2,4,8,16,32,64,128])
            self.assertEqual(data["marks"],marks)
            self.assertEqual(db.asset(project,asset["id"])["content"],raw)
            fig=Figure(figsize=(6,4))
            FigureCanvasAgg(fig)
            publication.render(data,[],[],publication.style(dict(width=140,reverse=True)),target=fig)
            ax=fig.axes[0]
            self.assertTrue(ax.xaxis_inverted())
            self.assertTrue(ax.yaxis_inverted())
            self.assertEqual(list(ax.lines[0].get_ydata()),[1,2,4,8,None,32,64,128])
            inset=ax.child_axes[0]
            self.assertEqual(tuple(inset.get_xlim()),(4,1))
            self.assertEqual(tuple(inset.get_ylim()),(4,1))
            self.assertEqual(inset.get_xscale(),"log")
            with ZipFile(BytesIO(publication.build(result,"演示",dict(width=145)))) as bundle:
                svg=bundle.read("figure.svg").decode()
                for label in ("低值区","峰位","参照","区间"):
                    self.assertIn(label,svg)
                self.assertIn(b"16",bundle.read("table.csv"))
                self.assertIn("断轴隐藏",bundle.read("caption.txt").decode())
            panel=dict(result=result["id"],y=0,w=100,h=95)
            self.assertTrue(figures.build(db,dict(project=project,width=200,height=95,
                panels=[dict(panel,x=0),dict(panel,x=100)]),True))

    def test_segment_separation_without_internal_samples(self):
        fig=Figure()
        ax=fig.subplots()
        curve=dict(x=[1,2,8,9],y=[10,20,80,90],errors=[1,2,3,4],markers=False,line=1,color=0)
        gap=plot_marks.Gap(dict(mark_range=[1,9],axes={},marks=[dict(kind="break",x=2,end=8)]))
        plot_marks.sheet_curve(ax,curve,publication.style({}),0,"y",gap)
        self.assertEqual(list(ax.lines[0].get_ydata()),[10,20,None,80,90])
        self.assertEqual(len(ax.collections[0].get_segments()),4)
