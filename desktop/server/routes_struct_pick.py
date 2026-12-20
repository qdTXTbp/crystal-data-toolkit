# -*- coding: utf-8 -*-
"""/api/structure/pick —— 结构编辑：点选、改元素、移动、增删、超胞、撤销。

设计要点（与原版 Tkinter 编辑器一致，但放在后端做，界面只管点）：
  · 编辑的是 STATE["edit_model"] 里的一份工作副本，不动原始 CIF；
  · 每次改动前把模型压进 STATE["edit_undo"]，所以撤销是可靠的；
  · 返回新的结构 PNG（供界面直接显示）+ 概要信息（原子数/公式/已选）。

几何坐标用分数坐标（与 CIF 一致），屏幕点选由前端把点击换算成原子序号，
也可以直接用 /api/structure/pick?x=&y=&w=&h= 让后端算——两套都支持。
"""

import copy
import math

__all__ = ["pick", "edit", "undo", "redo", "reset", "export", "ROUTES"]

try:
    import structurelib
except Exception:      # noqa: BLE001
    structurelib = None
try:
    import structedit
except Exception:      # noqa: BLE001
    structedit = None

from .core import STATE, cif_path


def _model():
    if structurelib is None or structedit is None:
        raise RuntimeError("结构引擎不可用")
    if STATE.get("edit_model") is None:
        p = cif_path()
        if not p:
            raise RuntimeError("还没有 CIF")
        st = structurelib.parse_structure(p)
        model = structurelib.build_model(st)
        # Keep exactly the parsed source of this view for unedited powder calculations.
        model["_powder_source"] = st
        model["source_formula"] = st.get("formula_sum") or ""
        STATE["edit_model"] = model
        STATE["edit_undo"] = []
        STATE["edit_redo"] = []
    return STATE["edit_model"]


def _push():
    m = _model()
    STATE.setdefault("edit_undo", []).append(copy.deepcopy(m))
    if len(STATE["edit_undo"]) > 60:
        STATE["edit_undo"].pop(0)
    STATE.setdefault("edit_redo", []).clear()


def _summary():
    m = _model()
    s = structedit.summary(m)
    return {"atoms": s["atoms"], "bonds": s["bonds"],
            "formula": s.get("formula") or "", "volume": round(s.get("volume", 0.0), 2)}


def _png_bytes(model, w, h):
    import io
    import os
    import tempfile

    from PIL import Image
    fd, tmp = tempfile.mkstemp(suffix=".png")
    os.close(fd)
    out = structurelib.render_structure(tmp, model,
                                        opts={"width": w, "height": h,
                                              "supersample": 1},
                                        return_geometry=True)
    geo = None
    if isinstance(out, tuple):
        img, geo = out
    else:
        img, geo = None, None
    with open(tmp, "rb") as fh:
        data = fh.read()
    os.remove(tmp)
    return data, geo


import base64


def _react(w, h):
    """改动后统一返回：PNG + 概要 + 选中信息。"""
    model = _model()
    data, geo = _png_bytes(model, w, h)
    return {"png_b64": base64.b64encode(data).decode("ascii"),
            "width": w, "height": h,
            "summary": _summary(),
            "can_undo": bool(STATE.get("edit_undo")),
            "can_redo": bool(STATE.get("edit_redo"))}


def _int(q, key, default):
    try:
        return int(float(q.get(key, [default])[0]))
    except Exception:      # noqa: BLE001
        return default


def pick(q):
    """点选：按屏幕坐标找最近的原子（取最靠前的）。"""
    import structurelib as SL
    from .structure_display import atom_details, check_view
    if "index" in q:
        model = _model()
        check_view(model, q)
        return atom_details(model, _int(q, "index", -1))
    w = _int(q, "w", 900)
    h = _int(q, "h", 700)
    x = float(q.get("x", ["0"])[0])
    y = float(q.get("y", ["0"])[0])
    model = _model()
    data, geo = _png_bytes(model, w, h)
    atoms = (geo or {}).get("atoms") or []
    hit = SL.pick_atom(atoms, x, y)
    out = _react(w, h)
    out["index"] = hit["index"] if hit else None
    out["element"] = hit.get("element") if hit else None
    if hit:
        out.update(atom_details(model, hit["index"]))
    return out


