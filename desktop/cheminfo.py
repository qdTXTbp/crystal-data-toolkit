# -*- coding: utf-8 -*-
"""化学结构引擎接入层（v4.0 M14）。

设计：装了就用、没装就退。打包版会带 RDKit，但源码/测试环境可能没有，
所以这里所有函数都先探测依赖，缺失时抛带说明的 StructureEngineError，
而不是把 ImportError 直接甩到用户面前。

能力：SMILES/InChI → 2D 坐标、名称 → SMILES（PubChem 联网）、Molecule → SMILES。
"""

__all__ = ["available", "engine_info", "from_smiles", "from_inchi",
           "from_name", "smiles_of", "StructureEngineError"]


class StructureEngineError(RuntimeError):
    """引擎缺失或转换失败（消息直接给用户看）。"""


try:                       # 纯 Python 的 SMILES 解析器：没有 RDKit 时兜底
    import os as _os
    import sys as _sys
    _VENDOR = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "vendor")
    if _os.path.isdir(_VENDOR) and _VENDOR not in _sys.path:
        _sys.path.insert(0, _VENDOR)
    from pysmiles import read_smiles as _psmiles_read
    _HAVE_PYSMILES = True
except Exception:      # noqa: BLE001
    _psmiles_read = None
    _HAVE_PYSMILES = False


def _rdkit():
    try:
        from rdkit import Chem
        return Chem
    except Exception:      # noqa: BLE001
        return None


def available():
    """RDKit 是否可用（打包版应当始终为 True）。"""
    return _rdkit() is not None


def engine_info():
    """返回各引擎的可用性，界面上可以直接显示。"""
    info = {"rdkit": False, "rdkit_version": "", "pubchempy": False,
            "pysmiles": _HAVE_PYSMILES}
    try:
        import rdkit
        info["rdkit"] = True
        info["rdkit_version"] = getattr(rdkit, "__version__", "")
    except Exception:      # noqa: BLE001
        pass
    try:
        import pubchempy      # noqa: F401
        info["pubchempy"] = True
    except Exception:      # noqa: BLE001
        pass
    return info


def _to_molecule(mol, name=""):
    """RDKit 分子 → mollib.Molecule（二维坐标 + 形式电荷）。"""
    import mollib
    from rdkit.Chem import AllChem
    Chem = _rdkit()

    # 芳香键在 RDKit 里是 1.5 级：直接四舍五入会全部变成双键（苯环画成六条双键）。
    # 先凯库勒化，得到交替的单/双键——这才是化学结构图该有的样子。
    try:
        Chem.Kekulize(mol, clearAromaticFlags=True)
    except Exception:      # noqa: BLE001
        pass
    if mol.GetNumConformers() == 0:
        AllChem.Compute2DCoords(mol)

    out = mollib.Molecule(name or "")
    conf = mol.GetConformer()
    for atom in mol.GetAtoms():
        pos = conf.GetAtomPosition(atom.GetIdx())
        el = atom.GetSymbol()
        if el not in mollib.ATOMIC_MASS:
            el = "C"                 # 未知元素退化成碳，不让整张图崩掉
        out.add_atom(el, pos.x, pos.y, pos.z, charge=atom.GetFormalCharge())
    for bond in mol.GetBonds():
        order = int(round(bond.GetBondTypeAsDouble()))
        out.add_bond(bond.GetBeginAtomIdx(), bond.GetEndAtomIdx(),
                     max(1, min(3, order)))
    return out


def from_smiles(smiles, name="", embed3d=False, optimize=True, seed=0xf00d):
    """SMILES → Molecule。

    embed3d=True 时用 ETKDG 生成**真实三维构象**（可再用力场优化），
    否则只算二维坐标。三维嵌入较慢（几十个原子约 0.1–1 秒），按需开启。
    """
    Chem = _rdkit()
    if Chem is None:
        # 没有 RDKit：用随包分发的 pysmiles 兜底（画得出连通结构即可）
        if _HAVE_PYSMILES:
            return _from_smiles_pysmiles(smiles, name=name)
        raise StructureEngineError(
            "没有可用的化学引擎（解释器：%s）。装上其中一个即可："
            "pip install rdkit 或 pip install pysmiles" % _sys.executable)
    text = str(smiles).strip()
    if not text:
        raise StructureEngineError("SMILES 是空的")
    mol = Chem.MolFromSmiles(text)
    if mol is None:
        raise StructureEngineError("SMILES 解析失败：%s" % text[:60])
    if embed3d:
        mol = _embed3d(mol, optimize=optimize, seed=seed)
    return _to_molecule(mol, name or text)


