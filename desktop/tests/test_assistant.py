import json
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from server import routes_desktop as routes
from workbench import assistant_models as models, assistant_queries as queries, tutorial, workflows
from workbench.store import Projects, pack


class Assistant(TestCase):
    def setUp(self):
        temp=TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(temp.cleanup)
        self.db=Projects(Path(temp.name)/"test.db")
        guide=tutorial.create(self.db,"raman")
        self.p,self.a,self.r=guide["project"],guide["asset"],guide["result"]
        self.args=dict(project=self.p,result=self.r,intent="method",provider="deepseek")
        for field,hook in [("store",patch.object(routes,"store",return_value=self.db)),
                           ("key",patch.object(models,"_cloud_key",return_value="fake-token")),
                           ("https",patch.object(models.http.client,"HTTPSConnection")),
                           ("http",patch.object(models.http.client,"HTTPConnection"))]:
            setattr(self,field,hook.start())
            self.addCleanup(hook.stop)

    def act(self,action,**changes):
        return routes.assistant({**self.args,"action":action,**changes})

    def ticket(self,**changes):
        value=self.act("preview",**changes)
        return dict(ticket=value["ticket"],digest=value["digest"],confirmed=True)

    def test_retrieval(self):
        cases=json.loads(Path(__file__).with_name("assistant_queries.json").read_text(encoding="utf8"))
        self.assertEqual(len({x["q"] for x in cases}),13)
        for case in cases:
            with self.subTest(q=case["q"]):
                self.assertEqual(routes.assistant(dict(action="search",query=case["q"]))["hits"][0]["key"],case["key"])
        for term in ("ＦＷＨＭ","半高宽","半高全宽"):
            self.assertEqual(self.act("search",query=term)["terms"][0]["title"],"半高全宽 / FWHM")
        for term in ("HWHM","半高半宽"):
            self.assertEqual(self.act("search",query=term)["terms"][0]["title"],"半高半宽 / HWHM")
        self.assertFalse(self.act("search",query="zzzzzzzz")["hits"])
        self.key.assert_not_called()

    def test_draft(self):
        q="拉曼去尖峰、SG 平滑窗口 7、线性扣底、找峰阈值 7%、峰距 12、拟合区间 450–480、输出 PDF 实验报告"
        g=self.act("draft",asset=self.a,query=q)["spec"]
        self.assertEqual(g,workflows.validate(g))
        self.assertEqual(g["nodes"][1]["options"],dict(spikes="repair",smooth="sg",window=7,baseline="linear"))
        self.assertEqual(g["nodes"][2], {"op":"peaks", "from":"preprocess", "options":dict(threshold=7,distance=12)})
        self.assertEqual(g["nodes"][3], {"op":"fit", "from":"peaks", "options":dict(lo=450,hi=480)})
        self.assertEqual(g["output"][2]["options"]["formats"],["html","pdf"])
        self.assertEqual(queries.draft("structure",dict(query="CIF 晶胞参数和模拟衍射 波长 1.5406"))["nodes"][2]["options"]["wavelength"],1.5406)
        for width_label in ("半高宽", "半高全宽"):
            spec=queries.draft("structure",dict(query=f"模拟衍射 波长 1.5406 {width_label} 0.13"))
            self.assertEqual(spec["nodes"][-1]["options"]["fwhm"],0.13)
        self.assertEqual(queries.draft("gem",dict(query="宝石观察"))["nodes"][-1]["op"],"gem")
        for bad in ["不做拟合","拟合区间 20–10","寻峰阈值 102","SG 平滑窗口 6","基线","模拟衍射","鉴定产地","共享峰宽拟合","寻峰阈值 3e3","寻峰阈值 7 阈值 5"]:
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                self.act("draft",asset=self.a,query=bad)
        with self.db.connect() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM workflow_templates").fetchone()[0],0)

    def test_draft_channel_and_review(self):
        raw = b"Raman shift (cm-1),A,B\n460,0,1\n461,1,0\n462,0,2\n463,1,0\n464,0,1\n"
        asset = self.db.import_file(self.p, "two.csv", "raman", raw)["id"]
        result = self.act("draft", asset=asset, query="第2通道，寻峰，拟合")
        self.assertEqual(result["spec"]["channel"], 1)
        self.assertEqual(result["source"]["sha256"], sha256(raw).hexdigest())
        self.assertEqual(result["source"]["channel"], 1)
        self.assertEqual(result["spec"]["nodes"][-1]["from"], "peaks")
        standalone = self.act("draft", asset=asset, query="高斯拟合，阈值 7", channel=1)
        self.assertEqual(standalone["spec"]["nodes"][-1]["options"]["threshold"], 7)
        for query, channel in (("第2通道寻峰", 0), ("寻峰", 2), ("寻峰", True), ("拟合后寻峰", 1)):
            with self.subTest(query=query, channel=channel), self.assertRaises(ValueError):
                self.act("draft", asset=asset, query=query, channel=channel)
        self.https.assert_not_called()

    def test_instrument_digest_and_identity_stay_local(self):
        from workbench import instrument_methods
        path = self.db.path.parent / "private-method.csv"
        raw = b"parameter,value\ntechnique,private-parameter\n"
        path.write_bytes(raw)
        config = dict(project=self.p, asset=self.a, path=str(path), title="private-title",
                      vendor="other", model="private-model")
        preview = instrument_methods.handle(self.db, config)
        record = instrument_methods.handle(self.db, dict(config, save=True, review_sha256=preview["review_sha256"]))
        path.unlink()
        note = self.act("note", result=record["id"])
        self.assertIn("公开参数交换表", note["text"])
        self.assertEqual(note["trace"]["instrument_method"]["sha256"], sha256(raw).hexdigest())
        self.assertNotIn("private-parameter", pack(note))
        self.assertTrue(any("固件" in warning for warning in note["warnings"]))
        preview = self.act("preview", result=record["id"], include_metrics=True)
        self.assertNotIn("private-", preview["payload"])
        self.assertNotIn(sha256(raw).hexdigest(), preview["payload"])
        self.https.assert_not_called()

    def test_local_source(self):
        before=self.db.asset(self.p,self.a)["content"]
        fit=self.db.calculate(self.p,self.a,"fit",{})
        for intent in ("method","caption","report","risk"):
            note=self.act("note",intent=intent,result=fit["id"])
            self.assertEqual(note["trace"]["output_sha256"],fit["params"]["provenance"]["output_sha256"])
            self.assertEqual(note["trace"]["params_sha256"],sha256(pack(fit["params"]).encode()).hexdigest())
            self.assertEqual(note["trace"]["inputs"][0]["sha256"],sha256(before).hexdigest())
            if intent=="report":
                self.assertIn("RMSE",note["text"])
        self.assertEqual(before,self.db.asset(self.p,self.a)["content"])
        self.http.assert_not_called()
        self.https.assert_not_called()
        self.key.assert_not_called()

    def test_crystal_gem_and_color(self):
        x=tutorial.create(self.db,"xrd")
        note=self.act("note",project=x["project"],result=x["result"],intent="report")
        self.assertIn("峰位匹配容差",note["text"])
        self.assertEqual(len(note["trace"]["inputs"]),2)
        self.assertTrue(any("波长" in w for w in note["warnings"]))
        g=tutorial.create(self.db,"gem")
        note=self.act("note",project=g["project"],result=g["result"])
        self.assertIn("相对密度",note["text"])
        a=self.db.import_file(self.p,"neutral.csv","uvvis",tutorial.neutral_filter())["id"]
        color=self.db.calculate(self.p,a,"colorimetry",dict(path_mm=1,illuminant="D65",observer="2",unit="percent",range="full",confirmed=True))
        note=self.act("note",result=color["id"],intent="caption")
        self.assertIn("D65 光源",note["text"])
        self.assertIn("Y = 50",note["text"])
        self.assertNotIn("D65",self.act("preview",result=color["id"],include_metrics=True)["payload"])
        self.https.assert_not_called()

    def test_provenance(self):
        with self.assertRaises((ValueError,LookupError)):
            self.act("note",project="elsewhere")
        with self.db.connect() as db:
            db.execute("UPDATE assets SET content=? WHERE id=?",(b"changed",self.a))
        with self.assertRaisesRegex(ValueError,"校验"):
            self.act("preview")
        with self.db.connect() as db:
            db.execute("UPDATE results SET data='{}' WHERE id=?",(self.r,))
        with self.assertRaisesRegex(ValueError,"结果"):
            self.act("note")

    def test_confirmation(self):
        t=self.ticket()
        routes.assistant(dict(action="discard",ticket=t["ticket"]))
        with self.assertRaises(ValueError):
            self.act("send",**t)
        t=self.ticket()
        with self.assertRaises(ValueError):
            self.act("send",**{**t,"confirmed":1})
        with self.assertRaises(ValueError):
            self.act("send",**t)
        for mod in (dict(intent="caption"),dict(include_metrics=True),dict(digest="abc"),dict(provider="ollama",model="demo")):
            with self.assertRaises(ValueError):
                self.act("send",**{**self.ticket(),**mod})
        with patch.object(models.time,"monotonic",side_effect=[1,302]),self.assertRaises(ValueError):
            self.act("send",**self.ticket())
        t=self.ticket()
        p=self.db.result(self.p,self.r)["params"]
        p["private_field"]="changed"
        with self.db.connect() as db:
            db.execute("UPDATE results SET params=? WHERE id=?",(pack(p),self.r))
        with self.assertRaises(ValueError):
            self.act("send",**t)
        self.http.assert_not_called()
        self.https.assert_not_called()
        self.key.assert_not_called()

    def test_preview_and_exact_body(self):
        p=self.db.result(self.p,self.r)["params"]
        p["provenance"]["inputs"][0]["conditions"]={"instrument":"private-name"}
        p["distance"]="private-name"
        with self.db.connect() as db:
            db.execute("UPDATE results SET params=? WHERE id=?",(pack(p),self.r))
        prv=self.act("preview",query="private-name",model="private-name")
        self.assertNotIn("threshold",prv["payload"])
        self.assertNotIn("private-name",prv["payload"])
        value=self.act("preview",include_metrics=True)
        self.key.assert_not_called()
        self.https.assert_not_called()
        self.assertIn("threshold",value["payload"])
        for s in ("private-name","fake-token",self.r,self.p,self.a,".csv","series","rows","sha256"):
            self.assertNotIn(s,value["payload"])
        raw=value["payload"].encode()
        self.assertEqual(value["digest"],sha256(raw).hexdigest())
        conn=self.https.return_value
        res=conn.getresponse.return_value
        res.status=200
        res.read.return_value=pack(dict(choices=[dict(message=dict(content='["conditions"]'))])).encode()
        args=dict(ticket=value["ticket"],digest=value["digest"],confirmed=True,include_metrics=True)
        reply=self.act("send",**args)
        self.assertEqual(reply["checks"],[models.CHECKS["conditions"]])
        self.assertEqual(reply["review"]["digest"],value["digest"])
        self.https.assert_called_once_with("api.deepseek.com",timeout=30)
        self.assertEqual(conn.request.call_args.kwargs["body"],raw)
        with self.assertRaises(ValueError):
            self.act("send",**args)
        conn.request.assert_called_once()

    def test_exponential_and_query(self):
        import math
        self.assertEqual(self.act("search",query="指数衰减背景")["hits"][0]["key"],"fitting")
        spec=self.act("draft",asset=self.a,query="指数衰减背景 双高斯拟合 峰数2")["spec"]
        self.assertEqual(spec["nodes"][-1]["options"],
                         dict(background="exponential",shape="gaussian",max_peaks=2))
        graph=self.act("draft",asset=self.a,query="线性背景高斯拟合")["spec"]
        self.assertEqual(len(graph["nodes"]),2)
        self.assertEqual(graph["nodes"][1]["options"]["background"],"linear")
        for q in ("指数衰减背景寻峰","指数背景和常数背景拟合","指数衰减分峰"):
            with self.assertRaises(ValueError):
                self.act("draft",asset=self.a,query=q)
        raw=("x,y\n"+"".join(f"{x},{100+x+90*math.exp(-((x-40)/5)**2)}\n" for x in range(81))).encode()
        asset=self.db.import_file(self.p,"secret-name.csv","raman",raw,
                                  conditions={"instrument":"secret-device"})["id"]
        opts=dict(shape="gaussian",background="exponential",
                  initial_peaks=[dict(center=40,height=90,fwhm=8,fixed=True)])
        r=self.db.calculate(self.p,asset,"fit",opts)
        self.assertTrue(any(b["seed"] is None for b in r["data"]["boundary"]))
        note=self.act("note",result=r["id"])
        self.assertIn("指数背景",note["text"])
        self.assertTrue(any("指数背景触及边界" in w for w in note["warnings"]))
        self.assertEqual(note["trace"]["parameters"]["background"],"exponential")
        self.assertNotIn("exponential",self.act("preview",result=r["id"])["payload"])
        extra=self.act("preview",result=r["id"],include_metrics=True)["payload"]
        self.assertIn("exponential",extra)
        for name in ("secret","initial_peaks","amplitude","origin","decay","指数背景触及","seed"):
            self.assertNotIn(name,extra)
        self.key.assert_not_called()

    def test_joint_source_risks_and_consent(self):
        import math
        records=[]
        for scale in (1.,2.):
            rows=[(x,scale*(100*math.exp(-x/110)+99*math.exp(-((x-110)/23)**2)+
                            72*math.exp(-((x-146)/20)**2)+.4*math.sin(3*x))) for x in range(251)]
            raw=("x,y\n"+"".join(f"{x},{y}\n" for x,y in rows)).encode()
            aid=self.db.import_file(self.p,f"private-{scale}.csv","raman",raw,
                                    conditions={"intensity_unit":"private-counts"})["id"]
            records.append(self.db.calculate(self.p,aid,"fit",
                dict(shape="gaussian",background="exponential",max_peaks=2)))
        note=self.act("note",intent="risk",result=records[0]["id"])
        self.assertTrue(any("残差候选峰" in w for w in note["warnings"]))
        opts=dict(sources=[dict(project=self.p,id=r["id"]) for r in records],link_width=True)
        joint=self.db.calculate(self.p,records[0]["asset"],"joint_fit",opts,parent=records[0]["id"])
        note=self.act("note",result=joint["id"])
        self.assertIn("跨区共享半高全宽",note["text"])
        self.assertIn("指数背景",note["text"])
        self.assertEqual(len(note["trace"]["source_fits"]),2)
        self.assertTrue(any("第 2 区段" in w for w in note["warnings"]))
        preview=self.act("preview",result=joint["id"],include_metrics=True)
        for private in ("private",records[0]["id"],"source_fits","残差候选峰","sha256"):
            self.assertNotIn(private,preview["payload"])
        with self.db.connect() as conn:
            conn.execute("UPDATE results SET data='{}' WHERE id=?",(records[-1]["id"],))
        with self.assertRaisesRegex(ValueError,"来源结果"):
            self.act("send",result=joint["id"],include_metrics=True,confirmed=True,
                     ticket=preview["ticket"],digest=preview["digest"])
        self.key.assert_not_called()
        self.https.assert_not_called()

    def test_large_interval_and_derived_lineage(self):
        from workbench import large_spectrum
        raw=("x,private-signal,private-other\n"+"".join(
            f"{x},{10 if x in (152,153,154) else 0},7\n" for x in range(150001,0,-1))).encode()
        asset=self.db.import_file(self.p,"private.csv","raman",raw)["id"]
        body=dict(action="derive",project=self.p,asset=asset,lo=100,hi=200,channel=0,compare=[1],
                  sha256=sha256(raw).hexdigest())
        result=large_spectrum.handle(self.db,self.db.path.parent,body)
        record=result["record"]
        note=self.act("note",result=record["id"],intent="report")
        self.assertIn("闭区间 [100, 200]",note["text"])
        self.assertIn("有符号积分 30",note["text"])
        self.assertTrue(any("平顶" in w for w in note["warnings"]))
        self.assertTrue(any("第 2 通道" in w and "恒定" in w for w in note["warnings"]))
        p=self.act("preview",result=record["id"],include_metrics=True)["payload"]
        for word in ("private","compare","有符号积分","最大值位置","101 个实测点",asset):
            self.assertNotIn(word,p)
        derived=self.db.calculate(self.p,result["asset"],"peaks",{})
        origin=self.act("note",result=derived["id"])["trace"]["spectrum_origin"]
        self.assertEqual(origin["result"],record["id"])
        self.assertEqual(origin["source_sha256"],sha256(raw).hexdigest())
        with self.db.connect() as conn:
            conn.execute("UPDATE results SET data='{}' WHERE id=?",(record["id"],))
        with self.assertRaisesRegex(ValueError,"派生谱段"):
            self.act("preview",result=derived["id"])
        self.key.assert_not_called()
        self.https.assert_not_called()

    def test_map_and_band_warnings_are_local(self):
        raw=Path(__file__).with_name("synthetic_raman_scan.csv").read_bytes()
        a=self.db.import_file(self.p,"private.csv","table",raw)["id"]
        opts=dict(lo=100,hi=108,technique="raman",space="μm",unit="private-unit",metric="area")
        scan=self.db.calculate(self.p,a,"spectral_map",opts)
        note=self.act("note",result=scan["id"])
        self.assertIn("积分面积",note["text"])
        self.assertTrue(any("空间标定" in w for w in note["warnings"]))
        self.assertNotIn("private",self.act("preview",result=scan["id"],include_metrics=True)["payload"])
        items=[]
        for level in ("before","after"):
            raw=("x,y\n"+"".join(f"{460+i},{v}\n" for i,v in enumerate([0,0,1,3,5,3,1,0,0]))).encode()
            item=self.db.import_file(self.p,level+".csv","raman",raw,conditions=dict(
                point="P",treatment=level,direction="parallel",instrument="private",intensity_unit="raw",laser_nm=532))
            items.append(dict(id=item["id"]))
        opts=dict(mode="treatment",items=items,bands_confirmed=False,
                  windows=[dict(kind="raman",lo=460,hi=468,polarity="positive",name="private")])
        report=self.db.calculate(self.p,items[0]["id"],"gem_report",opts)
        note=self.act("note",result=report["id"])
        self.assertIn("端点直线扣底",note["text"])
        self.assertTrue(any("配对差值第 1 项" in w for w in note["warnings"]))
        self.assertNotIn("private",self.act("preview",result=report["id"],include_metrics=True)["payload"])
        self.http.assert_not_called()
        self.key.assert_not_called()

    def test_send_with_invalid_input_consumes_consent(self):
        ticket=self.ticket()
        with self.assertRaises(ValueError):
            self.act("send",provider="disabled",**ticket)
        with self.assertRaises(ValueError):
            self.act("send",**ticket)
        self.key.assert_not_called()
        self.http.assert_not_called()
        self.https.assert_not_called()

    def test_local_and_failure(self):
        for invalid in ("../token","https://other","demo:cloud",""):
            with self.assertRaises(ValueError):
                self.act("preview",provider="ollama",model=invalid)
        opt=dict(provider="ollama",model="demo:8b")
        res=self.http.return_value.getresponse.return_value
        res.status=200
        res.read.return_value=pack(dict(message=dict(content='["units"]'))).encode()
        self.assertEqual(self.act("send",**opt,**self.ticket(**opt))["checks"],[models.CHECKS["units"]])
        self.http.assert_called_once_with("127.0.0.1",11434,timeout=45)
        self.key.assert_not_called()
        for status,data in [(302,b""),(200,b"z"*65537),(200,b'{"message":{"content":"secret"}}')]:
            res.status=status
            res.read.return_value=data
            with self.assertRaises(ValueError) as err:
                self.act("send",**opt,**self.ticket(**opt))
            self.assertNotIn("secret",str(err.exception))
        self.key.return_value=""
        with self.assertRaisesRegex(ValueError,"凭据"):
            self.act("send",**self.ticket())
        self.https.assert_not_called()
