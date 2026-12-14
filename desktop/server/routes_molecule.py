# -*- coding: utf-8 -*-
"""/api/molecule —— SMILES → 2D 结构式 / 3D 球棍（PNG）。

后端引擎顺序：RDKit（精确）→ pysmiles（随 vendor/ 分发，兜底）。
两者都在包里，所以"打开即用"：不需要用户 pip install 任何东西。
"""

import base64
import os
import tempfile

__all__ = ["molecule", "ROUTES"]


def _style(q):
    s = str(q.get("style", ["2d"])[0]).lower()
    return s if s in ("2d", "3d") else "2d"


def molecule(q):
    smiles = str(q.get("smiles", [""])[0]).strip()
    if not smiles:
        raise ValueError("缺少 smiles 参数")
    try:
        import cheminfo
        import mollib
    except Exception as exc:      # noqa: BLE001
        raise ValueError("化学引擎不可用：%s" % exc)

    mol = cheminfo.from_smiles(smiles)
    tmp = os.path.join(tempfile.gettempdir(), "molecule_api.png")
    if _style(q) == "3d":
        svg = mollib.molecule_3d_svg(mol, width_mm=110, height_mm=95, style="ball")
        import svgpreview
        svgpreview.render(svg, tmp, scale=2)
    else:
        try:
            mollib.molecule_png(mol, tmp)       # RDKit Cairo
        except Exception:      # noqa: BLE001
            svg = mollib.molecule_svg(mol)
            import svgpreview
            svgpreview.render(svg, tmp, scale=2)

    fmt = str(q.get("fmt", ["png"])[0]).lower()
    if fmt == "svg":
        # 矢量版：贴进论文/报告不糊（PNG 只有位图）
        svg_text = mollib.molecule_3d_svg(mol, width_mm=110, height_mm=95, style="ball")             if _style(q) == "3d" else mollib.molecule_svg(mol)
        if str(q.get("save", ["0"])[0]) in ("1", "true", "yes"):
            try:
                import jws2csv as _J
                root = _J.data_root()
            except Exception:      # noqa: BLE001
                root = os.getcwd()
            out_dir = os.path.join(root, "导出")
            os.makedirs(out_dir, exist_ok=True)
            name = str(q.get("name", ["molecule"])[0]) or "molecule"
            dst = os.path.join(out_dir, name + ".svg")
            with open(dst, "w", encoding="utf-8", newline="") as fh:
                fh.write(svg_text)
            return {"saved": dst, "fmt": "svg", "formula": mol.formula()}
        return {"svg": svg_text, "fmt": "svg", "formula": mol.formula(),
                "mw": round(mol.molecular_weight(), 2)}

    if str(q.get("save", ["0"])[0]) in ("1", "true", "yes"):
        try:
            import jws2csv as _J
            root = _J.data_root()
        except Exception:      # noqa: BLE001
            root = os.getcwd()
        out_dir = os.path.join(root, "导出")
        os.makedirs(out_dir, exist_ok=True)
        name = str(q.get("name", ["molecule"])[0]) or "molecule"
        dst = os.path.join(out_dir, name + ".png")
        with open(tmp, "rb") as fh, open(dst, "wb") as out:
            out.write(fh.read())
        try:
            os.remove(tmp)
        except Exception:      # noqa: BLE001
            pass
        mol_meta = {"saved": dst, "formula": mol.formula(),
                    "mw": round(mol.molecular_weight(), 2)}
        return mol_meta

    with open(tmp, "rb") as fh:
        data = fh.read()
    from PIL import Image
    import io
    with Image.open(io.BytesIO(data)) as im:
        size = im.size
    # 分子式用 RDKit 算（会把隐式氢补上）；拿不到再退回 mollib 的显式原子统计
    formula = None
    try:
        from rdkit import Chem
        from rdkit.Chem import rdMolDescriptors
        rd = Chem.MolFromSmiles(smiles)
        if rd is not None:
            formula = rdMolDescriptors.CalcMolFormula(rd)
    except Exception:      # noqa: BLE001
        formula = None

    return {"png_b64": base64.b64encode(data).decode("ascii"),
            "width": size[0], "height": size[1],
            "smiles": smiles, "formula": formula or mol.formula(),
            "mw": round(mol.molecular_weight(), 2),
            "atoms": len(mol.atoms), "bonds": len(mol.bonds)}


_COV = {"H": 0.31, "C": 0.76, "N": 0.71, "O": 0.66, "F": 0.57, "P": 1.07,
        "S": 1.05, "Cl": 1.02, "Br": 1.20, "I": 1.39, "B": 0.84, "Si": 1.11}


def molecule_geometry(q):
    """SMILES -> 可交互的三维几何（前端用 Struct3View 旋转/测量）。

    对照 chemistry.ink/mol：那边用 WebGL 渲染并支持测距/键角/扭转角；
    这里把同样的坐标与键表交给本地渲染层，不依赖浏览器。
    """
    smiles = str(q.get("smiles", [""])[0]).strip()
    if not smiles:
        raise ValueError("缺少 smiles 参数")
    import cheminfo
    import elements as E
    import polyrender as P

    # embed3d=True：给的是 ETKDG 生成并 MMFF 优化的三维构象，
    # 不是把二维图摊平（z 全 0 时旋转起来会像纸片）。
    mol = cheminfo.from_smiles(smiles, embed3d=True)
    atoms = []
    for a in mol.atoms:
        el = a["element"]
        r = P._ball_radius(_COV.get(el, 0.9))
        atoms.append({"element": el,
                      "x": round(a["x"], 4), "y": round(a["y"], 4), "z": round(a["z"], 4),
                      "r": r, "color": E.color_of(el), "charge": a.get("charge", 0)})
    bonds = [{"i": b["i"], "j": b["j"], "order": b.get("order", 1)} for b in mol.bonds]
    charge = sum(a.get("charge", 0) for a in mol.atoms)
    return {"smiles": smiles, "atoms": atoms, "bonds": bonds,
            "polys": [], "cell": None,
            "count": len(atoms), "charge": charge,
            "name": smiles[:40]}


ROUTES = {
    ("GET", "/api/molecule"): molecule,
    ("GET", "/api/molecule/geometry"): molecule_geometry,
}