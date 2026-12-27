"""Print a local candidate with Edge, Playwright and FontTools, offline.

From desktop: python.exe -B packaging/print_handbook.py output.pdf
Run packaging/verify_handbook.py on the candidate before replacing the PDF
and packaging/handbook.json. No extra dependencies are needed by the app.
"""

import argparse
from base64 import b64encode
from io import BytesIO
from pathlib import Path
import sys

from fontTools import subset
from fontTools.ttLib import TTFont
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from workbench import learning_docs
from workbench.sc_fonts import guide_css


def print_source():
    source = (ROOT / "docs/说明书与实操课程.html").read_bytes()
    if source != learning_docs.html():
        raise ValueError("请先同步离线 HTML 与课程正文。")
    text = source.decode("utf-8")
    # Several Han characters share glyphs with Kangxi radicals. Without
    # subsetting, Chromium may put the radical in ToUnicode, breaking search.
    # Keep only the code points in the source, without changing the font files.
    faces = []
    for style, weight in (("Regular", 400), ("Bold", 700)):
        path = ROOT / "flutter_ui/assets/fonts" / f"CrystalSerifSC-{style}.ttf"
        with TTFont(path, recalcTimestamp=False) as font:
            options = subset.Options()
            options.layout_features = ["locl", "ccmp", "kern", "mark", "mkmk"]
            subsetter = subset.Subsetter(options=options)
            subsetter.populate(text=text)
            subsetter.subset(font)
            stream = BytesIO()
            font.save(stream)
        encoded = b64encode(stream.getvalue()).decode("ascii")
        faces.append(f'@font-face{{font-family:"Crystal Serif SC";font-weight:{weight};'
                     f'src:url("data:font/ttf;base64,{encoded}") format("truetype")}}')
    if text.count(guide_css()) != 1:
        raise ValueError("请核对手册字体样式。")
    return text.replace(guide_css(), "\n".join(faces) + "\n*{font-variant-ligatures:none}")


def render():
    source = print_source()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            channel="msedge", headless=True,
            args=["--disable-background-networking", "--disable-sync",
                  "--disable-component-update", "--no-first-run", "--disable-extensions"])
        try:
            context = browser.new_context(offline=True, service_workers="block")
            page = context.new_page()
            page.emulate_media(media="print")
            page.set_content(source, wait_until="load")
            page.evaluate("document.fonts.ready.then(()=>true)")
            page.wait_for_load_state("networkidle")
            if not page.evaluate("document.fonts.size===2 && "
                                 "Array.from(document.fonts).every(f=>f.status==='loaded')"):
                raise ValueError("手册字体加载失败。")
            return page.pdf(print_background=True, prefer_css_page_size=True,
                            tagged=True, outline=True)
        finally:
            browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path, help="New candidate PDF (never overwritten)")
    target = parser.parse_args().pdf
    if target.suffix.lower() != ".pdf" or target.exists():
        parser.error("请选择尚不存在的 PDF 文件。")
    data = render()
    with target.open("xb") as handle:
        handle.write(data)
