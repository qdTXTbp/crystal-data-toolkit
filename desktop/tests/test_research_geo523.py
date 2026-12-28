"""Independent geometry, analytical solutions and file readback for #15,116,174."""
from decimal import Decimal as D, localcontext
from io import BytesIO
import csv
import json
import unittest
from zipfile import ZipFile

import numpy as np
from test_research523 import ResearchTest
from workbench import geostatistics as ok, research_geo as geo, rock_fields, publication


def reference(points,values,target):
    """Independent 40-digit semivariogram system; elimination, not covariance inversion."""
    def gamma(a,b):
        dx,dy=D(a[0])-D(b[0]),D(a[1])-D(b[1])
        t=(dx**2+dy**2).sqrt()/D(270)
        return D(0) if not t else D(19) if t>=1 else D(1)+D(9)*(3*t-t**3)
    with localcontext() as ctx:
        ctx.prec=40
        n=len(points)
        a=[[gamma(i,j) for j in points]+[D(1),gamma(i,target)] for i in points]+[[D(1)]*n+[D(0),D(1)]]
        for k in range(n+1):
            pivot=max(range(k,n+1),key=lambda i:abs(a[i][k]))
            a[k],a[pivot]=a[pivot],a[k]
            a[k]=[x/a[k][k] for x in a[k]]
            for j in range(n+1):
                if j!=k:
                    a[j]=[x-y*a[j][k] for x,y in zip(a[j],a[k])]
        return float(sum(D(v)*row[-1] for v,row in zip(values,a))), float(
            (sum(gamma(i,target)*row[-1] for i,row in zip(points,a))+a[-1][-1]).sqrt())


class Benchmarks(unittest.TestCase):
    def test_projection_official_control(self):
        # PROJ webmerc worked example. Printed precision is 0.01 m.
        control=geo.transform(2,49,"4326","3857")
        np.testing.assert_allclose(control,[222638.98,6274861.39],atol=.005,rtol=0)
        np.testing.assert_allclose(geo.transform(*control,"3857","4326"),[2,49],atol=1e-12,rtol=0)
        for a,b,crs in ((2,92,"4326"),(0,87,"4326"),(102,25,"unknown")):
            with self.assertRaises(ValueError):
                geo.transform(a,b,crs,"3857")

    def test_ordinary_known_and_independent_weights(self):
        xy=np.array([[0,0],[3,0],[0,4],[3,4]],dtype=float)
        for model in ("spherical","gaussian","exponential"):
            options=dict(model=model,sill=25,nugget=.1,range=6)
            mean,se,errors,sd=ok.predict(xy,np.array([1.,2.,3.,10.]),np.vstack(([1.5,2],xy)),options)
            self.assertAlmostEqual(mean[0],4,places=10)
            np.testing.assert_array_equal(mean[1:],[1,2,3,10])
            np.testing.assert_array_equal(se[1:],0)
            if model=="spherical":
                g=lambda h:.1+24.9*(h/4-h**3/432)
                self.assertAlmostEqual(se[0]**2,2*g(2.5)-(g(3)+g(4)+g(5))/4,places=9)
        with self.assertRaisesRegex(ValueError,"重复坐标"):
            ok.predict(xy[[0,0,1,2]],np.arange(4.),xy,options)
        with self.assertRaisesRegex(ValueError,"共线"):
            ok.predict(np.array([[0,0],[1,0],[2,0],[4,0]]),np.arange(4.),xy,options)
        self.assertEqual(ok.inside(ok.hull(xy[:3]),np.array([[0,0],[1,1],[3,4]])).tolist(),[True,True,False])

    def test_tas(self):
        # Hand-picked interior points in all 17 closed regions.
        points={"Pc":(43,1),"Ba":(47,4),"Bs":(50,2),"O1":(55,3),"O2":(60,4),"O3":(65,5),
                "R":(74,7),"S1":(48,6),"S2":(53,7),"S3":(57,8),"T1":(64,12),"T2":(66,9),
                "U1":(43,6),"U2":(49,9),"U3":(53,12),"Ph":(56,15),"F":(40,10)}
        for code,xy in points.items():
            self.assertEqual(rock_fields.membership(*xy),("区内",[code]))
        self.assertEqual(set(rock_fields.membership(69,8)[1]),{"O3","R","T2"})
        self.assertEqual(rock_fields.membership(52,4)[0],"区界")
        self.assertEqual(rock_fields.membership(40,1),("图外",[]))


