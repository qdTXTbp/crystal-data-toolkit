"""Exercise all 25 publication tasks with synthetic inputs only.

Run from desktop with python3.15 -B tests/verify_research_output523.py.
--ids 45 78 --widths 70 180 --dpis 300 can repeat a subset.
--fixtures guide.json writes a new manual checklist under flutter_ui/build.
--summary RUN [RUN ...] combines complete per-task evidence in that folder.
--timing compares internal raster resolutions for six high-cost preview cases,
using the same saved version and requested 220 mm wide, 600 dpi print layout.
When an ID recurs the last run replaces all its layouts, not individual records.
One publication at a time. Evidence goes under a new flutter_ui/build folder.
This verifies the production publication pipeline. It is not an EXE/UI test.
"""
from __future__ import annotations

import argparse
import base64
from datetime import datetime, timezone
from dataclasses import replace
from contextlib import ExitStack, contextmanager
import csv
from functools import lru_cache
import gc
from hashlib import sha256
from io import BytesIO, StringIO
import json
import math
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory, mkdtemp
import time
from unittest.mock import patch
import warnings
from xml.etree import ElementTree
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "docs" / "示例工程" / "科研制图"
BUILD = ROOT / "flutter_ui" / "build"
sys.path.insert(0, str(ROOT))

import matplotlib
matplotlib.use("Agg")
from matplotlib.backends.backend_agg import RendererAgg
from matplotlib.backends.backend_pdf import RendererPdf
from matplotlib.backends.backend_svg import RendererSVG
from matplotlib.patheffects import PathEffectRenderer
import numpy as np
from openpyxl import load_workbook
from PIL import Image

from workbench import gemology, publication, research
from workbench.result_tables import matrix
from workbench.store import Projects, pack

WIDTHS = (70, 85, 180, 220)
DPIS = (300, 600)
TASKS = {
    2: ("element_screen", "微量元素筛选.csv"),
    5: ("phosphorescence", "钻石磷光.csv"),
    8: ("pearl_images", "影像/珍珠观察.csv"),
    15: ("sample_map", "分层采样.csv"),
    27: ("lab_pairs", "颜色配对.csv"),
    45: ("adp_ellipsoids", "配位与位移椭球.cif"),
    48: ("coordination_ivton", "配位与位移椭球.cif"),
    61: ("eos_fit", "高压/pressure-volume.csv"),
    62: ("eos_fit", "高压/pressure-volume.csv"),
    65: ("strain_tensor", "高压/strain-cells.csv"),
    74: ("reciprocal_volume", "体数据/倒易强度.csv"),
    78: ("adp_ellipsoids", "配位与位移椭球.cif"),
    82: ("tilt_modes", "模式/02-室温-Pc.cif"),
    84: ("tilt_modes", "模式/03-中间相-P4mbm.cif"),
    91: ("adp_table", "配位与位移椭球.cif"),
    92: ("habit_sketch", "影像/参考显微图.png"),
    96: ("micro_insets", "影像/参考显微图.png"),
    116: ("kriging", "分层采样.csv"),
    123: ("emission_cie", "光谱/发射光谱.csv"),
    133: ("libs_pca", "光谱/LIBS光谱.csv"),
    151: ("mossbauer", "光谱/穆斯堡尔双峰.csv"),
    160: ("tw_concordia", "同位素/tw-zirconolite.csv"),
    161: ("luhf_isochron", "同位素/luhf-garnet.csv"),
    164: ("spectral_volume", "体数据/光谱体.csv"),
    174: ("tas", "TAS-主量氧化物.csv"),
}


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(raw):
    return sha256(raw).hexdigest()


def photo_layers(number):
    """Synthetic 1280x720 image. Stored positions are in source pixel coordinates."""
    if number == 92:
        return [
            dict(type="outline", label="主晶",
                 points=[[164,220],[354,102],[840,102],[1030,220],[1030,470],[840,587],[354,587],[164,470]]),
            dict(type="hole", label="孔洞", points=[
                [round(428+72*math.cos(t), 3), round(302+72*math.sin(t), 3)]
                for t in (k * math.pi / 12 for k in range(24))]),
            dict(type="plate", label="薄片", points=[[768,469],[979,319],[1190,469],[979,620]]),
            dict(type="attached", label="附晶", points=[[1008,358],[1086,287],[1165,358],[1086,429]]),
        ]
    return [
        dict(type="frame", points=[[295,185],[561,419]], label="孔洞"),
        dict(type="frame", points=[[964,242],[1210,474]], label="附晶"),
        dict(type="band", points=[[685,106],[532,585]], label="条带"),
        dict(type="axis", points=[[792,506],[885,185]], label="c"),
        dict(type="face", points=[[684,102],[840,102]], label="(001)"),
    ]


