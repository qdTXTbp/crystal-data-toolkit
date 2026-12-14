# -*- coding: utf-8 -*-
"""本地后端：把 jws2csv 的计算函数包成 HTTP 接口，供 webui/ 使用。

拆分方式见 docs/重构计划.md 的 P0：
    server/app.py            路由表 + Handler + serve()
    server/core.py           进程内状态与公共辅助
    server/routes_files.py   /api/state|add|active|clear
    server/routes_plot.py    /api/preview|structure
    server/routes_analysis.py /api/peaks
"""
from .app import serve, make_handler   # noqa: F401
