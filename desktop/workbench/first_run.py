"""Per-user welcome preferences and explicitly requested, data-only components."""
from functools import lru_cache
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import shutil
import stat
import tempfile
import threading
from urllib.parse import urlsplit
from urllib.request import Request, HTTPRedirectHandler, build_opener
from zipfile import ZipFile

import jws2csv as engine
from core import settings
from . import practice_files


def preferences_path():
    return Path(os.environ.get("LOCALAPPDATA") or Path.home())/"CrystalDataToolkit"/"welcome.json"


def preferences():
    try:
        saved=json.loads(preferences_path().read_bytes())
        if saved.get("language") in ("zh","en") and saved.get("completed") is True:
            return dict(language=saved["language"],completed=True)
    except (OSError,ValueError,AttributeError):
        pass
    return dict(language=engine.detect_ui_lang(),completed=False)


def save(language):
    if language not in ("zh","en"):
        raise ValueError("请选择简体中文或 English。")
    path=preferences_path()
    path.parent.mkdir(parents=True,exist_ok=True)
    data=dict(language=language,completed=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as folder:
        temp=Path(folder)/"welcome.json"
        temp.write_text(json.dumps(data),encoding="utf-8")
        temp.replace(path)
    return data


def example_path(root):
    return root/"学习资料"/"科研工作台-合成示例-v50-8.crystalproject"


@lru_cache(maxsize=2)
def _handout(key):
    from . import learning_docs, algorithm_guide
    return (learning_docs if key=="guide" else algorithm_guide).html()


_TITLES = {"guide":"使用说明书与实操课程", "methods":"科研算法说明", "samples":"合成练习"}


def targets(root):
    study=root/"学习资料"
    # A content change creates a separate edition, preserving any local annotations.
    editions = {k:sha256(_handout(k)).hexdigest()[:12] for k in ("guide","methods")}
    files={**{k:(study/f"{_TITLES[k]}-v50-{v}.html",) for k,v in editions.items()},
           "samples":(study/"合成练习-v50-5",),
           "example":(example_path(root),)}
    for p in engine.all_packages():
        key=p["key"]
        files[key]=tuple(root/"RRUFF数据包"/(key+suffix) for suffix in (".zip",".index.csv"))
    return files


def _plain(path, *, folder=False):
    try:
        attrs = path.lstat()
        return (not getattr(attrs, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
                and (stat.S_ISDIR if folder else stat.S_ISREG)(attrs.st_mode))
    except OSError:
        return False


def _repairable(archive, index):
    return (_plain(archive.parent, folder=True) and _plain(archive)
            and not os.path.lexists(index))


def catalog(root):
    info={"guide":dict(label="离线手册与课程",en="Offline handbook and courses",size="< 1 MB"),
          "samples":dict(label="合成练习文件与参考结构",en="Practice files and reference structure",size="< 5 MB",
                         examples_count=len(practice_files.FILES))}
    info["methods"] = dict(label="科研算法说明 · 可检索，含手算示例", en="Algorithm guide with worked examples (Chinese)",size="< 1 MB")
    info["example"] = dict(label="示例工程 · 从项目保护与迁移打开", en="Example project · open in Project protection", size="< 5 MB")
    for p in engine.all_packages():
        info[p["key"]]=dict(label=p["kind"]+" · "+p["label"],en=p["key"].replace("_"," "),size=p["size"])
    rows=[]
    for key,paths in targets(root).items():
        have=[p.exists() for p in paths]
        state="missing" if not any(have) else "ready" if all(have) else "partial"
        if len(paths) == 2:
            archive,index = paths
            if any(os.path.lexists(p) for p in paths):
                if not (_plain(archive.parent, folder=True) and _plain(archive) and _plain(index)):
                    state = "partial"
            info[key]["repairable"] = state == "partial" and _repairable(archive,index)
        if key in _TITLES:
            current = paths[0]
            if state == "ready":
                if key == "samples":
                    expected = ["教学晶胞.cif", "示例工程/练习索引.txt",
                                *("示例工程/"+n for n in practice_files.FILES)]
                    if any(not (current/n).is_file() for n in expected):
                        state = "partial"
                elif not current.is_file():
                    state = "partial"
            info[key]["upgrade"] = state=="missing" and any(current.parent.glob(_TITLES[key]+"-v50-*"))
        if len(paths)==1 and state=="ready":
            info[key]["path"]=str(paths[0])
        rows.append(dict(key=key,network=len(paths)>1,state=state,
                         filename=package_name(key) if len(paths)>1 else None,**info[key]))
    return rows


class Cancelled(Exception):
    pass


def package_name(key):
    return Path(urlsplit(engine._package_url(engine.rruff_package(key))).path).name


def allowed(url):
    p=urlsplit(url)
    if p.scheme!="https" or p.netloc.lower() not in {"rruff.net","www.rruff.net","rruff.info","www.rruff.info"}:
        raise ValueError("下载地址不在 RRUFF HTTPS 来源清单内。")
    return url


class Redirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        return super().redirect_request(req,fp,code,msg,headers,allowed(newurl))


def fetch(url):
    return build_opener(Redirect).open(Request(allowed(url),headers={"User-Agent":"CrystalDataToolkit"}),timeout=25)


def samples(folder,stage,check):
    from . import tutorial
    from .store import Projects
    folder.mkdir()
    db=Projects(stage/"examples.db")
    for kind in ("raman","xrd","gem"):
        check()
        project=tutorial.create(db,kind)["project"]
        if kind=="gem":
            tutorial.paired(db,project)
        with db.connect() as conn:
            for row in conn.execute("SELECT name,content FROM assets WHERE project=?",(project,)):
                (folder/Path(row["name"]).name).write_bytes(row["content"])
    lines=["h,k,l,two_theta_deg,u_deg"]
    for i,n in enumerate([1,2,3,4,5,6,8,9,10]):
        h,k,l=[(1,0,0),(1,1,0),(1,1,1),(2,0,0),(2,1,0),(2,1,1),(2,2,0),(3,0,0),(3,1,0)][i]
        angle=math.degrees(2*math.asin(1.5406*math.sqrt(n)/(2*5)))+.045
        lines.append(f"{h},{k},{l},{angle:.9f},0.003")
    (folder/"立方索引峰表.csv").write_text("\n".join(lines)+"\n",encoding="utf-8")
    (folder/"合成标尺.png").write_bytes(tutorial.scale_target())
    (folder/"合成透过率.csv").write_bytes(tutorial.transmission())
    (folder/"中性滤光片.csv").write_bytes(tutorial.neutral_filter())
    for filename,raw in tutorial.group_samples():
        (folder/filename).write_bytes(raw)
    for filename,raw in tutorial.width_tables().items():
        (folder/filename).write_bytes(raw)
    practice_files.install(folder, check)
    (folder/"README.txt").write_text(
        "打开「示例工程/练习索引.txt」查看多工作表、GSAS-II、仪器原谱和整批定量的操作提示。\n"
        "示例工程/论文制图含 32 个教学文件和公开堇青石结构 COD 1527410。仅供练习，不能作矿物鉴定依据。\n"
        "Teaching data and COD 1527410 for practice only.\n"
        "立方索引峰表.csv 为独立几何示例，与教学硅 CIF 无关。按普通表格导入，索引峰表精修，"
        "列号 1 2 3 4 5，立方，λ = 1.5406 Å，联合拟合零点。\n"
        "Indexed table: cubic a = 5 Å, wavelength 1.5406 Å, fit zero shift +0.045°.\n"
        "窗口对照-1 和 -2 为 532 nm 教学拉曼，强度 counts，460–470 cm⁻¹ 闭窗均值为 465 cm⁻¹。\n"
        "联合前后两组观察与拉曼谱可在学习中心打开配对练习，测点 P4、平行方向、532 nm、counts。相对密度差值 +0.02。\n"
        "中性滤光片.csv 为 50% 等透过率，选 D65、2°、光程 1 mm、%T、全波段，应得到 Y = 50。\n"
        "合成标尺.png 用白线 100 μm 校准，黄色线长 120 μm。合成透过率.csv 按 UV–Vis–NIR 百分比换算，"
        "端点扣底后两峰位于 460、620 nm，面积分别为 18、15 A · nm。\n"
        "合成标准峰宽.csv 和合成样品峰宽.csv 按普通表格导入，峰宽单位度。用标准表校准并归档，"
        "再从样品表引用校准，取前两列。仪器 Demo，标准样 S1，高斯扣除，平方模型，λ = 1.5406 Å，K = 0.9。"
        "也可直接使用样品表的三列数据，见学习中心「从峰宽分离尺寸和应变」。\n"
        "Gaussian synthetic widths, quadratic W-H model. D = 80 nm, strain = 0.002.\n"
        "合成拉曼.csv 双峰 464、608 cm⁻¹。教学晶胞.cif 对应合成偏移谱 +0.08°。"
        "三次合成观察相对密度均值 2.65。\n",encoding="utf-8-sig")


def publish(src,dst):
    # Both files are on the same volume. Never replace a pre-existing package.
    if os.name=="nt" or src.is_dir():
        if dst.exists():
            raise FileExistsError
        src.rename(dst)
    else:
        os.link(src,dst)


class Installer:
    def __init__(self,opener=fetch):
        self.opener=opener
        self.lock=threading.RLock()
        self.stop=threading.Event()
        self.task=dict(state="idle",done=[],failed=[],remaining=[])

    def status(self):
        with self.lock:
            return {k:list(v) if isinstance(v,list) else v for k,v in self.task.items()}

    def update(self,**fields):
        with self.lock:
            self.task.update(fields)

    def check(self):
        if self.stop.is_set():
            raise Cancelled

    def download(self,key,path):
        pkg=engine.rruff_package(key)
        limit=min(512*1024**2,max(16*1024**2,int(engine.package_bytes(pkg)*3)))
        self.update(stage="download")
        with self.opener(engine._package_url(pkg)) as response:
            if "html" in response.headers.get("Content-Type","").lower():
                self.update(stage="browser")
                raise ValueError("请在浏览器获取 ZIP 后导入。")
            size=int(response.headers.get("Content-Length",0))
            if size<0 or size>limit or shutil.disk_usage(path.parent).free<(size or limit)+1024**2:
                raise ValueError("数据包过大或可用空间不足。")
            got=0
            with path.open("xb") as f:
                while True:
                    self.check()
                    chunk=response.read(128*1024)
                    if not chunk:
                        break
                    got+=len(chunk)
                    if got>limit:
                        raise ValueError("数据包超过预期大小。")
                    f.write(chunk)
                    self.update(received=got,total=size)
            if size and got!=size:
                raise ValueError("下载不完整。")


    def verify(self,path,index):
        self.update(stage="verify")
        with ZipFile(path) as z:
            files=z.infolist()
            if (not files or len(files)>100000 or sum(f.file_size for f in files)>2*1024**3
                    or any(f.file_size>64*1024**2 or chr(10) in f.filename or chr(13) in f.filename for f in files)
                    or not any(f.filename.lower().endswith((".txt",".jdx",".dx",".csv",".xy",".dat",".dif")) for f in files)):
                raise ValueError("无效的参考数据包。")
            for f in files:
                self.check()
                if not f.is_dir():
                    with z.open(f) as item:
                        while item.read(128*1024):
                            self.check()
        self.update(stage="index")
        rows=engine.rruff_archive_rows(path,lambda *_:self.check())
        if not rows:
            raise ValueError("数据包没有可检索条目。")
        with index.open("w",encoding="utf-8-sig",newline="") as f:
            for row in rows:
                f.write(",".join(row)+"\n")

    def install(self,key,paths,local):
        first=paths[0]
        first.parent.mkdir(exist_ok=True,parents=True)
        if any(p.exists() for p in paths):
            raise FileExistsError
        with tempfile.TemporaryDirectory(dir=first.parent) as work:
            stage=Path(work)
            item=stage/first.name
            if key in ("guide","methods"):
                item.write_bytes(_handout(key))
            elif key=="example":
                from .example_project import generate
                generate(item,self.check)
            elif key=="samples":
                samples(item,stage,self.check)
            else:
                index=stage/paths[1].name
                if local:
                    self.update(stage="copy")
                    if local.stat().st_size>512*1024**2:
                        raise ValueError("文件超过 512 MiB。")
                    shutil.copyfile(local,item)
                else:
                    self.download(key,item)
                self.verify(item,index)
            self.check()
            publish(item,first)
            if len(paths)>1:
                publish(index,paths[1])

    def repair_index(self, paths):
        archive, index = paths
        if not _repairable(archive, index):
            raise FileExistsError
        def fingerprint(info):
            return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns
        before = fingerprint(archive.lstat())
        if not 0 < before[2] <= 512*1024**2:
            raise ValueError("数据包为空或超过 512 MiB。")
        with tempfile.TemporaryDirectory(dir=archive.parent) as work, archive.open("rb") as stream:
            # Both ZIP inspection and index generation use the same open file.
            if before != fingerprint(os.fstat(stream.fileno())):
                raise ValueError("参考库文件有变化。")
            staged = Path(work)/index.name
            self.verify(stream, staged)
            self.check()
            if (not _repairable(archive, index)
                    or before != fingerprint(archive.lstat())
                    or before != fingerprint(os.fstat(stream.fileno()))):
                raise ValueError("补建期间参考库文件有变化，请重新核对。")
            publish(staged, index)

    def run(self,keys,files,local,*,repair=False):
        try:
            for key in keys:
                self.check()
                self.update(key=key,stage="prepare",received=0,total=0)
                try:
                    if repair:
                        self.repair_index(files[key])
                    else:
                        self.install(key,files[key],local.get(key))
                except Cancelled:
                    raise
                except Exception as ex:
                    reason="exists" if isinstance(ex,FileExistsError) else "failed"
                    with self.lock:
                        self.task["failed"].append(dict(key=key,stage=self.task["stage"],reason=reason))
                else:
                    with self.lock:
                        self.task["done"].append(key)
                with self.lock:
                    self.task["remaining"].remove(key)
            self.update(state="finished")
        except Cancelled:
            self.update(state="cancelled")

    def handle(self,body):
        action=body.get("action")
        with self.lock:
            if action=="preferences":
                return preferences()
            if action=="save":
                return save(body.get("language"))
            if action=="cancel":
                self.stop.set()
                return self.status()
            if action=="status":
                return self.status()
            root=Path(settings.data_root())
            if action=="website":
                key=body.get("key")
                if not isinstance(key,str) or not engine.rruff_package(key):
                    raise ValueError("未知参考库。")
                os.startfile(allowed(engine._package_url(engine.rruff_package(key))))
                return dict(ok=True)
            if action=="catalog":
                return dict(path=str(root),study_path=str(root/"学习资料"),items=catalog(root),task=self.status())
            if action=="open_study":
                path = root/"学习资料"
                if (set(body)!={"action"} or not path.is_dir() or path.resolve().parent != root.resolve()
                        or not any(not v["network"] and v["state"]=="ready" for v in catalog(root))):
                    raise ValueError("请先安装可用的离线学习资料。")
                os.startfile(str(path), "explore")
                return dict(ok=True)
            if action not in ("install", "repair_index") or self.task["state"]=="running":
                raise ValueError("安装操作无效或已有安装任务在运行。")
            files=targets(root)
            if action == "repair_index":
                key = body.get("key")
                if (set(body) != {"action", "key", "confirm"} or body.get("confirm") is not True
                        or not isinstance(key, str) or len(files.get(key, ())) != 2
                        or not _repairable(*files[key])):
                    raise ValueError("请先确认补建。只允许校验现有本地参考包并补建缺失索引。")
                self.stop.clear()
                self.task = dict(action=action,state="running",stage="prepare",
                                 key=key,done=[],failed=[],remaining=[key])
                self.worker = threading.Thread(target=self.run, args=([key], files, {}),
                                               kwargs={"repair":True}, daemon=True)
                self.worker.start()
                return self.status()
            keys=body.get("keys")
            local=body.get("local",{})
            if not isinstance(local,dict) or not isinstance(keys,list):
                raise ValueError("请指定组件。")
            for key,value in local.items():
                if (key not in keys or not engine.rruff_package(key) or not isinstance(value,str) or
                    not Path(value).is_absolute() or Path(value).name.lower()!=package_name(key).lower()
                    or not Path(value).is_file()):
                    raise ValueError("请选择与 RRUFF 数据包名称一致的本机 ZIP 文件。")
            if (not isinstance(keys,list) or not 1<=len(keys)<=len(files)
                    or any(not isinstance(k,str) or k not in files for k in keys) or len(set(keys))!=len(keys)
                    or body.get("confirm") is not True or
                    (any(len(files[k])>1 and k not in local for k in keys) and body.get("online") is not True)):
                raise ValueError("请确认要安装的组件和联网范围。")
            if any(os.path.lexists(p) for k in keys for p in files[k]):
                raise ValueError("已存在的组件不会被覆盖，请刷新列表。")
            self.stop.clear()
            self.task=dict(state="running",stage="prepare",done=[],failed=[],remaining=list(keys))
            self.worker=threading.Thread(target=self.run,args=(list(keys),files,{k:Path(v) for k,v in local.items()}),daemon=True)
            self.worker.start()
            return self.status()


installer=Installer()
