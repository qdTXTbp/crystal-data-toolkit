# -*- coding: utf-8 -*-
"""元素表（118 种）：符号、中文名、周期/族、分类、颜色。

颜色策略：
1. 常用元素用 CPK/Jmol 系惯用色（H 白、C 深灰、N 蓝、O 红、Si 青、Al 蓝、Mg 黄…），
   和文献插图对得上；
2. 其余元素按"分类基色 + 依原子序微调明度"，保证同族相近、彼此可分；
3. 全表都有颜色，结构渲染不再有"紫色巨球"这种兜底色。

周期表布局（group 1..18，镧系/锕系单独两行）由 GROUP_LAYOUT 给出。
"""

from __future__ import annotations

# 分类基色（同一类元素共享色相，靠明度区分个体）
CATEGORY_BASE = {
    "碱金属": (214, 130, 60),
    "碱土金属": (222, 176, 60),
    "过渡金属": (110, 140, 175),
    "后过渡金属": (140, 150, 160),
    "类金属": (120, 165, 120),
    "非金属": (90, 170, 120),
    "卤素": (80, 180, 160),
    "稀有气体": (150, 120, 190),
    "镧系": (190, 140, 120),
    "锕系": (170, 120, 140),
}

# 惯用色覆盖（有文献惯例的元素）
OVERRIDES = {
    "H": "#f2f2f2", "He": "#d9ffff", "Li": "#cc80ff", "Be": "#c2ff00",
    "B": "#ffb5b5", "C": "#404040", "N": "#3050f8", "O": "#dc2626",
    "F": "#90e050", "Ne": "#b3e3f5", "Na": "#ab5cf2", "Mg": "#facc15",
    "Al": "#1e40af", "Si": "#00aeef", "P": "#ff8000", "S": "#e6c300",
    "Cl": "#1ff01f", "Ar": "#80d1e3", "K": "#8f40d4", "Ca": "#22c55e",
    "Sc": "#e6e6e6", "Ti": "#bfc2c7", "V": "#a6a6ab", "Cr": "#8a99c7",
    "Mn": "#9c7ac7", "Fe": "#ea580c", "Co": "#f090a0", "Ni": "#50d050",
    "Cu": "#c88033", "Zn": "#7d80b0", "Ga": "#c28f8f", "Ge": "#668f8f",
    "As": "#bd80e3", "Se": "#ffa100", "Br": "#a62929", "Kr": "#5cb8d1",
    "Rb": "#702eb0", "Sr": "#00ff00", "Y": "#94ffff", "Zr": "#10b981",
    "Ag": "#c0c0c0", "I": "#940094", "Xe": "#429eb0", "Cs": "#e6b800",
    "Ba": "#00c900", "La": "#70d4ff", "Ce": "#ffffc7", "Nd": "#c7ffc7",
    "Au": "#ffd123", "Hg": "#b8b8d0", "Pb": "#575961", "Bi": "#9e4fb5",
}

