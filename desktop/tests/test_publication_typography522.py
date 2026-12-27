"""Offline export checks for actual SC glyphs, Office runs and unchanged records."""
from copy import deepcopy
import csv
from hashlib import sha256
from io import BytesIO, StringIO
import json
from pathlib import Path
import re
from types import SimpleNamespace
from unittest import TestCase
from xml.etree import ElementTree as ET
from zipfile import ZipFile
import warnings
import zlib

import matplotlib as mpl
from matplotlib import font_manager
from matplotlib.ft2font import FT2Font
from openpyxl import load_workbook
from PIL import Image, ImageChops

from workbench import publication, sc_fonts, spectrum_workspace_export, workflow_reports


LABELS = "角度 三点夹角 二面角 有向二面角 占位率 𫟷 α β γ Å μm cm⁻¹ SiO₂ 2θ × −"
ROWS = [
    {"site_id": "角 𫟷", "angle_deg": 104.5232, "occupancy": 0.8725, "备注": "SiO₂ cm⁻¹"},
    {"site_id": "有向二面角", "angle_deg": -5.125, "occupancy": 0.5, "备注": "α β γ Å 2θ × −"},
]
RECORD = dict(id="synthetic522", project="p", engine="test", operation="contrast",
              params={"provenance": {"version": 1}}, data=dict(rows=ROWS, summary="合成示例"))
WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
SVG = "{http://www.w3.org/2000/svg}"


def samples():
    """Generate the complete proof in memory. No database, fonts or files are installed."""
    title = "合成示例 · 角 𫟷 SiO₂ cm⁻¹"
    model = dict(title=title, subtitle=LABELS, sections=["结构"], mono=False, blocks=[
        ("heading", "1　结构"),
        ("text", LABELS),
        ("table", "表 1　合成测量数据", ["位点号", "夹角 (°)", "占位率", "备注"],
         [[str(v) for v in row.values()] for row in ROWS])])
    options = dict(family="serif", width=156, font=10, footnote=LABELS, tiff=True, eps=True, docx=True)
    with warnings.catch_warnings(), mpl.rc_context({"pdf.use14corefonts": True, "ps.useafm": True}):
        warnings.filterwarnings("error", message=r"Glyph .* missing from font")
        archive = publication.build(deepcopy(RECORD), title, options)
        with ZipFile(BytesIO(archive)) as bundle:
            files = {name: bundle.read(name) for name in bundle.namelist()}
        for fmt in ("pdf", "html", "docx", "tex"):
            files["workflow." + fmt] = workflow_reports.render(model, fmt, {})
        sans = publication.render({}, ["示例"], [["角 𫟷 SiO₂ cm⁻¹"]], publication.style({}))
        files["sans.svg"] = sans["figure.svg"]
    return files


def spectrum():
    job = SimpleNamespace(ensure_active=lambda: None)
    curves = [dict(role="input", label="合成 𫟷", unit="μm", x=[100.25, 102.5, 104.0], y=[1, 3.25, -2])]
    source = dict(name="合成 𫟷 SiO₂ <A&B>", axis="波数 (cm⁻¹)", x_unit="cm⁻¹",
                  parent=None, asset="demo", channel=0, sha256="a" * 64)
    meta = dict(source=source, result=None, range=[100.25, 104.0], points=3)
    return (meta, curves, spectrum_workspace_export._csv(job, meta, curves),
            spectrum_workspace_export._svg(job, meta, curves, []))


def unicode_maps(pdf):
    # Check ToUnicode mappings, including the supplementary-plane surrogate pair.
    maps = []
    for stream in re.findall(rb"\bstream\r?\n(.*?)\r?\nendstream", pdf, re.S):
        try:
            stream = zlib.decompress(stream)
        except zlib.error:
            pass
        if b"begincmap" in stream:
            maps.append(stream.lower())
    return b"\n".join(maps)


