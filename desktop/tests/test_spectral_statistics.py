import csv
import hashlib
import json
from io import BytesIO,StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from zipfile import ZipFile

import numpy as np

from workbench import comparison,publication,spectral_bands
from workbench.result_tables import headers, matrix, report_tables
from workbench.store import Projects


class ScoreLabelLayout(TestCase):
    def test_offsets_separate_neighboring_records_and_stay_inside_axes(self):
        from workbench.spectral_statistics import _score_offsets

        points = [(4, 5), (11, 5), (40, 32), (40, 32), (59, 45)]
        sizes = [(8, 7), (4, 7), (8, 7), (4, 7), (8, 7)]
        offsets = list(_score_offsets(points, sizes, (0, 0, 64, 50)))
        self.assertEqual(len(offsets), len(points))
        occupied = [(x, y, 3, 3) for x, y in points]
        for (x, y), (w, h), (dx, dy) in zip(points, sizes, offsets):
            u, v = x + dx, y + dy
            self.assertTrue(w / 2 <= u <= 64 - w / 2)
            self.assertTrue(h / 2 <= v <= 50 - h / 2)
            for px, py, a, b in occupied:
                self.assertTrue(abs(u-px) >= w/2+a or abs(v-py) >= h/2+b)
            occupied.append((u, v, w / 2, h / 2))


