"""Portable data-only project packages. Resolve relationships before asking for export consent."""
from collections import defaultdict
from contextlib import contextmanager
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from uuid import uuid4
from zipfile import BadZipFile, ZipFile

from . import archive, documents, outputs, tables
from .store import Projects, now, pack

ID=re.compile(r"[a-f0-9]{32}")
IDS=re.compile(r'"([a-f0-9]{32})"')
LINE=96*1024*1024
CHUNK=1024*1024
EXTRAS=("layouts","drafts","presets")
PRESETS=("instrument","publication","panels","xrd")
VERSION=1


def require(ok,reason="项目包内容无效或版本不匹配。"):
    if not ok:
        raise ValueError(reason)


def scope(db,base):
    """Follow provenance, method sources and all members of a cross-project workflow."""
    projects={row["id"]:row["name"] for row in db.execute("SELECT id,name FROM projects ORDER BY rowid")}
    if base is None:
        return projects,None
    require(isinstance(base,str) and base in projects,"请选择要导出的项目。")
    owners={p:p for p in projects}
    for table in ("assets","results","workflow_groups","workflow_runs","outputs"):
        owners.update(db.execute(f"SELECT id,project FROM {table}"))
    links=defaultdict(set)
    for table,field in (("results","params"),("workflow_runs","state"),("workflow_groups","members")):
        for project,raw in db.execute(f"SELECT project,{field} FROM {table}"):
            links[project].update(IDS.findall(raw))
    for key,source in db.execute("SELECT id,source FROM method_templates"):
        owners[key]=owners.get(source)
    for p,t in db.execute("SELECT project,template FROM analysis_jobs"):
        links[p].add(t)
    for p,asset in db.execute("SELECT j.project,i.asset FROM analysis_jobs j JOIN analysis_items i ON j.id=i.job"):
        links[p].add(asset)
    for p,result in db.execute("SELECT o.project,l.result FROM outputs o JOIN output_results l ON l.output=o.id"):
        links[p].add(result)
    # A group member also needs the group record when it is selected on its own.
    for p,raw in db.execute("SELECT project,members FROM workflow_groups"):
        for member in json.loads(raw):
            links[owners[member]].add(p)
    selected=set()
    refs=set()
    todo=[base]
    while todo:
        p=todo.pop()
        if p in selected:
            continue
        selected.add(p)
        refs.update(links[p])
        todo.extend(owners[k] for k in links[p] if owners.get(k) and owners[k] not in selected)
    return {k:v for k,v in projects.items() if k in selected},refs


def rows(db,table,all_data):
    if table in EXTRAS:
        if not any(r[1]==table for r in db.execute("PRAGMA database_list")):
            return ()
        select=("SELECT * FROM layouts.layouts" if table=="layouts" else
                "SELECT project,asset,sha,data FROM drafts.sheets")
        return db.execute(select+" WHERE project IN chosen ORDER BY rowid")
    if all_data:
        return db.execute(f"SELECT * FROM {table} ORDER BY rowid")
    where={
        "projects":"id IN chosen",
        "analysis_items":"job IN (SELECT id FROM analysis_jobs WHERE project IN chosen)",
        "method_templates":"""source IN (SELECT id FROM results WHERE project IN chosen)
            OR id IN (SELECT template FROM analysis_jobs WHERE project IN chosen)""",
        # A revised run can still use results created with an earlier template.
        # Follow their recorded origin only within the selected run and asset.
        "workflow_templates":"""id IN (SELECT template FROM workflow_runs WHERE project IN chosen)
            OR id IN (SELECT template FROM workflow_groups WHERE project IN chosen)
            OR id IN (SELECT json_extract(f.value,'$.template') FROM workflow_runs w,
                      json_each(w.state,'$.failures') f WHERE w.project IN chosen)
            OR id IN (SELECT json_extract(r.params,'$.provenance.workflow.template')
                      FROM results r JOIN workflow_runs w
                        ON w.id=json_extract(r.params,'$.provenance.workflow.run')
                       AND w.project=r.project AND w.asset=r.asset
                      WHERE r.project IN chosen)""",
        "output_results":"output IN (SELECT id FROM outputs WHERE project IN chosen)",
        "peak_library":"id IN refs","gem_library":"id IN refs",
    }.get(table,"project IN chosen")
    return db.execute(f"SELECT * FROM {table} WHERE {where} ORDER BY rowid")


