# -*- coding: utf-8 -*-
"""分子编辑器的操作逻辑（v4.0 M4）。

为什么把逻辑单独放一个模块：编辑器的每条操作都要能**不开窗口就测**——
撤销/重做、删原子后的下标重排、成键的合法性，这些用界面测太慢，也测不全。
界面层（Tkinter）只负责把鼠标事件翻译成这里的方法调用。
"""

import copy
import math

import mollib

__all__ = ["Editor", "RING_TEMPLATES", "PALETTE"]

# 元素板：常用元素，按"有机化学最常画的顺序"排
PALETTE = ("C", "N", "O", "S", "P", "F", "Cl", "Br", "I", "H", "B", "Si")

# 环模板：名字 → (原子数, 是否芳香)
RING_TEMPLATES = {
    "苯环": (6, True),
    "环己烷": (6, False),
    "环戊烷": (5, False),
    "环丁烷": (4, False),
}


class Editor(object):
    """一个分子 + 撤销栈 + 当前选择。

    坐标用 Å（与 mollib 一致），界面负责 像素↔Å 的换算。
    """

    def __init__(self, mol=None, max_undo=120):
        self.mol = mol if mol is not None else mollib.Molecule("未命名分子")
        self.max_undo = int(max_undo)
        self._undo = []
        self._redo = []
        self.selected = None        # 当前选中的原子下标
        self.pending = None         # 成键时第一步选中的原子

    # ---------- 撤销 / 重做 ----------
    def _snapshot(self):
        return {"atoms": copy.deepcopy(self.mol.atoms),
                "bonds": copy.deepcopy(self.mol.bonds),
                "name": self.mol.name}

    def _push_undo(self):
        self._undo.append(self._snapshot())
        if len(self._undo) > self.max_undo:
            self._undo.pop(0)
        self._redo = []

    def _restore(self, snap):
        self.mol.atoms = copy.deepcopy(snap["atoms"])
        self.mol.bonds = copy.deepcopy(snap["bonds"])
        self.mol.name = snap["name"]
        self.selected = None
        self.pending = None

    def undo(self):
        if not self._undo:
            return False
        self._redo.append(self._snapshot())
        self._restore(self._undo.pop())
        return True

    def redo(self):
        if not self._redo:
            return False
        self._undo.append(self._snapshot())
        self._restore(self._redo.pop())
        return True

    def can_undo(self):
        return bool(self._undo)

    def can_redo(self):
        return bool(self._redo)

    # ---------- 编辑操作 ----------
    def add_atom(self, x, y, element="C"):
        """在 (x, y) 加一个原子；太靠近已有原子时**吸附**到那个原子上。

        吸附很重要：手点不可能点准，不吸附会画出 0.1 Å 的重叠原子。
        """
        near = self.atom_near(x, y, radius=0.45)
        if near is not None:
            return near
        self._push_undo()
        idx = self.mol.add_atom(element, x, y, 0.0)
        # 与鼠标位置最近且距离 < 1.8 Å 的原子自动连一条单键（画链时省一半点击）
        best, best_d = None, 1.8
        for k, a in enumerate(self.mol.atoms):
            if k == idx:
                continue
            d = math.hypot(a["x"] - x, a["y"] - y)
            if d < best_d:
                best, best_d = k, d
        if best is not None:
            self.mol.add_bond(best, idx, 1)
        self.selected = idx
        return idx

    def atom_near(self, x, y, radius=0.5):
        """返回离 (x, y) 最近且在半径内的原子下标，没有就 None。"""
        best, best_d = None, float(radius)
        for k, a in enumerate(self.mol.atoms):
            d = math.hypot(a["x"] - float(x), a["y"] - float(y))
            if d <= best_d:
                best, best_d = k, d
        return best

    def select(self, idx):
        self.selected = idx
        return idx

    def move_atom(self, idx, x, y, record=True):
        if not (0 <= int(idx) < len(self.mol.atoms)):
            raise IndexError("原子下标越界")
        if record:
            self._push_undo()
        self.mol.atoms[int(idx)]["x"] = float(x)
        self.mol.atoms[int(idx)]["y"] = float(y)
        return True

    def delete_atom(self, idx):
        if not (0 <= int(idx) < len(self.mol.atoms)):
            return False
        self._push_undo()
        self.mol.remove_atom(int(idx))
        self.selected = None
        self.pending = None
        return True

    def bond_first(self, idx):
        """成键第一步：记住起点。再点一次同一个原子就取消。"""
        if self.pending == idx:
            self.pending = None
            return None
        self.pending = idx
        return idx

    def bond_to(self, idx, order=1, stereo=None):
        """成键第二步：把 pending 与 idx 连起来。stereo 可为 wedge / dash。"""
        if self.pending is None or self.pending == idx:
            self.pending = None
            return None
        self._push_undo()
        try:
            bond = self.mol.add_bond(self.pending, idx, order, stereo)
        finally:
            self.pending = None
        return bond

    def set_bond_stereo(self, i, j, stereo):
        """改一条键的立体标记（None / wedge / dash）。"""
        self._push_undo()
        for b in self.mol.bonds:
            if {b["i"], b["j"]} == {int(i), int(j)}:
                if stereo in ("wedge", "dash"):
                    b["stereo"] = stereo
                else:
                    b.pop("stereo", None)
                return True
        return False

    def set_bond_order(self, i, j, order):
        self._push_undo()
        return self.mol.add_bond(i, j, order)

    def delete_bond(self, i, j):
        self._push_undo()
        return self.mol.remove_bond(i, j) > 0

    def set_element(self, idx, element):
        if not (0 <= int(idx) < len(self.mol.atoms)):
            return False
        if str(element) not in mollib.ATOMIC_MASS:
            raise ValueError("不认识的元素：%s" % element)
        self._push_undo()
        self.mol.atoms[int(idx)]["element"] = str(element)
        return True

    def add_ring(self, kind, cx=0.0, cy=0.0):
        """插入环模板。芳香环用交替单双键（凯库勒式），与 2D 渲染一致。"""
        if kind not in RING_TEMPLATES:
            raise ValueError("没有这个环模板：%s" % kind)
        k, aromatic = RING_TEMPLATES[kind]
        self._push_undo()
        r = 1.45 / (2.0 * math.sin(math.pi / k))
        first = len(self.mol.atoms)
        for t in range(k):
            ang = math.pi / k + 2.0 * math.pi * t / k
            self.mol.add_atom("C", cx + r * math.cos(ang), cy + r * math.sin(ang), 0.0)
        for t in range(k):
            order = 2 if (aromatic and t % 2 == 0) else 1
            self.mol.add_bond(first + t, first + (t + 1) % k, order)
        self.selected = first
        return first

    def clean(self):
        """重新整理 2D 布局（环正多边形、链锯齿）。"""
        self._push_undo()
        self.mol.auto_layout_2d()
        return True

    def clear(self):
        self._push_undo()
        self.mol = mollib.Molecule(self.mol.name)
        self.selected = None
        self.pending = None
        return True

    # ---------- 输出 ----------
    def stats(self):
        return {"atoms": len(self.mol.atoms), "bonds": len(self.mol.bonds),
                "formula": self.mol.formula() if self.mol.atoms else "",
                "mw": self.mol.molecular_weight() if self.mol.atoms else 0.0}

    def to_svg(self, **kw):
        return mollib.molecule_svg(self.mol, **kw)

    def to_molblock(self):
        return self.mol.to_molblock()