# 周期表主表（第 1–7 周期，group 1..18，空位用 None）
MAIN_TABLE = {
    1: [("H", "氢", "非金属"), None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None, ("He", "氦", "稀有气体")],
    2: [("Li", "锂", "碱金属"), ("Be", "铍", "碱土金属"), None, None, None, None, None, None, None, None, None, None,
        ("B", "硼", "类金属"), ("C", "碳", "非金属"), ("N", "氮", "非金属"), ("O", "氧", "非金属"),
        ("F", "氟", "卤素"), ("Ne", "氖", "稀有气体")],
    3: [("Na", "钠", "碱金属"), ("Mg", "镁", "碱土金属"), None, None, None, None, None, None, None, None, None, None,
        ("Al", "铝", "后过渡金属"), ("Si", "硅", "类金属"), ("P", "磷", "非金属"), ("S", "硫", "非金属"),
        ("Cl", "氯", "卤素"), ("Ar", "氩", "稀有气体")],
    4: [("K", "钾", "碱金属"), ("Ca", "钙", "碱土金属"),
        ("Sc", "钪", "过渡金属"), ("Ti", "钛", "过渡金属"), ("V", "钒", "过渡金属"), ("Cr", "铬", "过渡金属"),
        ("Mn", "锰", "过渡金属"), ("Fe", "铁", "过渡金属"), ("Co", "钴", "过渡金属"), ("Ni", "镍", "过渡金属"),
        ("Cu", "铜", "过渡金属"), ("Zn", "锌", "过渡金属"),
        ("Ga", "镓", "后过渡金属"), ("Ge", "锗", "类金属"), ("As", "砷", "类金属"), ("Se", "硒", "非金属"),
        ("Br", "溴", "卤素"), ("Kr", "氪", "稀有气体")],
    5: [("Rb", "铷", "碱金属"), ("Sr", "锶", "碱土金属"),
        ("Y", "钇", "过渡金属"), ("Zr", "锆", "过渡金属"), ("Nb", "铌", "过渡金属"), ("Mo", "钼", "过渡金属"),
        ("Tc", "锝", "过渡金属"), ("Ru", "钌", "过渡金属"), ("Rh", "铑", "过渡金属"), ("Pd", "钯", "过渡金属"),
        ("Ag", "银", "过渡金属"), ("Cd", "镉", "过渡金属"),
        ("In", "铟", "后过渡金属"), ("Sn", "锡", "后过渡金属"), ("Sb", "锑", "类金属"), ("Te", "碲", "类金属"),
        ("I", "碘", "卤素"), ("Xe", "氙", "稀有气体")],
    6: [("Cs", "铯", "碱金属"), ("Ba", "钡", "碱土金属"),
        ("La", "镧", "镧系"), ("Hf", "铪", "过渡金属"), ("Ta", "钽", "过渡金属"), ("W", "钨", "过渡金属"),
        ("Re", "铼", "过渡金属"), ("Os", "锇", "过渡金属"), ("Ir", "铱", "过渡金属"), ("Pt", "铂", "过渡金属"),
        ("Au", "金", "过渡金属"), ("Hg", "汞", "过渡金属"),
        ("Tl", "铊", "后过渡金属"), ("Pb", "铅", "后过渡金属"), ("Bi", "铋", "后过渡金属"), ("Po", "钋", "类金属"),
        ("At", "砹", "卤素"), ("Rn", "氡", "稀有气体")],
    7: [("Fr", "钫", "碱金属"), ("Ra", "镭", "碱土金属"),
        ("Ac", "锕", "锕系"), ("Rf", "𬬻", "过渡金属"), ("Db", "𬭊", "过渡金属"), ("Sg", "𬭳", "过渡金属"),
        ("Bh", "𬭛", "过渡金属"), ("Hs", "𬭶", "过渡金属"), ("Mt", "鿏", "过渡金属"), ("Ds", "𫟼", "过渡金属"),
        ("Rg", "𬬭", "过渡金属"), ("Cn", "鿔", "过渡金属"),
        ("Nh", "鿭", "后过渡金属"), ("Fl", "𫓧", "后过渡金属"), ("Mc", "镆", "后过渡金属"), ("Lv", "𫟷", "后过渡金属"),
        ("Ts", "鿬", "卤素"), ("Og", "鿫", "稀有气体")],
}

# 镧系（15）与锕系（15）单独两行
LANTHANIDES = [("La", "镧", "镧系"), ("Ce", "铈", "镧系"), ("Pr", "镨", "镧系"), ("Nd", "钕", "镧系"),
               ("Pm", "钷", "镧系"), ("Sm", "钐", "镧系"), ("Eu", "铕", "镧系"), ("Gd", "钆", "镧系"),
               ("Tb", "铽", "镧系"), ("Dy", "镝", "镧系"), ("Ho", "钬", "镧系"), ("Er", "铒", "镧系"),
               ("Tm", "铥", "镧系"), ("Yb", "镱", "镧系"), ("Lu", "镥", "镧系")]
ACTINIDES = [("Ac", "锕", "锕系"), ("Th", "钍", "锕系"), ("Pa", "镤", "锕系"), ("U", "铀", "锕系"),
             ("Np", "镎", "锕系"), ("Pu", "钚", "锕系"), ("Am", "镅", "锕系"), ("Cm", "锔", "锕系"),
             ("Bk", "锫", "锫系"), ("Cf", "锎", "锕系"), ("Es", "锿", "锕系"), ("Fm", "镄", "锕系"),
             ("Md", "钔", "锕系"), ("No", "锘", "锕系"), ("Lr", "铹", "锕系")]


def _hex(rgb):
    return "#%02x%02x%02x" % rgb


def _shade(rgb, t):
    """t>0 提亮，t<0 压暗（0..1 比例）。"""
    if t >= 0:
        return tuple(int(round(c + (255 - c) * t)) for c in rgb)
    return tuple(int(round(c * (1 + t))) for c in rgb)


def _category_color(cat, z):
    base = CATEGORY_BASE.get(cat, (130, 130, 140))
    # 同族元素按原子序做明度抖动，避免整族一个颜色
    step = ((z * 37) % 5 - 2) * 0.055
    return _hex(_shade(base, step))


