"""Synthetic cross-format checks, CSV-R6-TABLE-01 plus CIF-specific expectations."""
import csv
import io
import json
from pathlib import Path
import unittest
from zipfile import ZipFile

from openpyxl import load_workbook
from workbench import publication
from workbench.app import csv_result
from workbench.result_tables import matrix, report_tables

CASES = json.loads(Path(__file__).with_name("result_table_cases.json").read_text(encoding="utf8"))


class Tables(unittest.TestCase):
    def test_five_tables(self):
        self.assertEqual(len(CASES), 10)
        for case in CASES:
            with self.subTest(case=case):
                row = case["row"]
                data = {"rows":[row], "axis":"拉曼位移 (cm⁻¹)"}
                head, rows = matrix(data)
                self.assertEqual(next(csv.DictReader(io.StringIO(csv_result(data).decode("utf-8-sig")))),
                                 {k:"" if v is None else str(v) for k,v in row.items()})
                tex = publication.latex(head, rows, "demo", 3).decode()
                self.assertIn(" & ".join(case["display"]), tex)
                html = report_tables(data, 3)
                self.assertIn("".join(f"<td>{v}</td>" for v in case["display"]), html)
                payload = publication.workbook(head, rows, "demo", 3, "caption", [])
                cells = load_workbook(io.BytesIO(payload)).active[2]
                for cell,(key,value) in zip(cells,row.items(),strict=True):
                    if case["kind"]=="site" and key in ("x","y","z","occupancy") and value.replace(".","").isdigit():
                        value = float(value)
                    self.assertEqual(cell.value,value)
                    if isinstance(value, float):
                        self.assertEqual(cell.number_format,"0.000")

    def test_integer_intensity_and_peak_scale(self):
        from workbench.analysis import spectrum_operation
        _, rows = matrix({"rows":[{"h":1, "rel":100}]})
        self.assertEqual([type(v) for v in rows[0]], [int,float])
        raw = ("X,Y\n" + "\n".join(f"{x},{2+max(0,10-abs(x-120))}" for x in range(90,151))).encode()
        _, data = spectrum_operation(dict(kind="raman",suffix=".csv",content=raw,name="demo.csv"),
                                     "peaks", {"baseline":"linear"})
        peak = data["rows"][0]
        self.assertEqual(peak["raw_y"],12)
        self.assertAlmostEqual(peak["y"],10)
        self.assertAlmostEqual(peak["normalized_y"],1)
        self.assertAlmostEqual(data["normalization"]["divisor"],10)

    def test_package(self):
        stats = [v["row"] for v in CASES if v["kind"]=="stats"]
        stats[1] = dict(reversed(list(stats[1].items())))
        data = dict(rows=[v["row"] for v in CASES if v["kind"]=="gem"],statistics=stats,summary="A&B")
        record = dict(project="p",id="r",engine="E",operation="contrast",data=data,
                      params={"provenance":{"parent":"old","version":2}})
        payload = publication.build(record,"<sample>",{"decimals":3})
        with ZipFile(io.BytesIO(payload)) as z:
            self.assertEqual(json.loads(z.read("manifest.json"))["parent"],"old")
            report = z.read("report.html").decode()
            self.assertIn("&lt;sample&gt;",report)
            self.assertIn("<td>01</td>",report)
            self.assertIn("<td>—</td>",report)
            self.assertIn("乙组 & 2 & 8.765 & 1.235",z.read("statistics.tex").decode())
            sheet = load_workbook(io.BytesIO(z.read("table.xlsx")))["分组统计"]
            self.assertEqual(sheet["C3"].value,8.7654)
            self.assertEqual(sheet["C3"].number_format,"0.000")
            self.assertIsNone(sheet["D2"].value)