@contextmanager
def source(store,base):
    with store.connect() as db:
        for alias,suffix in (("layouts",".layout"),("drafts",".drafts")):
            path=Path(str(store.path)+suffix)
            if path.is_file():
                require(not path.is_symlink(),"工作台附属文件不能为链接。")
                db.execute(f"ATTACH DATABASE ? AS {alias}",(str(path),))
        db.execute("BEGIN")
        # Hold the three read views while encoding records. Exported files are checked separately.
        for alias in ("main","layouts","drafts"):
            if any(r[1]==alias for r in db.execute("PRAGMA database_list")):
                db.execute(f"SELECT 1 FROM {alias}.sqlite_master LIMIT 1").fetchone()
        projects,refs=scope(db,base)
        db.execute("CREATE TEMP TABLE chosen(id TEXT PRIMARY KEY)")
        db.executemany("INSERT INTO chosen VALUES(?)",((k,) for k in projects))
        db.execute("CREATE TEMP TABLE refs(id TEXT PRIMARY KEY)")
        db.executemany("INSERT INTO refs VALUES(?)",((k,) for k in refs or ()))
        yield db,projects


def output_path(folder,item):
    name=item["filename"]
    require(outputs.valid_filename(name),"发现无法安全恢复的导出文件名，请检查导出历史。")
    path=folder/name
    require(not folder.is_symlink() and not path.is_symlink() and path.resolve().parent==folder.resolve()
            and folder.resolve().parent==folder.parent.resolve(),
            "导出件路径不能为链接或指向目录外。")
    return path


def preset_files(root):
    parent=root/"个人预设"
    for domain in PRESETS:
        folder=parent/domain
        if not folder.is_dir():
            continue
        require(not parent.is_symlink() and not folder.is_symlink() and
                folder.resolve().is_relative_to(root.resolve()),"个人预设目录不能指向数据目录外。")
        for path in sorted(folder.glob("*.json")):
            if ID.fullmatch(path.stem):
                require(not path.is_symlink() and path.is_file() and path.stat().st_size<=256*1024,
                        "个人预设包含无效文件。")
                yield domain,path


def check_preset(value):
    require(isinstance(value,dict) and set(value)=={"title","value"}
            and isinstance(value["title"],str) and 0<len(value["title"])<=80
            and isinstance(value["value"],dict) and len(pack(value["value"]))<=32768,"个人预设格式无效。")
    return value


def presets(root,base):
    if base is None:
        for domain,path in preset_files(root):
            yield dict(domain=domain,key=path.stem,preset=check_preset(json.loads(path.read_bytes())))


def describe(db,projects,base,folder,preset_rows,automatic=False):
    files=[]
    seen=set()
    for r in rows(db,"outputs",base is None):
        item=dict(r)
        key=item["filename"].casefold()
        require(key not in seen,"导出历史有同名文件，请核对。")
        seen.add(key)
        path=output_path(folder,item)
        status="missing"
        if path.is_file():
            with path.open("rb") as fp:
                status="verified" if path.stat().st_size==item["size"] and outputs.digest(fp)==item["sha256"] else "changed"
        files.append(dict(item,status=status))
    counts={}
    h=sha256()
    for table in (*archive.TABLES,*EXTRAS):
        count=0
        if automatic:
            continue
        source_rows=preset_rows if table=="presets" else rows(db,table,base is None)
        for row in source_rows:
            # Bind every field to the review. Asset content is separately verified during output.
            obj=dict(row)
            if table=="assets":
                obj.pop("content")
            h.update(pack(obj).encode())
            count+=1
        counts[table]=count
    summary=dict(base=base,projects=[dict(id=k,name=v) for k,v in projects.items()],counts=counts,
                 files=files,unavailable=sum(i["status"]!="verified" for i in files))
    h.update(pack(summary).encode())
    return dict(summary,review=h.hexdigest())


def preview(store,root,base):
    with source(store,base) as (db,projects):
        return describe(db,projects,base,root/"分析结果",presets(root,base))