def _embed3d(mol, optimize=True, seed=0xf00d):
    """生成三维构象。ETKDG 对环状分子给的是合理几何，不是随机点。"""
    from rdkit import Chem
    from rdkit.Chem import AllChem

    m = Chem.AddHs(mol)
    params = AllChem.ETKDGv3()
    params.randomSeed = int(seed) & 0x7FFFFFFF
    if AllChem.EmbedMolecule(m, params) != 0:
        # 第一次失败很常见（大环/高张力），退回随机初始坐标再试一次
        params.useRandomCoords = True
        if AllChem.EmbedMolecule(m, params) != 0:
            raise StructureEngineError("三维坐标生成失败（分子太大或约束太紧）")
    if optimize:
        try:
            AllChem.MMFFOptimizeMolecule(m, maxIters=400)
        except Exception:      # noqa: BLE001
            try:
                AllChem.UFFOptimizeMolecule(m, maxIters=400)
            except Exception:      # noqa: BLE001
                pass
    return m


def from_inchi(inchi, name=""):
    Chem = _rdkit()
    if Chem is None:
        raise StructureEngineError("没有找到 RDKit，无法解析 InChI")
    mol = Chem.MolFromInchi(str(inchi).strip())
    if mol is None:
        raise StructureEngineError("InChI 解析失败")
    return _to_molecule(mol, name or "InChI")


def smiles_of(mol_obj):
    """Molecule → SMILES。"""
    Chem = _rdkit()
    if Chem is None:
        raise StructureEngineError("没有找到 RDKit，无法生成 SMILES")
    rw = Chem.RWMol()
    mapping = []
    for a in mol_obj.atoms:
        atom = Chem.Atom(a["element"])
        atom.SetFormalCharge(int(a.get("charge", 0)))
        mapping.append(rw.AddAtom(atom))
    kind = {1: Chem.BondType.SINGLE, 2: Chem.BondType.DOUBLE,
            3: Chem.BondType.TRIPLE}
    for b in mol_obj.bonds:
        rw.AddBond(mapping[b["i"]], mapping[b["j"]],
                   kind[int(b.get("order", 1))])
    m = rw.GetMol()
    try:
        Chem.SanitizeMol(m)
    except Exception:      # noqa: BLE001
        pass
    return Chem.MolToSmiles(m)


def from_name(name):
    """按名称查 PubChem 拿 SMILES，再建结构（需要联网）。"""
    try:
        import pubchempy as pcp
    except Exception:      # noqa: BLE001
        raise StructureEngineError(
            "没有找到 pubchempy，无法按名称查询（pip install pubchempy）")
    query = str(name).strip()
    if not query:
        raise StructureEngineError("名称是空的")
    try:
        hits = pcp.get_compounds(query, "name")
    except Exception as exc:      # noqa: BLE001
        raise StructureEngineError("PubChem 查询失败（网络？）：%s" % exc)
    if not hits:
        raise StructureEngineError("PubChem 里没查到「%s」" % query)
    first = hits[0]
    smi = first.canonical_smiles or ""
    if not smi:
        raise StructureEngineError("PubChem 返回的条目没有 SMILES")
    mol = from_smiles(smi, name=query)
    mol.name = query
    return mol


def _from_smiles_pysmiles(smiles, name=""):
    """没有 RDKit 时的兜底：pysmiles（随 vendor/ 分发）解析 + 简单二维摆放。

    只保证"能画出连通的结构"，不做立体化学与芳香性标注；
    要精确几何还是得装 RDKit。
    """
    from mollib import Molecule
    if _psmiles_read is None:
        raise StructureEngineError("pysmiles 不可用")
    try:
        g = _psmiles_read(str(smiles).strip())
    except Exception as exc:      # noqa: BLE001
        raise StructureEngineError("SMILES 解析失败：%s" % exc)
    mol = Molecule(name or str(smiles))
    order = list(g.nodes())
    if not order:
        raise StructureEngineError("SMILES 里没有原子")
    idx_of = {}
    for node in order:
        data = g.nodes[node]
        el = str(data.get("element") or "C")
        el = (el[0].upper() + el[1:].lower()) if len(el) > 1 else el.upper()
        idx_of[node] = mol.add_atom(el, 0.0, 0.0)
    for u, v, data in g.edges(data=True):
        o = int(data.get("order") or 1)
        if data.get("aromatic"):
            o = 2 if (idx_of[u] + idx_of[v]) % 2 == 0 else 1
        mol.add_bond(idx_of[u], idx_of[v], o)
    import math
    placed = {order[0]: (0.0, 0.0)}
    queue = [order[0]]
    while queue:
        cur = queue.pop(0)
        kids = [n for n in g.neighbors(cur) if n not in placed]
        base_xy = placed[cur]
        for k, kid in enumerate(kids):
            ang = math.radians(120 * k + (30 if len(kids) > 2 else 0))
            placed[kid] = (base_xy[0] + 1.45 * math.cos(ang),
                           base_xy[1] + 1.45 * math.sin(ang))
            queue.append(kid)
    for node, (x, y) in placed.items():
        mol.atoms[idx_of[node]]["x"] = x
        mol.atoms[idx_of[node]]["y"] = y
    return mol