class PublicationTypography(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = samples()

    def test_bundled_faces_and_used_svg_outlines(self):
        for family, default in [("serif", sc_fonts.SERIF), ("sans", sc_fonts.SANS)]:
            svg = ET.fromstring(self.files["figure.svg" if family == "serif" else "sans.svg"])
            self.assertFalse(svg.findall(f".//{SVG}text"))
            paths = {p.get("id") for p in svg.iter(SVG + "path") if p.get("d")}
            references = {u.get("{http://www.w3.org/1999/xlink}href") for u in svg.iter(SVG + "use")}
            for weight in ("normal", "bold"):
                faces = {}
                for name in sc_fonts.plot_families(family == "serif"):
                    prop = font_manager.FontProperties(family=name, weight=weight)
                    path = Path(font_manager.findfont(prop, fallback_to_default=False))
                    if name in (sc_fonts.SERIF, sc_fonts.SANS):
                        self.assertEqual(path.resolve().parent, sc_fonts.directory().resolve())
                    faces[name] = FT2Font(str(path))
                for char, expected in [("角", default), ("𫟷", sc_fonts.SANS),
                                       ("⁻", "DejaVu " + family.title()), ("₂", "DejaVu " + family.title())]:
                    face = next(name for name, font in faces.items() if font.get_char_index(ord(char)))
                    self.assertEqual(face, expected, (weight, char))
                    if weight == "normal":
                        font = faces[face]
                        # Matplotlib uses glyph IDs or Unicode scalars depending on version.
                        ids = {f"{font.postscript_name}-{value:x}" for value in
                               (font.get_char_index(ord(char)), ord(char))}
                        self.assertTrue(any(i in paths and "#" + i in references for i in ids), (family, char))

    def test_pdf_embeds_searchable_chinese_and_scientific_notation(self):
        for name in ("figure.pdf", "workflow.pdf"):
            pdf = self.files[name]
            self.assertIn(b"/FontFile2", pdf)
            for family in (b"CrystalSerifSC-Regular", b"CrystalSansSC-Regular", b"DejaVuSerif"):
                self.assertIn(family, pdf)
            mappings = unicode_maps(pdf)
            for char in "角𫟷⁻₂αθ−":
                self.assertIn(b"<" + char.encode("utf-16be").hex().encode() + b">", mappings, name)
        for family in (b"CrystalSerifSC-Bold", b"CrystalSansSC-Bold"):
            self.assertIn(family, self.files["workflow.pdf"])

    def test_eps_embeds_outlines_and_tiff_preserves_png_pixels(self):
        eps = self.files["figure.eps"]
        for token in (b"CrystalSerifSC-Regular", b"CrystalSansSC-Regular", b"DejaVuSerif",
                      b"/uni207B glyphshow", b"/uni2082 glyphshow"):
            self.assertIn(token, eps)
        self.assertNotIn(b"/.notdef glyphshow", eps)
        # Only the rare element uses Sans in this serif table. Check both
        # the embedded PostScript outline and the reference that paints it.
        font = eps.split(b"/FontName /CrystalSansSC-Regular", 1)[1]
        glyph = re.search(rb"/Encoding \[(/\w+)\]", font)[1]
        self.assertIn(glyph + b"{", font)
        self.assertIn(glyph + b" glyphshow", font)
        with Image.open(BytesIO(self.files["figure.png"])) as png, \
                Image.open(BytesIO(self.files["figure.tiff"])) as tiff:
            for image in (png, tiff):
                self.assertAlmostEqual(image.info["dpi"][0], 300, places=1)
                self.assertAlmostEqual(image.width * 25.4 / 300, 156, places=1)
                self.assertLess(image.convert("L").getextrema()[0], 64)
            self.assertIsNone(ImageChops.difference(png.convert("RGB"), tiff.convert("RGB")).getbbox())

    def test_word_font_runs_and_language(self):
        for name in ("table.docx", "workflow.docx"):
            with ZipFile(BytesIO(self.files[name])) as archive:
                doc = ET.fromstring(archive.read("word/document.xml"))
                if name == "workflow.docx":
                    styles = ET.fromstring(archive.read("word/styles.xml"))
                    self.assertEqual({e.get(WORD+"eastAsia") for e in styles.iter(WORD+"rFonts")},
                                     {"Source Han Serif SC"})
            runs = {}
            for run in doc.iter(WORD + "r"):
                value = "".join(t.text or "" for t in run.iter(WORD + "t"))
                font = run.find(f"{WORD}rPr/{WORD}rFonts")
                runs[value] = font.get(WORD+"eastAsia")
                lang = run.find(f"{WORD}rPr/{WORD}lang")
                self.assertEqual(lang.get(WORD+"eastAsia"), "zh-CN")
            self.assertEqual(runs["𫟷"], "SimSun-ExtB")
            self.assertEqual(runs["⁻¹"], "Cambria Math")
            self.assertEqual(runs["₂"], "Cambria Math")
            self.assertEqual(runs["占位率"], "Source Han Serif SC")
            content = "".join(t.text or "" for t in doc.iter(WORD + "t"))
            for row in ROWS:
                self.assertIn(row["site_id"], content)
                self.assertIn(row["备注"], content)

    def test_excel_round_trip_and_literal_input(self):
        package = self.files["table.xlsx"]
        with ZipFile(BytesIO(package)) as archive:
            sheet = ET.fromstring(archive.read("xl/worksheets/sheet1.xml"))
            fonts = {node.get("val") for node in sheet.findall(".//{*}rFont")}
            self.assertEqual(fonts, {"Cambria Math", "SimSun-ExtB"})
        book = load_workbook(BytesIO(package), read_only=True)
        try:
            self.assertEqual(book.active["A1"].font.name, "Source Han Serif SC")
            self.assertEqual(book.active["A1"].font.charset, 134)
            values = list(book.active.values)
            self.assertEqual(values[0], ("位点号", "angle (°)", "占位率", "备注"))
            self.assertEqual(values[1:], [tuple(r.values()) for r in ROWS])
            self.assertEqual(book.active["C2"].data_type, "n")
        finally:
            book.close()
        literal = "=A1+𫟷 <B> & SiO₂ cm⁻¹  "
        raw = ["𫟷", "⁻", "₂", "SiO₂", "cm⁻¹", literal, "  SiO₂   ", "𫟷\nSiO₂", 0.123456789]
        paper = dict(raw_head=["raw_𫟷"], raw_rows=[[item] for item in raw], sources=[])
        data = publication.workbook(["波数 (cm⁻¹)"], [[literal]], "角", 3, literal, [], paper)
        book = load_workbook(BytesIO(data))
        try:
            self.assertEqual(book.active["A1"].value, "波数 (cm⁻¹)")
            self.assertEqual(book.active["A2"].data_type, "s")
            self.assertEqual(book.active["A2"].value, literal)
            self.assertEqual(book["方法与来源"]["A2"].value, literal)
            self.assertEqual(list(book["原始数值"].values), [("raw_𫟷",)] + [(v,) for v in raw])
        finally:
            book.close()

    def test_editable_html_and_xelatex_sources(self):
        for name in ("report.html", "workflow.html"):
            html = self.files[name].decode()
            self.assertIn('lang="zh-CN"', html)
            self.assertIn(sc_fonts.PAPER_STACK, html)
            self.assertIn("SiO₂ cm⁻¹", html)
            self.assertIn("𫟷", html)
        for name in ("table.tex", "tables.tex", "workflow.tex"):
            tex = self.files[name].decode()
            for token in (r"^{-1}", r"_{2}", r"\theta", r"\ensuremath{-}", "𫟷"):
                self.assertIn(token, tex)
            if name == "table.tex":
                self.assertNotIn(r"\documentclass", tex)
            else:
                self.assertIn(r"\setCJKmainfont{Source Han Serif SC}", tex)
                self.assertIn(r"\setCJKfallbackfamilyfont{\CJKrmdefault}{Source Han Sans SC}", tex)
                self.assertIn(r"\IfFontExistsTF{SimSun-ExtB}", tex)

    def test_machine_csv_record_and_hashes(self):
        self.assertEqual(json.loads(self.files["record.json"]), RECORD)
        manifest = json.loads(self.files["manifest.json"])
        for name, digest in manifest["sha256"].items():
            self.assertEqual(sha256(self.files[name]).hexdigest(), digest, name)
        csv_bytes = self.files["table.csv"]
        self.assertTrue(csv_bytes.startswith(b"\xef\xbb\xbf"))
        rows = list(csv.reader(StringIO(csv_bytes.decode("utf-8-sig"))))
        self.assertEqual(rows[0], ["site_id", "angle_deg", "occupancy", "备注"])
        self.assertEqual(rows[1:], [[str(v) for v in row.values()] for row in ROWS])

    def test_spectrum_native_svg_and_csv_keep_units_coordinates_and_metadata(self):
        meta, curves, data, svg = spectrum()
        root = ET.fromstring(svg)
        group = root.find(SVG + "g")
        self.assertEqual(group.get("{http://www.w3.org/XML/1998/namespace}lang"), "zh-CN")
        for family in ("Source Han Serif SC", "Source Han Sans SC", "SimSun-ExtB", "Cambria Math"):
            self.assertIn(family, group.get("font-family"))
        self.assertEqual(json.loads(root.find(SVG + "metadata").text), meta)
        labels = [el.text for el in group.iter(SVG + "text")]
        self.assertIn("波数 (cm⁻¹)", labels)
        self.assertTrue(any(meta["source"]["name"] in value for value in labels))
        points = root.find(f".//{SVG}polyline").get("points").split()
        pairs = list(zip(curves[0]["x"], curves[0]["y"]))
        self.assertEqual([tuple(map(float, pair.split(","))) for pair in points], pairs)
        rows = list(csv.reader(StringIO(data.decode("utf-8-sig"))))
        self.assertEqual(rows[0], ["波数 (cm⁻¹)", "输入信号 (μm)", "备注"])
        self.assertEqual(json.loads(rows[1][-1]), meta)
        self.assertEqual([(float(x), float(y)) for x, y, note in rows[1:]], pairs)