def build_elements():
    """返回 118 条：{z, symbol, name, period, group, category, color, row}。

    row：'main' 主表 / 'f' 镧锕系单独两行（前端排版用）。
    """
    name_cat = {}
    for period in range(1, 8):
        for cell in MAIN_TABLE[period]:
            if cell:
                name_cat[cell[0]] = (cell[1], cell[2], "main")
    for cell in LANTHANIDES + ACTINIDES:
        name_cat.setdefault(cell[0], (cell[1], cell[2], "f"))

    # 原子序顺序（1..118）
    ORDER = []
    for period in range(1, 8):
        for cell in MAIN_TABLE[period]:
            if cell:
                ORDER.append(cell[0])
    ORDER += [c[0] for c in LANTHANIDES]
    ORDER += [c[0] for c in ACTINIDES]
    # 去重保序：La/Ac 既在主表也在 f 行，只保留主表位置，但原子序仍连续
    seen = set()
    seq = []
    for sym in ORDER:
        if sym in seen:
            continue
        seen.add(sym)
        seq.append(sym)

    # 真正的 118 元素顺序（补上主表没列出的：镧系其余 14 个、锕系其余 14 个）
    full = ["H", "He", "Li", "Be", "B", "C", "N", "O", "F", "Ne",
            "Na", "Mg", "Al", "Si", "P", "S", "Cl", "Ar",
            "K", "Ca", "Sc", "Ti", "V", "Cr", "Mn", "Fe", "Co", "Ni", "Cu", "Zn",
            "Ga", "Ge", "As", "Se", "Br", "Kr",
            "Rb", "Sr", "Y", "Zr", "Nb", "Mo", "Tc", "Ru", "Rh", "Pd", "Ag", "Cd",
            "In", "Sn", "Sb", "Te", "I", "Xe",
            "Cs", "Ba", "La", "Ce", "Pr", "Nd", "Pm", "Sm", "Eu", "Gd", "Tb", "Dy",
            "Ho", "Er", "Tm", "Yb", "Lu",
            "Hf", "Ta", "W", "Re", "Os", "Ir", "Pt", "Au", "Hg",
            "Tl", "Pb", "Bi", "Po", "At", "Rn",
            "Fr", "Ra", "Ac", "Th", "Pa", "U", "Np", "Pu", "Am", "Cm", "Bk", "Cf",
            "Es", "Fm", "Md", "No", "Lr",
            "Rf", "Db", "Sg", "Bh", "Hs", "Mt", "Ds", "Rg", "Cn",
            "Nh", "Fl", "Mc", "Lv", "Ts", "Og"]

    # 主表位置索引
    pos = {}
    for period in range(1, 8):
        for gi, cell in enumerate(MAIN_TABLE[period], start=1):
            if cell:
                pos[cell[0]] = (period, gi, "main")
    f_index = {c[0]: i for i, c in enumerate(LANTHANIDES)}
    f_index.update({c[0]: i for i, c in enumerate(ACTINIDES)})

    lant = {c[0]: i for i, c in enumerate(LANTHANIDES)}
    act = {c[0]: i for i, c in enumerate(ACTINIDES)}

    out = []
    for i, sym in enumerate(full, start=1):
        name, cat, _row = name_cat.get(sym, (sym, "其他", "main"))
        if sym in pos:
            period, group, row = pos[sym]
        elif sym in lant:
            period, group, row = 6, 3, "f"
        else:
            period, group, row = 7, 3, "f"
        fx = lant.get(sym, act.get(sym))
        out.append({"z": i, "symbol": sym, "name": name,
                    "period": period, "group": group, "category": cat,
                    "row": row, "fx": fx,
                    "color": OVERRIDES.get(sym) or _category_color(cat, i)})
    return out


ELEMENTS = build_elements()
BY_SYMBOL = {e["symbol"]: e for e in ELEMENTS}


def color_of(symbol, default="#8c8c99"):
    e = BY_SYMBOL.get(symbol)
    return e["color"] if e else default


def element_info(symbol):
    return BY_SYMBOL.get(symbol)


def polyrender_colors():
    """给 polyrender 用的 {symbol: (r,g,b)} 全表。"""
    out = {}
    for e in ELEMENTS:
        h = e["color"].lstrip("#")
        out[e["symbol"]] = (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
    return out


if __name__ == "__main__":
    print(len(ELEMENTS), "elements")
    for s in ("H", "C", "O", "Si", "Al", "Mg", "Fe", "Cs", "U", "Og"):
        e = BY_SYMBOL[s]
        print(s, e["name"], e["color"], e["category"])