def options(number, header, link):
    if number == 2:
        return dict(sample="编号", group="群", x="Fe_ppm", y="Ga_ppm", unit="ppmw",
                    filters=[dict(column="Fe_ppm", low=200, high=350), dict(column="Ga_ppm", low=10, high=32)])
    if number == 5:
        return dict(group="体色", category="磷光", normalize="percent")
    if number == 8:
        pairs = []
        for specimen, point in (("P01", "A"), ("P02", "B")):
            for suffix, slot, mode in (("XR", "xray", "X 射线"), ("CT", "ct", "微米 CT")):
                if (specimen, suffix) == ("P02", "CT"):
                    continue  # Intentional missing modality in the teaching sample.
                photo = link(f"影像/{specimen}-{point}-{suffix}.png", "gem",
                             {"样品编号":specimen, "测点":point, "影像类别":mode})
                pairs.append(dict(key=[specimen, point], slot=slot, asset=photo))
        return dict(sample="编号", point="测点", position="生长位置", pairs=pairs)
    if number == 15:
        return dict(sample="编号", east="经度", north="纬度", input_crs="4326", output_crs="3857",
                    base=link("采样底图.csv"), credit="实习区示意 · 自绘", group="层位", label="index")
    if number == 27:
        pairs = []
        for specimen in ("P01", "P02", "P03", "P04"):
            for point in ("A", "B"):
                photo = link(f"影像/{specimen}-{point}.png", "gem",
                             {"样品编号":specimen, "测点":point, "影像类别":"样照"})
                pairs.append(dict(key=[specimen, point], slot="photo", asset=photo))
        return dict(sample="编号", point="测点", illuminant="D65", observer="2", matched=True,
                    pairs=pairs, **{key+c:prefix+c+"*" for c in "Lab"
                                    for key, prefix in [("a_", "仪器"), ("b_", "视觉")]})
    if number in (45, 78):
        return dict(center="Mg1" if number == 45 else "Mg1,Si1", element="O", radius=2.4,
                    scope="local" if number == 45 else "cell", probability="50" if number == 45 else "99",
                    polyhedra=True)
    if number == 48:
        return dict(center="Mg1", element="O", radius=2.4, bvs_preset="brese1991")
    if number in (61, 62):
        return dict(pressure="P_GPa", volume="V_A3", sigma_p="sigma_P_GPa", split=16,
                    view="fit" if number == 61 else "ellipse")
    if number == 65:
        return dict(mode="both", temperature="T_K", pressure="P_GPa", model="ab2", t_ref=240,
                    p_ref=0, p_second=.9, a="a_A", b="b_A", c="c_A",
                    alpha="alpha_deg", beta="beta_deg", gamma="gamma_deg")
    if number == 74:
        return dict(x="h", y="k", z="l", intensity="I", h0=0, k0=3, l0=2, unit="counts")
    if number in (82, 84):
        return dict(parent_asset=link("模式/01-母相-I4mmm.cif", "structure"),
                    mode="triplet" if number == 82 else "m1p")
    if number == 91:
        return {}
    if number in (92, 96):
        return dict(scale=.45, layers=photo_layers(number))
    if number == 116:
        return dict(sample="编号", east="E_m", north="N_m", layer="层位", quantity="浓度_ppm",
                    unit="ppm", plane="局部直角坐标", coordinate_unit="m", sill=19,
                    nugget=1, range=270, grid=51)
    if number == 123:
        return dict(wavelength="波长 (nm)", spectra=["样品 " + s for s in "ABCD"], observer="2",
                    quantity="relative", excitation_nm=464, corrected=True)
    if number == 133:
        return dict(sample="样品编号", group="组别", features=header[2:], unit="counts")
    if number == 151:
        return dict(velocity="速度 (mm/s)", signal="透射率 (%)", unit="percent", weight="sigma",
                    sigma="标准不确定度 (%)", reference="α-Fe 箔，室温", calibrated=True)
    if number in (160, 161):
        return dict(x="U238_Pb206" if number == 160 else "Lu176_Hf177",
                    y="Pb207_Pb206" if number == 160 else "Hf176_Hf177",
                    sigma_x="sigma_x", sigma_y="sigma_y", rho="rho", spot="spot", group="group",
                    include="use", reason="reason")
    if number == 164:
        return dict(x=header[0], y=header[1], z=header[2], spectra=header[3:],
                    position_unit="um", unit="counts", excitation_nm=405, corrected=True)
    if number == 174:
        return dict(sample="编号", si="SiO2", na="Na2O", k="K2O", basis="total", total="无水合计", rock="intrusive")
    raise ValueError(f"未知编号 {number}")


COSTLY = {45, 74, 78, 82, 84, 164}


def speed_review(record, number):
    """Repeat the former internal drawing resolution, leaving the production renderer intact."""
    operation = record["operation"]
    current = research.METHODS[operation]
    style = dict(width=220, dpi=600)
    sha = digest(pack(record).encode())
    results = {}
    previews = {}
    # Archive already rendered a 165 mm preview and initialized the font cache.
    # Alternate the order rather than giving one version all the warm starts.
    order = ("before", "after") if number in (45,74,82) else ("after", "before")
    for phase in order:
        observed = []

        def timed_draw(figure, data, cfg):
            observed.append(cfg["dpi"])
            return current.draw(figure, data, {**cfg, "dpi":600} if phase=="before" else cfg)

        # Limit the old behavior to this single isolated test draw. The style
        # received by the consumer and the requested export DPI stay unchanged.
        with patch.dict(research.METHODS, {operation:replace(current, draw=timed_draw)}):
            gc.collect()
            start, cpu = time.perf_counter(), time.process_time()
            raw = publication.build(record, "合成样品", style, True)
            duration = time.perf_counter()-start
            elapsed = time.process_time()-cpu
        check(observed==[150] and style==dict(width=220,dpi=600), "预览不应修改出版分辨率")
        check(digest(pack(record).encode())==sha, "预览修改了归档结果")
        with Image.open(BytesIO(raw)) as source:
            check(abs(source.info["dpi"][0]-150)<.03, "预览必须写入 150 dpi")
            check(abs(source.width-round(220*150/25.4))<=1,"预览宽度错误")
            pixels = list(source.size)
            source.thumbnail((192,192),Image.Resampling.BOX)
            previews[phase]=255-np.asarray(source.convert("L").resize((84,84),Image.Resampling.BOX),dtype=np.float32)
        results[phase] = dict(wall_s=round(duration,3), cpu_s=round(elapsed,3), pixels=pixels)
    check(results["before"]["pixels"]==results["after"]["pixels"], "两次预览画布尺寸不同")
    score, alternate = alignment(previews["before"],previews["after"])
    check(score>.7 and score+.03>alternate, "预览前后图像方向或内容不符")
    results["correlation"] = round(score,4)
    results["ratio"] = round(results["before"]["wall_s"]/max(.001,results["after"]["wall_s"]),2)
    return results


def stamp(record):
    """Check the independent binding in addition to payload and preview hashes."""
    params = record["params"].copy()
    trace = params.pop("provenance").copy()
    actual = trace.pop("record_sha256", None)
    identity = [record[k] for k in ("id","project","asset","operation","engine","created")]
    check(actual == digest(pack([identity, params, trace]).encode("utf-8")), "归档版本与输入的绑定摘要错误")
    return actual


