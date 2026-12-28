"""Pressure and strain methods through the table and publication contracts."""
import base64
import csv
from hashlib import sha256
from io import BytesIO, StringIO
import json
import math
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

import numpy as np

from workbench import pressure_eos as eos, pressure_tensor as tensor, research, research_pressure
from workbench.store import Projects


SOURCE = Path(__file__).resolve().parents[1] / "docs" / "示例工程" / "科研制图" / "高压"


def example(name):
    txt = (SOURCE/name).read_text(encoding="utf-8-sig")
    return list(csv.DictReader(StringIO(txt)))


def defaults(fields, headers):
    options = {}
    for field in fields:
        aliases = {alias.lower() for alias in field.get("aliases",())}
        hits = [h for h in headers if h.lower() in aliases]
        if len(hits)==1:
            options[field["key"]]=hits[0]
    return options


def simulate(operation, rows=None, **options):
    if rows is None:
        rows = example("strain-cells.csv" if operation=="strain_tensor" else "pressure-volume.csv")
    spec = research.METHODS[operation]
    head = list(rows[0])
    params = research.options_for(operation,{**defaults(spec.fields,head),**options},head)
    return spec.run(research.Context(None,"",{},head,rows,[]),params)


class EquationOfState(unittest.TestCase):

    def test_noiseless_bm_and_linear_limit(self):
        volume = np.linspace(125.,111.,20)
        for kp in (2.8,3.,4.,4.+1e-13,5.,7.1):
            p = eos.pressure(volume,125.,170.,kp)
            data = eos.fit(volume,p)
            np.testing.assert_allclose([data[k] for k in ("v0","k0","kp")], [125,170,kp], rtol=1e-9)
            self.assertIsNone(data["ellipse"])
            self.assertIsNone(data["covariance"])
            self.assertIn("接近零", "".join(data["warnings"]))
            weighted = eos.fit(volume,p,np.full(len(p),.04),absolute=True)
            self.assertGreater(weighted["ellipse"]["radius2"], 0)
            self.assertLess(weighted["reduced_chi2"],1e-12)

    def test_effective_variance_and_derivatives(self):
        v = np.linspace(140.,123.,24)
        p = eos.pressure(v,140.,155.,4.2)+.01*np.cos(np.arange(len(v)))
        sp, sv = np.full(len(v),.013), .025+.01*np.sin(np.arange(len(v)))
        fit = eos.fit(v,p,sp,sv,absolute=True)
        self.assertGreater(fit["iterations"],1)
        pars = [fit[k] for k in ("v0","k0","kp")]
        jac,dv = eos.derivatives(v,*pars)
        np.testing.assert_allclose(fit["sigma"],np.hypot(sp,sv*dv),rtol=1e-9)
        np.testing.assert_allclose(dv,(eos.pressure(v+.0001,*pars)-eos.pressure(v-.0001,*pars))/.0002,
                                   rtol=1e-8)
        for j in range(3):
            step = np.eye(3)[j]*.00001
            np.testing.assert_allclose(jac[:,j],(eos.pressure(v,*(pars+step))-eos.pressure(v,*(pars-step)))/.00002,
                                       rtol=1e-7,atol=1e-9)

    def test_unsafe_inputs(self):
        v = [120.,118.,116.,114.]
        p = [0.,2.,4.,6.]
        for args in ((v[:3],p[:3]),(v,p[::-1]),(v,p,[1.,1.,1.,0.]),(v,p,None,[.1]*3),
                     (v,[1.,2.,3.,math.nan]),([100.,100.,100.,100.],p)):
            with self.assertRaises(ValueError):
                eos.fit(*args)
        with self.assertRaises(ValueError):
            eos.fit(v,p,absolute=True)
        for cov in (np.eye(2),np.diag([1,0,1]),np.diag([1,-.1,1])):
            with self.assertRaises(ValueError):
                eos.joint(155,4,cov,.95,12,False)

    def test_selection_labels_and_boundary(self):
        low = simulate("eos_fit",split=16)
        high = simulate("eos_fit",split=16,boundary="upper")
        self.assertEqual([r["n"] for r in low["eos"]["fits"]],[17,16,33])
        self.assertEqual([r["n"] for r in high["eos"]["fits"]],[16,17,33])
        self.assertEqual(low["rows"][-1],high["rows"][-1])
        self.assertIn("约化 χ²","".join(low["warnings"]))
        for bad in (dict(split=2),dict(split=65),dict(p_unit="MPa"),dict(v_unit="nm3"),
                    dict(sigma_p="P_GPa"),dict(pressure="missing"),
                    dict(weighting="absolute",sigma_p=None)):
            with self.assertRaises(ValueError):
                simulate("eos_fit",**bad)
        equal = simulate("eos_fit",weighting="equal")
        self.assertIsNone(equal["eos"]["sigma_p"])
        self.assertIn("不参与拟合","".join(equal["warnings"]))

    def test_rescaled_units_and_shuffled_rows(self):
        rows = [dict(P_MPa=float(q["P_GPa"])*1000,V_nm3=float(q["V_A3"])/1000,
                     sigma_P_MPa=float(q["sigma_P_GPa"])*1000) for q in example("pressure-volume.csv")]
        converted = simulate("eos_fit",rows[::-1],p_unit="MPa",v_unit="nm3",volume="V_nm3",
                             sigma_p="sigma_P_MPa",split=16000)
        reference = simulate("eos_fit",split=16)
        for a,b in zip(converted["eos"]["fits"],reference["eos"]["fits"],strict=True):
            for key in ("v0","k0","kp","rms","correlation"):
                self.assertAlmostEqual(a[key],b[key],delta=2e-8)


