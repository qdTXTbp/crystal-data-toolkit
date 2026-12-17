import base64
import io
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from openpyxl import Workbook
from server import routes_desktop as routes
from workbench import analysis, archive, extensions as ext, publication, tutorial
from workbench.extension_contract import EXAMPLES,checksum,encode,validate
from workbench.store import Projects

ROOT=Path(__file__).resolve().parents[1]


class Extensions(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory(dir=ROOT/"tests")
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.db=Projects(self.root/"study.db")
        item=tutorial.create(self.db,"raman")
        self.project=item["project"]
        self.asset=item["asset"]
        for hook in [patch.object(routes,"store",return_value=self.db),
                     patch.object(routes.settings,"data_root",return_value=self.root)]:
            hook.start()
            self.addCleanup(hook.stop)

    def call(self,action,**fields):
        return routes.extensions(dict(action=action,**fields))

    def install(self,spec,enable=True,previous=None):
        args=dict(source=encode(spec))
        info=self.call("inspect",**args)
        key=dict(id=spec["id"],digest=info["digest"])
        saved=self.call("install",**args,digest=key["digest"],previous=previous)
        self.assertFalse(saved["enabled"])
        if enable:
            self.call("set",**key,enabled=True,confirmed=True)
        return key

    def execute(self,key,asset=None,channel=0):
        rid=self.call("run",project=self.project,asset=asset or self.asset,channel=channel,**key)["result"]
        return self.db.result(self.project,rid)

    def convert(self,record):
        return self.call("materialize",project=self.project,result=record["id"])

    def test_manifests(self):
        fixtures=json.loads(Path(__file__).with_name("extension_manifests.json").read_text())
        self.assertEqual(len({f["tag"] for f in fixtures}),12)
        spec=dict(EXAMPLES[1],id="lab.raman",config={"expression":"y"})
        for f in fixtures:
            raw=encode(dict(spec,**f["patch"]))
            with self.subTest(tag=f["tag"]):
                if f["ok"]:
                    self.assertFalse(self.call("inspect",source=raw)["enabled"])
                else:
                    with self.assertRaises(ValueError):
                        self.call("inspect",source=raw)
        with self.assertRaises(ValueError):
            self.call("inspect",source=encode(spec)[:-1]+',"id":"lab.other"}')
        for bad in ("a", "foo(x)", "x.real","y[0]","x if y else 1","mean(x+y)","log(1,2)"):
            with self.assertRaises(ValueError):
                validate(dict(spec,config={"expression":bad}))
        with self.assertRaises(ValueError):
            self.call("install",source=encode(spec),digest="wrong")
        self.assertEqual(self.call("catalog")["installed"],[])

    def test_approval_version_replay(self):
        key=self.install(EXAMPLES[1],False)
        with self.assertRaises(ValueError):
            self.execute(key)
        with self.assertRaises(ValueError):
            self.call("set",**key,enabled=True,confirmed=1)
        self.call("set",**key,enabled=True,confirmed=True)
        saved=self.execute(key)
        self.assertEqual(len(saved["data"]["rows"]),801)
        self.assertEqual(max(r["Y"] for r in saved["data"]["rows"]),1)
        opts=dict(saved["params"])
        repeated=self.db.calculate(self.project,self.asset,"extension",opts,saved["id"])
        self.assertEqual(repeated["params"]["provenance"]["version"],2)
        self.call("set",**key,enabled=False)
        with self.assertRaises(ValueError):
            self.db.calculate(self.project,self.asset,"extension",opts,saved["id"])
        with self.assertRaises(ValueError):
            self.install(EXAMPLES[1])
        newer=dict(EXAMPLES[1],version="1.10.0")
        with self.assertRaises(ValueError):
            self.install(newer)
        changed=self.install(newer,False,key["digest"])
        with self.assertRaises(ValueError):
            self.execute(changed)
        self.call("set",**changed,enabled=True,confirmed=True)
        with self.assertRaises(ValueError):
            self.execute(key)
        with self.assertRaises(ValueError):
            self.db.calculate(self.project,self.asset,"extension",changed,saved["id"])
        with self.assertRaises(ValueError):
            self.install(dict(newer,version="1.9.9"),previous=changed["digest"])
        self.assertEqual(self.db.result(self.project,saved["id"]),saved)
        derived=self.convert(saved)["asset"]
        asset=self.db.asset(self.project,derived)
        self.assertEqual(json.loads(asset["metadata"])["derivation"]["digest"],key["digest"])
        self.assertEqual(max(analysis.selected_series(asset,{})[1]),1)
        self.assertEqual(self.convert(saved)["asset"],derived)
        self.assertIn(saved["id"],routes.project_source(dict(project=self.project,asset=derived))["note"])
        peaks=self.db.calculate(self.project,derived,"peaks",{})
        self.assertEqual(peaks["params"]["provenance"]["inputs"][0]["derivation"]["result"],saved["id"])
        note=routes.assistant(dict(action="note",project=self.project,result=saved["id"],intent="method"))
        self.assertIn(key["digest"],note["text"])

    def test_parser(self):
        key=self.install(EXAMPLES[0])
        raw=b"shift;signal\n500;1\n480;9\n460;4\n440;1\n"
        a=self.db.import_file(self.project,"instrument.dat","table",raw)
        record=self.execute(key,a["id"])
        self.assertEqual(record["data"]["rows"][0],dict(X=440,Y=1))
        target=self.convert(record)["asset"]
        self.assertEqual(self.db.asset(self.project,a["id"])["content"],raw)
        xs,ys,_,_=analysis.selected_series(self.db.asset(self.project,target),{})
        self.assertEqual((xs,ys),([440,460,480,500],[1,4,9,1]))
        for payload in (raw+b"440;7\n",raw+b"430;NaN\n",raw+b"420\n"):
            src=self.db.import_file(self.project,"bad.dat","table",payload)
            with self.assertRaises(ValueError):
                self.execute(key,src["id"])
        with self.assertRaises(ValueError):
            self.execute(key)

    def test_chart_and_reference(self):
        record=self.execute(self.install(EXAMPLES[2]))
        for style in ("area","step","sticks","scatter"):
            with self.subTest(style=style):
                data=dict(record["data"],extension_chart=style)
                fig=publication.build(dict(record,data=data),"合成",{},True)
                self.assertTrue(fig.startswith(b"\x89PNG"))
        with ZipFile(io.BytesIO(publication.build(record,"合成",dict(width=90,dpi=300)))) as z:
            self.assertIn("figure.svg",z.namelist())
            self.assertIn("table.xlsx",z.namelist())
        spec=EXAMPLES[3]
        refs=self.execute(self.install(spec))
        self.assertEqual([r["候选位置"] for r in refs["data"]["rows"]],[464,608])
        self.assertEqual(refs["params"]["provenance"]["reference_library"]["digest"],checksum(spec))
        source=self.db.import_file(self.project,"more.csv","raman",b"x,y\n463,1\n464,4\n465,2\n466,5\n467,1\n607,1\n609,1\n")
        more=self.execute(dict(id=spec["id"],digest=checksum(spec)),source["id"])
        self.assertTrue(all(r["候选位置"] is None for r in more["data"]["rows"]))
        grid=[[460,0],[463,2],[464,1],[465,2],[470,0]]
        self.assertEqual(ext.worker(spec,grid)[0]["状态"],"多峰待核")

    def test_export_history_and_restore(self):
        item=self.execute(self.install(EXAMPLES[4]))
        output=self.convert(item)
        path=Path(output["path"])
        self.assertEqual(path.suffix,".jsonl")
        rows=path.read_text(encoding="utf8").splitlines()
        self.assertEqual(len(rows),801)
        self.assertAlmostEqual(json.loads(rows[0])["x"],300)
        self.assertNotEqual(output["path"],self.convert(item)["path"])
        with self.db.connect() as db:
            self.assertEqual(db.execute("SELECT result FROM output_results WHERE output=?",(output["output"],)).fetchone()[0],item["id"])
        b=Path(archive.backup(self.db,self.root)["path"])
        copy=Projects(Path(archive.restore(b,self.root)["path"])/"项目"/"projects.sqlite3")
        self.assertEqual(ext.manage(copy,dict(action="catalog"))["installed"],[])
        self.assertEqual(copy.result(self.project,item["id"]),item)
        with self.db.connect() as db:
            db.execute("UPDATE results SET data='{}' WHERE id=?",(item["id"],))
        with self.assertRaises(ValueError):
            self.convert(item)

    def test_process_failure_no_write(self):
        key=self.install(EXAMPLES[1])
        n=len(self.db.overview(self.project)["results"])
        with patch.object(ext.subprocess,"run",side_effect=subprocess.TimeoutExpired("worker",20)) as run:
            with self.assertRaisesRegex(ValueError,"超时"):
                self.execute(key)
            request=run.call_args.kwargs
            self.assertNotIn("shell",request)
            self.assertNotIn("DEEPSEEK_API_KEY",request["env"])
            self.assertNotIn("CRYSTAL_DESKTOP_TOKEN",request["env"])
            self.assertNotIn(self.asset.encode(),request["input"])
            self.assertNotIn(b".csv",request["input"])
        with self.assertRaises(ValueError):
            self.execute(key,channel=2)
        self.assertEqual(len(self.db.overview(self.project)["results"]),n)

    def test_wasm(self):
        sys.path.insert(0,str(ROOT/".extension-runtime"))
        try:
            from wasmtime import wat2wasm
        finally:
            sys.path.pop(0)
        d=ROOT/"docs"/"extensions"
        spec=json.loads((d/"twice.json").read_text(encoding="utf8"))
        self.assertEqual(base64.b64decode(spec["config"]["wasm"]),wat2wasm((d/"twice.wat").read_text()))
        result=self.execute(self.install(spec))
        self.assertNotIn("wasm",result["params"]["config"])
        before=analysis.selected_series(self.db.asset(self.project,self.asset),{})[1]
        self.assertEqual([row["Y"] for row in result["data"]["rows"]],[v*2 for v in before])
        for wat in ['(module (import "env" "other" (func)))',
                    '(module (memory (export "memory") 150) (func (export "transform") (param i32)))',
                    '(module (memory (export "memory") 1) (func (export "transform") (param i32) (loop br 0)))',
                    '(module (memory (export "memory") 1) (func (export "transform") (param i32) i32.const 8 f64.const nan f64.store))']:
            with self.subTest(wat=wat),self.assertRaises(ValueError):
                binary=base64.b64encode(wat2wasm(wat)).decode()
                ext.worker(dict(spec,config=dict(wasm=binary)),[[1,2]])

    def test_excel_and_channels(self):
        def sheet(header="Raman",v=10,sheets=1):
            wb=Workbook()
            for _ in range(sheets-1):
                wb.create_sheet()
            for row in [[header,"A","B"],[460,2,5],[461,4,v],[462,1,9]]:
                wb.active.append(row)
            raw=io.BytesIO()
            wb.save(raw)
            return self.db.import_file(self.project,"test.xlsx","raman",raw.getvalue())
        src=sheet()
        result=self.execute(self.install(EXAMPLES[1]),src["id"],1)
        self.assertEqual([r["Y"] for r in result["data"]["rows"]],[.5,1,.9])
        for invalid in [dict(header="nm"),dict(v="=1+3"),dict(v=None),dict(sheets=2)]:
            with self.assertRaises(ValueError):
                sheet(**invalid)
