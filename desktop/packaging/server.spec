# -*- mode: python ; coding: utf-8 -*-
"""打包 CrystalServer（Flutter 前端的后端）。

用 onedir：启动快、缺模块时容易补；onefile 每次解压反而慢。
构建：pyinstaller packaging/server.spec --noconfirm
产物：dist/CrystalServer/CrystalServer.exe
"""
import os
import sys

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
sys.path.insert(0, ROOT)

# 显式列出会被动态导入的模块，PyInstaller 静态分析看不到它们
HIDDEN = [
    "core", "core.io", "core.peaks", "core.signal", "core.render",
    "core.settings", "core.i18n", "core.i18n_data", "core.errors", "core.plotopts",
    "server", "server.app", "server.core",
    "server.routes_analysis", "server.routes_batch", "server.routes_chart",
    "server.routes_export", "server.routes_files", "server.routes_plot",
    "server.routes_render", "server.routes_molecule",
    "mplcharts", "cheminfo", "mollib", "moledit", "pysmiles", "networkx",
    "matplotlib", "matplotlib.backends.backend_agg",
    "server.routes_report", "server.routes_structure",
    "server.routes_render", "server.routes_mineral", "server.routes_rruff", "server.routes_mol", "server.routes_lists", "server.routes_table_export", "server.routes_tools",
    "server.routes_struct_edit", "server.routes_ops", "server.routes_sys",
    "structurelib", "charts", "svgkit", "svgpreview", "speclib", "xrdlib",
    "report", "listkit", "tablekit", "units", "audit",
]

from PyInstaller.utils.hooks import collect_all

_mpl_datas, _mpl_bins, _mpl_hidden = collect_all('matplotlib')

a = Analysis(
    [os.path.join(ROOT, "server_main.py")],
    pathex=[ROOT],
    binaries=_mpl_bins,
    datas=_mpl_datas + [(os.path.join(ROOT, "webui"), "webui"),
           (os.path.join(ROOT, "assets"), "assets"),
           (os.path.join(ROOT, "vendor"), "vendor")],
    hiddenimports=HIDDEN + _mpl_hidden,
    hookspath=[],
    runtime_hooks=[],
    # 注意：**不能排除 tkinter** —— /api/pick 用它弹原生文件对话框，
    # 排掉之后"添加文件"直接 500（ModuleNotFoundError: No module named 'tkinter'）
    excludes=["PyQt5", "PyQt6", "PySide2", "PySide6", "IPython", "pytest"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="CrystalServer",
    debug=False,
    strip=False,
    upx=False,
    console=True,
    icon=os.path.join(ROOT, "assets", "icon.ico"),
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="CrystalServer",
)
