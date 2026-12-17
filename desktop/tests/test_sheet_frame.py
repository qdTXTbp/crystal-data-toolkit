"""Shared physical limits and discontinuities in scientific sheet figures."""
import csv
import json
from io import BytesIO, StringIO
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from workbench import plot_marks, publication, tables
from workbench.store import Projects


class SheetFrame(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(tmp.cleanup)
        self.db=Projects(Path(tmp.name)/"plot.db")
        self.project=self.db.create("range")["id"]
        a=self.db.import_file(self.project,"frame.csv","table",b"x,y\n1,2")
        self.x=dict(role="X",unit="nm",axes=dict(xLog=True,xReverse=True,y2Log=True,y2Reverse=True))
        self.body=dict(action="save",project=self.project,asset=a["id"],
                       sha256=tables.handle(self.db,dict(project=self.project,asset=a["id"]))["sha256"],
                       columns=[self.x,dict(role="Y",unit="mV"),dict(role="误差"),
                                dict(role="右Y",unit="K"),dict(role="误差")],
                       rows=[["1","1","0.5","10","5"],["2","2","","20",""],
                             ["3","3","0.5","30","5"],["5","99","0.5","990","1"],
                             ["10","4","1","40","10"],["20","5","","50",""]])
        self.x["marks"]=[dict(kind="break",x=3,end=10),dict(kind="inset",x=1,end=3,y=1,top=4)]

    def calculate(self):
        asset=tables.handle(self.db,self.body)
        return self.db.calculate(self.project,asset["id"],"sheet_plot",{})

    def test_raw_data_limits_caption_and_gap_inset(self):
        self.x["limits"]=dict(x=[.5,15],y=[0,6],y2=[1,100])
        self.x["ticks"]=dict(x=[1,2,5,10],y2=[1,10,100])
        result=self.calculate()
        data=result["data"]
        self.assertEqual(data["plot_limits"],self.x["limits"])
        fig=Figure()
        FigureCanvasAgg(fig)
        publication.render(data,[],[],publication.style(dict(reverse=True)),target=fig)
        left,right=fig.axes
        gap=plot_marks.Gap(data)
        self.assertEqual(tuple(left.get_xlim()),(gap.position(15),gap.position(.5)))
        self.assertEqual(tuple(left.get_ylim()),(0,6))
        self.assertEqual(tuple(right.get_ylim()),(100,1))
        self.assertEqual(len(left.get_xticks()),3)
        self.assertEqual(len(right.collections[0].get_segments()),3)
        inset=left.child_axes[0]
        self.assertEqual(list(inset.lines[0].get_xdata()),[1,2,3,None,10,20])
        self.assertEqual(len(inset.collections[0].get_segments()),3)
        with ZipFile(BytesIO(publication.build(result,"frame",dict(width=125)))) as z:
            self.assertEqual(json.loads(z.read("manifest.json"))["plot_limits"],self.x["limits"])
            self.assertIn("右 Y [1, 100]",z.read("caption.txt").decode())
            rows=list(csv.reader(StringIO(z.read("table.csv").decode("utf-8-sig"))))
            self.assertEqual(len(rows),7)
            self.assertEqual(float(rows[4][1]),99)
            self.assertEqual(float(rows[6][0]),20)

    def test_shifted_series_publication_preserves_readings_and_disclosure(self):
        from workbench.workflow_reports import effective_method
        from workbench import figures

        self.x.pop("marks")
        self.body["columns"][1]["yOffset"]=12.5
        self.body["columns"][3]["yOffset"]=-2
        self.body["header"]=True
        self.body["rows"].insert(0,["波数","名称很长的样品沿光轴的偏振光谱测量读数","标准差","温度","温差"])
        result=self.calculate()
        data=result["data"]
        self.assertIn("C2 左轴 ΔY=+12.5 mV",effective_method(result))
        self.assertIn("C4 右轴 ΔY=-2 K",effective_method(result))
        for show in (True,False):
            fig=Figure()
            FigureCanvasAgg(fig)
            publication.render(data,[],[],publication.style(dict(legend=show)),target=fig)
            left,right=fig.axes
            if show:
                labels=[text.get_text() for text in left.get_legend().get_texts()]
                self.assertIn("左 · C2 [ΔY=+12.5]",labels)
                self.assertIn("ΔY=-2",labels[-1])
            else:
                self.assertIn("显示偏移",left.get_ylabel())
                self.assertIn("显示偏移",right.get_ylabel())
        with ZipFile(BytesIO(publication.build(result,"偏移示例",dict(width=125)))) as z:
            self.assertEqual(json.loads(z.read("manifest.json"))["display_offsets"],data["display_offsets"])
            self.assertIn("原值 + ΔY",z.read("caption.txt").decode())
            self.assertIn("ΔY=+12.5",z.read("report.html").decode())
            raw=list(csv.reader(StringIO(z.read("table.csv").decode("utf-8-sig"))))
            self.assertEqual(list(map(float,raw[1][1:])),[1,.5,10,5])
            self.assertEqual([s["y"][0] for s in data["series"]],[13.5,8])
        cfg=figures.layout(dict(width=200,height=125,shared=True,panels=[
            dict(result=result["id"],x=x,y=0,w=99,h=105) for x in (0,100)]))
        with ZipFile(BytesIO(figures.package(cfg,[result,result],self.project,["甲","乙"],False))) as z:
            for panel in json.loads(z.read("manifest.json"))["panels"]:
                self.assertEqual(panel["display_offsets"],data["display_offsets"])
            self.assertEqual(z.read("caption.txt").decode().count("原值 + ΔY"),2)

    def test_auto_padding_ignores_omitted_outliers(self):
        frame=self.calculate()["data"]["plot_limits"]
        self.assertEqual(frame["x"],[1,20])
        self.assertEqual(frame["y"],[.275,5.225])
        self.assertAlmostEqual(frame["y2"][0],5/10**.05)
        self.assertAlmostEqual(frame["y2"][1],50*10**.05)

    def test_validation(self):
        for bad in [dict(x=[1,1]),dict(y=[True,3]),dict(y2=[0,4]),dict(z=[1,2]),
                    dict(x=[1,6]),dict(y2=[1,4]),dict(x=[2,20])]:
            self.x["limits"]=bad
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                self.calculate()
        self.x.pop("limits")
        self.x["ticks"]=dict(x=[5])
        with self.assertRaisesRegex(ValueError,"刻度"):
            self.calculate()

    def test_segments(self):
        examples=json.loads(Path(__file__).with_name("sheet_segment_cases.json").read_bytes())
        self.assertEqual(len(examples),12)
        for c in examples:
            gap=None
            if c["gap"]:
                gap=plot_marks.Gap(dict(mark_range=[1,20],axes={},marks=[dict(kind="break",x=5,end=10)]))
            # Unique y tags let us recover actual source indices from each artist.
            tags=[i if y is not None else None for i,y in enumerate(c["y"])]
            for inset in (True,False):
                ax=Figure().subplots()
                curve=dict(x=c["x"],y=tags,markers=False,line=1,color=0)
                plot_marks.sheet_curve(ax,curve,publication.style({}),0,"y",gap,inset=inset)
                xs,ys=ax.lines[0].get_data(orig=True)
                ids=[i if x is not None else None for x,i in zip(xs,ys)]
                self.assertEqual([[a,b] for a,b in zip(ids,ids[1:]) if a is not None and b is not None],c["links"])
                self.assertEqual(list(ax.lines[1].get_ydata()) if len(ax.lines)>1 else [],c["singles"])
