# -*- coding: utf-8 -*-
"""交互式 3D 视图（v4.0.1 重做）：用 3Dmol.js 真实 WebGL 渲染，单文件离线可用。

**为什么换引擎**：v4.0 第一版是手写的 canvas 2D 投影器，只能旋转/缩放，
没有光照、没有真正的几何、也没有原子选择。重做时按用户给的参考工具考察了三个：

  · CrysViz      —— AGPL-3.0。AGPL 要求衍生作品同样开源（且网络使用也算），
                    嵌进本工具会把整个项目变成 AGPL，**不能用**。
  · ReciPro      —— MIT，但是 C#/.NET。Python 桌面程序里没法直接用它的代码。
  · CrystalWalk  —— MIT（gvcm/CWAPP），是完整的 WebGL 教学应用，
                    拆出渲染器要连带 three.js 与整套构建，工程量与风险都高。

最终用 **3Dmol.js 3.0.0（BSD-3-Clause）**：它本身就是"可嵌入的分子/晶体渲染库"，
单个 567 KB 的 JS、无外部依赖、支持 CIF/MOL/XYZ、球棍/空间填充/线框、
标签、自转。许可允许随程序分发，因此**内联进 HTML**，产物是一个自包含文件：
发给别人、断网、丢进报告附件都能打开。

输出格式：
  · 分子 → MOL V2000 文本
  · 晶体 → CIF（P1，与我们显示/编辑的原子一一对应）
"""

import json
import os

__all__ = ["write_html", "build_html", "from_molecule", "from_crystal",
           "available_engine", "ENGINE"]

ENGINE = "3Dmol.js 3.0.0"
_LIB_NAME = "3Dmol-min.js"


def _base_dir():
    """打包成 onefile 后，资源在 sys._MEIPASS 里，不在模块旁边。"""
    import sys as _sys
    if getattr(_sys, "frozen", False):
        return getattr(_sys, "_MEIPASS", os.path.dirname(_sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def _lib_path():
    return os.path.join(_base_dir(), "assets", _LIB_NAME)


def available_engine():
    """引擎是否可用（打包版应当始终为 True）。"""
    return os.path.isfile(_lib_path())


def _read_lib():
    path = _lib_path()
    if not os.path.isfile(path):
        raise RuntimeError("缺少 %s（3Dmol.js 构建产物）" % _LIB_NAME)
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        return fh.read()


_JS = r"""
const D = window.__VIEW__;
const el = document.getElementById('viewer');
let viewer = null;

function boot(){
  if (typeof $3Dmol === 'undefined') {
    document.getElementById('hud').textContent =
      '渲染引擎未能加载（浏览器过旧或不支持 WebGL）';
    return;
  }
  viewer = $3Dmol.createViewer(el, {backgroundColor: D.bg || '#12161d'});
  viewer.addModel(D.data, D.format);
  applyStyle(D.style || 'ball');
  viewer.zoomTo();
  viewer.render();
}

function applyStyle(style){
  if (!viewer) return;
  const s = {};
  if (style === 'spacefill') { s.sphere = {scale: 1.0}; }
  else if (style === 'wire') { s.stick = {radius: 0.08}; }
  else if (style === 'licorice') { s.stick = {radius: 0.22}; }
  else { s.stick = {radius: 0.14}; s.sphere = {scale: 0.28}; }
  viewer.setStyle({}, s);
  viewer.render();
}

document.querySelectorAll('[data-style]').forEach(function (btn) {
  btn.onclick = function () { applyStyle(btn.getAttribute('data-style')); };
});
document.getElementById('btn-reset').onclick = function () {
  viewer.spin(false); document.getElementById('btn-spin').textContent = '自转';
  viewer.zoomTo(); viewer.render();
};
document.getElementById('btn-spin').onclick = function () {
  const on = !viewer.isSpinning();
  viewer.spin(on ? 'y' : false);
  this.textContent = on ? '停止' : '自转';
};

boot();
"""

_TPL = """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>__TITLE__</title>
<!-- 3D 渲染引擎：3Dmol.js 3.0.0 (BSD-3-Clause)，已内联，离线可用 -->
<style>
  html,body{margin:0;height:100%;background:#12161d;color:#e6ebf1;
            font-family:"Crystal Sans SC","Source Han Sans SC","Noto Sans SC","Microsoft YaHei",system-ui,sans-serif;overflow:hidden}
  #viewer{position:absolute;inset:0}
  #bar{position:absolute;right:14px;top:12px;display:flex;gap:6px}
  button{background:#1a2029;color:#e6ebf1;border:1px solid #2b3444;border-radius:6px;
         padding:6px 11px;cursor:pointer;font-size:12px}
  button:hover{background:#232c38}
  #hud{position:absolute;left:14px;bottom:12px;font-size:12px;color:#8b95a5}
</style></head>
<body>
<div id="viewer"></div>
<div id="bar">
  <button data-style="ball">球棍</button>
  <button data-style="spacefill">空间填充</button>
  <button data-style="licorice">棒状</button>
  <button data-style="wire">线框</button>
  <button id="btn-spin">自转</button>
  <button id="btn-reset">复位</button>
</div>
<div id="hud">__HUD__</div>
<script>__LIB__</script>
<script>window.__VIEW__ = __DATA__;</script>
<script>__JS__</script>
</body></html>
"""


def build_html(payload, title=""):
    """payload: {"data": 文本, "format": "cif"|"mol"|"xyz", "style": ..., "bg": ...}"""
    if not isinstance(payload, dict) or "data" not in payload:
        raise ValueError("payload 需要 data 与 format")
    fmt = str(payload.get("format") or "").lower()
    if fmt not in ("cif", "mol", "xyz", "pdb", "sdf"):
        raise ValueError("不支持的格式：%s" % fmt)
    safe = dict(payload)
    safe["format"] = fmt
    safe.setdefault("style", "ball")
    safe.setdefault("bg", "#12161d")
    data = json.dumps(safe, ensure_ascii=False)
    hud = "%s · %s" % (title or "", ENGINE)
    return (_TPL.replace("__TITLE__", title or "3D viewer")
                 .replace("__HUD__", hud)
                 .replace("__DATA__", data)
                 .replace("__LIB__", _read_lib())
                 .replace("__JS__", _JS))


def from_molecule(mol, style="ball"):
    """分子 → payload（MOL V2000）。"""
    return {"data": mol.to_molblock(), "format": "mol", "style": style,
            "bg": "#12161d", "name": mol.name or ""}


def from_crystal(model, style="ball", name="crystal"):
    """晶体模型 → payload（CIF，P1，与编辑器里看到的一致）。"""
    import structedit
    return {"data": structedit.to_cif(model, name=name), "format": "cif",
            "style": style, "bg": "#12161d", "name": name}


def write_html(path, target, style="ball", title=""):
    """target 可以是 mollib.Molecule，也可以是结构 model（含 atoms/cell）。"""
    if isinstance(target, dict) and "atoms" in target and "cell" in target:
        payload = from_crystal(target, style=style, name=title or "crystal")
    else:
        payload = from_molecule(target, style=style)
    html = build_html(payload, title=title or payload.get("name") or "")
    with open(path, "w", encoding="utf-8", newline=chr(10)) as fh:
        fh.write(html)
    return path
