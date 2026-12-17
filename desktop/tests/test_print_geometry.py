"""Physical publication checks on actual vector and raster bytes. No sample files required."""
from io import BytesIO
from itertools import product
import re
import unittest
import warnings
from xml.etree import ElementTree as ET
import zlib

import matplotlib as mpl
from PIL import Image, ImageChops

from workbench import figures, publication as pub

AXIS = "中文 Å μm cm⁻¹ 2θ Al₂O₃ Fe³⁺ −12"
UNITS = ("svg", "pdf", "eps", "png", "tiff")


def data():
    return dict(axis=AXIS, ylabel="强度", comparison=True, series=[
        dict(label=f"组分{i+1}", x=[1,2,3,4,5], y=[i,i+1,i+2,i,i+1]) for i in range(5)])


def sizes(files):
    svg = ET.fromstring(files["figure.svg"])
    dims = [tuple(float(svg.get(k).removesuffix("pt")) for k in ("width","height"))]
    for fmt, pattern in (("pdf", rb"/MediaBox\s*\[\s*0\s+0\s+"),
                         ("eps", rb"%%HiResBoundingBox:\s*0\.0+\s+0\.0+\s+")):
        match = re.search(pattern + rb"([0-9.]+)\s+([0-9.]+)",files["figure."+fmt])
        dims.append(tuple(map(float,match.groups())))
    return [tuple(pt*25.4/72 for pt in pair) for pair in dims]


def streams(pdf):
    # Our PDF backend writes compressed indirect objects. Only look at
    # application-generated PDFs, never parse documents supplied by a user.
    for raw in re.findall(rb"stream\n(.*?)\nendstream",pdf,re.S):
        if raw.startswith(b"x"):
            yield zlib.decompress(raw)


class PhysicalOutput(unittest.TestCase):
    def dimensions(self,files,width,height,dpi,mono):
        self.assertEqual(set(files),{"figure."+fmt for fmt in UNITS})
        vector_error=max(abs(actual-target) for pair in sizes(files)
                         for actual,target in zip(pair,(width,height)))
        self.assertLessEqual(vector_error,.5)
        with Image.open(BytesIO(files["figure.png"])) as png, Image.open(BytesIO(files["figure.tiff"])) as tiff:
            self.assertEqual(png.size,tiff.size)
            pixel_error=max(abs(actual-target*dpi/25.4) for actual,target in zip(png.size,(width,height)))
            self.assertLessEqual(pixel_error,1)
            for image in (png,tiff):
                for value in image.info["dpi"]:
                    self.assertAlmostEqual(value,dpi,delta=.05)
            self.assertIsNone(ImageChops.difference(png.convert("RGB"),tiff.convert("RGB")).getbbox())
            r,g,b = png.convert("RGB").split()
            self.assertLess(r.getextrema()[0],50)
            self.assertGreater(r.getextrema()[1],240)
            if mono:
                self.assertIsNone(ImageChops.difference(r,b).getbbox())
                self.assertIsNone(ImageChops.difference(g,b).getbbox())
            else:
                self.assertIsNotNone(ImageChops.difference(r,b).getbbox())
            if __name__=="__main__":
                print(f"{width} x {height:.3f} mm {dpi} dpi {png.size} {vector_error:.9f} mm {pixel_error:.5f} px")

    def vectors(self,files,font,line,mono):
        svg=files["figure.svg"]
        pdf=files["figure.pdf"]
        eps=files["figure.eps"]
        root=ET.fromstring(svg)
        axis=svg.split(("<!-- "+AXIS+" -->").encode())[1].split(b"</g>")[0]
        glyphs=re.findall(rb'xlink:href="#([^"]+)"',axis)
        self.assertEqual(len(glyphs),len(AXIS))
        paths={p.get("id"):p.get("d","").strip() for p in root.findall(".//{*}path")}
        for ch,ref in zip(AXIS,glyphs):
            if ch!=" ":
                self.assertTrue(paths.get(ref.decode()),ch)
        self.assertIn(f"scale({font/100:g} -{font/100:g})".encode(),axis)
        lines=[dict(item.strip().split(": ",1) for item in p.get("style","").split(";") if ": " in item)
               for p in root.findall(".//{*}path[@clip-path]")]
        self.assertEqual(len(lines),5)
        self.assertEqual({float(item.get("stroke-width","1")) for item in lines},{line})
        self.assertEqual(len({item.get("stroke-dasharray") for item in lines}),5)
        self.assertEqual(len({item["stroke"] for item in lines}),1 if mono else 5)
        decoded=list(streams(pdf))
        text=b"\n".join(part for part in decoded if b"beginbf" in part).lower()
        for ch in set(AXIS):
            self.assertIn(f"<{ord(ch):04x}>".encode(),text)
        page=next(part for part in decoded if b" Tf" in part and b"BT" in part)
        self.assertRegex(page,rb"/F\d+ "+str(font).encode()+rb" Tf")
        self.assertIn(f"{line:g} w".encode(),page)
        self.assertIn(b"/FontFile2",pdf)
        self.assertIn(f"{line:g} setlinewidth".encode(),eps)
        self.assertIn(f"{font:.3f} selectfont".encode(),eps)
        self.assertNotIn(b"/.notdef glyphshow",eps)
        self.assertIn(b"glyphshow",eps)
        if mono:
            self.assertNotIn(b"setrgbcolor",eps)
            self.assertNotRegex(page,rb"\s(?:rg|RG)\b")
            for v in re.findall(rb"(?:stroke|fill): #([0-9a-f]{6})",svg):
                self.assertTrue(v[:2]==v[2:4]==v[4:6])

    def test_columns_and_bounds(self):
        for width,dpi in product((70,85,170,180,220),(300,600)):
            mono=dpi==300
            font=8 if width<=85 else 10 if width==170 else 9
            line=.6 if width<=85 else 1.5
            cfg=pub.style(dict(width=width,dpi=dpi,mono=mono,font=font,line=line,tiff=True,eps=True,
                               family="serif" if width==170 else "sans"))
            with self.subTest(width=width,dpi=dpi),warnings.catch_warnings(),mpl.rc_context({
                    "savefig.bbox":"tight","axes.labelsize":18,"xtick.labelsize":19,
                    "axes.facecolor":"red","text.color":"green","axes.grid":True}):
                warnings.filterwarnings("error",message=".*Glyph.*missing.*")
                files=pub.render(data(),[],[],cfg)
                self.dimensions(files,width,max(66,width*.63),dpi,mono)
                self.vectors(files,font,line,mono)
                self.assertEqual(mpl.rcParams["axes.labelsize"],18)

    def test_a4_plate(self):
        records=[dict(operation="peaks",data=data()) for _ in range(2)]
        layout=figures.layout(dict(width=210,height=297,dpi=300,tiff=True,eps=True,mono=True,
                                  panels=[dict(result=str(i),x=0,y=i*148,w=210,h=148) for i in range(2)]))
        files=figures.draw(layout,records,False)
        self.dimensions(files,210,297,300,True)


if __name__=="__main__":
    unittest.main()