class LatticeResponse(unittest.TestCase):

    def test_axis_sign_and_degeneracy(self):
        cell = [6,7,8,90,90,90]
        a = tensor.tensor(cell,[-.06,-.07,.024,0,0,0],"pressure")
        np.testing.assert_allclose(a["matrix"],np.diag([.01,.01,-.003]),atol=1e-13)
        self.assertEqual([q["degenerate"] for q in a["axes"]],[True,True,False])
        for q in a["axes"][:2]:
            self.assertIsNone(q["direction"])
            self.assertIsNone(q["fractional"])
        self.assertAlmostEqual(a["trace"],.017)
        isotropic = [dict(temperature=270+i,a=6*(1+.0001*i),b=7*(1+.0001*i),
                          c=8*(1+.0001*i),alpha=90,beta=90,gamma=90) for i in range(4)]
        out = simulate("strain_tensor",isotropic)
        self.assertTrue(all(r["说明"]=="简并" and r["方向 X"] is None for r in out["rows"]))
        self.assertIn("简并","".join(out["warnings"]))

    def test_crossed_series(self):
        out = simulate("strain_tensor",model="ab2",p_second=.9)
        manual = simulate("strain_tensor",mode="both",model="ab2",t_ref=240,p_ref=0,p_second=.9)
        self.assertEqual(out["strain"],manual["strain"])
        self.assertIn("自动固定","".join(out["warnings"]))
        self.assertFalse(manual["warnings"])
        series = out["strain"]["series"]
        self.assertEqual([q["n"] for q in series],[9,10])
        self.assertEqual(len(out["rows"]),9)
        t = simulate("strain_tensor",mode="thermal",p_ref=0,t_ref=250)
        self.assertIn("9 行","".join(t["warnings"]))

    def test_overlap_and_invalid_cells(self):
        for cell in ([5,6,7,90,90,0],[5,6,-7,90,90,90],[5,6,7,12,50,110],
                     [5,6,7,120,120,120],[5,6,7,90,90,float("nan")]):
            with self.assertRaises(ValueError):
                tensor.frame(cell)
        for bad in (dict(p_second=0),dict(p_second=1),dict(t_ref=320),
                    dict(length_unit="nm"),dict(t_unit="C"),dict(azimuth=365),
                    dict(mode="thermal",p_second=.4),dict(mode="both",temperature=None)):
            with self.assertRaises(ValueError):
                simulate("strain_tensor",**bad)
        rows = example("strain-cells.csv")
        rows.extend(dict(row,T_K=260) for row in rows[9:])
        with self.assertRaisesRegex(ValueError,"固定温度"):
            simulate("strain_tensor",rows)
        # Polynomial crosses a narrow interval of negative edge lengths
        # between measured points. This must fail even off the plotting grid.
        x = np.array([-1,-.5,.5,1])
        cells = np.tile([6.,7.,8.,90.,90.,90.],(4,1))
        cells[:,0]=(x-.018)**2-.00001
        with self.assertRaises(ValueError):
            tensor.series(x,cells,[.5],"pressure","quadratic")

    def test_reject_column_formula_in_csv(self):
        raw = research_pressure._csv([[" =1+2","+1","-not a number","@example",-1.]])
        row = next(csv.reader(StringIO(raw.decode("utf-8-sig"))))
        self.assertTrue(all(x.startswith("'") for x in row[:4]))
        self.assertEqual(row[-1],"-1.0")


