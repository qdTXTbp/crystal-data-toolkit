# -*- coding: utf-8 -*-
"""列表类输出（v4.0 M9）：自动编号、图注清单、BibTeX、数据自检。

为什么单独一个模块：这三类东西都要"编号一致、引用对得上"。
散在界面与报告里各写一份，迟早出现"正文写图 3、图注写图 4"这种事。
"""

import math
import re

__all__ = ["numbered", "FigureRegistry", "bibtex", "data_check", "CheckReport"]


def numbered(items, style="latex", start=1, marker=""):
    """自动编号列表。style: latex / markdown / plain。"""
    rows = [str(x) for x in items]
    if not rows:
        return ""
    lines = []
    if style == "latex":
        lines.append("\\begin{enumerate}")
        for r in rows:
            lines.append("  \\item %s" % r)
        lines.append("\\end{enumerate}")
    elif style in ("markdown", "md"):
        for i, r in enumerate(rows, int(start)):
            lines.append("%d. %s" % (i, r))
    else:
        for i, r in enumerate(rows, int(start)):
            lines.append("%s%d. %s" % (marker, i, r))
    return "\n".join(lines)


class FigureRegistry(object):
    """图注登记表：按加入顺序编号，正文用 key 引用，导出时统一生成清单。"""

    def __init__(self, prefix="图"):
        self.prefix = str(prefix)
        self.items = []
        self._by_key = {}

    def add(self, key, caption, source=""):
        """登记一张图。key 重复会报错——重复的 key 会让正文引用指向错的图。"""
        key = str(key)
        if key in self._by_key:
            raise ValueError("图 key 重复：%s" % key)
        idx = len(self.items) + 1
        item = {"key": key, "number": idx, "caption": str(caption),
                "source": str(source)}
        self.items.append(item)
        self._by_key[key] = item
        return item

    def number_of(self, key):
        if key not in self._by_key:
            raise KeyError("没有登记这张图：%s" % key)
        return self._by_key[key]["number"]

    def ref(self, key, style="latex"):
        """正文引用。LaTeX 用 ~\\ref{fig:key} 的写法，这里给"图 3"这种可读形式。"""
        n = self.number_of(key)
        if style == "latex":
            return "%s~%d" % (self.prefix, n)
        return "%s%d" % (self.prefix, n)

    def to_list(self, style="latex"):
        lines = []
        for it in self.items:
            if style == "latex":
                lines.append("%s%d  %s" % (self.prefix, it["number"], it["caption"]))
            elif style in ("markdown", "md"):
                lines.append("- %s%d  %s" % (self.prefix, it["number"], it["caption"]))
            else:
                lines.append("%s%d. %s" % (self.prefix, it["number"], it["caption"]))
        return "\n".join(lines)

    def to_latex_labels(self):
        """生成 \\label{fig:key} 片段，方便贴到 \\caption 后面。"""
        return "\n".join("\\label{fig:%s}" % it["key"] for it in self.items)


def bibtex(entries):
    """把字典列表写成 BibTeX 条目。

    每个 entry 需要 type / key / 其余字段；缺失必填项直接报错，
    免得生成一个 LaTeX 编译时才炸的 .bib。
    """
    out = []
    for e in entries:
        if not isinstance(e, dict):
            raise ValueError("BibTeX 条目必须是字典")
        typ = str(e.get("type") or "").strip().lower()
        key = str(e.get("key") or "").strip()
        if not typ or not key:
            raise ValueError("BibTeX 条目缺少 type 或 key：%r" % (e,))
        fields = []
        for k, v in e.items():
            if k in ("type", "key"):
                continue
            if v is None or str(v).strip() == "":
                continue
            fields.append("  %s = {%s}," % (str(k), str(v).strip()))
        out.append("@%s{%s,\n%s\n}" % (typ, key, "\n".join(fields)))
    return "\n\n".join(out) + ("\n" if out else "")