def records(db,table,all_data):
    for row in rows(db,table,all_data):
        if table=="results":
            proof=json.loads(row["params"]).get("provenance",{})
            if proof.get("output_sha256"):
                require(sha256(row["data"].encode()).hexdigest()==proof["output_sha256"],"分析结果摘要校验失败。")
        line=archive.encode_row(table,row)
        require(len(line)<LINE,"单条归档记录过大，无法保证还原。")
        yield line


def stream_file(path):
    with path.open("rb") as f:
        while chunk:=f.read(CHUNK):
            yield chunk


def write(sink,name,chunks):
    digest=sha256()
    size=count=0
    with sink.open(name,"w",force_zip64=True) as out:
        for raw in chunks:
            digest.update(raw)
            count+=1
            size+=len(raw)
            out.write(raw)
    return dict(count=count,size=size,sha256=digest.hexdigest())


def build(store,root,sink,base=None,review=None,allow_missing=False,automatic=False):
    folder=root/"分析结果"
    indexes={}
    extra={}
    created=now()
    with source(store,base) as (db,projects):
        saved_presets=list(presets(root,base))
        desc=describe(db,projects,base,folder,saved_presets,automatic)
        if not automatic:
            require(review==desc["review"],"项目或文件已变化，请重新预览导出范围。")
            require(not desc["unavailable"] or allow_missing is True,"有导出文件缺失或已变化，请先核对。")
        for table in (*archive.TABLES,*EXTRAS):
            chunks=records(db,table,base is None) if table!="presets" else (
                (pack(row)+"\n").encode() for row in saved_presets)
            part=write(sink,table+".jsonl",chunks)
            desc["counts"][table]=part["count"]
            if table in EXTRAS:
                extra[table]=part
            else:
                indexes[table]=dict(count=part["count"],sha256=part["sha256"])
    manifest=pack(dict(schema=8,created=created,tables=indexes)).encode()
    write(sink,"manifest.json",[manifest])
    for item in desc["files"]:
        if item["status"]!="verified":
            continue
        path=output_path(folder,item)
        result=write(sink,"outputs/"+item["id"],stream_file(path))
        require(result["sha256"]==item["sha256"] and result["size"]==item["size"],"导出文件在打包时发生变化。")
    meta=dict(schema=VERSION,created=created,base=base,manifest=sha256(manifest).hexdigest(),extra=extra,
              files={f["id"]:f["status"] for f in desc["files"]})
    data=pack(meta).encode()
    require(len(data)<=16*1024*1024,"项目包清单过大。")
    write(sink,"protection.json",[data])
    return desc


def export(store,root,body,*,target=None):
    require("project" in body and body.get("confirmed") is True,"请先确认项目范围。")
    path = target or root/"项目包"/f"科研项目-{uuid4().hex[:12]}.crystalproject"
    path.parent.mkdir(parents=True, exist_ok=True)
    with archive.new_bundle(path) as bundle:
        desc=build(store,root,bundle,body["project"],body.get("review"),body.get("allow_missing"))
    return dict(path=str(path),counts=desc["counts"],unavailable=desc["unavailable"])


def unique(pairs):
    require(len(pairs)==len(dict(pairs)),"项目包包含重复字段。")
    return dict(pairs)


def extras(bundle,table,spec):
    digest=sha256()
    count=size=0
    with bundle.open(table+".jsonl") as stream:
        while raw:=stream.readline(LINE):
            require(raw.endswith(b"\n") and len(raw)<LINE)
            digest.update(raw)
            size+=len(raw)
            count+=1
    require(spec==dict(count=count,size=size,sha256=digest.hexdigest()),"工作台附属数据校验失败。")
    # Verify the entire stream before using identifiers or writing drafts.
    # A second streaming pass avoids buffering multiple large tables.
    with bundle.open(table+".jsonl") as stream:
        while raw:=stream.readline(LINE):
            require(raw.endswith(b"\n") and len(raw)<LINE)
            yield json.loads(raw,object_pairs_hook=unique)


