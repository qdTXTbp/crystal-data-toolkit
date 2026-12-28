"""Scientific guardrails, article-style tables and reproducible figures."""
import csv
from hashlib import sha256
import io
import json
import math
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

import numpy as np

from workbench import isotope_ages as ages, isotope_line as line, research, research_isotopes as method
from workbench.store import Projects


BASE = Path(__file__).resolve().parents[1]/"docs"/"示例工程"/"科研制图"/"同位素"
TW, LU = "tw_concordia","luhf_isochron"
NAMES = {TW:"tw-zirconolite.csv",LU:"luhf-garnet.csv"}
U = dict(lambda238=.000155125,lambda235=.00098485,u_ratio=137.818)
H = dict(lambda176=.00001867)


def raw(op):
    with (BASE/NAMES[op]).open(encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f))


def selected(fields,headers):
    values = {}
    for field in fields:
        aliases = {name.lower() for name in field.get("aliases",())}
        hits = [name for name in headers if name.lower() in aliases]
        if len(hits)==1:
            values[field["key"]] = hits[0]
    return values


def execute(op, rows=None, **overrides):
    if rows is None:
        rows = raw(op)
    cols = list(rows[0])
    action = research.METHODS[op]
    params = research.options_for(op,{**selected(action.fields,cols),**overrides},cols)
    return action.run(research.Context(None,"",{},cols,rows,[]),params)


class Numerical(unittest.TestCase):

    def test_two_roots_and_zero_not_a_root(self):
        targets = np.array([128.,2350.])
        x,y = ages.concordia(targets,U)
        b,a = np.polyfit(x,y,1)
        fit = dict(intercept=a,slope=b,covariance=np.diag([1e-11,1e-13]))
        both,notes = ages.intersections(fit,U,4600)
        self.assertFalse(notes)
        np.testing.assert_allclose([q["age_ma"] for q in both],targets,rtol=1e-10)
        self.assertEqual([q["kind"] for q in both],["下交点","上交点"])
        one,_ = ages.intersections(fit,U,500)
        self.assertEqual(len(one),1)
        fit.update(slope=0.,intercept=.1)
        out,_ = ages.intersections(fit,U,4600)
        self.assertEqual(len(out),1)
        self.assertGreater(out[0]["age_ma"],0)
        self.assertEqual(out[0]["kind"],"上交点")

    def test_no_root_tangent_and_unresolved_pair(self):
        fit = dict(intercept=.02,slope=-.0001,covariance=np.eye(2)*1e-6)
        out,notes = ages.intersections(fit,U,4600)
        self.assertEqual(out,[])
        self.assertIn("没有","".join(notes))
        t = 1800.
        x,y = ages.concordia(t,U)
        a = U["lambda235"]*math.exp((U["lambda235"]-U["lambda238"])*t)/(U["u_ratio"]*U["lambda238"])
        fit.update(intercept=a,slope=(y-a)/x)
        out,notes = ages.intersections(fit,U,4600)
        self.assertEqual(out,[])
        self.assertIn("相切","".join(notes))
        fit["slope"] += 1e-7
        out,notes = ages.intersections(fit,U,4600)
        self.assertEqual(out,[])
        self.assertIn("重叠","".join(notes))

    def test_inverse_hafnium_and_refusal(self):
        beta,initial = math.expm1(1800.*H["lambda176"]),.2817
        fit = dict(intercept=1/initial,sigma_intercept=.001,slope=-beta/initial,
                   covariance=[[1e-6,1e-8],[1e-8,4e-8]])
        result,_ = ages.luhf(fit,H,4600,True)
        self.assertAlmostEqual(result[0]["initial"],initial,places=12)
        self.assertAlmostEqual(result[0]["age_ma"],1800.,places=10)
        self.assertGreater(result[0]["sigma_ma"],0.)
        self.assertEqual(ages.luhf(fit,H,4600)[0],[])
        self.assertEqual(ages.luhf(fit,H,1000,True)[0],[])
        fit.update(intercept=-.1)
        self.assertEqual(ages.luhf(fit,H,4600,True)[0],[])

    def test_ellipse_and_probability(self):
        cov = np.array([[.2**2,.2*.01*(-.7)],[.2*.01*(-.7),.01**2]])
        d = np.array(line.ellipse(97,.1,.2,.01,-.7,2.))-[97,.1]
        q = np.einsum("ni,ij,nj->n",d,np.linalg.inv(cov),d)
        np.testing.assert_allclose(q,4.,atol=1e-11)
        self.assertAlmostEqual(line.tail_probability(3.841458820694,1),.05,places=10)
        self.assertAlmostEqual(line.tail_probability(5.991464547108,2),.05,places=10)
        self.assertAlmostEqual(line.tail_probability(18.30703805328,10),.05,places=10)
        self.assertGreater(line.tail_probability(2000.,2000),.49)
        self.assertLess(line.tail_probability(2000.,2000),.51)

    def test_invalid_line_and_observed_rho(self):
        x = np.arange(1.,7.)
        sx = np.full(6,.01)
        y = x+.01*np.sin(x)
        for args in ((x*0,y,sx,sx,sx),(x,y,sx,sx,np.ones(6)),(x,y,-sx,sx,sx),
                     (x[:2],y[:2],sx[:2],sx[:2],sx[:2])):
            with self.assertRaises(ValueError):
                line.fit(*args)
        a = line.fit(x,y,sx,sx,np.full(6,.75))
        b = line.fit(x,y,sx,sx,np.full(6,-.75))
        self.assertLess(a["sigma_slope"],b["sigma_slope"])
        inflated = line.fit(x,y,sx/20,sx/20,sx,inflate=True)
        self.assertEqual(inflated["mswd"],inflated["dispersion_factor"])