def archive(folder, number):
    method, filename = TASKS[number]
    definition = research.METHODS[method]
    check(number in definition.papers, "方法编号有误")
    db_path = folder / "合成样品.sqlite3"
    db = Projects(db_path)
    project = db.create(f"合成样品 {number}")["id"]
    originals = {}

    def link(name, kind="table", fields=None):
        path = SAMPLES / name
        if kind == "gem":
            raw = gemology.snapshot(fields or {"测点":"A"}, path)
            title = path.stem + ".json"
        else:
            raw, title = path.read_bytes(), path.name
        asset = db.import_file(project, title, kind, raw)
        originals[asset["id"]] = digest(raw)
        return asset["id"]

    source = link(filename, definition.kind)
    query = dict(project=project, asset=source, operation=method)
    fields = research.route(db, dict(query, action="fields"))
    check(fields["sha256"] == originals[source], "原始资料摘要有误")
    spec = options(number, fields["columns"], link)
    preview = research.route(db, dict(query, action="preview", options=spec))
    png = base64.b64decode(preview["figure"], validate=True)
    check(png.startswith(b"\x89PNG\r\n\x1a\n"), "预览图缺失")
    record = db.calculate(project, source, method, preview["options"], review_sha256=preview["review_sha256"])
    db = Projects(db_path)
    loaded = db.result(project, record["id"])
    check(loaded == record, "归档结果读回后有变化")
    trace = loaded["params"]["provenance"]
    check(loaded["data"]["research"]["operation"] == method and loaded["operation"] == method,
          "归档方法与预览不一致")
    check(loaded["data"]["summary"] == preview["summary"], "归档摘要与预览不一致")
    check(trace["inputs"] == preview["inputs"] and trace["version"] == 1, "输入来源或版本错误")
    check({p["id"]:p["sha256"] for p in trace["inputs"]} == originals, "关联原件不全")
    for key, expected in originals.items():
        check(db.asset(project, key)["sha256"] == expected, "原件在归档时发生变化")
    head, rows = matrix(loaded["data"])
    check(head == preview["headers"] and len(rows) == preview["count"] and rows[:200] == preview["rows"],
          "结果表与预览不一致")
    check(preview["review_sha256"] == research.digest(method, trace["inputs"], preview["options"], loaded["data"]),
          "审阅摘要不一致")
    return loaded, dict(method=method, title=definition.label, version=trace["version"],
                        inputs=len(originals), source=originals[source], rows=len(rows),
                        columns=head, preview=digest(png), review=preview["review_sha256"],
                        record_sha256=stamp(loaded))


# Use actual baselines, fonts, rotations and positions sent to the export
# backends. Text3D restores its model position after drawing, so querying artist
# positions after a save can produce wildly incorrect collision reports.
_DRAW_AGG = RendererAgg.draw_text
_CHINESE = re.compile(r"[\u3400-\u9fff]")


@lru_cache(maxsize=640)
def ink(text, font, angle, mathtext, dpi):
    """Replay one line in a small transparent buffer, not the full paper."""
    sampler = RendererAgg(10, 10, dpi)
    advance, height, descent = sampler.get_text_width_height_descent(text, font, mathtext)
    margin = math.ceil(max(4, font.get_size_in_points() * dpi / 72 * 1.5))
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    corners = [(x*c-y*s, -x*s-y*c) for x in (0, advance) for y in (-descent, height-descent)]
    x0, y0 = (math.floor(min(p[k] for p in corners))-margin for k in (0,1))
    w, h = (math.ceil(max(p[k] for p in corners))+margin-z for k,z in enumerate((x0,y0)))
    surface = RendererAgg(w, h, dpi)
    _DRAW_AGG(surface, surface.new_gc(), -x0, -y0, text, font, angle, mathtext)
    alpha = np.asarray(surface.buffer_rgba())[:, :, 3]
    yy, xx = np.nonzero(alpha >= 110)
    if not len(xx):
        return None
    left, right = int(xx.min()), int(xx.max())+1
    top, bottom = int(yy.min()), int(yy.max())+1
    return x0+left, y0+top, alpha[top:bottom,left:right] >= 110


class PrintAudit:
    """Ignore marks, contours, picture content, perspective and physical occlusion."""
    def __init__(self):
        self.pages = {}
        self.runs = {}
        self.issues = []
        self.sizes = []
        self.texts = {}
        self.axes = {}
        self.current = ""

    def issue(self, key, *parts):
        note = " | ".join([self.current or "bundle", key, *map(str, parts)])
        if note not in self.issues and len(self.issues) < 40:
            self.issues.append(note)

    def draw(self, original):
        def draw_text(renderer, gc, x, y, s, prop, angle, ismath=False, mtext=None):
            if self.current and s.strip() and gc.get_alpha() != 0:
                # Atom labels use a white stroke and are routed through
                # PathEffectRenderer as outlines, bypassing normal text calls.
                outlined = isinstance(renderer, PathEffectRenderer)
                effective = renderer._renderer if outlined else renderer
                # Layout prepasses disable the real draw_path by assigning an
                # unbound no-op. They must not generate phantom outline labels.
                if not outlined or getattr(effective.draw_path, "__self__", None) is not None:
                    self.add(effective, gc, x, y, s, prop, angle, ismath)
            return original(renderer, gc, x, y, s, prop, angle, ismath, mtext)
        return draw_text

    def add(self, renderer, context, x, y, text, font, angle, mathtext):
        # PNG and preview use their native resolution. For the two vector
        # formats we sample the glyph outlines at 300 dpi using the active
        # font, keeping each backend's own measured text position.
        native = isinstance(renderer, RendererAgg)
        dpi = int(round(renderer.dpi)) if native else 300
        zoom = 1 if native else dpi/72
        width, height = renderer.get_canvas_width_height()
        if not renderer.flipy():
            y = height-y
        self.texts.setdefault(self.current, []).append(text)
        self.sizes.append(float(font.get_size_in_points()))
        glyphs = ink(text, font.copy(), float(angle), mathtext, dpi)
        if glyphs is None:
            self.issue("无字形", text[:44])
            return
        dx, dy, mask = glyphs
        x0, y0 = round(x*zoom)+dx, round(y*zoom)+dy
        x1, y1 = x0+mask.shape[1], y0+mask.shape[0]
        left, top, right, bottom = 0, 0, int(width*zoom), int(height*zoom)
        clip = context.get_clip_rectangle()
        if clip is not None:
            left = max(left, round(clip.x0*zoom))
            right = min(right, round(clip.x1*zoom))
            top = max(top, round((height-clip.y1)*zoom))
            bottom = min(bottom, round((height-clip.y0)*zoom))
        label = text.replace("\n"," ")[:48]
        loss = max(left-x0, top-y0, x1-right, y1-bottom)
        if loss > 0:
            self.issue("文字越界", label, f"{loss*25.4/dpi:.2f} mm")
        key = (self.current, dpi)
        lines = self.runs.setdefault(key, [])
        for a, b, c, d, other, bitmap in lines:
            i, j = max(x0,a), max(y0,b)
            u, v = min(x1,c), min(y1,d)
            if i >= u or j >= v:
                continue
            if (x0,y0,x1,y1,label) == (a,b,c,d,other):
                continue
            overlap = int(np.count_nonzero(mask[j-y0:v-y0,i-x0:u-x0] & bitmap[j-b:v-b,i-a:u-a]))
            # One antialiased pixel is not sufficient evidence of overlap.
            if overlap >= max(2, round(0.012*(dpi/25.4)**2)):
                self.issue("文字相交", label, other, f"{overlap*(25.4/dpi)**2:.3f} mm²")
        lines.append((x0,y0,x1,y1,label,mask))

    @contextmanager
    def observe(self):
        original = publication.encode_figure
        def encode(fig, cfg, preview):
            save = fig.savefig
            def actual(*args, **kwargs):
                self.current = "preview" if preview else kwargs["format"]
                self.pages[self.current] = [float(v)*25.4 for v in fig.get_size_inches()]
                result = save(*args, **kwargs)
                self.axes[self.current] = [[bool(a.xaxis_inverted()),bool(a.yaxis_inverted())]
                                           for a in fig.axes if a.axison]
                self.current = ""
                self.runs.clear()
                return result
            with patch.object(fig, "savefig", actual):
                return original(fig, cfg, preview)
        with ExitStack() as stack, warnings.catch_warnings(record=True) as notices:
            warnings.simplefilter("always", UserWarning)
            stack.enter_context(patch.object(publication, "encode_figure", encode))
            for cls in (RendererAgg, RendererSVG, RendererPdf, PathEffectRenderer):
                stack.enter_context(patch.object(cls, "draw_text", self.draw(cls.draw_text)))
            yield
        for item in notices:
            s = str(item.message)
            if any(term in s.lower() for term in ("glyph ", "tight_layout", "constrained_layout", "clipping")):
                self.issue("渲染警告", s[:106])

    def info(self):
        check(set(self.pages) == {"preview","png","svg","pdf"}, "未捕捉完整预览与导出画布")
        for kind, size in self.pages.items():
            check(np.allclose(size, self.pages["png"], atol=.001), kind+" 与 PNG 画布大小不符")
            check(self.axes[kind] == self.axes["png"], kind+" 与 PNG 坐标方向不符")
        labels = self.texts.get("png", [])
        chinese = sum(bool(_CHINESE.search(v)) for v in labels)
        return dict(text_runs=len(labels), chinese_runs=chinese,
                    min_font_pt=round(min(self.sizes), 3) if self.sizes else None,
                    axes=self.axes["png"])