class Publication(unittest.TestCase):

    def test_two_project_roundtrips(self):
        from workbench import publication
        from PIL import Image
        for op,name,values,width,dpi in (
            ("eos_fit","pressure-volume.csv",dict(split=16),85,600),
            ("strain_tensor","strain-cells.csv",dict(model="ab2",p_ref=0,t_ref=240,p_second=.9),180,300),
        ):
            with self.subTest(method=op),tempfile.TemporaryDirectory(dir=Path(__file__).parent) as tmp:
                source = (SOURCE / name).read_bytes()
                db = Projects(Path(tmp)/"test.db")
                p = db.create("压力与应变")["id"]
                asset = db.import_file(p,name,"table",source)["id"]
                base = dict(project=p,asset=asset,operation=op)
                descriptors = research.route(db,dict(base,action="fields"))
                options = {**defaults(descriptors["fields"],descriptors["columns"]),**values}
                preview = research.route(db,dict(base,action="preview",options=options))
                self.assertTrue(base64.b64decode(preview["figure"]).startswith(b"\x89PNG"))
                with self.assertRaisesRegex(ValueError,"预览"):
                    db.calculate(p,asset,op,preview["options"],review_sha256="wrong")
                saved = db.calculate(p,asset,op,preview["options"],review_sha256=preview["review_sha256"])
                record = db.result(p,saved["id"])
                package = publication.build(record,"高压",dict(width=width,dpi=dpi))
                with ZipFile(BytesIO(package)) as archive:
                    manifest = json.loads(archive.read("manifest.json"))
                    self.assertEqual(manifest["method"],op)
                    self.assertEqual(manifest["inputs"][0]["sha256"],sha256(source).hexdigest())
                    for member,digest in manifest["sha256"].items():
                        self.assertEqual(sha256(archive.read(member)).hexdigest(),digest)
                    with Image.open(BytesIO(archive.read("figure.png"))) as image:
                        self.assertLessEqual(abs(image.width - round(width*dpi/25.4)),1)
                    self.assertIn(b"<svg",archive.read("figure.svg")[:300])
                    self.assertTrue(archive.read("figure.pdf").startswith(b"%PDF"))
                    def records(member):
                        return list(csv.DictReader(StringIO(archive.read(member).decode("utf-8-sig"))))
                    if op=="eos_fit":
                        self.assertEqual(len(records("eos-observations.csv")),66)
                        self.assertEqual(len(records("eos-covariance.csv")),9)
                        self.assertEqual(len(records("eos-ellipses.csv")),3*241)
                        self.assertEqual(len(records("eos-curves.csv")),3*301)
                        self.assertEqual(json.loads(archive.read("eos-fit.json")),record["data"]["eos"])
                    else:
                        self.assertEqual(len(records("strain-input-fit.csv")),19)
                        self.assertEqual(len(records("strain-tensors.csv")),9)
                        self.assertEqual(len(records("strain-axes.csv")),9)
                        self.assertEqual(json.loads(archive.read("strain-series.json")),record["data"]["strain"])
                self.assertEqual(db.asset(p,asset)["sha256"],sha256(source).hexdigest())

    def test_projected_axes_do_not_overlap_scale_or_other_labels(self):
        import matplotlib as mpl
        from matplotlib.figure import Figure
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        from workbench import publication,pressure_plots
        for width,angle,elevation in ((70,-55,26),(165,0,0),(220,90,89)):
            data = simulate("strain_tensor",model="ab2",p_second=.9,azimuth=angle,elevation=elevation)
            opts = publication.style(dict(width=width,font=12,mono=width==220))
            with self.subTest(width=width),mpl.rc_context(publication.print_settings(opts)):
                height = pressure_plots.tensor_height(data,width)
                figure = Figure(figsize=(width/25.4,height/25.4),layout="constrained",dpi=150)
                canvas = FigureCanvasAgg(figure)
                pressure_plots.draw_tensor(figure,data,opts)
                canvas.draw()
                renderer = canvas.get_renderer()
                self.assertEqual(len(figure.axes),6)
                for ax,footer in zip(figure.axes[::2],figure.axes[1::2],strict=True):
                    self.assertEqual(ax.name,"3d")
                    self.assertGreater(len(ax.collections),0)
                    texts = [text for text in ax.texts if text.get_text()]
                    self.assertEqual(len(texts),6)
                    boxes = [q.get_window_extent(renderer) for q in [*texts,ax.title,*footer.texts]]
                    for i,b in enumerate(boxes):
                        self.assertTrue(all(not b.overlaps(other) for other in boxes[:i]))
                        self.assertGreaterEqual(min(b.x0,b.y0),0)
                        self.assertLessEqual(b.x1,figure.bbox.width)
                        self.assertLessEqual(b.y1,figure.bbox.height)
                figure.clear()


if __name__ == "__main__":
    unittest.main()
