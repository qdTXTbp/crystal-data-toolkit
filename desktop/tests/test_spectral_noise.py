"""Offline full-resolution cross-spectrum S/N and condition comparisons."""
import csv
from io import BytesIO, StringIO
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from server import routes_desktop as routes
from workbench import publication
from workbench.store import Projects

NOISE=dict(lo=20,hi=27,minimum=5)


class Window(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(tmp.cleanup)
        self.db=Projects(Path(tmp.name)/"stats.db")
        self.p=self.db.create("synthetic")["id"]
        self.items=[]

    def add(self,peak,other=12,noise=1,reverse=False,missing=None,**overrides):
        # Noise residual pattern has zero sum, zero inner product with X, SSE=8.
        data=[]
        for x in range(28):
            y=2*x+7+peak*max(0,1-abs(x-4)/3)+other*max(0,1-abs(x-14)/3)
            if x>=20:
                y+=noise*(1,-1,-1,1)[x%4]
            data.append(f"{x},{'' if x==missing else y}\n")
        raw=("x,y\n"+"".join(reversed(data) if reverse else data)).encode()
        i=len(self.items)
        conditions=dict(instrument="one",intensity_unit="counts",laser_nm=532,power_mw=1,integration_s=2,
                        direction="A",temperature_c=25,point=f"P{i}")
        conditions.update(overrides)
        item=self.db.import_file(self.p,f"{i}.csv","raman",raw,conditions=conditions,
                                 mapping={"missing_policy":"interpolate"} if missing else None)
        self.items.append(dict(project=self.p,id=item["id"],channel=0,angle=i*90))

    def compute(self,**changes):
        opts=dict(items=self.items,mode="bands",group="temperature_c",lo=0,hi=8,noise_window=NOISE)
        opts.update(changes)
        return self.db.calculate(self.p,self.items[0]["id"],"spectral_stats",opts)

    def test_ir_path_and_method_trace(self):
        from workbench import assistant, spectral_noise
        warnings=[]
        self.assertFalse(spectral_noise.comparability(
            [dict(conditions=dict(instrument="a",path_mm=n)) for n in (1,2)],
            "ir", warnings, polar=False))
        self.assertIn("光程", warnings[-1])
        self.add(12)
        self.add(20)
        record=self.compute()
        method=assistant.method_text(record,"raman")
        self.assertIn("无峰窗",method)
        self.assertIn("最低 S/N",method)

    def test_noise_reference_and_publication(self):
        self.add(1)
        self.add(12,reverse=True)
        self.add(24)
        self.add(20,noise=0)
        self.add(16,missing=22)
        self.add(22)
        self.items[-1]["exclude"]="damaged"
        record=self.compute()
        data=record["data"]
        detail=data["spectral_stats"]
        self.assertEqual(detail["noise_rejected"],[1,4,5])
        self.assertEqual(detail["reference"],2)
        a,b,c,d,e,f=data["rows"]
        self.assertIn("低于阈值",a["排除原因"])
        self.assertAlmostEqual(b["原谱噪声 σ"],math.sqrt(8/6))
        self.assertAlmostEqual(b["主窗 S/N"],12/math.sqrt(8/6))
        self.assertAlmostEqual(c["面积比（对首谱）"],2)
        self.assertIn("为零",d["排除原因"])
        self.assertEqual(e["无峰窗实测点数"],7)
        self.assertEqual(e["筛查忽略插值点数"],1)
        self.assertEqual(f["排除原因"],"damaged")
        self.assertTrue(all(s["有效 n"]==2 for s in data["statistics"]))
        self.assertEqual(record["params"]["items"][0]["exclude"],"")
        with patch.object(routes,"store",return_value=self.db):
            replay=routes.project_analyze(dict(project=self.p,asset=self.items[0]["id"],
                                               operation="spectral_stats",parent=record["id"]))
        self.assertEqual(replay["data"],data)
        with ZipFile(BytesIO(publication.build(record,"synthetic",dict(width=110)))) as archive:
            table=list(csv.DictReader(StringIO(archive.read("spectral-noise.csv").decode("utf-8-sig"))))
            self.assertEqual([r["筛查状态"] for r in table],["信噪筛除","计入","计入","信噪筛除","信噪筛除","手动排除"])
            self.assertAlmostEqual(float(table[1]["主窗 S/N"]),12/math.sqrt(8/6))

    def test_polar_ratio_both_windows(self):
        for peak,other in [(20,10),(20,1),(30,10),(10,10)]:
            self.add(peak,other=other)
        opts=dict(mode="polar",metric="area_ratio",secondary=dict(lo=10,hi=18))
        data=self.compute(**opts)["data"]
        points=data["spectral_stats"]["points"]
        self.assertEqual([(angle,i) for angle,_,i in points],[(0,1),(180,3),(270,4)])
        for point,expected in zip(points,[2,3,1],strict=True):
            self.assertAlmostEqual(point[1],expected,places=12)
        self.assertIn("对照窗",data["rows"][1]["排除原因"])
        self.assertTrue(any("测点" in w for w in data["warnings"]))
        self.items[3]["exclude"]="exclude"
        with self.assertRaisesRegex(ValueError,"三个不同方向"):
            self.compute(**opts)

    def test_negative_signal_and_fractional_limits(self):
        self.add(-12,reverse=True)
        self.add(-16)
        data=self.compute(polarity="negative",lo=.5,hi=7.5,
                          noise_window=dict(NOISE,lo=19.5))["data"]
        self.assertEqual(data["rows"][0]["无峰窗实测点数"],8)
        self.assertAlmostEqual(data["rows"][0]["主窗 S/N"],12/math.sqrt(8/6))
        self.assertAlmostEqual(data["rows"][1]["面积比（对首谱）"],4/3)

    def test_processed_spectra_use_raw_noise(self):
        self.add(12)
        self.add(20)
        for item in self.items:
            r=self.db.calculate(self.p,item["id"],"preprocess",dict(smooth="mean",window=3,spikes="none"))
            item["result"]=r["id"]
        data=self.compute()["data"]
        self.assertAlmostEqual(data["rows"][0]["主窗 S/N"],12/math.sqrt(8/6))
        self.assertLess(data["rows"][0]["峰高"],12)
        self.assertAlmostEqual(data["rows"][0]["原谱主窗峰高"],12)
        self.items[1].pop("result")
        mixed=self.compute()["data"]
        self.assertIsNone(mixed["rows"][1]["面积比（对首谱）"])
        self.assertTrue(any("预处理方法" in w for w in mixed["warnings"]))

    def test_conflicts_and_temperature_precision(self):
        self.add(12,temperature_c=25.00001)
        self.add(12,temperature_c=25.00002,power_mw=2)
        self.add(12,temperature_c=None)
        data=self.compute(noise_window=None)["data"]
        self.assertEqual(len({r["分组"] for r in data["rows"]}),3)
        self.assertTrue(all(r["峰高比（对首谱）"] is None for r in data["rows"]))
        self.assertTrue(any("激光功率" in w for w in data["warnings"]))
        self.assertTrue(any("未填写温度" in w for w in data["warnings"]))
        with self.assertRaisesRegex(ValueError,"激光功率"):
            self.compute(mode="polar")

    def test_invalid_configuration_and_insufficient_data(self):
        self.add(1)
        self.add(2)
        for invalid in [dict(NOISE,lo=8),dict(NOISE,hi=20),dict(NOISE,minimum=True),
                        dict(NOISE,minimum=0),dict(NOISE,lo=math.nan),{},[]]:
            with self.subTest(invalid=invalid),self.assertRaises(ValueError):
                self.compute(noise_window=invalid)
        with self.assertRaisesRegex(ValueError,"重叠"):
            self.compute(secondary=dict(lo=18,hi=20))
        with self.assertRaisesRegex(ValueError,"仅用于"):
            self.compute(mode="pca")
        with self.assertRaisesRegex(ValueError,"两条有效光谱"):
            self.compute()
        self.assertNotIn("noise_window",self.compute(noise_window=None)["params"])
