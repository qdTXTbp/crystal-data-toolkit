"""Project extensions. Trust state is local to the host and never travels with a project."""
from base64 import b64decode
from contextlib import closing
from hashlib import sha256
import csv
import io
import json
import math
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from threading import BoundedSemaphore

from . import analysis, outputs
from .extension_contract import (AXES, EXAMPLES, KINDS, MAX_POINTS, checksum, decode,
                                 encode, ensure, validate)
from .store import pack, input_record

_slots=BoundedSemaphore(2)


def native():
    return [dict(kind=kind,title=title,formats=sorted(suffixes)) for kind,title,suffixes,_ in analysis.PARSERS]


def registry(store):
    # Separate file: never load enablement from a restored library.
    return store.path.with_name(store.path.name+".extensions.sqlite3")


def version(s):
    return tuple(int(v) for v in s.split("."))


def info(spec,active=False):
    cfg=dict(spec["config"])
    if "wasm" in cfg:
        binary=b64decode(cfg.pop("wasm"))
        cfg.update(wasm_sha256=sha256(binary).hexdigest(),bytes=len(binary))
    if "lines" in cfg:
        cfg["count"]=len(cfg.pop("lines"))
    return dict(spec,config=cfg,enabled=active,digest=checksum(spec),title=KINDS[spec["kind"]])


def stored(row):
    spec=validate(decode(row[1]))
    ensure(row[0]==spec["id"] and row[2]==checksum(spec),"已安装扩展摘要不一致，请检查本机扩展库。")
    return spec


def manage(store,body):
    action=body["action"]
    if action=="inspect":
        return info(validate(decode(body.get("source"))))
    with closing(sqlite3.connect(registry(store),timeout=8)) as db,db:
        db.execute("""CREATE TABLE IF NOT EXISTS plugins(
            id TEXT PRIMARY KEY, spec TEXT NOT NULL, digest TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 0)""")
        if action=="catalog":
            items=[info(stored(r),r[3]==1) for r in db.execute("SELECT * FROM plugins ORDER BY id")]
            return dict(installed=items,native=native(),examples=[
                dict(info(s),source=encode(s)) for s in EXAMPLES])
        db.execute("BEGIN IMMEDIATE")
        if action=="install":
            spec=validate(decode(body.get("source")))
            ensure(body.get("digest")==checksum(spec),"清单已经变化，请重新查看。")
            row=db.execute("SELECT * FROM plugins WHERE id=?",(spec["id"],)).fetchone()
            if row:
                old=stored(row)
                ensure(version(spec["version"])>version(old["version"]),"同一 ID 仅接受更高版本。更新后需重新启用。")
                ensure(body.get("previous")==row[2],"请先刷新扩展列表并确认替换的版本。")
            db.execute("INSERT OR REPLACE INTO plugins VALUES(?,?,?,0)",(spec["id"],encode(spec),checksum(spec)))
            return info(spec)
        key=body.get("id")
        ensure(isinstance(key,str))
        row=db.execute("SELECT * FROM plugins WHERE id=?",(key,)).fetchone()
        ensure(row and row[2]==body.get("digest"),"扩展未安装或版本已变，请核对扩展列表。")
        spec=stored(row)
        if action=="set":
            active=body.get("enabled")
            ensure(type(active) is bool and (not active or body.get("confirmed") is True),
                   "启用前请核对版本、来源和读取权限。")
            db.execute("UPDATE plugins SET enabled=? WHERE id=?",(active,key))
            return info(spec,active)
        ensure(action=="resolve" and row[3]==1,"请先启用与记录版本一致的扩展。")
        return spec


def resolve(store,opts):
    return manage(store,dict(action="resolve",id=opts.get("id"),digest=opts.get("digest")))