def vector_size(pdf, svg):
    box = re.findall(rb"/MediaBox\s*\[\s*([0-9.+\-\s]+)\]", pdf)
    check(len(box)==1, "PDF 页数或幅面错误")
    x, y, x1, y1 = map(float, box[0].split())
    doc = ElementTree.fromstring(svg)
    check(doc.tag.endswith("}svg"), "SVG 结构错误")
    sw, sh = [float(doc.attrib[k].removesuffix("pt")) for k in ("width","height")]
    vx, vy, vw, vh = map(float, doc.attrib["viewBox"].split())
    check(vx == vy == 0 and abs(sw-vw)<.001 and abs(sh-vh)<.001, "SVG viewBox 与尺寸不一致")
    return np.array([[x1-x,y1-y],[sw,sh]]) * 25.4/72


def raster(raw, fmt, dpi, physical):
    with Image.open(BytesIO(raw)) as source:
        check(source.format == fmt and getattr(source,"n_frames",1) == 1, fmt+" 格式或页数错误")
        check(max(abs(v-dpi) for v in source.info["dpi"]) < .03, fmt+" 分辨率写入错误")
        expected = [round(mm*dpi/25.4) for mm in physical]
        check(max(abs(w-v) for w,v in zip(expected,source.size)) <= 1, fmt+" 位图尺寸误差超过 1 px")
        pixels = list(source.size)
        source.thumbnail((190,190), Image.Resampling.BOX)
        gray = np.asarray(source.convert("L").resize((84,84), Image.Resampling.BOX), dtype=np.float32)
        check(gray.std()>1 and gray.min()<245, fmt+" 图像空白")
        return pixels, 255-gray


def alignment(preview, printed):
    def corr(a, b):
        a, b = a-a.mean(), b-b.mean()
        return float(np.sum(a*b)/math.sqrt(float(np.sum(a*a))*float(np.sum(b*b))))
    reference = corr(preview, printed)
    others = [corr(preview, flipped) for flipped in (printed[::-1], printed[:,::-1],printed.T)]
    return reference, max(others)


# At least one independently specified scientific field and its unit or
# categorical equivalent must survive publication for each paper task.
EXPECTED = {
    2: (20, "状态", "ppmw"), 5: (5, "有效总数", "%"), 8: (2, "微米 CT", "X 射线"),
    15: (24, "采样点", "(m)"), 27: (8, "ΔE*ab", "仪器L*"),
    45: (7, "短半轴 (Å)", "Å"), 48: (1, "体积 (Å³)", "v.u."),
    61: (3, "K₀ (GPa)", "Å³"), 62: (3, "ρ(K₀,K′)", "GPa"),
    65: (9, "主值", "K⁻¹"), 74: (1, "k (r.l.u.)", "计数"),
    78: (13, "长半轴 (Å)", "Å"), 82: (76, "总位移 Δx (Å)", "X₃⁺"),
    84: (76, "总位移 Δy (Å)", "M₁⁺"), 91: (13, "U¹³ (Å²)", "Å²"),
    92: (4, "像素坐标", "μm"), 96: (5, "像素坐标", "μm"),
    116: (24, "留一预测", "ppm"), 123: (4, "x 色品坐标", "nm"),
    133: (24, "PC3", "PC1"), 151: (2, "δ (mm/s)", "mm/s"),
    160: (1, "年龄 (Ma)", "MSWD"), 161: (1, "初始 ¹⁷⁶Hf/¹⁷⁷Hf", "Ma"),
    164: (3, "选点 X (μm)", "计数·nm"), 174: (16, "SiO₂ (%)", "Na₂O + K₂O (%)"),
}

