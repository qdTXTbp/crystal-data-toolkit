# -*- coding: utf-8 -*-
"""/api/mol —— 手绘分子 → SMILES / 结构图。

界面只负责画（原子 + 键 + 坐标），化学正确性交给 RDKit：
把 MOL 块喂进去，能解析就返回 SMILES，解析不了给出明确原因（而不是静默失败）。
"""

__all__ = ["mol", "ROUTES"]

import base64
import os
import tempfile


def mol(body):
    body = body or {}
    block = str(body.get("mol") or "")
    if "V2000" not in block and "V3000" not in block:
        raise ValueError("没有收到 MOL 块")

    try:
        from rdkit import Chem
        from rdkit.Chem import AllChem
    except Exception as exc:      # noqa: BLE001
        raise ValueError("RDKit 不可用：%s" % exc)

    # sanitize=False：手绘的分子可能价键不全，先拿到结构再谈规范化
    m = Chem.MolFromMolBlock(block, sanitize=False, removeHs=False)
    if m is None:
        raise ValueError("RDKit 解析不了这个结构：检查是否有孤立原子或超价元素")

    out = {"atoms": m.GetNumAtoms(), "bonds": m.GetNumBonds()}
    errors = []
    try:
        Chem.SanitizeMol(m)
        out["sanitized"] = True
        out["smiles"] = Chem.MolToSmiles(m)
        out["formula"] = Chem.rdMolDescriptors.CalcMolFormula(m)
        try:
            out["mw"] = round(Descriptors_MolWt(m), 2)
        except Exception:      # noqa: BLE001
            pass
    except Exception as exc:      # noqa: BLE001
        errors.append(str(exc))
        out["sanitized"] = False
        try:
            out["smiles"] = Chem.MolToSmiles(m, sanitize=False)
        except Exception:      # noqa: BLE001
            out["smiles"] = ""
        out["warning"] = "结构能读出来，但价键不合法（缺氢或超价）：%s" % errors[0][:120]

    if str(body.get("png") or "1") in ("1", "true", "yes"):
        try:
            from rdkit.Chem import Draw
            from rdkit.Chem.Draw import rdMolDraw2D
            tmp = os.path.join(tempfile.gettempdir(), "_drawn_mol.png")
            drawer = rdMolDraw2D.MolDraw2DCairo(520, 420)
            drawer.DrawMolecule(m)
            drawer.FinishDrawing()
            with open(tmp, "wb") as fh:
                fh.write(drawer.GetDrawingText())
            with open(tmp, "rb") as fh:
                out["png_b64"] = base64.b64encode(fh.read()).decode("ascii")
        except Exception:      # noqa: BLE001
            pass

    return out


def Descriptors_MolWt(m):
    from rdkit.Chem import Descriptors
    return Descriptors.MolWt(m)


ROUTES = {
    ("POST", "/api/mol"): mol,
}
