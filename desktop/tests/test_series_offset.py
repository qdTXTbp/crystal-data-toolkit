"""Display-only offsets in archived XY sheet plots, through desktop handlers."""
import csv
from copy import deepcopy
from hashlib import sha256
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from server import routes_desktop as routes
from workbench import tables
from workbench.store import Projects


class SeriesOffset(TestCase):
    def setUp(self):
        temp = TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db = Projects(self.root/"plot.db")
        self.project = self.db.create("offset")["id"]
        original = b"x,a,u,b,s\n1,1,0.5,10,2\n2,2,1,20,1\n3,3,0.5,30,1"
        source = self.db.import_file(self.project, "dual.csv", "table", original)["id"]
        self.key = dict(project=self.project, asset=source)
        self.columns = [dict(role="X", unit="nm"),
                        dict(role="Y", unit="mV", yOffset=12.5),
                        dict(role="误差", unit="mV"),
                        dict(role="右Y", yOffset=-2.0), dict(role="误差")]
        self.rows = list(csv.reader(original.decode().splitlines()))
        self.body = dict(**self.key, columns=self.columns, header=True,
                         rows=self.rows, sha256=sha256(original).hexdigest())
        for mock in (patch.object(routes,"store",return_value=self.db),
                     patch.object(routes.settings,"data_root",return_value=self.root)):
            mock.start()
            self.addCleanup(mock.stop)

    def save(self):
        return routes.desktop_tables(dict(deepcopy(self.body), action="save"))["id"]

    def calc(self, key=None, op="sheet_plot", **kwargs):
        return routes.project_analyze(dict(project=self.project, asset=key or self.save(),
                                           operation=op, **kwargs))

    def test_draft_reload_plot_replay_and_unshifted_csv(self):
        routes.desktop_tables(dict(deepcopy(self.body), action="draft"))
        self.assertEqual(routes.desktop_tables(self.key)["draft"]["columns"][1]["yOffset"], 12.5)
        key = self.save()
        opened = routes.desktop_tables(dict(self.key,asset=key))
        self.assertEqual(opened["rows"], self.rows)
        self.assertEqual(opened["sheet"]["columns"][3]["yOffset"], -2)
        result = self.calc(key)
        data = result["data"]
        self.assertEqual(data["warnings"], [])
        self.assertEqual(data["display_offsets"], [
            dict(column=2,offset=12.5,unit="mV",side="left"),
            dict(column=4,offset=-2,unit="",side="right")])
        left,right = data["series"]
        self.assertEqual([left["yOffset"], right["yOffset"]], [12.5,-2])
        self.assertEqual(left["label"], "C2 a (mV) [ΔY=+12.5]")
        self.assertEqual(right["label"], "C4 b [ΔY=-2]")
        self.assertEqual(left["y"], [13.5,14.5,15.5])
        self.assertEqual(right["y"], [8,18,28])
        self.assertEqual(left["errors"], [.5,1,.5])
        self.assertEqual(right["errors"], [2,1,1])
        self.assertEqual(data["plot_limits"]["y"], [12.85,16.15])
        self.assertEqual(data["plot_limits"]["y2"], [4.85,30.15])
        table = self.calc(key, "sheet_table")["data"]
        self.assertEqual(table["rows"], data["rows"])
        self.assertNotIn("display_offsets", table)
        self.assertEqual([r["C2 a (mV)"] for r in table["rows"]], [1,2,3])
        self.assertEqual([r["C4 b"] for r in table["rows"]], [10,20,30])
        query = dict(id=[self.project], result=[result["id"]])
        self.assertEqual(routes.project_log(query)["data"], data)
        self.assertEqual(self.calc(key,parent=result["id"])["data"], data)
        output = routes.project_csv(query)
        with Path(output["path"]).open(encoding="utf-8-sig",newline="") as stream:
            exported = list(csv.DictReader(stream))
        self.assertEqual([float(r["C2 a (mV)"]) for r in exported], [1,2,3])
        self.assertEqual([float(r["C4 b"]) for r in exported], [10,20,30])
        self.assertEqual(sha256(self.db.asset(self.project,self.key["asset"])["content"]).hexdigest(),
                         self.body["sha256"])

    def test_custom_legend_survives_versions_and_uses_only_the_display_layer(self):
        from matplotlib.figure import Figure
        from workbench import figures, publication

        self.columns[1]["legendName"] = "  Ruby A  "
        self.columns[3]["legendName"] = "红外复核"
        routes.desktop_tables(dict(deepcopy(self.body), action="draft"))
        draft = routes.desktop_tables(self.key)["draft"]
        self.assertEqual(draft["columns"][1]["legendName"], "Ruby A")
        key = self.save()
        saved = routes.desktop_tables(dict(self.key, asset=key))
        self.assertEqual(saved["rows"], self.rows)
        self.assertEqual(saved["sheet"]["columns"][3]["legendName"], "红外复核")
        first = self.calc(key)
        data = first["data"]
        self.assertEqual(first["params"]["columns"][1]["legendName"], "Ruby A")
        self.assertEqual(data["axis_columns"]["y"][0]["title"], "a")
        self.assertEqual(data["rows"], self.calc(key, "sheet_table")["data"]["rows"])
        self.assertEqual([row["C2 a (mV)"] for row in data["rows"]], [1, 2, 3])
        self.assertEqual(self.calc(key, parent=first["id"])["data"], data)
        self.assertEqual(sha256(self.db.asset(self.project,self.key["asset"])["content"]).hexdigest(),
                         self.body["sha256"])

        def legend(record):
            fig = Figure()
            publication.render(record["data"], [], [], publication.style({}), target=fig)
            return figures.legend_info(fig, record["data"], "sheet_plot")

        _, labels, signature = legend(first)
        self.assertEqual(labels, ["左 · Ruby A [ΔY=+12.5]", "右 · 红外复核 [ΔY=-2]"])
        self.columns[1]["legendName"] = "Ruby B"
        revised = self.calc()
        self.assertNotEqual(first["asset"], revised["asset"])
        self.assertEqual(revised["data"]["rows"], data["rows"])
        self.assertNotEqual(legend(revised)[2], signature)
        self.assertEqual(legend(self.db.result(self.project,first["id"]))[2], signature)

    def test_invalid_or_removed_legend(self):
        self.columns[1]["legendName"] = "  "
        key = self.save()
        saved = routes.desktop_tables(dict(self.key, asset=key))
        self.assertNotIn("legendName", saved["sheet"]["columns"][1])
        asset = self.db.asset(self.project, key)
        for index, value in ((0, "X"), (2, "Error"), (1, "_hidden"), (1, "a\nb"),
                             (1, "A"*17), (1, 10), (1, None)):
            with self.subTest(column=index, name=value):
                columns = deepcopy(self.columns)
                columns[index]["legendName"] = value
                for action in ("draft","save"):
                    with self.assertRaisesRegex(ValueError, "图例显示名"):
                        routes.desktop_tables(dict(self.body,columns=columns,action=action))
                original = json.loads(asset["metadata"])
                original["sheet"]["columns"][index]["legendName"] = value
                with self.assertRaisesRegex(ValueError, "图例显示名"):
                    tables.sheet_result(dict(asset,metadata=json.dumps(original)),True)

    def test_zero_absent_and_independent_same_axis(self):
        del self.columns[1]["yOffset"], self.columns[3]["yOffset"]
        old = self.calc()["data"]
        for c in self.columns:
            c["yOffset"] = -0.0
        key = self.save()
        for c in routes.desktop_tables(dict(self.key,asset=key))["sheet"]["columns"]:
            self.assertNotIn("yOffset", c)
        self.assertEqual(old, self.calc(key)["data"])
        self.assertNotIn("display_offsets", old)
        self.columns[3].update(role="Y",unit="mV",yOffset=-1.25)
        data = self.calc()["data"]
        self.assertEqual(data["series"][0], {k:v for k,v in old["series"][0].items() if k!="side"})
        self.assertEqual(data["series"][1]["y"], [8.75,18.75,28.75])
        self.assertEqual(data["display_offsets"], [dict(column=4,offset=-1.25,unit="mV",side="left")])

    def test_discontinuity_and_missing_error(self):
        self.rows[2][1] = ""
        self.rows[3][4] = ""
        data = self.calc()["data"]
        self.assertEqual(data["series"][0]["y"], [13.5,None,15.5])
        self.assertEqual(data["series"][1]["errors"], [2,1,None])
        self.assertEqual(data["rows"][1]["C2 a (mV)"], "")
        self.assertEqual(len(data["warnings"]), 2)

    def test_invalid_offset_save_draft_and_restored_columns(self):
        asset = self.db.asset(self.project,self.save())
        original = json.loads(asset["metadata"])
        for role,values in [
            ("Y", [True,False,None,{},[], "1", math.nan,math.inf,-math.inf,10**400]),
            ("右Y", [True,None,math.inf]),
            *((s,[1]) for s in ("X","Z","标签","误差","分组","备注","普通"))]:
            for offset in values:
                with self.subTest(role=role,offset=offset):
                    self.columns[1].update(role=role,yOffset=offset)
                    for action in ("draft","save"):
                        with self.assertRaisesRegex(ValueError,"纵向偏移"):
                            routes.desktop_tables(dict(self.body,action=action))
                    original["sheet"]["columns"][1].update(role=role,yOffset=offset)
                    with self.assertRaisesRegex(ValueError,"纵向偏移"):
                        tables.sheet_result(dict(asset,metadata=json.dumps(original)),True)

    def test_overflow_in_both_directions_and_log_error_bounds(self):
        for sign in (-1,1):
            self.columns[1]["yOffset"] = sign*1e308
            self.rows[2][1] = str(sign*1e308)
            with self.assertRaisesRegex(ValueError, "超出有限"):
                self.calc()
            self.rows[2][1] = "1"
            self.rows[2][2] = "1e308"
            with self.assertRaisesRegex(ValueError, "超出有限"):
                self.calc()
            self.rows[2][2] = "1"
        self.columns[0]["axes"] = dict(yLog=True,y2Log=True)
        self.columns[1]["yOffset"] = -.5
        with self.assertRaisesRegex(ValueError, "C2 对数"):
            self.calc()
        self.rows[1][1] = "-4"
        self.columns[1]["yOffset"] = 8
        self.columns[3]["yOffset"] = -8
        with self.assertRaisesRegex(ValueError, "C4 对数"):
            self.calc()
        self.columns[3]["yOffset"] = -7
        data = self.calc()["data"]
        self.assertEqual(data["rows"][0]["C2 a (mV)"], -4)
        self.assertEqual(data["series"][0]["y"][0], 4)
        self.assertGreater(data["plot_limits"]["y2"][0], 0)

    def test_marks_ticks_and_window_follow_display_coordinates(self):
        axis = self.columns[0]
        axis.update(limits=dict(y=[13,16],y2=[7,30]),ticks=dict(y=[14],y2=[18]),
                    marks=[dict(kind="text",label="R",x=1,y=8,side="right"),
                           dict(kind="arrow",x=3,y=15.5),
                           dict(kind="inset",x=1,end=2,y=13,top=15)])
        self.assertEqual(self.calc()["data"]["plot_limits"]["y"], [13,16])
        for n,params in [(0,dict(y=30)),(1,dict(y=3)),(2,dict(y=1,top=3))]:
            old = axis["marks"][n].copy()
            axis["marks"][n].update(params)
            with self.assertRaises(ValueError):
                self.calc()
            axis["marks"][n] = old
        axis["ticks"] = dict(y=[1,2,3])
        with self.assertRaisesRegex(ValueError, "刻度"):
            self.calc()
        axis.pop("ticks")
        axis["limits"]["y"] = [1,3]
        with self.assertRaisesRegex(ValueError, "没有实测点"):
            self.calc()

    def test_grid_and_live_formulas_use_original_values(self):
        self.columns[:] = [dict(role="X"), dict(role="Y",yOffset=12.5),
                           dict(role="Z",formula="2*C2",live=True)]
        self.rows[:] = [["x","y","z"],["1","2",""],["1","3",""],["2","2",""],["2","3",""]]
        key = self.save()
        grid = self.calc(key,"sheet_grid")["data"]
        self.assertEqual(grid["grid_plot"]["y"], [2,3])
        self.assertEqual(grid["grid_plot"]["matrix"], [[4,4],[6,6]])
        self.assertNotIn("display_offsets", grid)
        self.assertEqual(self.calc(key)["data"]["series"][0]["y"], [14.5,15.5,14.5,15.5])