class Stats(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(tmp.cleanup)
        self.db=Projects(Path(tmp.name)/"stats.db")
        self.p=self.db.create("sample")["id"]
        self.x=np.arange(20)
        self.items=[]
        self.ys=[]
        for i in range(4):
            y=(i+1)*np.maximum(0,1-abs(self.x-4-i)/2)+2*np.maximum(0,1-abs(self.x-15)/2)
            self.ys.append(y)
            self.items.append(self.add(i,self.x,y))

    def add(self,i,x,y,unit="counts"):
        p=self.p if not i else self.db.create(f"sample-{i}")["id"]
        raw=("shift,counts\n"+"".join(f"{t},{v}\n" for t,v in zip(x,y))).encode()
        a=self.db.import_file(p,f"scan{i}.csv","raman",raw,
            conditions=dict(intensity_unit=unit,temperature_c=i*10,point=f"pt{i}"))
        return dict(id=a["id"],project=p,angle=90*i,channel=0)

    def compute(self,mode="bands",**options):
        opts=dict(items=self.items,mode=mode,group="temperature_c")
        if mode!="pca":
            opts.update(lo=0,hi=10,baseline="linear")
        return self.db.calculate(self.p,self.items[0]["id"],"spectral_stats",{**opts,**options})

    def test_windows(self):
        m=spectral_bands.measure([0,1,2,3,4],[0,1,2,1,0],.5,3.5,"none","positive")
        self.assertEqual((m["position"],m["width"],m["area"]),(2,2,3.75))
        self.assertEqual(spectral_bands.measure([0,1,2],[2,0,2],0,2,"linear","negative")["height"],2)
        self.assertIsNone(spectral_bands.measure([0,1,2,3],[0,2,2,0],0,3,"linear","positive")["position"])
        result=self.compute(secondary=dict(lo=11,hi=19))
        for i,row in enumerate(result["data"]["rows"]):
            self.assertEqual(row["峰位漂移"],i)
            self.assertEqual(row["峰宽变化"],0)
            self.assertEqual(row["面积比（对首谱）"],i+1)
            self.assertEqual(row["双窗峰高比"],(i+1)/2)
            self.assertEqual(row["双窗面积比"],(i+1)/2)
        self.assertEqual(result["data"]["rows"][0]["分组"],"0 °C")
        with self.assertRaises(ValueError):
            self.compute(hi=20)

    def test_polar(self):
        self.items[0]["exclude"]="bad laser"
        record=self.compute("polar")
        d=record["data"]
        self.assertEqual(d["spectral_stats"]["reference"],2)
        self.assertEqual(d["rows"][0]["排除原因"],"bad laser")
        self.assertEqual(d["spectral_stats"]["points"],[[90,2,2],[180,3,3],[270,4,4]])
        self.assertTrue(publication.build(record,"polar",{"width":125},preview=True).startswith(b"\x89PNG"))
        self.items[-1]["angle"]=90
        with self.assertRaisesRegex(ValueError,"方向"):
            self.compute("polar")
        del self.items[-1]["angle"]
        with self.assertRaisesRegex(ValueError,"偏振角"):
            self.compute("polar")

    def test_prepared(self):
        ref=self.items[0]
        processed=self.db.calculate(self.p,ref["id"],"preprocess",dict(normalize="max",spikes="none"))
        ref["result"]=processed["id"]
        data=self.compute()["data"]
        self.assertEqual(data["rows"][0]["峰高"],.5)
        self.assertIsNone(data["rows"][1]["峰高比（对首谱）"])
        self.assertTrue(any(row["prepared"] for row in comparison.catalog(self.db)["items"]))
        self.items[1]["result"]=ref["result"]
        with self.assertRaises(ValueError):
            self.compute()

    def test_pca(self):
        record=self.compute("pca",normalize=False,cut=.3)
        info=record["data"]["spectral_stats"]
        mat=np.asarray(self.ys)
        _,sv,_=np.linalg.svd(mat-mat.mean(axis=0),full_matrices=False)
        np.testing.assert_allclose(info["correlation"],np.corrcoef(mat),atol=1e-12)
        np.testing.assert_allclose(info["explained"],100*sv[:3]**2/(sv@sv))
        np.testing.assert_allclose(np.array(info["scores"])@info["loadings"]+info["mean"],mat,atol=1e-12)
        self.assertEqual(len(info["merges"]),3)
        self.assertEqual(info["cut"],.3)
        repeated=self.db.calculate(self.p,self.items[0]["id"],"spectral_stats",record["params"],record["id"])
        self.assertEqual(repeated["data"],record["data"])
        with ZipFile(BytesIO(publication.build(record,"stats",dict(width=150)))) as z:
            hashes=json.loads(z.read("manifest.json"))["sha256"]
            for name in ("cosine.csv","correlation.csv","pca-loadings.csv","cluster-merges.csv","cluster-leaves.csv"):
                self.assertEqual(hashlib.sha256(z.read(name)).hexdigest(),hashes[name])
            self.assertEqual(len(z.read("pca-loadings.csv").splitlines()),21)
        with self.assertRaises(ValueError):
            self.compute("pca",cut=2.1)

    def test_full_resolution(self):
        x=np.arange(10001)*.001
        a=self.add(5,x,np.sin(x))
        record=self.compute("pca",items=[self.items[0],a])
        info=record["data"]["spectral_stats"]
        self.assertEqual(len(info["grid"]),len(x))
        self.assertEqual(len(info["explained"]),1)
        const=self.add(6,x,np.ones(len(x)))
        with self.assertRaisesRegex(ValueError,"恒定"):
            self.compute("pca",items=[self.items[0],const])

    def test_width_display_keeps_archive_and_csv_keys(self):
        scan = {"scan":{"space":"mm","spectral_unit":"nm"}, "rows":[{"半高宽":2}]}
        self.assertEqual(matrix(scan), (["半高全宽 (nm)"], [[2]]))
        self.assertEqual(scan["rows"], [{"半高宽":2}])
        self.assertEqual(publication.csv_result(scan).decode("utf-8-sig").splitlines()[0], "半高宽")
        self.assertEqual(headers({"absorption_bands":{"unit":"nm"}}, ["半高宽 (nm)"]), ["半高全宽 (nm)"])
        self.assertEqual(headers({}, ["fwhm", "left_hwhm", "right_hwhm", "gamma"]),
                         ["半高全宽", "左侧半高半宽", "右侧半高半宽", "洛伦兹半高半宽"])
        gem = {"gem_report":{"traces":{}}, "band_shifts":[{"半高宽 B − A":1}]}
        self.assertIn("<th>半高全宽 B − A</th>", report_tables(gem, 3))
        self.assertIn("半高宽 B − A", gem["band_shifts"][0])

    def test_scan(self):
        raw=Path(__file__).with_name("synthetic_raman_scan.csv").read_bytes()
        aid=self.db.import_file(self.p,"map.csv","table",raw)["id"]
        opts=dict(lo=100,hi=108,technique="raman",space="μm",unit="counts")
        for metric,key in [("position","峰位"),("height","峰高"),("width","半高宽"),("area","积分面积")]:
            record=self.db.calculate(self.p,aid,"spectral_map",dict(opts,metric=metric))
            grid=record["data"]["grid_plot"]
            self.assertEqual(grid["missing"],1)
            self.assertIsNone(grid["matrix"][1][1])
            self.assertEqual(len(record["data"]["rows"]),5)
            for row in record["data"]["rows"]:
                x,y=row["X"],row["Y"]
                self.assertEqual(row["峰位"],103+x)
                self.assertEqual(row["峰高"],4+2*x+2*y)
                self.assertEqual(row["半高宽"],2)
                self.assertEqual(row["积分面积"],2*row["峰高"])
                self.assertEqual(grid["matrix"][int(y)][int(x)],row[key])
        self.assertEqual(self.db.asset(self.p,aid)["content"],raw)
        self.assertTrue(publication.build(record,"map",{},preview=True).startswith(b"\x89PNG"))
        wide="X,Y,100,101,102,103,104,105,106,107,108\n"
        table=list(csv.reader(StringIO(raw.decode())))[1:]
        for i in range(0,len(table),9):
            block=sorted(table[i:i+9],key=lambda r:r[2])
            wide+=",".join([*block[0][:2],*[r[3] for r in block]])+"\n"
        other=self.db.import_file(self.p,"wide.csv","table",wide.encode())["id"]
        self.assertEqual(self.db.calculate(self.p,other,"spectral_map",dict(opts,layout="wide"))["data"]["rows"],record["data"]["rows"])
        bad=self.db.import_file(self.p,"bad.csv","table",raw+b"0,0,103,18\n")["id"]
        with self.assertRaisesRegex(ValueError,"重复"):
            self.db.calculate(self.p,bad,"spectral_map",opts)