BASE_FILES = {
    "figure.png","figure.tiff","figure.svg","figure.pdf","table.csv","table.xlsx",
    "table.tex","tables.tex","record.json","caption.txt","report.html","manifest.json",
}


_UNCERTAINTY = r"\([0-9]+\)"
_EXPONENT = r"[eE][+-]?[0-9]+"
_SIGNED_VALUE = re.compile(
    r"[+-](?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)"
    rf"(?:{_UNCERTAINTY}(?:{_EXPONENT})?|{_EXPONENT}(?:{_UNCERTAINTY})?)?"
)


def csv_field(value):
    """Compare literal bytes independently of the production CSV writer.

    A signed CIF quantity such as -0.0004(1) must survive unchanged. Only
    complete numeric tokens qualify, never an expression or whitespace.
    """
    if value is None:
        return ""
    if isinstance(value, str) and not _SIGNED_VALUE.fullmatch(value):
        if re.match(r"\s*[-=+@\x00-\x1f\x7f-\x9f\u200b\ufeff]", value):
            return "'" + value
    return str(value)


def same_cell(value, expected):
    if isinstance(expected, (int,float)):
        return isinstance(value, (int,float)) and math.isclose(value, expected, rel_tol=1e-12, abs_tol=1e-21)
    return (value or "") == (expected or "")


def verify_bundle(z, record, number, cfg, audit):
    names = set(z.namelist())
    check(len(names)==len(z.namelist()) and names.issuperset(BASE_FILES), "出版包文件缺失或重复")
    meta = json.loads(z.read("manifest.json"))
    saved = json.loads(z.read("record.json"))
    trace = record["params"]["provenance"]
    check(set(meta["sha256"]) == names-{"manifest.json"}, "摘要清单缺项")
    for key, expected in meta["sha256"].items():
        check(digest(z.read(key)) == expected, key+" 摘要不符")
    check(stamp(saved)==stamp(record), "出版包版本绑定错误")
    check(saved == record and meta["result"] == record["id"] and meta["project"] == record["project"],
          "出版包结果或项目错误")
    check(meta["inputs"] == trace["inputs"] and meta["version"] == trace["version"]
          and meta["method"] == record["operation"], "出版包版本或来源错误")
    check(all(meta["style"][k] == v for k,v in cfg.items()), "版宽、分辨率或格式不符")
    check(digest(pack(saved["data"]).encode()) == trace["output_sha256"], "科研结果数据摘要有误")
    cap = z.read("caption.txt").decode()
    html = z.read("report.html").decode()
    check(all(x in cap and x in html for x in [record["id"], "版本 "+str(trace["version"]),
          research.METHODS[record["operation"]].label]), "图注或网页没有对应版本")
    check('src="figure.svg"' in html, "网页未引用同包图件")
    data = saved["data"]
    head, rows = matrix(data)
    n, column, keyword = EXPECTED[number]
    check(len(rows) == n and column in head, "合成表格行数或专业列名错误")
    csv_text = z.read("table.csv").decode("utf-8-sig")
    data_csv = list(csv.reader(StringIO(csv_text, newline="")))
    check(data_csv[0] == head and len(data_csv)==len(rows)+1, "CSV 列名或行数变化")
    for j, row in enumerate(data["rows"], 1):
        check(data_csv[j] == [csv_field(row.get(h)) for h in head], f"CSV 第 {j} 行内容变化")
    workbook = load_workbook(BytesIO(z.read("table.xlsx")), read_only=True)
    try:
        cells = list(workbook.active.values)
        check(list(cells[0]) == head and len(cells)==len(rows)+1, "XLSX 列名或行数变化")
        for i, (a,b) in enumerate(zip(cells[1:], rows, strict=True),1):
            check(len(a)==len(b) and all(same_cell(x,y) for x,y in zip(a,b, strict=True)),
                  f"XLSX 第 {i} 行内容变化")
    finally:
        workbook.close()
    labels = "\n".join(audit.texts.get("png", []))
    corpus = "\n".join([cap.split("\n参数 ")[0], csv_text, labels])
    check(_CHINESE.search(csv_text) and _CHINESE.search(cap), "缺中文标题或表头")
    check("\ufffd" not in corpus and "\ufffd" not in html, "出现替代字符")
    if keyword not in corpus:
        audit.issue("未见预期单位或标记", keyword)
    extras = sorted(names-BASE_FILES)
    for name in extras:
        if name.endswith(".csv"):
            it = csv.reader(StringIO(z.read(name).decode("utf-8-sig")))
            header = next(it)
            check(header and all(len(row)==len(header) for row in it), "附表行宽错误 "+name)
        if name.endswith(".json"):
            json.loads(z.read(name))
    return extras


def one(record, number, width, dpi, folder=None):
    cfg = dict(width=width, dpi=dpi, tiff=True)
    observer = PrintAudit()
    with observer.observe():
        preview = publication.build(record, "合成样品", cfg, True)
        bundle = publication.build(record, "合成样品", cfg)
    evidence = observer.info()
    physical = observer.pages["png"]
    check(abs(physical[0]-width)<.001, "设置版宽有误")
    with ZipFile(BytesIO(bundle)) as z:
        evidence["attachments"] = verify_bundle(z, record, number, cfg, observer)
        vector = vector_size(z.read("figure.pdf"), z.read("figure.svg"))
        delta = float(np.max(np.abs(vector-physical)))
        check(delta<=.5, "PDF 或 SVG 尺寸偏差大于 0.5 mm")
        preview_px, a = raster(preview, "PNG", 150, physical)
        png = z.read("figure.png")
        png_px, b = raster(png, "PNG", dpi, physical)
        tiff_px, c = raster(z.read("figure.tiff"), "TIFF", dpi, physical)
        check(png_px==tiff_px and float(np.abs(b-c).max())<=1, "TIFF 图像与 PNG 不符")
        score, alt = alignment(a, b)
        if score < .7 or alt > score+.03:
            observer.issue("请复核图像朝向", f"{score:.3f}", f"{alt:.3f}")
        if folder is not None:
            with Image.open(BytesIO(png)) as picture:
                picture.thumbnail((830,1100),Image.Resampling.LANCZOS)
                picture.save(folder/f"p{number:03}-{width}-{dpi}.png")
        evidence.update(mm=[width, round(physical[1],5)], dpi=dpi, preview_px=preview_px, pixels=png_px,
                        orientation="横" if physical[0]>physical[1]+.01 else "纵" if physical[0]<physical[1]-.01 else "方",
                        vector_error_mm=round(delta,7), correlation=round(score,4),
                        paper_png=digest(png), proof_png=digest(preview), bundle=digest(bundle),
                        issues=observer.issues)
    return evidence