class CheckReport(object):
    """数据自检结果。问题按严重度排序：error 必须先处理。"""

    def __init__(self):
        self.issues = []

    def add(self, level, kind, detail):
        self.issues.append({"level": level, "kind": kind, "detail": detail})

    def ok(self):
        return not any(i["level"] == "error" for i in self.issues)

    def summary(self):
        n_err = sum(1 for i in self.issues if i["level"] == "error")
        n_warn = sum(1 for i in self.issues if i["level"] == "warn")
        if not self.issues:
            return "数据自检通过"
        return "数据自检：%d 个错误，%d 个提醒" % (n_err, n_warn)

    def to_text(self):
        if not self.issues:
            return self.summary()
        lines = [self.summary()]
        for i in self.issues:
            lines.append("  [%s] %s：%s" % (i["level"].upper(), i["kind"], i["detail"]))
        return "\n".join(lines)


def data_check(xs, ys, spike_sigma=8.0, saturation_ratio=0.999,
               duplicate_tol=1e-9):
    """数据自检：NaN/Inf、重复 x、尖刺、饱和、单调性。

    这些都是"画出来看不出来、算出来全错"的问题，必须在进分析前拦下。
    """
    rep = CheckReport()
    n = min(len(xs), len(ys))
    if n == 0:
        rep.add("error", "空数据", "没有任何点")
        return rep
    if len(xs) != len(ys):
        rep.add("error", "长度不一致", "x=%d，y=%d" % (len(xs), len(ys)))

    bad_x = [i for i in range(n) if not _finite(xs[i])]
    bad_y = [i for i in range(n) if not _finite(ys[i])]
    if bad_x:
        rep.add("error", "x 含 NaN/Inf", "%d 个（首个下标 %d）" % (len(bad_x), bad_x[0]))
    if bad_y:
        rep.add("error", "y 含 NaN/Inf", "%d 个（首个下标 %d）" % (len(bad_y), bad_y[0]))
    if bad_x or bad_y:
        return rep

    vals = [float(v) for v in ys[:n]]
    fxs = [float(v) for v in xs[:n]]

    # 重复 x：热图/拟合都会因此出怪结果
    dups = 0
    for i in range(1, n):
        if abs(fxs[i] - fxs[i - 1]) <= duplicate_tol:
            dups += 1
    if dups:
        rep.add("warn", "重复 x 值", "%d 处相邻点 x 相同" % dups)

    # 尖刺：与相邻两点的中位数差超过 spike_sigma 倍噪声
    diffs = [vals[i + 1] - vals[i] for i in range(n - 1)]
    if len(diffs) > 4:
        med = sorted(abs(d) for d in diffs)[len(diffs) // 2] or 1e-12
        spikes = []
        for i in range(2, n - 2):
            nb = sorted([vals[i - 2], vals[i - 1], vals[i + 1], vals[i + 2]])
            local = 0.5 * (nb[1] + nb[2])
            if abs(vals[i] - local) > spike_sigma * med * 3.0:
                spikes.append(i)
        if spikes:
            rep.add("warn", "可能的尖刺/宇宙射线", "%d 处（首个下标 %d）" % (len(spikes), spikes[0]))

    # 饱和：大量点贴在同一极值上，多半是探测器过曝
    top = max(vals)
    if top > 0:
        at_top = sum(1 for v in vals if v >= top * saturation_ratio)
        if at_top >= max(3, int(0.02 * n)):
            rep.add("warn", "可能的饱和", "%d 个点贴在最大值 %.4g 上" % (at_top, top))

    # 单调性（只提醒，不算错：有些谱本来就是来回扫的）
    inc = all(fxs[i] <= fxs[i + 1] for i in range(n - 1))
    dec = all(fxs[i] >= fxs[i + 1] for i in range(n - 1))
    if not inc and not dec:
        rep.add("warn", "x 轴不单调", "既非递增也非递减（可能重复扫或点乱序）")
    return rep


def _finite(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return False
    return not (math.isnan(f) or math.isinf(f))
