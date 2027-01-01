"""Per-machine workspace layout. No sample data is copied to this cache."""
import json
import sqlite3
from contextlib import closing


def spectrum_view(asset, value):
    """Persist only the viewport and a cursor coordinate, never sampled arrays."""
    meta = asset.get("metadata") or {}
    if (not meta.get("large") or not isinstance(value,dict)
            or value.keys()-{"sha256","lo","hi","channel","compare","target"}
            or not asset.get("sha256") or value.get("sha256") != asset["sha256"]):
        raise ValueError("大谱图视图与原件不匹配。")
    n = len(meta.get("channels",[]))
    others = value.get("compare",[])
    if not isinstance(others,list) or len(others)>=n:
        raise ValueError("大谱图对照通道无效。")
    order = [value.get("channel"),*others]
    if any(type(k) is not int or not 0<=k<n for k in order) or len(set(order))!=len(order):
        raise ValueError("大谱图通道无效或重复。")
    bounds = meta.get("range",[])
    lo,hi = value.get("lo"),value.get("hi")
    target = value.get("target",lo)
    if (len(bounds)!=2 or any(type(v) not in (int,float) for v in (lo,hi,target))
            or not bounds[0]<=lo<hi<=bounds[1] or not lo<=target<=hi):
        raise ValueError("大谱图范围或定位点无效。")
    return dict(value)


def sheet_view(asset, view):
    """A bounded location in a specific source or draft. No cell contents here."""
    allowed = {"sha256","revision","rows","cols","r","c","endR","endC","firstRow","firstCol","chart"}
    if (not asset or asset.get("kind")!="table" or not isinstance(view,dict)
            or view.keys()-{"display"}!=allowed or not asset.get("sha256") or view["sha256"]!=asset["sha256"]):
        raise ValueError("表格视图与原件不匹配。")
    rev = view["revision"]
    if (not isinstance(rev,str) or len(rev) not in (0,64)
            or any(c not in "0123456789abcdef" for c in rev)):
        raise ValueError("表格视图的草稿版本无效。")
    n,m = view["rows"],view["cols"]
    if (type(n) is not int or type(m) is not int or not 1<=n<=150001
            or not 1<=m<=128 or n*m>3000000 or type(view["chart"]) is not bool):
        raise ValueError("表格视图尺寸或联动图设置无效。")
    for keys,limit in ((("r","endR","firstRow"),n),(("c","endC","firstCol"),m)):
        if any(type(view[k]) is not int or not 0<=view[k]<limit for k in keys):
            raise ValueError("表格视图的选区或滚动位置越界。")
    # Visual preferences may contain bounded indices and widths only. Filter
    # text and cell data are deliberately not persisted in the workspace.
    if "display" in view:
        prefs = view["display"]
        if not isinstance(prefs,dict) or prefs.keys()-{"order","first","widths","pinned"}:
            raise ValueError("表格显示设置无效。")
        count = prefs.get("pinned",0)
        if type(count) is not int or not 0<=count<=m or type(prefs.get("first",False)) is not bool:
            raise ValueError("冻结区域超出表格。")
        if "order" in prefs:
            order = prefs["order"]
            if (not isinstance(order,list) or len(order)!=2 or type(order[0]) is not int
                    or not 0<=order[0]<m or type(order[1]) is not bool):
                raise ValueError("表格排序设置无效。")
        widths = prefs.get("widths",{})
        if (not isinstance(widths,dict) or len(widths)>m
                or not widths.keys()<={str(i) for i in range(m)}
                or any(type(v) is not int or not 60<=v<=640 for v in widths.values())):
            raise ValueError("表格列宽设置无效。")
    return dict(view)


