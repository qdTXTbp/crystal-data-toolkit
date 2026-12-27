from io import BytesIO
from pathlib import Path
import json
import tempfile
import unittest
from zipfile import ZipFile

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from workbench import figures, grid_plots, publication, tables
from workbench.store import Projects


class SparseLabels(unittest.TestCase):
    def test_close_centres_do_not_hide_the_outer_coordinates(self):
        from matplotlib.transforms import Bbox
        boxes = [Bbox.from_bounds(x, 0, 8, 6) for x in (0, 2, 18, 38, 40)]
        self.assertEqual(grid_plots._spaced_labels(boxes), {0, 2, 4})
        self.assertEqual(grid_plots._spaced_labels(boxes[::-1]), {0, 2, 4})
        vertical = [Bbox.from_bounds(0, y, 20, 8) for y in (0, 17, 34)]
        self.assertEqual(grid_plots._spaced_labels(vertical), {0, 1, 2})


class GridPlots(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(tmp.cleanup)
        self.db=Projects(Path(tmp.name)/"grid.db")
        self.project=self.db.create("synthetic")["id"]
        self.fixture=json.loads(Path(__file__).with_name("xyz_grid.json").read_bytes())
        a=self.db.import_file(self.project,"grid.csv","table",b"x,y,z\n1,2,3")
        self.key=dict(project=self.project,asset=a["id"],action="save",sha256=self.db.asset(self.project,a["id"])["sha256"],header=True)
        self.columns=[dict(role=r,unit=u) for r,u in zip("XYZ",["μm","μm","a.u."])]
        self.asset=self.save(self.fixture["rows"])

    def save(self,rows,columns=None):
        return tables.handle(self.db,dict(self.key,rows=[["x","y","signal"],*rows],
                                         columns=columns or self.columns))["id"]

    def render(self,mode):
        return self.db.calculate(self.project,self.asset,"sheet_grid",dict(mode=mode,palette="cividis",xReverse=True))

    def test_nonuniform_grid(self):
        record=self.render("heatmap")
        grid=record["data"]["grid_plot"]
        for k in ("x","y","matrix"):
            self.assertEqual(grid[k],self.fixture[k])
        self.assertEqual(grid["missing"],1)
        self.assertEqual(grid["minimum"],-6)
        self.assertEqual(grid["maximum"],42)
        self.assertEqual(grid_plots.edges(grid["x"]),[-4,-2,-.5,1,3.5,7,11])
        fig=Figure()
        FigureCanvasAgg(fig)
        grid_plots.draw(fig,grid,publication.style(dict(reverse=True)))
        self.assertTrue(fig.axes[0].xaxis_inverted())
        self.assertTrue(fig.axes[0].collections[0].get_array().mask[2,1])
        with ZipFile(BytesIO(publication.build(record,"XY",dict(width=140)))) as bundle:
            self.assertEqual(json.loads(bundle.read("record.json")),record)
            self.assertIn("μm".encode(),bundle.read("figure.svg"))
            self.assertIn("缺测".encode(),bundle.read("caption.txt"))
        second=self.db.calculate(self.project,self.asset,"sheet_grid",dict(mode="contour"),parent=record["id"])
        self.assertEqual(second["params"]["provenance"]["parent"],record["id"])

    def test_four_views(self):
        panels=[]
        for i,mode in enumerate(grid_plots.MODES):
            with self.subTest(mode=mode):
                r=self.render(mode)
                png=publication.build(r,"Demo",dict(width=120),preview=True)
                self.assertTrue(png.startswith(b"\x89PNG"))
                panels.append(dict(result=r["id"],x=i%2*105,y=i//2*105,w=105,h=105))
        if len(panels)==4:
            self.assertTrue(figures.build(self.db,dict(project=self.project,width=210,height=210,panels=panels),True))

    def test_reject_invalid(self):
        for rows,reason in [
                ([["1","2","3"],["1","2","4"]],"重复"),
                ([["1","2","NaN"]],"Z 需要"),
                ([["1","2","3"],["1","3","4"]],"至少"),
                ([["-","2","3"]],"有限数")]:
            with self.assertRaisesRegex(ValueError,reason):
                self.db.calculate(self.project,self.save(rows),"sheet_grid",{})
        with self.assertRaisesRegex(ValueError,"2×2"):
            self.db.calculate(self.project,self.save([["0","0","3"],["1","1","4"]]),"sheet_grid",dict(mode="surface"))
        with self.assertRaises(ValueError):
            self.db.calculate(self.project,self.asset,"sheet_grid",dict(levels=100))

    def test_styles_and_linked_limits(self):
        cols=[dict(role="X",unit="nm",axes=dict(xReverse=True),ticks=dict(x=[1,2,3],y=[-1,0,1])),
              dict(role="Y",unit="mV",dash="dot",opacity=.4,markers=True,marker="diamond"),dict(role="普通")]
        rows=[["1","-1",""],["2","0",""],["3","1",""]]
        def plot():
            return self.db.calculate(self.project,self.save(rows,cols),"sheet_plot",{})
        a=plot()
        b=plot()
        fig=Figure()
        FigureCanvasAgg(fig)
        publication.render(a["data"],[],[],publication.style({}),target=fig)
        ax=fig.axes[0]
        self.assertEqual(list(ax.get_xticks()),[1,2,3])
        self.assertEqual((ax.lines[0].get_linestyle(),ax.lines[0].get_marker(),ax.lines[0].get_alpha()),(":","D",.4))
        body=dict(project=self.project,width=180,height=90,linked={"x":[1.25,2.75],"y":None},
                  panels=[dict(result=r["id"],x=i*90,y=0,w=90,h=90) for i,r in enumerate([a,b])])
        result={}
        figures.build(self.db,body,True,result)
        self.assertEqual(result["x"]["view"],[1.25,2.75])
        with ZipFile(BytesIO(figures.build(self.db,body,False))) as z:
            layout=json.loads(z.read("layout.json"))
            self.assertEqual(layout["ranges"],result)
            self.assertIn("共享 X 轴".encode(),z.read("caption.txt"))
        cols[0]["unit"]="cm⁻¹"
        body["panels"][1]["result"]=plot()["id"]
        with self.assertRaisesRegex(ValueError,"单位"):
            figures.build(self.db,body,True)
        cols[0]["ticks"]["x"]=[2,1]
        with self.assertRaisesRegex(ValueError,"递增"):
            plot()
