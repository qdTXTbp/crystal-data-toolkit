"""Comparable direct-lattice projections in angstroms, independent of the live viewer."""
from itertools import product
import math

import structurelib as sl
from .analysis import read_structure
from . import crystal_camera as camera, crystal_warnings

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


def _frame(cell, direction):
    # Observer on +[uvw], looking at the cell centre. Vertical = projected c (b for [001]).
    uvw = camera.direction(direction)
    z = unit(sl.to_cart(cell, tuple(uvw)))
    up = sl.to_cart(cell, (0, 1, 0) if not any(uvw[:2]) else (0, 0, 1))
    x = unit(cross(up, z))
    y = unit(cross(z, x))
    return x, y, z


def projector(cell, direction):
    x, y, z = _frame(cell, direction)

    def project(frac):
        p = sl.to_cart(cell, frac)
        return [sum(a*b for a, b in zip(p, axis)) for axis in (x, y, z)]
    return project


def workspace_pose(cell, view):
    """Compose the [uvw] basis and relative camera into the 3D studio frame.

    The publication editor reopens the projection itself (fixed Å span). For
    legacy studio clients retain the same orientation, including exact axial
    views, and carry the zoom factor into the studio's bounding-sphere framing.
    """
    basis = _frame(cell, view["direction"])
    pose = camera.validate(view.get("camera", {}))
    rotate = camera.rotation(pose)
    rows = list(zip(*(rotate(col) for col in zip(*basis))))
    cp = math.hypot(rows[2][0], rows[2][2])
    pitch = math.atan2(rows[2][1], cp)
    if cp < 1e-12:
        yaw = 0.
        roll = math.atan2(rows[1][0], rows[0][0])
    else:
        yaw = math.atan2(-rows[2][0], rows[2][2])
        roll = math.atan2(-rows[0][1], rows[1][1])
    return dict(yaw=yaw, pitch=pitch, roll=roll, zoom=max(.25, pose["zoom"]), pan_x=0., pan_y=0.)


def compare(db, primary, options, inputs, record_input, *, single=False):
    items = options.get("items")
    if single:
        items = [dict(id=primary["id"],project=primary["project"])]
    if (not isinstance(items,list) or not (1 if single else 2) <= len(items) <= 6 or
            any(not isinstance(v,dict) or not all(isinstance(v.get(k),str) for k in ("project","id"))
                for v in items) or items[0]["id"]!=primary["id"] or items[0]["project"]!=primary["project"]):
        raise ValueError("请选择 2–6 个晶体结构，首项应来自当前样品。")
    uvw = camera.direction(options.get("direction", "001"))
    direction = camera.label(uvw)
    pose = camera.validate(options.get("camera", {}))
    palette = options.get("palette", "accessible")
    if palette not in ("accessible", "element", "mono"):
        raise ValueError("请选择有效的晶向与配色。")
    if len({v["id"] for v in items}) != len(items):
        raise ValueError("结构不能重复。")
    compare_sites = options.get("compare_sites", False)
    if type(compare_sites) is not bool or (single and compare_sites):
        raise ValueError("请在多份 CIF 对照中确认晶轴、原点、设置和位点对应关系。")
    structures = []
    panels, rows, warnings, sources = [], [], [], []
    cif_codes = []
    radius = 0
    base = None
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
        if compare_sites:
            structures.append(st)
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
        cell=st["cell"]
        volume=sl.cell_volume(cell)
        if base is None:
            base=(cell,volume,{v[3] for v in atoms})
        rows[-1].update({"体积 (Å³)":volume,"相对首图 ΔV (%)":100*(volume/base[1]-1),
                         "新增元素":" ".join(sorted({v[3] for v in atoms}-base[2])),
                         "缺少元素":" ".join(sorted(base[2]-{v[3] for v in atoms}))})
        for axis,value,reference in zip("abcαβγ",cell,base[0]):
            unit="Å" if axis in "abc" else "°"
            rows[-1][f"{axis} ({unit})"]=value
            rows[-1][f"Δ{axis} ({unit})"]=value-reference
        cif_codes.append(list(st.get("warnings", [])))
        warnings.extend(f"图 {i+1} · {w}" for w in crystal_warnings.messages(st))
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
    span = radius * 2.5 / pose["zoom"]
    if not math.isfinite(span) or span <= 0:
        raise ValueError("无法确定晶胞尺寸。")
    step = 10**math.floor(math.log10(span/4))
    bar = max(v * step for v in (1, 2, 5) if v * step <= span/4)
    # Equal-depth markers retain their original panel order, as in the
    # stable sort in camera.orient. Old saved previews keep their renderer.
    view = dict(panels=panels, legend=legend, span=span, bar=bar, direction=direction,
                depth_order="panel-index")
    params = dict(direction=direction, palette=palette)
    if not single:
        params["items"] = sources
        warnings.append("差值以首图的原始晶胞设置为准。未自动变换晶轴、原点或常规胞，比较前请核对设置。")
    else:
        rows[0] = {k:v for k,v in rows[0].items() if "Δ" not in k and k not in ("新增元素","缺少元素")}
    up = "b" if not any(uvw[:2]) else "c"
    orientation = f"从 [{direction}] 正方向看向晶胞中心 · 向上为 {up} 轴投影"
    if "camera" in options:
        view["camera"] = params["camera"] = pose
        rotate = camera.rotation(pose)
        cropped = []
        for i,(panel,row) in enumerate(zip(panels, rows), 1):
            row["起始晶向"] = row.pop("晶向")
            row.update({"绕 Y (°)":pose["yaw"], "绕 X (°)":pose["pitch"],
                        "绕 Z (°)":pose["roll"], "视野 (Å)":span})
            if any(abs(t)>span/2 for p in panel["corners"] for t in rotate(p)[:2]):
                cropped.append(str(i))
        if cropped:
            warnings.append("视野裁切晶胞边界 · 图 " + "、".join(cropped) + "。如需完整晶胞，请使用适配全部。")
        orientation = (f"初始{orientation} · 依次绕视图固定轴 Y {pose['yaw']:.6g}°、"
                       f"X {pose['pitch']:.6g}°、Z {pose['roll']:.6g}°")
    summary = (f"{orientation} · 共同视野 {span:.3f} Å · "
               "标记仅示元素，重叠位点可能遮挡，不代表占位率。")
    data = dict(projection=view, rows=rows, summary=summary, warnings=warnings,
                cif_warning_codes=cif_codes)
    if compare_sites:
        from . import site_differences
        params["compare_sites"] = True
        data["site_differences"] = site_differences.compare(structures, rows, warnings)
        rows[0].update({"匹配位点数":None, "未匹配数":None, "位移 RMS (Å)":None, "最大位移 (Å)":None})
        data["summary"] += " 位点差异以图 1 为基准。"
    return params, data