class InputPolicy(unittest.TestCase):

    def test_filters_and_exclusion_notes(self):
        out = execute(TW,select_group="核部",exclude_ids="Zrl-01",exclude_note="演练排除")
        points = out["isotopes"]["points"]
        self.assertEqual(out["isotopes"]["line"]["n"],8)
        self.assertIn("演练排除",points[0]["reason"])
        self.assertIn("核部",points[1]["reason"])
        self.assertFalse(points[7]["included"])
        self.assertIn("合成混合测点",points[7]["reason"])
        for opts in (dict(reason=None),dict(exclude_ids="Zrl-01"),dict(exclude_note="未指定"),
                     dict(exclude_ids="不存在",exclude_note="演练"),dict(select_group="不存在"),
                     dict(include="reason",reason="use"),dict(sigma_x="U238_Pb206")):
            with self.assertRaises(ValueError):
                execute(TW,**opts)

    def test_withheld_observation_and_csv_escape(self):
        rows = raw(TW)
        rows[7]["reason"]="=command"
        rows[7]["rho"]="?"
        result = execute(TW,rows)
        self.assertIn("unplottable",result["isotopes"]["points"][7])
        published = method.attachments(result)["isotope-spots.csv"].decode("utf-8-sig")
        self.assertIn("'=command",published)
        rows[0]["rho"] = "?"
        with self.assertRaisesRegex(ValueError,"第 2 行"):
            execute(TW,rows)

    def test_units_and_correlation(self):
        original = execute(TW)["isotopes"]
        for mode in ("abs2","pct1","pct2"):
            rows = raw(TW)
            for row in rows:
                for d,r in (("sigma_x","U238_Pb206"),("sigma_y","Pb207_Pb206")):
                    row[d] = float(row[d])*(2 if mode.endswith("2") else 1)
                    if mode.startswith("pct"):
                        row[d] *= 100/float(row[r])
            calculated = execute(TW,rows,uncertainty=mode)["isotopes"]
            for name in ("age_ma","sigma_ma"):
                self.assertAlmostEqual(calculated["ages"][0][name],original["ages"][0][name],places=10)
        with self.assertRaisesRegex(ValueError,"相关系数"):
            execute(TW,rho=None)
        result = execute(TW,rho=None,correlation="zero")
        self.assertIn("ρ = 0","".join(result["warnings"]))
        for key in ("-1","1","1.1"):
            rows = raw(TW)
            rows[1]["rho"]=key
            with self.assertRaisesRegex(ValueError,"第 3 行"):
                execute(TW,rows)
        with self.assertRaisesRegex(ValueError,"正反坐标"):
            execute(LU,coordinates="inverse")

    def test_controls_constants_and_common_pb(self):
        for opts in (dict(correction="common"),dict(correction="common",common_pb=.84),
                     dict(correction="upstream"),dict(common_pb=.84),dict(lambda235=9.84),
                     dict(sigma_u_ratio=.045),dict(lambda238=-1)):
            with self.assertRaises(ValueError):
                execute(TW,**opts)
        a = execute(TW,correction="common",common_pb=.84,sigma_common=0.)
        b = execute(TW,correction="common",common_pb=.84,sigma_common=.05,correction_note="合成端元")
        self.assertGreater(b["rows"][0]["2σ (Ma)"],a["rows"][0]["2σ (Ma)"])
        external = execute(TW,sigma_u_ratio=.045,constants_note="定值复核")
        self.assertGreater(external["isotopes"]["ages"][0]["sigma_constants_ma"],0)
        c = execute(LU,sigma_lambda176=.007,constants_note="演练值")
        self.assertGreater(c["isotopes"]["ages"][0]["sigma_constants_ma"],6.)

    def test_no_age_and_negative_slope(self):
        for op in (LU,TW):
            data = execute(op,maximum=2.)
            self.assertEqual(data["isotopes"]["ages"],[])
            self.assertIsNone(data["rows"][0]["年龄 (Ma)"])
            self.assertIn("无有效年龄",data["summary"])
            self.assertTrue(data["warnings"])
        rows = raw(LU)
        for row in rows:
            row["Hf176_Hf177"]=.3-.004*float(row["Lu176_Hf177"])
        result = execute(LU,rows)
        self.assertEqual(result["isotopes"]["ages"],[])