def restore_extra(bundle,store,meta):
    for row in extras(bundle,"presets",meta["extra"]["presets"]):
        require(meta["base"] is None and row["domain"] in PRESETS and ID.fullmatch(row["key"]))
        folder=store.path.parent.parent/"个人预设"/row["domain"]
        folder.mkdir(parents=True,exist_ok=True)
        with (folder/(row["key"]+".json")).open("xb") as file:
            file.write(pack(check_preset(row["preset"])).encode())
    seen=set()
    for row in extras(bundle,"layouts",meta["extra"]["layouts"]):
        key=row["project"]
        require(key not in seen)
        seen.add(key)
        documents.layout(store,store.overview(key),json.loads(row["state"]))
    seen=set()
    for row in extras(bundle,"drafts",meta["extra"]["drafts"]):
        key=row["asset"]
        require(key not in seen)
        seen.add(key)
        draft=json.loads(row["data"])
        tables.handle(store,dict(action="draft",project=row["project"],asset=key,sha256=row["sha"],
                                 columns=draft["columns"],rows=draft["rows"],header=draft["header"]))


def unpack(bundle,target):
    names=bundle.namelist()
    require(len(set(names))==len(names) and bundle.getinfo("protection.json").file_size<=16*1024*1024)
    meta=json.loads(bundle.read("protection.json"),object_pairs_hook=unique)
    require(type(meta["schema"]) is int and meta["schema"]==VERSION and isinstance(meta["files"],dict))
    require(bundle.getinfo("manifest.json").file_size<=65536)
    raw=bundle.read("manifest.json")
    require(sha256(raw).hexdigest()==meta["manifest"] and json.loads(raw)["schema"]==8,"主清单校验失败。")
    expected={"manifest.json","protection.json",*(k+".jsonl" for k in (*archive.TABLES,*EXTRAS))}
    for key,status in meta["files"].items():
        require(ID.fullmatch(key) and status in ("verified","missing","changed"))
        if status=="verified":
            expected.add("outputs/"+key)
    require(set(names)==expected,"项目包有多余或缺失的文件。")
    result=archive.restore_data(bundle,target)
    store=Projects(target/"项目"/"projects.sqlite3")
    restore_extra(bundle,store,meta)
    folder=target/"分析结果"
    folder.mkdir()
    seen=set()
    with store.connect() as db:
        require(meta["base"] is None or db.execute("SELECT 1 FROM projects WHERE id=?",(meta["base"],)).fetchone())
        require({r[0] for r in db.execute("SELECT id FROM outputs")}==set(meta["files"]))
        for row in db.execute("SELECT * FROM outputs"):
            path=output_path(folder,row)
            name=path.name.casefold()
            require(name not in seen,"导出文件名冲突。")
            seen.add(name)
            if meta["files"][row["id"]]!="verified":
                continue
            member="outputs/"+row["id"]
            require(bundle.getinfo(member).file_size==row["size"])
            digest=sha256()
            with bundle.open(member) as stream,path.open("xb") as out:
                while chunk:=stream.read(CHUNK):
                    digest.update(chunk)
                    out.write(chunk)
            require(digest.hexdigest()==row["sha256"],"项目包中的导出文件校验失败。")
        for row in db.execute("SELECT data,params FROM results"):
            proof=json.loads(row["params"]).get("provenance",{})
            if proof.get("output_sha256"):
                require(sha256(row["data"].encode()).hexdigest()==proof["output_sha256"],"分析记录与来源不一致。")
    return dict(result,unavailable=sum(v!="verified" for v in meta["files"].values()))


def restore(path,root):
    require(path.suffix.lower()==".crystalproject","请选择 .crystalproject 文件。")
    return _restore_package(path,root)


def _restore_package(path_or_stream,root):
    """Accept a validated project path or the vault's open temporary file."""
    destination=root/"恢复副本"
    destination.mkdir(parents=True,exist_ok=True)
    target=destination/uuid4().hex[:12]
    try:
        with TemporaryDirectory(dir=destination,prefix=".restoring-") as work:
            source=Path(work)/"data"
            with ZipFile(path_or_stream) as bundle:
                result=unpack(bundle,source)
            source.rename(target)
        return dict(result,path=str(target),copy=target.name)
    except (LookupError,BadZipFile,TypeError,AttributeError,RecursionError,UnicodeError,RuntimeError) as exc:
        raise ValueError("项目包损坏或缺少必要数据，原库保持不变。") from exc
