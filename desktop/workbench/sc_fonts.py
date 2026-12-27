"""One offline source for UI and publication fonts, without OS installation."""
from functools import lru_cache
from pathlib import Path
import re
import sys

# Keep a numeric interval, uncertainty and physical unit together whenever
# they fit on one line. Character fallback applies only to overlong tokens.
_NUMBER = r"[+−-]?(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][+−-]?\d+)?(?:\(\d+\))?"
_UNIT_WORD = r"[a-zA-ZÅµμθ°%‰℃][a-zA-ZµμÅ⁺⁻⁰¹²³⁴⁵⁶⁷⁸⁹0-9-]*"
# Only join explicit products, ratios and powers. Never absorb a following
# sentence merely because it starts with Latin letters.
_MEASURE = (r"(?:" + _UNIT_WORD + r"(?:(?:[ \u00a0]*[·⋅/][ \u00a0]*" + _UNIT_WORD +
            r"|[ \u00a0]+[a-zA-ZÅµμ]+[⁻⁺]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+)){0,3})")
_RUN = re.compile(
    _NUMBER + r"(?:[ \u00a0]*(?:–|—|~|至|±|-)[ \u00a0]*" + _NUMBER +
    r")?(?:[ \u00a0]*" + _MEASURE + r")?|[A-Za-z][A-Za-z0-9_·⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺/-]*|.", re.S)


def _print_tokens(text):
    # Keep Chinese opening marks with the next unit and closing marks with the
    # preceding unit. An explicit line break supplied by the author wins.
    pending = ""
    prefix = ""
    for item in _RUN.finditer(text):
        word = item.group()
        if word == "\n":
            if pending or prefix:
                yield pending + prefix
            pending = prefix = ""
            yield word
        elif word in "（[【〔「『《〈“‘(":
            prefix += word
        elif pending and word in "，。；：！？、）]】〕」』》〉”’),.!?:;":
            pending = pending.rstrip() + word
        elif word.isspace() and (pending or prefix):
            if prefix:
                prefix += word
            else:
                pending += word
        else:
            if pending:
                yield pending
            pending = prefix + word
            prefix = ""
    if pending or prefix:
        yield pending + prefix


_RANGE_END = re.compile(_NUMBER + r"\s*[–—~至±-]\s*(?P<tail>" + _NUMBER +
                        r"\s*(?:" + _MEASURE + r")?[，。；：！？、）]?)")


def _break_print_run(word, measure, limit):
    """Keep the second value and its unit together on a very narrow page."""
    if word == "\n" or measure(word.rstrip()) <= limit:
        yield word
        return
    span = _RANGE_END.search(word)
    if span:
        # Break after the operator so the uncertainty sign cannot be mistaken
        # for a unary sign. Preserve any attached punctuation on the last line.
        split = span.start('tail')
        yield from _break_print_run(word[:split], measure, limit)
        yield from _break_print_run(word[split:], measure, limit)
        return
    if re.search(r"\S\s+\S", word):
        # Even if the value and unit cannot both fit, retain the unit as a
        # whole token before falling back to individual characters.
        for piece in re.findall(r"\S+\s*", word):
            yield from _break_print_run(piece, measure, limit)
        return
    # Split an overlong identifier only as far as necessary. Avoid separating
    # a final punctuation mark from the last visible glyph.
    core = word.rstrip()
    end = len(core.rstrip("，。；：！？、）]】〕」』》〉”’),.!?:;"))
    if end and end < len(core) and measure(core[end-1:]) <= limit:
        yield from word[:end-1]
        yield word[end-1:]
    else:
        yield from core
        if word[len(core):]:
            yield word[len(core):]


def wrap_measured(text, measure, limit, *, max_lines=None):
    """Wrap figure text using the actual print font, without changing stored fields."""
    lines = [""]
    tokens = _print_tokens(text.replace("\r", "").replace("\t", " "))
    for word in (part for token in tokens for part in _break_print_run(token, measure, limit)):
        if word == "\n":
            lines.append("")
        elif measure((lines[-1] + word).rstrip()) <= limit:
            lines[-1] += word
        elif not word.isspace():
            if lines[-1]:
                lines.append(word)
            else:
                lines[-1] = word
        if max_lines and len(lines) > max_lines:
            return lines[:max_lines-1] + ["…"]
    return [line.rstrip() for line in lines]


SANS = "Crystal Sans SC"
SERIF = "Crystal Serif SC"
FILES = ("CrystalSansSC-Regular.ttf", "CrystalSansSC-SemiBold.ttf",
         "CrystalSansSC-Bold.ttf", "CrystalSerifSC-Regular.ttf", "CrystalSerifSC-Bold.ttf")
NOTICES = ("LICENSE-sans.txt", "LICENSE-serif.txt", "NOTICE.txt")
# Exchanged editable files cannot assume that the recipient installed the
# private application fonts. Keep the SC-specific names before system fonts.
PAPER_STACK = ("Times New Roman, Crystal Serif SC, Source Han Serif SC, Noto Serif SC, SimSun, "
               "Crystal Sans SC, Source Han Sans SC, Noto Sans SC, SimSun-ExtB, Cambria Math, DejaVu Serif, serif")
UI_STACK = ("Crystal Sans SC, Source Han Sans SC, Noto Sans SC, Microsoft YaHei UI, "
            "SimSun-ExtB, Cambria Math, Segoe UI Symbol, Segoe UI, sans-serif")

