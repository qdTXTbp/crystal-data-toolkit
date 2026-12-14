# -*- coding: utf-8 -*-
"""界面语言与中英对照表。

界面文案全部以中文原文为键，英文译文在 i18n_data.RAW 里；T() 按当前语言查表，
查不到就原样返回并记进 _I18N_MISS（自测用）。

这里是**唯一**的语言状态。GUI 侧的 set_ui_lang() 只负责“应用 + 落盘”，
状态本身由 set_lang() 维护，所以命令行、Web 后端、core 各模块看到的语言总是一致的。
"""
import re

from .i18n_data import RAW as _I18N_RAW

_UI_LANG = ["zh"]

_I18N = [None]

_I18N_MISS = set()

def ui_lang():
    return _UI_LANG[0]

def _sp():
    """拼接两句话时用：英文需要空格，中文直接连写。"""
    return " " if _UI_LANG[0] == "en" else ""

def _unescape(text):
    """把表里的 \\n \\t \\\\ 还原成真实字符。"""
    out = []
    i = 0
    while i < len(text):
        ch = text[i]
        if ch == "\\" and i + 1 < len(text):
            nxt = text[i + 1]
            if nxt == "n":
                out.append("\n")
                i += 2
                continue
            if nxt == "t":
                out.append("\t")
                i += 2
                continue
            if nxt == "\\":
                out.append("\\")
                i += 2
                continue
        out.append(ch)
        i += 1
    return "".join(out)

def _parse_i18n(raw):
    """解析 `中文||English` 表；表内用 \\n 表示换行，\\| 表示竖线。

    日志类文案带前导空格（对齐用），所以不做 strip；同时登记去空格版本，
    这样写了空格或没写空格都能命中。
    """
    table = {}
    for line in raw.splitlines():
        if not line or line.lstrip().startswith("#") or "||" not in line:
            continue
        cn, _, en = line.partition("||")
        cn = _unescape(cn.replace("\\|", "|"))
        en = _unescape(en.replace("\\|", "|"))
        if not cn.strip() or not en.strip():
            continue
        table[cn] = en
        if cn != cn.strip():
            table.setdefault(cn.strip(), en)
    return table

def i18n_table():
    if _I18N[0] is None:
        _I18N[0] = _parse_i18n(_I18N_RAW)
    return _I18N[0]

_SPEC_RE = re.compile(r"%[-#0 +]?[\d*]*(?:\.\d+)?[hlL]?[diouxXeEfFgGcrsa%]")

_I18N_TMPL = [None]

def _template_regex(cn):
    """把带占位符的中文模板编译成正则（占位符变成捕获组）。"""
    out = []
    pos = 0
    for m in _SPEC_RE.finditer(cn):
        out.append(re.escape(cn[pos:m.start()]))
        out.append("%" if m.group(0) == "%%" else "(.*?)")
        pos = m.end()
    out.append(re.escape(cn[pos:]))
    return "".join(out)

def _fill_template(en, values):
    """把捕获到的实际值填回英文模板。"""
    out = []
    pos = 0
    values = list(values)
    idx = 0
    for m in _SPEC_RE.finditer(en):
        out.append(en[pos:m.start()])
        if m.group(0) == "%%":
            out.append("%")
        else:
            out.append(values[idx] if idx < len(values) else "")
            idx += 1
        pos = m.end()
    out.append(en[pos:])
    return "".join(out)

def i18n_templates():
    """模板回退翻译表：用于已经格式化好的字符串（如先赋值模板再拼接输出）。"""
    if _I18N_TMPL[0] is None:
        pats = []
        for cn, en in i18n_table().items():
            if "%" not in cn:
                continue
            try:
                pats.append((re.compile("^" + _template_regex(cn) + "$"), cn, en))
            except re.error:
                continue
        _I18N_TMPL[0] = pats
    return _I18N_TMPL[0]

def T(text):
    """把中文界面文案翻成当前语言；未收录的文案原样返回（并记下来便于查漏）。

    先查精确表；查不到再按“模板”匹配一次，这样先格式化再输出的文案
    （例如先拼好 "已下载，索引 639 条" 再打印）也能翻译。
    """
    if not text or _UI_LANG[0] == "zh":
        return text
    if not any("\u4e00" <= ch <= "\u9fff" for ch in text):
        return text
    table = i18n_table()
    hit = table.get(text)
    if hit is None:
        stripped = text.strip()
        if stripped != text:
            hit = table.get(stripped)
            if hit is not None and text.startswith(" "):
                pad = len(text) - len(text.lstrip(" "))
                hit = " " * pad + hit
    if hit is None:
        for rx, cn, en in i18n_templates():
            m = rx.match(text)
            if m:
                return _fill_template(en, m.groups())
    if hit is None:
        _I18N_MISS.add(text)
        return text
    return hit

def i18n_missing():
    """英文模式下没找到译文的中文文案（自测用）。"""
    return sorted(_I18N_MISS)


def set_lang(code):
    """只改状态，不碰界面、不落盘。"""
    code = "en" if str(code).lower().startswith("en") else "zh"
    _UI_LANG[0] = code
    return code


def reset_cache():
    """词表改了（或测试要重载）时清掉解析缓存。"""
    _I18N[0] = None
    _I18N_TMPL[0] = None
    _I18N_MISS.clear()
