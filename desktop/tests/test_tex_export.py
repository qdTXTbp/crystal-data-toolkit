"""Tests for printable LaTeX with scientific symbols and untrusted table text."""
import hashlib
import json
from io import BytesIO
from pathlib import Path
from unittest import TestCase
from zipfile import ZipFile

from workbench import publication, tex_report, workflow_reports

CASES=json.loads(Path(__file__).with_name("tex_glyph_cases.json").read_bytes())
HEAD=["序号","项目","测量值","备注"]
ROWS=[[item[key] for key in ("id","field","value","note")] for item in CASES]


def example():
    return dict(title="宝石报告 · SiO₂ Å Δ − μm",subtitle="合成 | 人工试样 ± 2θ",blocks=[
        ("heading","1　光谱与 XRD"),("table","表 1　合成组",HEAD,ROWS),
        ("table","表 2　溯源",["样品","版本","结果 SHA-256","测点","仪器","图件"],
         [["RUBY_00X3-PARALLEL-045-064-2100","12","a9b8"*16,"P04","Raman 532nm","0012.zip"]]),
        ("text","μm cm⁻¹ 2θ Fe³⁺ SiO₂ Å ± 0.12 × 10⁻⁵ β γ α Δ δ λ σ Σ ² − → ≥ ≤ √ ≈ °")])


def long_table():
    return tex_report.standalone("合成光谱参数 · 2θ",HEAD,ROWS*12,["有效数","均值"],[[8,0.324]],3,"提示 · 98%")


class TexExport(TestCase):
    def test_scientific_glyphs_and_escapes(self):
        self.assertEqual(len(ROWS),8)
        src=workflow_reports.tex(example()).decode()
        for key in [r"\AA{}",r"\mu",r"^{-1}",r"\theta",r"\ensuremath{-}",r"^{3+}",r"_{2}",r"\pm",
                    r"A\_B",r"5\%",r"A\&B",r"\#4",r"\{X\}",r"\$1",r"x\textasciicircum{}2",
                    r"C:\textbackslash{}lab\textasciitilde{}a",r"\allowbreak{}"]:
            self.assertIn(key,src)
        self.assertIn("a9b8"*16,src.replace(r"\allowbreak{}",""))

    def test_literals_do_not_become_commands(self):
        value="A&B\n"+r"\input{evil}\write18{foo}%"+chr(0)+r"^^5cend{document}"
        data=tex_report.standalone(value,["原件"],[[value]],[],[],3,value).decode()
        self.assertNotIn(r"\input",data)
        self.assertNotIn(r"\write",data)
        self.assertNotIn("^^",data)
        self.assertNotIn(chr(0),data)
        self.assertEqual(data.count(r"\end{document}"),1)

    def test_long_and_wide_keep_all_cells(self):
        long=long_table().decode()
        self.assertEqual(long.count("T08 &"),12)
        self.assertEqual(long.count(r"\endhead"),2)
        self.assertIn("8 & 0.324",long)
        wide=tex_report.standalone("对照",[f"列{i}" for i in range(17)],
            [[f"R{r}C{c}" for c in range(17)] for r in range(2)],[],[],2,"").decode().replace(r"\allowbreak{}","")
        self.assertEqual(wide.count(r"\begin{longtable}"),3)
        for n in range(2):
            for c in range(17):
                self.assertIn(f"R{n}C{c}",wide)
        self.assertIn("2 & R1C12",wide)
        self.assertEqual(wide.count("原行 &"),6)

    def test_tables_share_result_and_manifest(self):
        record=dict(id="r",project="p",engine="test",operation="contrast",params={"provenance":{"version":1}},
            data=dict(rows=[dict(zip(HEAD,row)) for row in ROWS],summary="合成",
                      statistics=[{"有效数":8,"均值":.324}]))
        with ZipFile(BytesIO(publication.build(record,"合成",dict(decimals=3)))) as z:
            manifest=json.loads(z.read("manifest.json"))
            for entry in ("table.tex","statistics.tex","tables.tex"):
                self.assertEqual(hashlib.sha256(z.read(entry)).hexdigest(),manifest["sha256"][entry])
            self.assertIn("0.324",z.read("tables.tex").decode())
            self.assertIn("晶格常数",z.read("tables.tex").decode())
            self.assertNotIn(b"documentclass",z.read("table.tex"))
            self.assertEqual(json.loads(z.read("record.json")),record)