def worker(spec,data):
    root=Path(__file__).resolve().parents[1]
    command=[sys.executable,"--extension-worker"]
    if not getattr(sys,"frozen",False):
        script="import sys;sys.path.insert(0,sys.argv[1]);from workbench.extension_worker import main;sys.exit(main())"
        command=[sys.executable,"-I","-B","-S","-c",script,str(root)]
    payload=pack(dict(spec=spec,data=data)).encode()
    ensure(len(payload)<32*1024*1024,"扩展输入超过 32 MiB。")
    env={k:os.environ[k] for k in ("SystemRoot","WINDIR","TEMP","TMP") if k in os.environ}
    env["PYINSTALLER_RESET_ENVIRONMENT"]="1"
    if not _slots.acquire(blocking=False):
        raise ValueError("已有两个扩展任务在运行，请稍后重试。")
    try:
        result=subprocess.run(command,input=payload,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                              timeout=20,env=env,cwd=root,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    except subprocess.TimeoutExpired:
        raise ValueError("扩展超时，已终止本次独立进程。") from None
    except OSError:
        raise ValueError("无法启动本机扩展进程。") from None
    finally:
        _slots.release()
    ensure(result.returncode==0 and len(result.stdout)<=20*1024*1024,"扩展未正常完成或输出超限。")
    try:
        output=json.loads(result.stdout)
    except (ValueError,RecursionError):
        raise ValueError("扩展没有返回有效 JSON。") from None
    ensure(isinstance(output,dict) and "value" in output,output.get("error","扩展输出无效。") if isinstance(output,dict) else "扩展输出无效。")
    return output["value"]


def parsed(spec,asset):
    ensure(asset["kind"]=="table", "解析扩展需要仪器表。")
    if asset.get("suffix") == ".xlsx":
        from .excel_tables import extension_text
        asset = {"content": extension_text(asset).encode("utf-8")}
    ensure(len(asset["content"])<=4*1024*1024,"解析扩展需要不超过 4 MiB 的仪器表。")
    try:
        text=asset["content"].decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            text=asset["content"].decode("gb18030")
        except UnicodeDecodeError:
            raise ValueError("仪器表需为 UTF-8 或 GB18030 文本。") from None
    points=worker(spec,text)
    ensure(isinstance(points,list) and 3<=len(points)<=MAX_POINTS and
           all(isinstance(v,list) and len(v)==2 and all(finite(n) for n in v) for v in points),
           "解析结果需要 3–150000 对有限数值。")
    axis=spec["config"]["axis"]
    xs,ys=zip(*points)
    _,x,channels=analysis.normalize_series(axis,analysis.AXIS[axis],list(xs),[("Y",list(ys))])
    return list(zip(x,channels[0][1])),axis


def finite(x):
    return type(x) in (int,float) and math.isfinite(x)


def calculate(store,asset,opts,previous):
    spec=resolve(store,opts)
    kind=spec["kind"]
    c=spec["config"]
    if previous:
        ensure(previous["params"]["digest"]==checksum(spec),"复算须使用相同的扩展版本。")
    params=info(spec)
    params.pop("enabled")
    warnings=["第三方扩展 · 实验性结果。请核对来源、适用条件和单位，不得据此作鉴定结论。"]
    if kind=="parser":
        points,axis=parsed(spec,asset)
        warnings.append("横轴由解析规则指定，请核对原仪器单位与设置。")
    else:
        axis=asset["kind"]
        ensure(axis in AXES and c.get("axis",axis)==axis,"扩展与原件类型不匹配。")
        ensure(type(opts.get("channel",0)) is int,"请选择一个通道。")
        xs,ys,_,channel=analysis.selected_series(asset,opts)
        params.update(channel=channel)
        points=list(zip(xs,ys))
    params["axis"]=axis
    rows=None
    style="line"
    label="原始强度"
    if kind=="algorithm":
        values=worker(spec,points)
        ensure(isinstance(values,list) and len(values)==len(points) and all(map(finite,values)),
               "算法扩展必须为每个采样点返回一个有限数值。")
        points=list(zip(xs,values))
        label="派生值"
    elif kind=="reference":
        rows=worker(spec,points)
        ensure(isinstance(rows,list) and len(rows)==len(c["lines"]))
        warnings.append("逐窗口筛查严格局部极大值，未扣底或分峰。重叠窗口可能重复命中。来源 · "+c["source"])
    elif kind=="chart":
        style=worker(spec,points)
        ensure(style==c["style"])
    elif kind=="export":
        # Verify the entire conversion before archiving, without writing a file.
        payload=worker(spec,points).encode()
        params["file_sha256"]=sha256(payload).hexdigest()
    xs,ys=zip(*points)
    if rows is None:
        rows=[dict(X=x,Y=y) for x,y in points]
    # Store full precision for publication and for subsequent derived curves.
    result=dict(summary=f"{spec['name']} · v{spec['version']} · {len(points)} 点",
                axis=analysis.AXIS[axis],ylabel=label,rows=rows,warnings=warnings,
                extension_chart=style,series=[dict(label=label,x=list(xs),y=list(ys))])
    return params,result


def materialize(store,body,folder):
    project=body["project"]
    record=store.result(project,body.get("result"))
    ensure(record["operation"]=="extension","请选择扩展结果。")
    params=record["params"]
    data=record["data"]
    proof=params["provenance"]
    asset=store.asset(project,record["asset"])
    ensure(input_record(asset)["sha256"]==proof["inputs"][0]["sha256"] and
           sha256(pack(data).encode()).hexdigest()==proof["output_sha256"],"原件或派生结果校验失败。")
    kind=params["kind"]
    ensure(kind in ("parser","algorithm","export"),"该扩展请使用出版工具。")
    ensure(params["axis"] in AXES and isinstance(data.get("rows"),list)
           and 3<=len(data["rows"])<=MAX_POINTS
           and all(isinstance(r,dict) and finite(r.get("X")) and finite(r.get("Y")) for r in data["rows"]),
           "扩展记录缺少有效的逐点数据。")
    points=[(r["X"],r["Y"]) for r in data["rows"]]
    if kind=="export":
        spec=resolve(store,params)
        ensure(spec["kind"]=="export")
        fmt=spec["config"]["format"]
        raw=worker(spec,points).encode()
        ensure(sha256(raw).hexdigest()==params["file_sha256"],"格式转换与归档时的校验值不符。")
        folder.mkdir(parents=True,exist_ok=True)
        path,key=outputs.save_registered(store,project,"extension",folder/f"扩展-{record['id']}.{fmt}",
                                         [(record["id"],None)],raw)
        return dict(path=str(path),output=key)
    axis=params["axis"]
    stream=io.StringIO(newline="")
    writer=csv.writer(stream)
    writer.writerow((analysis.AXIS[axis],"Y"))
    writer.writerows(points)
    origin=dict(result=record["id"],output_sha256=proof["output_sha256"],source=asset["id"],
                source_sha256=asset["sha256"],plugin=params["id"],digest=params["digest"])
    derived=store.import_file(project,f"扩展-{record['id']}.csv",axis,stream.getvalue().encode("utf-8-sig"),
                              derivation=origin)
    return dict(asset=derived["id"])


def handle(store,body,folder):
    action=body.get("action")
    if action in ("catalog","inspect","install","set"):
        return manage(store,body)
    ensure(isinstance(body.get("project"),str),"请选择项目。")
    if action=="run":
        ensure(isinstance(body.get("asset"),str),"请选择原件。")
        result=store.calculate(body["project"],body["asset"],"extension",
                               {k:body[k] for k in ("id","digest","channel") if k in body})
        return dict(result=result["id"])
    if action=="materialize":
        ensure(isinstance(body.get("result"),str))
        return materialize(store,body,folder)
    raise ValueError("未知扩展操作。")