# Office runs have no CSS list of alternate faces. Use an explicit Windows
# face for U+2B7F7 (absent from Source Han Serif SC) and keep the whole of
# a super/subscript together, including signs such as the one in cm⁻¹.
OFFICE_SERIF = "Source Han Serif SC"
OFFICE_SPECIAL = re.compile(r"𫟷+|[⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎]+")


def office_runs(text):
    """Yield literal text and optional font overrides without changing values."""
    start = 0
    for match in OFFICE_SPECIAL.finditer(text):
        if start < match.start():
            yield text[start:match.start()], None
        yield match[0], "SimSun-ExtB" if match[0][0] == "𫟷" else "Cambria Math"
        start = match.end()
    if start < len(text) or not text:
        yield text[start:], None


@lru_cache(maxsize=64)
def paper_font(size, role="text"):
    """Return a project face without registering it with the OS."""
    import os
    from PIL import ImageFont
    win = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    serif = directory() / FILES[3]
    sans = directory() / FILES[0]
    preferred = {
        "rare": (sans, win / "simsunb.ttf"),
        "math": (win / "cambria.ttc", win / "seguisym.ttf", "DejaVuSerif.ttf"),
        "text": (),
    }
    for face in (*preferred[role], serif, sans, win / "simsun.ttc",
                 win / "msyh.ttc", "DejaVuSerif.ttf"):
        try:
            return ImageFont.truetype(str(face), int(size))
        except OSError:
            continue
    return ImageFont.load_default()


def _raster_runs(text, font):
    for run, override in office_runs(text):
        if override:
            role = "math" if override == "Cambria Math" else "rare"
            yield run, paper_font(font.size, role)
        else:
            yield run, font


def raster_width(draw, text, *, font):
    return sum(draw.textlength(run, font=face) for run, face in _raster_runs(text, font))


def raster_text(draw, xy, text, *, font, fill, anchor="la"):
    """Measure individual runs using the same face as when drawing them."""
    if not OFFICE_SPECIAL.search(text) or "\n" in text or not hasattr(font, "size"):
        return draw.text(xy, text, font=font, fill=fill, anchor=anchor)
    runs = [(run, face, draw.textlength(run, font=face))
            for run, face in _raster_runs(text, font)]
    anchor = anchor or "la"
    x = xy[0] - {"l": 0, "m": .5, "r": 1}[anchor[0]] * sum(r[2] for r in runs)
    # The same anchor can have different baselines in different families.
    # Measure the reference offset on the primary face, then use one baseline.
    baseline = (xy[1] + font.getbbox(text, anchor="l" + anchor[1])[1]
                - font.getbbox(text, anchor="ls")[1])
    for run, face, advance in runs:
        draw.text((x, baseline), run, font=face, fill=fill, anchor="ls")
        x += advance


def directory():
    if getattr(sys, "frozen", False):
        # CrystalDataToolkit/CrystalServer/CrystalServer.exe
        return Path(sys.executable).resolve().parents[1] / "data/flutter_assets/assets/fonts"
    return Path(__file__).resolve().parents[1] / "flutter_ui/assets/fonts"


@lru_cache(maxsize=1)
def _register():
    from matplotlib import font_manager
    root = directory()
    # No network access or installed font names required. The same process
    # can serve a published PDF after drawing a preview with other defaults.
    for filename in FILES:
        font_manager.fontManager.addfont(root / filename)


def plot_families(serif=True):
    # DejaVu supplies Latin and mathematical scripts (⁻, ₂). For Chinese
    # keep Sans after Serif as the fallback for 𫟷, including in bold headings.
    _register()
    return (["DejaVu Serif", SERIF, "DejaVu Sans", SANS] if serif
            else ["DejaVu Sans", SANS, "DejaVu Serif", SERIF])


def print_fonts(serif=True):
    """Keep ambient Matplotlib defaults from substituting Latin-only core fonts."""
    return {"font.family": plot_families(serif), "pdf.fonttype": 42,
            "pdf.use14corefonts": False, "text.parse_math": False, "text.usetex": False}


@lru_cache(maxsize=1)
def tk_family():
    """GDI private fonts last only for the lifetime of the classic UI process."""
    if sys.platform == "win32":
        import ctypes
        add = ctypes.WinDLL("gdi32").AddFontResourceExW
        add.argtypes = (ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_void_p)
        add.restype = ctypes.c_int
        for filename in (FILES[0], FILES[2]):
            if not add(str(directory() / filename), 0x10, None):
                return "Microsoft YaHei UI"
        return SANS
    return "Source Han Sans SC"


def ui_font_asset(url_path):
    """Only expose the three UI faces, never an arbitrary local path."""
    filename = {"/fonts/" + name: name for name in FILES[:3]}.get(url_path)
    if filename is None:
        return None
    path = directory() / filename
    return path if path.is_file() else None


def configure_tk(root):
    from tkinter import font
    family = tk_family()
    for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont",
                 "TkCaptionFont", "TkSmallCaptionFont", "TkTooltipFont", "TkIconFont"):
        if name in font.names(root):
            font.nametofont(name, root=root).configure(family=family)
    return family


def guide_css():
    """Local handbook relative paths for a source checkout and a portable copy."""
    rules = []
    for face in ("Sans", "Serif"):
        for style, weight in (("Regular", 400), ("Bold", 700)):
            filename = f"Crystal{face}SC-{style}.ttf"
            urls = ",".join(f'url("../{root}/assets/fonts/{filename}") format("truetype")'
                            for root in ("data/flutter_assets", "flutter_ui"))
            rules.append(f'@font-face{{font-family:"Crystal {face} SC";font-weight:{weight};'
                         f'font-display:swap;src:{urls}}}')
    return "\n".join(rules)
