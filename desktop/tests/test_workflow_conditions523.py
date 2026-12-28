"""Check source-bound confirmations and header fidelity in reusable methods."""
from copy import deepcopy
import csv
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from uuid import uuid4

from workbench import archive, tables, workflow_groups as groups, workflows as wf
from workbench.store import Projects

HERE=Path(__file__).resolve().parent
SAMPLES=HERE.parent/"docs"/"示例工程"/"科研制图"
TW=(SAMPLES/"同位素"/"tw-zirconolite.csv").read_bytes()
PRESSURE=(SAMPLES/"高压"/"pressure-volume.csv").read_bytes()
PV=dict(pressure="P_GPa",volume="V_A3",sigma_p="sigma_P_GPa")
U=dict(x="U238_Pb206",sigma_x="sigma_x",y="Pb207_Pb206",sigma_y="sigma_y",rho="rho",
       spot="spot",include="use",reason="reason",exclude_ids="Zrl-01",exclude_note="标样复核")


def graph(op,params,repeat=False):
    nodes=[{"id":"quality","op":"quality","from":"source","options":{}}]
    for suffix in ("","__2") if repeat else ("",):
        nodes.append({"id":op+suffix,"op":op,"from":"quality","options":dict(params)})
    return dict(schema=3,kind="table",channel=0,nodes=nodes)