def edit(body):
    """edit(body) —— op: set_element / move / delete / add / supercell。"""
    body = body or {}
    op = str(body.get("op") or "")
    model = _model()
    _push()
    w = int(body.get("w") or 900)
    h = int(body.get("h") or 700)
    try:
        if op == "set_element":
            STATE["edit_model"] = structedit.set_element(
                model, int(body["index"]), str(body["element"]))
        elif op == "move":
            STATE["edit_model"] = structedit.move_atom(
                model, int(body["index"]),
                (float(body["x"]), float(body["y"]), float(body["z"])))
        elif op == "delete":
            STATE["edit_model"] = structedit.delete_atom(model, int(body["index"]))
        elif op == "add":
            STATE["edit_model"] = structedit.add_atom(
                model, str(body.get("element") or "Si"),
                (float(body.get("x") or 0), float(body.get("y") or 0),
                 float(body.get("z") or 0)))
        elif op == "supercell":
            rep = (max(1, min(4, int(body.get("a") or 1))),
                   max(1, min(4, int(body.get("b") or 1))),
                   max(1, min(4, int(body.get("c") or 1))))
            STATE["edit_model"] = structedit.supercell(model, rep)
        elif op == "rebond":
            bonds, _s = structedit.recompute_bonds(model)
            model["bonds"] = bonds
            STATE["edit_model"] = model
        else:
            raise ValueError("不认识的编辑操作：%s" % op)
    except Exception:
        STATE.setdefault("edit_undo", []).pop()
        raise
    return _react(w, h)


def undo(_body=None):
    und = STATE.get("edit_undo") or []
    if not und:
        raise ValueError("没有可撤销的操作")
    STATE.setdefault("edit_redo", []).append(copy.deepcopy(_model()))
    STATE["edit_model"] = und.pop()
    STATE["edit_series"] = True
    return _react(900, 700)


def redo(_body=None):
    red = STATE.get("edit_redo") or []
    if not red:
        raise ValueError("没有可重做的操作")
    STATE.setdefault("edit_undo", []).append(copy.deepcopy(_model()))
    STATE["edit_model"] = red.pop()
    return _react(900, 700)


def reset(_body=None):
    STATE["edit_model"] = None
    STATE["edit_undo"] = []
    STATE["edit_redo"] = []
    return _react(900, 700)


def export(q):
    """CIF / HTML：保存文件或返回内容供前端使用。"""
    model = _model()
    fmt = str(q.get("fmt", ["cif"])[0]).lower()
    name = str(q.get("name", ["edited"])[0])
    save = str(q.get("save", ["0"])[0]) in ("1", "true", "yes")
    if save:
        import os
        from .export_destination import export_target
        try:
            import jws2csv as _J
            _root = _J.data_root(create=False)
        except Exception:      # noqa: BLE001
            _root = os.getcwd()
        out_dir = os.path.join(_root, "导出")
        if fmt not in ("cif", "html"):
            raise ValueError("不支持的格式：%s" % fmt)
        with export_target(out_dir, name + "." + fmt) as (temporary, final):
            if fmt == "cif":
                temporary.write_text(structedit.to_cif(model, name=name), encoding="utf-8", newline="")
            else:
                import html3d
                html3d.write_html(str(temporary), model, title=name)
        return {"saved": str(final)}

    if fmt == "cif":
        return {"filename": name + ".cif",
                "text": structedit.to_cif(model, name=name)}
    if fmt == "html":
        import html3d
        import tempfile
        import os
        fd, tmp = tempfile.mkstemp(suffix=".html")
        os.close(fd)
        html3d.write_html(tmp, model, title=name)
        with open(tmp, encoding="utf-8") as fh:
            text = fh.read()
        os.remove(tmp)
        return {"filename": name + ".html", "text": text}
    raise ValueError("不支持的格式：%s" % fmt)




def reindex(_body=None):
    """按磁盘上的 CIF 重建结构库索引。

    索引是增量写的，早期版本把 data_global 当矿物名记进去；重建一次可修好，
    不动 CIF 本身。Tkinter 版结构页有这条入口，Flutter 版之前没有。
    """
    try:
        import structure_import as SI
    except Exception as exc:      # noqa: BLE001
        raise RuntimeError("structure_import 不可用：%s" % exc)
    try:
        import jws2csv as _J
        SI.configure(_J.data_root)
    except Exception:      # noqa: BLE001
        pass
    rep = SI.rebuild_index()
    return {"ok": bool(rep.get("ok")), "count": int(rep.get("count", 0))}


ROUTES = {
    ("GET", "/api/structure/pick"): pick,
    ("POST", "/api/structure/edit"): edit,
    ("POST", "/api/structure/undo"): undo,
    ("POST", "/api/structure/redo"): redo,
    ("POST", "/api/structure/reset"): reset,
    ("GET", "/api/structure/export"): export,
    ("POST", "/api/structure/reindex"): reindex,
}
