"""Comparable direct-lattice projections in angstroms, independent of the live viewer."""
from itertools import product
import math

import structurelib as sl
from .analysis import read_structure

DIRECTIONS = ("100", "010", "001", "110", "111")
COLORS = ("#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9", "#444444")
MARKERS = "os^DvP<X>ph*"


def unit(v):
    length = math.hypot(*v)
    if not math.isfinite(length) or length < 1e-10:
        raise ValueError("晶胞参数无法定义投影方向。")
    return tuple(x / length for x in v)


def cross(a, b):
    return tuple(a[i-2]*b[i-1] - a[i-1]*b[i-2] for i in range(3))


def projector(cell, direction):
    # Observer on +[uvw], looking at the cell centre. Vertical = projected c (b for [001]).
    z = unit(sl.to_cart(cell, tuple(map(int, direction))))
    up = sl.to_cart(cell, (0, 1, 0) if direction == "001" else (0, 0, 1))
    x = unit(cross(up, z))
    y = unit(cross(z, x))

    def project(frac):
        p = sl.to_cart(cell, frac)
        return [sum(a*b for a, b in zip(p, axis)) for axis in (x, y, z)]
    return project


def compare(db, primary, options, inputs, record_input):
    items = options["items"]
    direction = options.get("direction", "001")
    palette = options.get("palette", "accessible")
    if direction not in DIRECTIONS or palette not in ("accessible", "element", "mono"):
        raise ValueError("请选择有效的晶向与配色。")
    if not 2 <= len(items) <= 6 or items[0]["id"] != primary["id"]:
        raise ValueError("请选择 2–6 个晶体结构，首项应来自当前样品。")
    if len({v["id"] for v in items}) != len(items):
        raise ValueError("结构不能重复。")
    panels, rows, warnings, sources = [], [], [], []
    radius = 0
    for i, item in enumerate(items):
        source = {k: item[k] for k in ("project", "id")}
        asset = db.asset(source["project"], source["id"])
        if asset["kind"] != "structure":
            raise ValueError("结构对照仅接受 CIF。")
        if i:
            inputs.append(record_input(asset))
        with db.connect() as conn:
            sample = conn.execute("SELECT name FROM projects WHERE id=?", (source["project"],)).fetchone()[0]
        inputs[-1].update(project=source["project"], sample=sample)
        sources.append(source)
        st = read_structure(asset)
        project = projector(st["cell"], direction)
        corners = [project(v) for v in product((-.5, .5), repeat=3)]
        radius = max(radius, *(abs(k) for p in corners for k in p[:2]))
        atoms = []
        for atom in sl.expand(st, merge_disorder=False):
            xyz = project([atom[k] - .5 for k in ("fx", "fy", "fz")])
            atoms.append([*xyz, atom["element"]])
        if not atoms:
            raise ValueError("晶胞没有可投影的原子。")
        panels.append(dict(corners=corners, atoms=sorted(atoms, key=lambda a:a[2])))
        rows.append({"图号":i+1, "样品":sample, "文件":asset["name"], "晶向":f"[{direction}]",
                     "空间群":st["sg_name"], "展开位点数":len(atoms)})
        warnings.extend(f"图 {i+1} · {w}" for w in st.get("warnings", []))
    elements = sorted({a[3] for panel in panels for a in panel["atoms"]})
    if len(elements) > len(MARKERS) and palette != "accessible":
        raise ValueError("超过 12 种元素，标记可能重复，请改用色觉友好配色或拆分对照。")
    if len(elements) > len(MARKERS)*len(COLORS):
        raise ValueError("元素种类过多，请拆分对照。")
    legend = {}
    for i, el in enumerate(elements):
        color = {"mono":"#555555", "accessible":COLORS[i % len(COLORS)],
                 "element":"#%02x%02x%02x" % sl.element_color(el)}[palette]
        legend[el] = [color, MARKERS[i % len(MARKERS)]]
    span = radius * 2.5
    if not math.isfinite(span) or span <= 0:
        raise ValueError("无法确定晶胞尺寸。")
    step = 10**math.floor(math.log10(span/4))
    bar = max(v * step for v in (1, 2, 5) if v * step <= span/4)
    view = dict(panels=panels, legend=legend, span=span, bar=bar, direction=direction)
    summary = (f"从 [{direction}] 正方向看向晶胞中心 · 向上为 {'b' if direction=='001' else 'c'} 轴投影 · "
               f"共同视野 {span:.3f} Å · 标记仅示元素，重叠位点可能遮挡，不代表占位率。")
    return dict(items=sources, direction=direction, palette=palette), dict(
        projection=view, rows=rows, summary=summary, warnings=warnings)


def draw(fig, view, cfg, columns, size, footer):
    from matplotlib.collections import LineCollection
    from matplotlib.lines import Line2D
    span, bar = view["span"], view["bar"]
    styles = view["legend"]
    font = cfg["font"]
    nrows = math.ceil(len(view["panels"]) / columns)
    for i, panel in enumerate(view["panels"]):
        row, col = divmod(i, columns)
        ax = fig.add_axes([(col+.04)/columns, (footer+(nrows-row-1+.04)*size)/(size*nrows+footer),
                           .92/columns, .92*size/(size*nrows+footer)])
        ax.set(xlim=(-span/2, span/2), ylim=(-span/2, span/2), aspect="equal")
        ax.axis("off")
        corners = panel["corners"]
        edges = [[p[:2], corners[j ^ bit][:2]] for j,p in enumerate(corners)
                 for bit in (1,2,4) if not j & bit]
        ax.add_collection(LineCollection(edges, colors="#888888", linewidths=.55))
        # One collection with per-point paths preserves back-to-front occlusion.
        from matplotlib.markers import MarkerStyle
        atoms = panel["atoms"]
        points = ax.scatter([a[0] for a in atoms], [a[1] for a in atoms],
                            s=font**2, c=[styles[a[3]][0] for a in atoms],
                            edgecolors="black", linewidths=.35, zorder=2)
        markers = {el:MarkerStyle(style[1]) for el,style in styles.items()}
        points.set_paths([markers[e].get_path().transformed(markers[e].get_transform())
                          for *_,e in atoms])
        ax.text(.01,.99,f"{i+1}  [{view['direction']}]",transform=ax.transAxes,va="top")
        ax.plot([-.46*span, -.46*span+bar], [-.46*span]*2, color="black", lw=1.2)
        ax.text(-.43*span+bar,-.46*span,f"{bar:g} Å",va="center")
    handles = [Line2D([], [], color=c, marker=m, markeredgecolor="black",
                      markeredgewidth=.35, linestyle="none", label=el)
               for el,(c,m) in styles.items()]
    fig.legend(handles=handles, loc="lower center", frameon=False,
               ncol=min(len(styles), max(1, int(cfg["width"]*2.83/(font*6)))))