def projected_sites(view):
    """Keep the base panel index stable even when the back-to-front order changes."""
    rotate = camera.rotation(camera.validate(view.get("camera", {})))
    for index, panel in enumerate(view["panels"], 1):
        for number, atom in enumerate(panel["atoms"], 1):
            x,y,z = rotate(atom)
            yield {"图号":index, "原投影序号":number, "元素":atom[3],
                   "视图 X (Å)":x, "视图 Y (Å)":y, "深度 (Å)":z,
                   "中心在视野内": "是" if max(abs(x),abs(y)) <= view["span"]/2 else "否"}


def draw(fig, view, cfg, columns, size, footer):
    from matplotlib.collections import LineCollection
    from matplotlib.lines import Line2D
    span, bar = view["span"], view["bar"]
    styles = view["legend"]
    if cfg.get("mono"):
        if len(styles)>len(MARKERS):
            raise ValueError("黑白符号最多区分 12 种元素，请拆分对照或使用颜色。")
        styles = {el:("#555555", style[1]) for el, style in styles.items()}
    font = cfg["font"]
    nrows = math.ceil(len(view["panels"]) / columns)
    for i, panel in enumerate(view["panels"]):
        row, col = divmod(i, columns)
        ax = fig.add_axes([(col+.04)/columns, (footer+(nrows-row-1+.04)*size)/(size*nrows+footer),
                           .92/columns, .92*size/(size*nrows+footer)])
        ax.set(xlim=(-span/2, span/2), ylim=(-span/2, span/2), aspect="equal")
        ax.axis("off")
        panel = camera.orient(panel, view.get("camera"))
        corners = panel["corners"]
        edges = [[p[:2], corners[j ^ bit][:2]] for j,p in enumerate(corners)
                 for bit in (1,2,4) if not j & bit]
        ax.add_collection(LineCollection(edges, colors="#888888", linewidths=.55*cfg.get("line", 1)))
        # One collection with per-point paths preserves back-to-front occlusion.
        from matplotlib.markers import MarkerStyle
        atoms = panel["atoms"]
        points = ax.scatter([a[0] for a in atoms], [a[1] for a in atoms],
                            s=font**2, c=[styles[a[3]][0] for a in atoms],
                            edgecolors="black", linewidths=.35, zorder=2)
        markers = {el:MarkerStyle(style[1]) for el,style in styles.items()}
        points.set_paths([markers[e].get_path().transformed(markers[e].get_transform())
                          for *_,e in atoms])
        pose = view.get("camera", {})
        turns = [f"{axis} {pose[key]:.6g}°" for axis, key in zip("YXZ", ("yaw", "pitch", "roll"))
                 if pose.get(key)]
        title = f"{i+1}  " + ("rot." if turns else f"[{view['direction']}]")
        # Do not label a rotated view with its initial [uvw]. Preserve the
        # full angles in the table even when a small panel only fits "rot.".
        if turns and size >= 100 and cfg["font"] <= 10:
            title += "  " + "  ".join(turns)
        ax.text(.01,.99,title,transform=ax.transAxes,va="top")
        ax.plot([-.46*span, -.46*span+bar], [-.46*span]*2, color="black", lw=1.2)
        ax.text(-.43*span+bar,-.46*span,f"{bar:g} Å",va="center")
    if not cfg.get("legend",True):
        return
    handles = [Line2D([], [], color=c, marker=m, markeredgecolor="black",
                      markeredgewidth=.35, linestyle="none", label=el)
               for el,(c,m) in styles.items()]
    fig.legend(handles=handles, loc="lower center", frameon=False,
               ncol=min(len(styles), max(1, int(cfg["width"]*2.83/(font*6)))))