class GeoFiles(ResearchTest):
    def test_sample_map(self):
        base=self.asset("采样底图.csv")
        source=self.asset("分层采样.csv")
        p=dict(sample="编号",east="经度",north="纬度",input_crs="4326",output_crs="3857",
               base=base,credit="实习区示意 · 自绘",group="层位",label="index")
        result=self.proof(source,"sample_map",p)
        view=result["data"]["location_map"]
        self.assertEqual(len(view["stations"]),12)
        self.assertEqual(view["stations"][2]["ids"],["T03","B03"])
        outline=next(f["xy"] for f in view["features"] if f["name"]=="实习区")
        self.assertEqual(outline[0],outline[-1])
        self.assertGreater(outline[1][0],outline[0][0])
        self.assertEqual(len(result["params"]["provenance"]["inputs"]),2)
        with ZipFile(BytesIO(publication.build(result,"练习",{"width":85}))) as z:
            self.assertIn("自绘",z.read("caption.txt").decode())
        with self.assertRaisesRegex(ValueError,"来源"):
            self.db.calculate(self.project,source,"sample_map",dict(p,credit=""))

    def test_english_basemap_and_reordered_columns(self):
        source = self.asset("分层采样.csv")
        params = dict(sample="编号", east="经度", north="纬度", input_crs="4326", output_crs="3857",
                      credit="Synthetic", group="层位", label="index")
        def plot(columns):
            base = self.asset("outline.csv", (columns+"\nTest,0,102,31\nTest,1,103,32\n").encode())
            result = self.db.calculate(self.project, source, "sample_map", dict(params, base=base))
            return result["data"]["location_map"]["features"]
        self.assertEqual(plot("Feature,Sequence,Longitude,Latitude"), plot("地物,序号,经度,纬度"))
        with self.assertRaisesRegex(ValueError, "底图表"):
            plot("Feature,Sequence,Latitude,Longitude")

    def test_layers(self):
        source=self.asset("分层采样.csv")
        p=dict(sample="编号",east="E_m",north="N_m",layer="层位",quantity="浓度_ppm",
               unit="ppm",plane="局部直角坐标",coordinate_unit="m",sill=19,nugget=1,range=270,grid=7)
        result=self.proof(source,"kriging",p)
        top,bottom=result["data"]["kriging"]["layers"]
        np.testing.assert_allclose(np.subtract(bottom["prediction"],top["prediction"]),4.,atol=1e-10)
        xy=[(100*x,120*y) for y in range(3) for x in range(4)]
        values=[10,13,14,17,14,15,18,19,16,19,20,23]
        for i,r in enumerate(result["data"]["rows"][:12]):
            value,se=reference(xy[:i]+xy[i+1:],values[:i]+values[i+1:],xy[i])
            self.assertAlmostEqual(value,r["留一预测"],places=9)
            self.assertAlmostEqual(se,r["标准误差"],places=9)
        with ZipFile(BytesIO(publication.build(result,"练习",{"width":180}))) as z:
            rows=list(csv.reader(z.read("kriging-grid.csv").decode("utf-8-sig").splitlines()))
            item=next(r for r in rows if r[0]=="表层" and float(r[1])==150 and float(r[2])==48)
            np.testing.assert_allclose(list(map(float,item[3:5])),reference(xy,values,(150,48)),atol=1e-9,rtol=0)
        with self.assertRaisesRegex(ValueError,"平面"):
            self.db.calculate(self.project,source,"kriging",dict(p,east="经度",north="纬度"))

    def test_tas_files(self):
        source=self.asset("TAS-主量氧化物.csv")
        p=dict(sample="编号",si="SiO2",na="Na2O",k="K2O",basis="total",total="无水合计",rock="intrusive")
        result=self.proof(source,"tas",p)
        rows=result["data"]["rows"]
        self.assertEqual([r["位置"] for r in rows],["区内"]*12+["区界"]*2+["图外"]*2)
        self.assertEqual(rows[6]["化学分区"],"花岗岩")
        self.assertAlmostEqual(rows[6]["SiO₂ (%)"],74.)
        with ZipFile(BytesIO(publication.build(result,"练习",{"width":85}))) as z:
            zones=json.loads(z.read("tas-fields.json"))
            self.assertEqual(len(zones["fields"]),17)
            self.assertEqual(zones["fields"]["T2"]["label"],"石英二长岩")
        with self.assertRaisesRegex(ValueError,"合计"):
            self.db.calculate(self.project,source,"tas",dict(p,basis="dry"))