def clean(exc):
    """Only synthetic case information; omit host paths, tracebacks and OS data."""
    text = str(exc).replace(str(ROOT), "<desktop>")
    if re.search(r"[A-Za-z]:[\\/]|\\\\|https?://", text):
        return type(exc).__name__
    return f"{type(exc).__name__}: {text[:180]}"


def save(area, evidence):
    path = area / "evidence.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(evidence, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    tmp.replace(path)


def glyph_control():
    """Check that representative words resolve to the packaged SC faces."""
    from matplotlib.font_manager import FontProperties
    from matplotlib.backends.backend_agg import get_hinting_flag
    sample = "晶体角度二面标尺坐标位点配位强度压力样品光谱"
    units = "ÅÅ³μmcm⁻¹2θ−±⁵⁷Fe₀₁₂₃⁺⁻ℓΔρσαβγ¹⁷⁶Hf²⁰⁷Pb"
    result = {"words":sample, "symbols":units}
    for style, expected in (("sans", "Crystal Sans SC"), ("serif", "Crystal Serif SC")):
        with matplotlib.rc_context(publication.print_settings(publication.style({"family":style}))):
            font = RendererAgg(48,48,150)._prepare_font(FontProperties())
            for line in (sample, units):
                if hasattr(font, "_layout"):
                    glyphs = [(g.ft_object.family_name, g.glyph_index)
                              for g in font._layout(line, flags=get_hinting_flag())]
                else:
                    # Older Matplotlib builds expose the same fallback data by character.
                    mapped = font._get_fontmap(line)
                    glyphs = [(mapped[ch].family_name, mapped[ch].get_char_index(ord(ch))) for ch in line]
                check(glyphs and all(index for _,index in glyphs), "缺少示例汉字或科学符号")
                if line==sample:
                    check(all(face==expected for face,_ in glyphs), "未采用简体中文字体")
                    result[style] = expected
    return result


def calibrate():
    """Positive and negative controls for the detector, independent of a paper."""
    from matplotlib import patheffects
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    glyph_control()
    cfg = publication.style(dict(width=70, dpi=300))
    for overlap in (False, True):
        detector = PrintAudit()
        with detector.observe(), matplotlib.rc_context(publication.print_settings(cfg)):
            for preview in (True, False):
                fig = Figure(figsize=(70/25.4, 36/25.4))
                FigureCanvasAgg(fig)
                ax = fig.add_axes([.2,.2,.6,.6])
                ax.set_axis_off()
                ax.plot([0,1],[0,1])
                ax.plot([0,1],[1,0])
                fig.text(.4, .42, "晶胞", path_effects=[patheffects.withStroke(linewidth=1, foreground="white")])
                fig.text(.4 if overlap else .7, .42, "晶轴")
                fig.text(.84, .94 if overlap else .62, "Y (Å)", rotation=-90)
                publication.encode_figure(fig, cfg, preview)
        check(detector.info()["text_runs"] == 3, "路径文字未计入检查")
        if not overlap:
            check(not detector.issues, "物理坐标交叉不应判为文字相交")
        else:
            for fmt in ("preview", "png", "svg", "pdf"):
                for kind in ("文字相交", "文字越界"):
                    check(any(note.startswith(fmt+" | "+kind) for note in detector.issues),
                          f"校准图 {fmt} 未检出{kind}")