class Export(unittest.TestCase):

    def test_button_contract_and_artifacts(self):
        from PIL import Image
        from workbench import publication
        for op,width,dpi in ((TW,85,600),(LU,180,300)):
            with self.subTest(operation=op), tempfile.TemporaryDirectory(dir=Path(__file__).parent) as tmp:
                name = NAMES[op]
                src = (BASE/name).read_bytes()
                db = Projects(Path(tmp)/"sample.db")
                pid = db.create("同位素")["id"]
                a = db.import_file(pid,name,"table",src)["id"]
                body = dict(project=pid,asset=a,operation=op)
                setup = research.route(db,dict(body,action="fields"))
                params = selected(setup["fields"],setup["columns"])
                preview = research.route(db,dict(body,action="preview",options=params))
                with self.assertRaisesRegex(ValueError,"预览"):
                    db.calculate(pid,a,op,dict(params,maximum=2000),review_sha256=preview["review_sha256"])
                result = db.calculate(pid,a,op,params,review_sha256=preview["review_sha256"])
                loaded = db.result(pid,result["id"])
                data = loaded["data"]
                self.assertEqual(len(data["rows"]),1)
                self.assertEqual(data["isotopes"]["line"]["n"],17 if op==TW else 52)
                export = publication.build(loaded,"同位素",dict(width=width,dpi=dpi))
                with ZipFile(io.BytesIO(export)) as archive:
                    manifest = json.loads(archive.read("manifest.json"))
                    self.assertEqual(manifest["inputs"][0]["sha256"],sha256(src).hexdigest())
                    for file,digest in manifest["sha256"].items():
                        self.assertEqual(sha256(archive.read(file)).hexdigest(),digest)
                    self.assertEqual(json.loads(archive.read("isotope-fit.json")),data["isotopes"])
                    with Image.open(io.BytesIO(archive.read("figure.png"))) as image:
                        self.assertLessEqual(abs(image.width-width*dpi/25.4),1.)
                    def rows(file):
                        return list(csv.DictReader(io.StringIO(archive.read(file).decode("utf-8-sig"))))
                    self.assertEqual(len(rows("isotope-spots.csv")),len(raw(op)))
                    self.assertEqual(len(rows("isotope-ellipses.csv")),len(raw(op))*97)
                    self.assertEqual(len(rows("isotope-line.csv")),201)
                    if op==TW:
                        self.assertEqual(len(rows("tw-concordia.csv")),601)
                self.assertEqual(db.asset(pid,a)["sha256"],sha256(src).hexdigest())

    def test_reverse_age_ticks_and_narrow_header(self):
        import matplotlib as mpl
        from matplotlib.figure import Figure
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        from workbench import publication,isotope_plots
        data = execute(TW)
        for w,rev in ((70,True),(85,False),(180,True)):
            opts = publication.style(dict(width=w,font=12,reverse=rev))
            h = isotope_plots.height(data,w)
            with self.subTest(width=w),mpl.rc_context(publication.print_settings(opts)):
                fig = Figure(figsize=(w/25.4,h/25.4),layout="constrained",dpi=150)
                canvas = FigureCanvasAgg(fig)
                isotope_plots.draw(fig,data,opts)
                canvas.draw()
                ax,header,footer = fig.axes
                bounds = [q.get_window_extent(canvas.get_renderer())
                          for q in [header.texts[0],footer.get_legend(),*ax.texts]]
                for rect in bounds:
                    self.assertGreaterEqual(min(rect.x0,rect.y0),0)
                    self.assertLessEqual(rect.x1,fig.bbox.width)
                    self.assertLessEqual(rect.y1,fig.bbox.height)
                self.assertGreater(len(ax.texts),0)
                for label in ax.texts:
                    age = float(label.get_text())
                    x,_ = ages.concordia(age,U)
                    left,right = ax.get_xlim()
                    self.assertAlmostEqual(label.get_position()[0],(x-left)/(right-left),places=5)
                fig.clear()


if __name__=="__main__":
    unittest.main()