class Review(TestCase):
    def setUp(self):
        temp=TemporaryDirectory(dir=HERE)
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.db=Projects(self.root/"teaching.sqlite3")
        self.pid=self.db.create("同位素对照")["id"]

    def table(self,raw):
        key=self.db.import_file(self.pid,uuid4().hex+".csv","table",raw)["id"]
        return self.db.asset(self.pid,key)

    def act(self,action,run=None,**opts):
        if run is not None:
            opts.update(run=run["id"],revision=run["revision"])
        return wf.handle(self.db,dict(project=self.pid,action=action,**opts))

    def saved(self,spec):
        return self.act("save",title="同位素工作流",spec=spec)

    def request(self,action,**opts):
        return groups.handle(self.db,dict(action=action,project=self.pid,**opts))

    def test_one_confirmation_per_copy_no_skip_and_no_reuse(self):
        asset=self.table(TW)
        template=self.saved(graph("tw_concordia",U,True))
        run=self.act("start",asset=asset["id"],template=template["id"])
        with self.assertRaisesRegex(ValueError,"跳过"):
            self.act("step",run,node="tw_concordia__2")
        run=self.act("step",run,node="quality")
        run=self.act("step",run,node="tw_concordia")
        review=run["state"]["research_review"]
        self.assertIn("Zrl-01"," ".join(review["terms"]))
        self.assertIn("U238_Pb206"," ".join(review["columns"]))
        self.assertEqual(review["source_sha256"],asset["sha256"])
        self.assertEqual(len(self.db.overview(self.pid)["results"]),0)
        for action,kwargs in [("review",{}),("step",{}),("step",{"research_confirmation":{"confirmed":True,"token":"bad"}})]:
            with self.assertRaises(ValueError):
                self.act(action,run,**kwargs)
        decision=dict(confirmed=True,token=review["token"])
        run=self.act("step",run,research_confirmation=decision)
        self.assertNotIn("error",run["state"])
        first=run["state"]["done"]["tw_concordia"]
        proof=self.db.result(self.pid,first["id"])["params"]["provenance"]["workflow"]
        self.assertEqual(proof["condition_review"],first["condition_review"])
        self.assertTrue(first["condition_review"]["confirmed"])
        with self.assertRaises(ValueError):
            self.act("step",run,node="tw_concordia")
        with self.assertRaises(ValueError):
            self.act("step",run,research_confirmation=decision)
        run=self.act("step",run)
        self.assertNotEqual(run["state"]["research_review"]["token"],review["token"])
        with self.assertRaises(ValueError):
            self.act("step",run,research_confirmation=decision)
        bad=deepcopy(run)
        bad["state"]["research_review"]["terms"].append("改动")
        with self.db.connect() as conn, self.assertRaisesRegex(ValueError,"复核"):
            wf.verify_state(conn,bad,restoring=True)
        # A pending review survives a database backup. Changed options invalidate
        # the old confirmation without deleting the already archived sibling.
        data=archive.backup(self.db,self.root)
        restored=archive.restore(Path(data["path"]),self.root/"副本")
        self.db=Projects(Path(restored["path"])/"项目"/"projects.sqlite3")
        run=self.act("status",run)
        pending=run["state"]["research_review"]
        changed=deepcopy(template["spec"])
        changed["nodes"][-1]["options"]["exclude_note"]="先核对标定条件"
        saved=self.act("save",title=template["title"],base=template["id"],spec=changed)
        run=self.act("revise",run,template=saved["id"])
        self.assertNotIn("research_review",run["state"])
        self.assertEqual(run["state"]["done"]["tw_concordia"],first)
        run=self.act("step",run)
        second=run["state"]["research_review"]
        self.assertNotEqual(pending["token"],second["token"])
        run=self.act("step",run,research_confirmation=dict(confirmed=True,token=second["token"]))
        self.assertEqual(len(run["state"]["done"]),3)
        with self.db.connect() as conn:
            wf.verify_state(conn,run,restoring=True)

    def test_group_rejects_approval_from_another_sample_with_identical_bytes(self):
        a,b=(self.table(TW) for _ in range(2))
        template=self.saved(graph("tw_concordia",U))
        payload=dict(asset=a["id"],template=template["id"])
        available=self.request("catalog",**payload)
        choices=[{k:v[k] for k in ("asset","project","review")} for v in available["items"]]
        group=self.request("start",**payload,items=choices,review=available["review"])
        def step(row,**extra):
            return self.request("step",group=group["id"],run=row["run"],revision=row["revision"],**extra)
        x,y=(step(step(row)) for row in group["items"])
        self.assertEqual([x["status"],y["status"]],["review","review"])
        decision=dict(confirmed=True,token=x["research_review"]["token"])
        self.assertNotEqual(x["research_review"]["token"],y["research_review"]["token"])
        with self.assertRaises(ValueError):
            step(y,research_confirmation=decision)
        self.assertEqual(step(x,research_confirmation=decision)["status"],"done")
        self.assertEqual(len(self.db.overview(self.pid)["results"]),1)

    def test_full_headers_wider_than_64_and_derived_columns_checked_before_execution(self):
        prefix=",".join("junk_"+str(i) for i in range(67))+","
        lines=PRESSURE.decode("utf-8-sig").splitlines()
        source=(prefix+lines[0]+"\n"+"\n".join("0,"*67+r for r in lines[1:])+"\n").encode()
        good=self.table(source)
        renamed=self.table(source.replace(b"V_A3",b"volume_nm3"))
        config=graph("eos_fit",PV)
        template=self.saved(config)
        def preview(table):
            return self.act("preflight",asset=table["id"],asset_sha256=table["sha256"],spec=config)
        self.assertEqual(preview(good)["planned_results"],1)
        with self.assertRaisesRegex(ValueError,"V_A3"):
            preview(renamed)
        catalog=self.request("catalog",asset=good["id"],template=template["id"])
        self.assertEqual(catalog["items"][0]["reason"],"")
        self.assertIn("V_A3",catalog["items"][1]["reason"])
        raw=self.table(PRESSURE)
        rows=list(csv.reader(lines))
        rows[0][1]="volume_nm3"
        derived=tables.handle(self.db,dict(action="save",project=self.pid,asset=raw["id"],
             sha256=raw["sha256"],columns=[{"role":s} for s in ("X","Y","Y")],header=True,rows=rows))
        changed=self.db.asset(self.pid,derived["id"])
        with self.assertRaisesRegex(ValueError,"V_A3"):
            preview(changed)
        with self.assertRaisesRegex(ValueError,"V_A3"):
            self.act("start",asset=changed["id"],template=template["id"])
        self.assertEqual(self.act("list")["runs"],[])

    def test_calibration_and_correction_cannot_be_implied_by_template(self):
        with self.assertRaisesRegex(ValueError,"暗信号"):
            wf.validate(graph("emission_cie",dict(wavelength="nm",spectra=["I"],observer="2",quantity="power")))
        with self.assertRaisesRegex(ValueError,"速度轴"):
            wf.validate(graph("mossbauer",dict(velocity="v",signal="y",unit="counts",reference="alpha-Fe")))

    def test_every_portable_method_preflights_and_archives_both_instances(self):
        from workbench import research
        if __package__:
            from .verify_research_output523 import TASKS, options
        else:
            from verify_research_output523 import TASKS, options
        checked=set()
        for number,(op,filename) in TASKS.items():
            if op not in research.TEMPLATES or op in checked:
                continue
            with self.subTest(method=op):
                kind=research.METHODS[op].kind
                src=SAMPLES/filename
                key=self.db.import_file(self.pid,src.name,kind,src.read_bytes())["id"]
                asset=self.db.asset(self.pid,key)
                headers=research.table(asset,headings_only=True)[0] if kind=="table" else []
                params=options(number,headers,None)
                spec=graph(op,params,True)
                spec["kind"]=kind
                preflight=self.act("preflight",asset=key,asset_sha256=asset["sha256"],spec=spec)
                self.assertEqual([n["op"] for n in preflight["nodes"]],["quality",op,op+"__2"])
                template=self.act("save",title=op,spec=spec)
                run=self.act("start",asset=key,template=template["id"])
                run=self.act("step",run,node="quality")
                if run["state"]["done"]["quality"]["warnings"]:
                    run=self.act("review",run)
                for name in (op,op+"__2"):
                    run=self.act("step",run,node=name)
                    if research.approval_terms(op,params):
                        review=run["state"]["research_review"]
                        self.assertEqual(review["node_id"],name)
                        run=self.act("step",run,node=name,research_confirmation={
                            "token":review["token"],"confirmed":True})
                    self.assertNotIn("error",run["state"],str(run["state"].get("error")))
                    self.assertIn(name,run["state"]["done"])
                with self.db.connect() as conn:
                    wf.verify_state(conn,run,restoring=True)
                self.assertNotEqual(run["state"]["done"][op]["id"],run["state"]["done"][op+"__2"]["id"])
                checked.add(op)
        self.assertEqual(checked,research.TEMPLATES)