def compact(names):
    """Combine *complete* per-paper repetitions, never fill gaps with assumptions."""
    cases = {}
    for name in names:
        check(re.fullmatch(r"proof-papers-[a-z0-9_-]+", name), "仅接受本检查器生成的目录名")
        source = BUILD / name / "evidence.json"
        check(source.resolve().is_relative_to(BUILD.resolve()), "证据文件不在 build 目录内")
        run = json.loads(source.read_text(encoding="utf-8"))
        check(run["schema"] == 1, "证据版本不符")
        for key, entry in run["cases"].items():
            cases[int(key)] = entry
    check(set(cases) == set(TASKS), "需覆盖 25 个编号方可汇总")
    result = {
        "schema": 1,
        "scope": "5.2.3 合成示例，实际出版模块。EXE 实操、真实样品及独立科研复核另行记录。",
        "verified_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "reproduce": "python3.15 -B tests/verify_research_output523.py --timing",
        "methods": len(research.METHODS), "papers": len(TASKS), "layouts": 0,
        "widths_mm": list(WIDTHS), "dpi": list(DPIS), "preview_dpi": 150,
        "glyph_control": glyph_control(),
        "formats": ["PNG","TIFF","SVG","PDF","CSV","XLSX","HTML","JSON","TeX"],
        "checks": [
            "校验原件、审阅摘要、归档重开、版本、方法、图注、包清单及 SHA-256。重算原件与版本的绑定摘要。",
            "逐项检查原表与 CSV、XLSX，读回关键字段和单位，核对 HTML 所引图件。TeX 核对有无及摘要，未运行排版引擎。",
            "预览、PNG、TIFF 尺寸容差 1 px。PDF MediaBox、SVG viewBox 及物理宽高容差 0.5 mm。",
            "比对画布横纵、各坐标轴反向状态及预览与成图的灰度相关性，排查镜像与轴互换。",
            "按实际绘制的文字基线、角度、字体与字号复绘字形，检查出界、相交和缺字警告。位图按原分辨率，矢量按 300 dpi 采样。",
            "检测器对交叉曲线、描边文字、越界和相交进行合成正负对照。图形遮挡和物理重叠须另行目视判断。",
        ],
        "limits": [
            "使用默认 8 pt 设置。下列字号为自动布局后的实际最小值。窄栏多面板、密集标注或长表建议另查双栏版。",
            "版宽 220 mm 超过 A4 短边。输出保留原始尺寸，打印前按纸张与页边距另行排版。",
            "本检查只判断文字相交、裁切、缺字警告与预览一致性。点位重合、三维前后遮挡、线条和标签关系另看成图。",
            "bundles_sha256 为按版宽、分辨率升序拼接的 8 个 ZIP 十六进制摘要的 SHA-256。时间和生成的项目标识会影响复跑摘要。",
            "预览计时取预热后单次壁钟秒数。旧路径在测试中恢复内部 600 dpi，现行 150 dpi。两次均生成 150 dpi 预览，交替先后顺序。运行环境存在并行任务，不能作为固定测试机性能基准。",
        ],
        "key": "每个版宽依次记录高度 mm、方向、300/600 dpi 位图像素、实际最小字号 pt、最小预览相关性。",
        "issues": 0, "papers_by_id": {}
    }
    max_error = 0
    pixel_error = 0
    sizes, correlations = [], []
    for number in sorted(TASKS):
        entry = cases[number]
        check("error" not in entry, f"#{number} 归档未通过")
        method = TASKS[number][0]
        check(entry["method"]==method and entry["rows"]==EXPECTED[number][0]
              and EXPECTED[number][1] in entry["columns"], f"#{number} 方法或列名变化")
        pages = {(p["mm"][0],p["dpi"]):p for p in entry["prints"]}
        check(len(pages)==len(entry["prints"])==8 and all((w,d) in pages for w in WIDTHS for d in DPIS),
              f"#{number} 有缺测或重复")
        paper = {k:entry[k] for k in ("title", "method", "inputs", "version", "rows", "source", "review", "record_sha256")}
        check(re.fullmatch("[a-f0-9]{64}",paper["record_sha256"]), f"#{number} 版本绑定摘要不合规")
        if "preview_speed" in entry:
            speed = entry["preview_speed"]
            paper["preview"] = dict(before_s=speed["before"]["wall_s"], after_s=speed["after"]["wall_s"],
                                    ratio=speed["ratio"], pixels=speed["after"]["pixels"],
                                    correlation=speed["correlation"])
        paper["field"], paper["unit_or_marker"] = EXPECTED[number][1:]
        paper["attachments"] = pages[WIDTHS[0], DPIS[0]].get("attachments", [])
        check(all(p.get("attachments") == paper["attachments"] for p in pages.values()),
              f"#{number} 不同版式的附件列表不一致")
        paper["layouts"] = {}
        page_hashes = []
        notes = []
        if number in (48, 91):
            notes.append("窄版分组展示并重复位点列。表格文件保留所有原列。")
        if number in (74, 164):
            notes.append("六子图采用双列布局，窄版坐标标识较小。请核对最终印刷比例。")
        if number == 84:
            notes.append("以中间相 P4/mbm 显示 M₁⁺ 位移。")
        if number == 8:
            notes.append("P02·B 的微米 CT 特意留空，检验缺图提示。")
        for width in WIDTHS:
            pair = [pages[width, dpi] for dpi in DPIS]
            check(all("bundle" in p for p in pair), f"#{number} {width} mm 存在未成功导出的图")
            p = pair[0]
            check(p["mm"] == pair[1]["mm"] and p["orientation"] == pair[1]["orientation"],
                  f"#{number} {width} mm 版面随 dpi 变化")
            min_pt = min(v["min_font_pt"] for v in pair if v["min_font_pt"] is not None)
            paper["layouts"][width] = [
                p["mm"][1],p["orientation"],p["pixels"],pair[1]["pixels"],min_pt,min(v["correlation"] for v in pair)]
            if min_pt < 6:
                notes.append(f"{width} mm 最小字号 {min_pt:g} pt")
            if p["mm"][1] > 297:
                notes.append(f"{width} mm 输出高度超过 A4 全高")
            elif p["mm"][1] > 275:
                notes.append(f"{width} mm 接近 A4 全高，注意上下页边距")
            if not p["chinese_runs"]:
                notes.append(f"{width} mm 图内采用符号，中文见图注和附表")
            for v in pair:
                result["layouts"] += 1
                max_error = max(max_error,v["vector_error_mm"])
                sizes.append(v["min_font_pt"])
                correlations.append(v["correlation"])
                for dpi,pixels in ((150,v["preview_px"]),(v["dpi"],v["pixels"])):
                    for physical,actual in zip(v["mm"],pixels,strict=True):
                        pixel_error = max(pixel_error,abs(actual-round(physical*dpi/25.4)))
                check(re.fullmatch("[a-f0-9]{64}", v["bundle"]), "出版包摘要错误")
                page_hashes.append(v["bundle"])
                if v["issues"]:
                    result["issues"] += 1
                    notes.extend(f"{width} mm {v['dpi']} dpi · {item}" for item in v["issues"])
        if notes:
            paper["notes"] = notes
        paper["printed_chinese_runs"] = [pages[w, DPIS[0]]["chinese_runs"] for w in WIDTHS]
        paper["bundles_sha256"] = digest("".join(page_hashes).encode("ascii"))
        result["papers_by_id"][str(number)] = paper
    result.update(max_vector_error_mm=max_error,max_pixel_error_px=pixel_error,
                  min_font_pt=min(sizes),min_preview_correlation=min(correlations))
    # Keep one compact, readable line per paper in the tracked report.
    entries = result.pop("papers_by_id")
    lead = json.dumps(result,ensure_ascii=False,allow_nan=False,indent=2).rstrip()[:-2]
    lines = [f'    "{key}": ' + json.dumps(item,ensure_ascii=False,allow_nan=False,separators=(",",":"))
             for key, item in entries.items()]
    text = lead + ',\n  "papers_by_id": {\n' + ',\n'.join(lines) + '\n  }\n}'
    check(len(json.loads(text)["papers_by_id"]) == len(entries), "汇总记录缺失")
    check(not re.search(r"[a-zA-Z]:[\\/]|\\\\|/Users/|/home/",text), "汇总中出现本机路径")
    out = Path(mkdtemp(dir=BUILD, prefix="proof-summary-"))
    (out/"summary.json").write_text(text+"\n",encoding="utf-8")
    print(out.name, len(cases), result["layouts"], result["issues"])
    return int(bool(result["issues"]))