def validate(project, state, *, restoring=False):
    if not isinstance(state, dict):
        raise ValueError("工作台布局无效。")
    ids = {a["id"]: a for a in project["assets"]}
    results = {r["id"]: r["asset"] for r in project["results"]}
    tabs = state.get("tabs")
    if not isinstance(tabs, list) or len(tabs) > 256:
        raise ValueError("工作台最多同时打开 256 份文档。")
    closed = state.get("closed", [])
    if not isinstance(closed, list) or len(closed) > 32:
        raise ValueError("最近关闭的文档最多保留 32 份。")
    def document(tab, is_closed):
        if not isinstance(tab, dict):
            raise ValueError("标签无效。")
        asset, result, view = (tab.get(k) for k in ("asset", "result", "view"))
        if not isinstance(asset, str) or asset not in ids or (
                result is not None and (not isinstance(result, str) or results.get(result) != asset)):
            raise ValueError("文档与样品不匹配。")
        if view not in (("source","plot","table") if result else ("source",)):
            raise ValueError("文档视图无效。")
        item = dict(asset=asset, result=result, view=view)
        if "closedAt" in tab:
            index = tab["closedAt"]
            if not is_closed or type(index) is not int or not 0 <= index < 256:
                if not restoring:
                    raise ValueError("已关闭标签的位置无效。")
            else:
                item["closedAt"] = index
        if "spectrum" in tab:
            try:
                item["spectrum"] = spectrum_view(ids[asset],tab["spectrum"])
            except ValueError:
                if not restoring:
                    raise
        return item

    # A layout can be newer than a restored project. Never move a closed
    # document into the open list to fill the gap left by a missing record.
    out = {"tabs": [], "closed": []}
    keys = set()
    for bucket, entries in (("tabs", tabs), ("closed", closed)):
        for tab in entries:
            try:
                item = document(tab, bucket == "closed")
                key = item["result"] or item["asset"]
                if key in keys:
                    raise ValueError("重复文档。")
            except ValueError:
                if not restoring:
                    raise
                continue
            keys.add(key)
            out[bucket].append(item)
    sheets = state.get("sheetViews",{})
    if not isinstance(sheets,dict) or len(sheets)>256:
        if not restoring:
            raise ValueError("工作台最多记住 256 个表格位置。")
        sheets = {}
    for key,view in sheets.items():
        try:
            checked = sheet_view(ids.get(key),view)
            out.setdefault("sheetViews",{})[key] = checked
        except ValueError:
            if not restoring:
                raise
    opened = {t["result"] or t["asset"] for t in out["tabs"]}
    for key in ("active","pinned"):
        value = state.get(key)
        if value is None and (key == "pinned" or not opened):
            out[key] = None
        elif isinstance(value, str) and value in opened:
            out[key] = value
        elif restoring:
            # Pick only from verified open entries. A stale pin must not be
            # silently redirected to a different source.
            first = out["tabs"][0] if key == "active" and opened else None
            out[key] = (first["result"] or first["asset"]) if first else None
        else:
            raise ValueError("标签索引无效。")
    for key, default, low, high in (("left",248,210,380),("right",218,180,360),("ratio",.5,.3,.7)):
        value = state.get(key,default)
        if type(value) not in (int,float) or not low <= value <= high:
            if not restoring:
                raise ValueError("窗格尺寸无效。")
            value = default
        out[key] = value
    # Width keys retain their v4.1 meaning: tree width and properties width.
    for key in ("hideTree","hideInfo","treeRight"):
        out[key] = state.get(key,False)
        if type(out[key]) is not bool:
            if not restoring:
                raise ValueError("面板状态无效。")
            out[key] = False
    return out


def layout(store, project, state=None):
    path = store.path.with_suffix(store.path.suffix+".layout")
    if state is None and not path.exists():
        return {}
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS layouts(project TEXT PRIMARY KEY, state TEXT NOT NULL)")
        if state is None:
            row = db.execute("SELECT state FROM layouts WHERE project=?", (project["id"],)).fetchone()
            try:
                return validate(project,json.loads(row[0]),restoring=True) if row else {}
            except (ValueError,TypeError):
                return {}
        clean = validate(project,state)
        db.execute("INSERT OR REPLACE INTO layouts VALUES(?,?)", (project["id"],json.dumps(clean)))
        return clean


def read(store, project):
    try:
        return layout(store,project)
    except sqlite3.Error:
        return {}