def fixtures(destination):
    """A reading aid only. Relative teaching files stand in for database IDs."""
    path = Path(destination)
    check(path.name and path.suffix.lower()==".json" and ":" not in path.name, "请指定新的 JSON 文件名。")
    if not path.is_absolute():
        path = (BUILD if path.parent == Path(".") else ROOT) / path
    target = path.resolve()
    check(target.parent.is_relative_to(BUILD.resolve()) and path.absolute()==target,
          "只可在 desktop/flutter_ui/build 下生成新的速查文件。")
    check(not path.exists() and not path.is_symlink(), "已存在同名文件，不覆盖。")
    guide = {
        "scope": "仅供逐项手动核对。先在样品树导入练习原件，再在可见界面选择各项参数。",
        "base": "docs/示例工程/科研制图",
        "terms": {"xray":"X 射线","ct":"微米 CT","photo":"样照","outline":"轮廓","hole":"孔洞",
                  "plate":"薄片","attached":"附生晶体","frame":"取景框","band":"条带","axis":"晶向","face":"晶面"},
        "note": "路径相对于练习目录。关联来源显示为相对文件名，实际操作需选择同一样品的归档原件。标注为原图像素坐标。",
        "tasks": [],
    }
    for number, (method, sample) in TASKS.items():
        spec = research.METHODS[method]
        extra = []

        def identify(name, kind="table", fields=None):
            check((SAMPLES/name).is_file(), "缺少关联源 "+name)
            source = {"file": name, "kind": kind}
            if fields:
                source["fields"] = fields
            extra.append(source)
            return name

        check((SAMPLES/sample).is_file(), "缺少主原件 "+sample)
        columns = []
        if spec.kind=="table":
            with (SAMPLES/sample).open(encoding="utf-8-sig", newline="") as stream:
                columns = next(csv.reader(stream))
        chosen = options(number, columns, identify)
        values = research.options_for(method, chosen, columns)
        steps = []
        for field in spec.fields:
            key = field["key"]
            if key not in values:
                continue
            value = values[key]
            if field["type"]=="choice":
                value = field["choices"][value]
            elif field["type"]=="bool":
                value = "勾选" if value else "不勾选"
            elif field["type"]=="columns" and len(value)>16:
                low, high = (columns.index(c)+1 for c in (value[0],value[-1]))
                if columns[low-1:high] == value:
                    value = f"第 {low}–{high} 列，{value[0]} 至 {value[-1]}，共 {len(value)} 列"
            steps.append(dict(group=field["group"], title=field["title"], key=key,
                              value=value, supplied=key in chosen))
        item = dict(number=number, method=method, title=spec.label, file=sample, kind=spec.kind,
                    columns=columns, related=extra, steps=steps, options=values,
                    expected_rows=EXPECTED[number][0], expected_field=EXPECTED[number][1],
                    expected_unit_or_mark=EXPECTED[number][2])
        if number == 8:
            item["note"] = "特意留出 P02-B 的微米 CT，核对缺图提示。"
        if number == 84:
            item["note"] = "M₁⁺ 位移用中间相 P4/mbm。室温 Pc 示例该投影为零。"
        if number in (92,96):
            item["note"] = "先选择模拟标定 0.45 μm/像素，再在原图上描绘。取景框的两点为相对角。"
        guide["tasks"].append(item)
    payload = json.dumps(guide,ensure_ascii=False,allow_nan=False,indent=2)+"\n"
    check(not re.search(r"[a-zA-Z]:[\\/]|\\\\|/Users/|/home/",payload), "速查文件不能包含本机路径。")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as out:
        out.write(payload)
    print(str(path.relative_to(ROOT)), len(guide["tasks"]), "paper tasks")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ids", nargs="+", type=int, choices=TASKS, default=list(TASKS))
    parser.add_argument("--widths", nargs="+", type=int, choices=WIDTHS, default=list(WIDTHS))
    parser.add_argument("--dpis", nargs="+", type=int, choices=DPIS, default=list(DPIS))
    parser.add_argument("--snapshots", action="store_true", help="keep review thumbnails in this run folder")
    parser.add_argument("--timing", action="store_true", help="compare the former and current preview resolution")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--summary", nargs="+", metavar="RUN", help="summarize complete cases from named build folders")
    mode.add_argument("--fixtures", metavar="NEW.json", help="write manual exercise hints under flutter_ui/build")
    mode.add_argument("--calibrate", action="store_true", help="run detector controls only")
    args = parser.parse_args()
    check(len(TASKS)==25 and {k for k,_ in TASKS.values()} == set(research.METHODS)
          and len(research.METHODS)==22 and set(TASKS)==set(EXPECTED), "登记方法或编号有变化")
    check(BUILD.resolve().is_relative_to(ROOT), "验证输出目录不能位于源码树外")
    BUILD.mkdir(parents=True, exist_ok=True)
    if args.fixtures:
        return fixtures(args.fixtures)
    calibrate()
    if args.calibrate:
        print("Ink audit controls passed.")
        return 0
    if args.summary:
        return compact(args.summary)
    area = Path(mkdtemp(dir=BUILD, prefix="proof-papers-"))
    print(area.name, flush=True)
    proof = dict(schema=1, scope="合成示例，生产出版模块。非 EXE 操作验证。", cases={})
    failures = 0
    start = time.monotonic()
    with TemporaryDirectory(dir=area, prefix="scratch-") as folder:
        for number in dict.fromkeys(args.ids):
            record = None
            case = proof["cases"][number] = dict(prints=[])
            try:
                record, info = archive(Path(folder), number)
                case.update(info)
                if args.timing and number in COSTLY:
                    times = case["preview_speed"] = speed_review(record, number)
                    print(number, "preview seconds", times["before"]["wall_s"], times["after"]["wall_s"], flush=True)
            except Exception as exc:
                case["error"] = clean(exc)
                failures += 1
                print(number, case["error"], flush=True)
            if record:
                for width in dict.fromkeys(args.widths):
                    for dpi in dict.fromkeys(args.dpis):
                        try:
                            item = one(record, number, width, dpi, area if args.snapshots else None)
                        except Exception as exc:
                            item = dict(mm=[width,None],dpi=dpi,issues=[clean(exc)])
                        if item["issues"]:
                            failures += 1
                            print(number, width, dpi, item["issues"][:2], flush=True)
                        case["prints"].append(item)
                        save(area,proof)
                        gc.collect()
            print(f"#{number} {len(case['prints'])} prints, {time.monotonic()-start:.1f} s", flush=True)
            save(area,proof)
    print(f"{len(proof['cases'])} cases. {failures} unresolved.",flush=True)
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
