"""Opt-in release discovery and verified download. No installation or execution."""
import hashlib
import json
import os
from pathlib import Path
from contextlib import contextmanager, suppress
from copy import deepcopy
import re
import tempfile
import threading
import time
from http.client import HTTPException, HTTPResponse
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

REPO = "qdTXTbp/crystal-data-toolkit"
FEED = f"https://api.github.com/repos/{REPO}/releases/latest"
DOWNLOAD = f"https://github.com/{REPO}/releases/download/"
MIRROR = f"https://cnb.cool/{REPO}/-/releases/download/"
SUFFIXES = {"setup":"setup.exe", "portable":"portable.zip"}
LIMIT = 2 * 1024**3
DAY = 86400


def version(tag):
    if not isinstance(tag,str) or not re.fullmatch(r"v?[0-9]{1,6}\.[0-9]{1,6}(?:\.[0-9]{1,6})?",tag):
        raise ValueError("版本号无效。")
    parts = tuple(map(int,tag.removeprefix("v").split(".")))
    return parts if len(parts)==3 else (*parts,0)


def installed():
    manifest = Path(__file__).resolve().parents[1] / "flutter_ui" / "pubspec.yaml"
    line = next((line for line in manifest.read_text(encoding="utf-8").splitlines()
                 if line.startswith("version:")), "")
    value = line.partition(":")[2].strip().split("+")[0]
    version(value)
    return value


def check_redirect(url,newurl):
    dest=urlsplit(newurl)
    hosts=({"asset.cnb.cool"} if urlsplit(url).hostname in ("cnb.cool","asset.cnb.cool")
           else {"release-assets.githubusercontent.com","objects.githubusercontent.com"})
    if url==FEED or dest.scheme!="https" or dest.netloc not in hosts:
        raise ValueError("发布地址重定向异常，已停止。")


class TrustedRedirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        check_redirect(req.full_url,newurl)
        return super().redirect_request(req,fp,code,msg,headers,newurl)


@contextmanager
def fetch(url,*,track=None):
    if os.name=="nt":
        from . import windows_release
        if windows_release.executable().is_file():
            opened=False
            try:
                with windows_release.response(url,check_redirect,1024**2 if url==FEED else LIMIT,url==FEED,track) as stream:
                    opened=True
                    yield stream
                    return
            except HTTPError:
                raise
            except OSError:
                if opened:
                    raise
    with python_fetch(url) as response:
        yield response


def python_fetch(url):
    headers={"User-Agent":"CrystalDataToolkit-Desktop","Accept-Encoding":"identity"}
    if url==FEED:
        headers["Accept"]="application/vnd.github+json"
    client=build_opener(TrustedRedirect())
    return client.open(Request(url,headers=headers),timeout=12)


def parse_release(data):
    if (not isinstance(data,dict) or data.get("draft") is not False or
            data.get("prerelease") is not False or not isinstance(data.get("assets"),list)):
        raise ValueError("没有有效的正式版信息。")
    tag=data.get("tag_name")
    version(tag)
    # A zero patch may be omitted in package names, never in the URL's tag.
    # Reject ambiguous matches before filtering by digest or upload state.
    labels=[tag]
    if tag.count(".")==1:
        labels.append(tag+".0")
    elif tag.endswith(".0"):
        labels.append(tag[:-2])
    packages={}
    for kind,suffix in SUFFIXES.items():
        names=[f"CrystalDataToolkit-{label}-windows-{suffix}" for label in labels]
        matches=[a for a in data["assets"] if isinstance(a,dict) and a.get("name") in names]
        if len(matches)!=1:
            continue
        a=matches[0]
        name=a["name"]
        digest=a.get("digest")
        if (a.get("state")!="uploaded" or a.get("browser_download_url")!=DOWNLOAD+tag+"/"+name
                or type(a.get("size")) is not int or not 0<a["size"]<=LIMIT
                or not isinstance(digest,str) or not re.fullmatch(r"sha256:[a-fA-F0-9]{64}",digest)):
            continue
        packages[kind]=dict(name=name,size=a["size"],sha256=digest[7:].lower())
    return dict(tag=tag,packages=packages)


class Cancelled(Exception):
    pass


def verify_file(path,folder,total,expected,stop=None):
    """Re-read only this session's package. Never accept a client-supplied path."""
    try:
        if (path.is_symlink() or getattr(path.parent,"is_junction",lambda:False)() or
                path.parent.is_symlink() or path.resolve(strict=True).parent.parent!=folder.resolve() or
                not path.is_file()):
            raise ValueError("下载文件已移动或路径已改变，请重新下载。")
        digest=hashlib.sha256()
        with path.open("rb") as stream:
            before=os.fstat(stream.fileno())
            if before.st_size!=total:
                raise ValueError("下载文件大小已改变，请勿使用，建议重新下载。")
            size=0
            while block:=stream.read(512*1024):
                if stop is not None and stop.is_set():
                    raise Cancelled
                size+=len(block)
                if size>total:
                    break
                digest.update(block)
            after=path.stat()
        if (size!=total or not os.path.samestat(before,after) or before.st_mtime_ns!=after.st_mtime_ns or
                after.st_size!=total or digest.hexdigest()!=expected):
            raise ValueError("下载文件 SHA-256 复核失败，请勿使用，建议重新下载。")
    except (OSError,RuntimeError):
        raise ValueError("下载文件已移动或无法读取，请检查文件后重新下载。") from None


PREFS_LIMIT=4096
FAILURES={
    "network": "无法连接 GitHub，请检查网络或稍后重试。",
    "metadata": "发布信息格式异常，无法确认最新版本。",
    "interrupted": "上次更新检查未完成，请手动重新检查。",
}


def _failure_message(code):
    if type(code) is int and 100<=code<=599:
        return f"GitHub 暂不可用（HTTP {code}），请稍后重试。"
    return FAILURES.get(code) if isinstance(code,str) else None


def _unique_fields(pairs):
    data={}
    for key,value in pairs:
        if key in data:
            raise ValueError("重复的更新字段。")
        data[key]=value
    return data


def _notice(tag,checked):
    # Detect accidental changes only. A local hint never authorizes a download.
    version(tag)
    text=f"{FEED}|{checked}|{tag}".encode("ascii")
    return dict(tag=tag,checksum=hashlib.sha256(text).hexdigest())


def _mark_internet_zone(path):
    marker=Path(str(path)+":Zone.Identifier")
    content=b"[ZoneTransfer]\r\nZoneId=3\r\n"
    try:
        if marker.write_bytes(content)==len(content) and marker.read_bytes()==content:
            return
    except OSError:
        pass
    raise ValueError("Windows 下载来源标记（Zone.Identifier）写入或复核失败，已停止保存。"
                     "请检查下载目录写入权限和文件系统是否支持备用数据流。")


def _verify_internet_zone(path):
    """Read only. A byte-for-byte copy can lose its Windows alternate stream."""
    prefix="文件大小和 SHA-256 已核对，但 Windows 下载来源标记（Zone.Identifier）"
    try:
        with Path(str(path)+":Zone.Identifier").open("rb") as marker:
            raw=marker.read(65537)
    except OSError:
        raise ValueError(prefix+"缺失或无法读取。请检查文件系统是否支持备用数据流，重新下载。") from None
    # Allow additional HostUrl/ReferrerUrl fields without logging their values.
    lines=[s.strip().lower() for s in raw.removeprefix(b"\xef\xbb\xbf").splitlines() if s.strip()]
    zones=[s.partition(b"=")[2].strip() for s in lines if s.partition(b"=")[0].strip()==b"zoneid"]
    if (len(raw)>65536 or b"\0" in raw or lines[:1]!=[b"[zonetransfer]"]
            or any(s.startswith(b"[") for s in lines[1:]) or zones!=[b"3"]):
        raise ValueError(prefix+"已变化或格式异常，请重新下载。")


class Updater:
    def __init__(self,prefs,folder,current=None,opener=fetch):
        self.prefs=Path(prefs)
        self.folder=Path(folder)
        self.current=current or installed()
        self.fetch=opener
        self.lock=threading.RLock()
        self.stop=threading.Event()
        self.worker=None
        self.transfer=None
        self.auto=False
        self.last=0
        self.release=None
        self.task={"state":"idle"}
        self.checking=False
        self.check_error=None
        self.attempted=0
        self.notice=None
        self.failure=None
        try:
            self._load_prefs()
        except (OSError,ValueError,RecursionError):
            pass

    def _load_prefs(self):
        if self.prefs.is_symlink() or not self.prefs.is_file():
            return
        with self.prefs.open("rb") as stream:
            raw=stream.read(PREFS_LIMIT+1)
        if len(raw)>PREFS_LIMIT:
            return
        data=json.loads(raw.decode("utf-8-sig"),object_pairs_hook=_unique_fields)
        if not isinstance(data,dict) or type(data.get("auto")) is not bool:
            return
        self.auto=data["auto"]
        now=time.time()
        last=data.get("last")
        if type(last) is int and 0<last<=now:
            self.last=last
        # Older preferences only recorded the last successful check.
        self.attempted=self.last
        attempt=data.get("attempted")
        if type(attempt) is not int or not self.last<=attempt<=now or not attempt:
            return
        self.attempted=attempt
        if not self.auto or now-attempt>=DAY:
            return
        if set(data)=={"auto","last","attempted","failure"}:
            self.check_error=_failure_message(data["failure"])
            if self.check_error:
                self.failure=data["failure"]
        elif set(data)=={"auto","last","attempted","notice"} and self.last==attempt:
            hint=data["notice"]
            if isinstance(hint,dict) and hint==_notice(hint.get("tag"),self.last):
                self.notice=hint["tag"]

    def save_prefs(self):
        data=dict(auto=self.auto,last=self.last,attempted=self.attempted)
        if self.auto and self.failure is not None:
            data["failure"]=self.failure
        elif self.auto and self.notice and self.last==self.attempted:
            data["notice"]=_notice(self.notice,self.last)
        self.prefs.parent.mkdir(exist_ok=True,parents=True)
        temp=None
        try:
            with tempfile.NamedTemporaryFile(dir=self.prefs.parent,delete=False) as f:
                temp=Path(f.name)
                f.write(json.dumps(data).encode())
            temp.replace(self.prefs)
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)

    def status(self):
        with self.lock:
            fresh=not self.check_error and 0<=time.time()-self.last<DAY
            release=deepcopy(self.release) if fresh else None
            return dict(current=self.current,auto=self.auto,last=self.last,
                        checking=self.checking,error=self.check_error,release=release,
                        available=bool(release and version(release["tag"])>version(self.current)),
                        task=dict(self.task))

    def _startup_status(self):
        info=self.status()
        if not self.auto:
            return dict(info,release=None,available=False)
        # The download dialog uses status, so it will recheck the live feed.
        if (self.notice and not self.release and not self.checking and not self.check_error
                and self.last>0 and 0<=time.time()-self.last<DAY
                and version(self.notice)>version(self.current)):
            return dict(info,release=dict(tag=self.notice,packages={}),available=True,cached=True)
        return info

    def check(self,startup=False):
        with self.lock:
            now=time.time()
            if startup and (not self.auto or self.attempted and 0<=now-self.attempted<DAY):
                return self._startup_status()
            if self.checking or self.task["state"]=="downloading":
                return self.status()
            self.attempted=int(now)
            self.notice=None
            self.release=None
            self.check_error=None
            self.failure="interrupted"
            if self.auto:
                try:
                    # Reserve the attempt before network I/O, even on interruption.
                    self.save_prefs()
                except OSError:
                    if startup:
                        self.check_error="无法保存自动检查时间，本次已跳过。请检查目录权限或手动检查更新。"
                        return self.status()
            self.checking=True
        failure=None
        try:
            with self.fetch(FEED) as response:
                raw=response.read(1024*1024+1)
            if len(raw)>1024*1024:
                raise ValueError("发布信息过大。")
            release=parse_release(json.loads(raw,object_pairs_hook=_unique_fields))
        except HTTPError as exc:
            with suppress(OSError):
                exc.close()
            failure=exc.code if type(exc.code) is int and 100<=exc.code<=599 else "network"
        except (ValueError,TypeError,RecursionError):
            failure="metadata"
        except Exception:
            failure="network"
        with self.lock:
            self.checking=False
            self.failure=failure
            self.check_error=_failure_message(failure)
            if failure is None:
                self.release=release
                self.last=self.attempted=int(time.time())
                self.notice=release["tag"]
            if self.auto:
                try:
                    self.save_prefs()
                except OSError:
                    pass  # A verified live release remains usable in this session.
            return self._startup_status() if startup else self.status()

    def start(self,tag,kind,source="auto"):
        with self.lock:
            if self.checking or self.task["state"]=="downloading":
                raise ValueError("正在检查或下载，请稍候。")
            if source not in ("auto","github","cnb"):
                raise ValueError("无效下载源。")
            if (not self.release or tag!=self.release["tag"] or not self.status()["available"]
                    or not isinstance(kind,str) or kind not in self.release["packages"]):
                raise ValueError("请先检查新版本并选择校验信息完整的安装包或绿色包。")
            asset=self.release["packages"][kind]
            self.task=dict(state="downloading",source=source,kind=kind,tag=tag,total=asset["size"],received=0)
            self.stop.clear()
            self.worker=threading.Thread(target=self._download,args=(tag,asset,source),daemon=True)
            self.worker.start()
            return self.status()

    @contextmanager
    def _track(self,process):
        # Cancel only the curl child of this transfer, including while waiting for headers.
        with self.lock:
            if self.stop.is_set():
                process.kill()
                raise Cancelled
            self.transfer=process
        try:
            yield
        finally:
            with self.lock:
                self.transfer=None
                if self.stop.is_set():
                    raise Cancelled

    def _download(self,tag,asset,host):
        folder=partial=None
        state="failed"
        error=None
        try:
            self.folder.mkdir(exist_ok=True,parents=True)
            folder=Path(tempfile.mkdtemp(prefix=tag+"-",dir=self.folder))
            final=folder/asset["name"]
            partial=folder/"download.part"
            hosts=["github","cnb"] if host=="auto" else [host]
            with partial.open("xb") as stream:
                for idx,current in enumerate(hosts):
                    if self.stop.is_set():
                        raise Cancelled
                    with self.lock:
                        self.task.update(received=0,source=current)
                    digest=hashlib.sha256()
                    size=0
                    origin=DOWNLOAD if current=="github" else MIRROR
                    url=origin+tag+"/"+asset["name"]
                    try:
                        request=fetch(url,track=self._track) if self.fetch is fetch else self.fetch(url)
                        with request as source:
                            read=source.read1 if isinstance(source,HTTPResponse) else source.read
                            while True:
                                if self.stop.is_set():
                                    raise Cancelled
                                block=read(256*1024)
                                if not block:
                                    break
                                size+=len(block)
                                if size>asset["size"]:
                                    raise ValueError("下载超出发布大小，已丢弃。")
                                digest.update(block)
                                try:
                                    stream.write(block)
                                except OSError:
                                    raise ValueError("下载文件写入失败，请检查目录权限和磁盘空间。") from None
                                with self.lock:
                                    self.task["received"]=size
                        break
                    except (OSError,HTTPException) as exc:
                        if isinstance(exc,HTTPError):
                            with suppress(OSError):
                                exc.close()
                        if self.stop.is_set():
                            raise Cancelled
                        if idx+1==len(hosts):
                            raise
                        stream.seek(0)
                        stream.truncate()
            if size!=asset["size"] or digest.hexdigest()!=asset["sha256"]:
                raise ValueError("文件大小或 SHA-256 校验失败，已丢弃下载。")
            with self.lock:
                self.task["verifying"]=True
            verify_file(partial,self.folder,size,asset["sha256"],self.stop)
            with self.lock:
                if self.stop.is_set():
                    raise Cancelled
                if os.name=="nt":
                    # Retain Windows Internet-zone handling for a downloaded package.
                    _mark_internet_zone(partial)
                partial.rename(final)
                state="downloaded"
                self.task.pop("verifying",None)
                self.task.update(state=state,path=str(final),sha256=digest.hexdigest())
        except Cancelled:
            state="cancelled"
        except ValueError as exc:
            error=str(exc)
        except Exception:
            error="下载失败，请切换下载源重试，并检查网络、下载目录权限和磁盘空间。"
        finally:
            if state!="downloaded":
                cleanup_failed=False
                try:
                    if partial:
                        partial.unlink(missing_ok=True)
                    if folder:
                        folder.rmdir()
                except OSError:
                    cleanup_failed=True
                    error=(error or "")+"未能清理临时文件，请检查下载目录。"
                with self.lock:
                    if self.stop.is_set():
                        state="cancelled"
                    self.task.pop("cancelling",None)
                    self.task.pop("verifying",None)
                    self.task.update(state=state,error=error if state=="failed" or cleanup_failed else None)

    def recheck(self,open_folder):
        with self.lock:
            task=self.task
            if task["state"]!="downloaded":
                raise ValueError("请先完成下载。")
            package=Path(task["path"])
            total,expected=task["total"],task["sha256"]
        try:
            verify_file(package,self.folder,total,expected)
            if os.name=="nt":
                _verify_internet_zone(package)
        except ValueError as exc:
            with self.lock:
                if self.task is task:
                    self.task=dict(state="failed",tag=task["tag"],kind=task["kind"],error=str(exc))
            raise
        with self.lock:
            if self.task is not task:
                raise ValueError("下载任务已变化，请刷新后重试。")
            task["rechecked"]=int(time.time())
            if open_folder:
                os.startfile(str(package.parent),"explore")
            return self.status()

    def handle(self,body):
        action=body.get("action")
        if action in ("check","startup"):
            return self.check(action=="startup")
        if action=="download":
            return self.start(body.get("tag"),body.get("kind"),body.get("source","auto"))
        if action in ("folder","verify"):
            return self.recheck(action=="folder")
        with self.lock:
            if action=="configure" and type(body.get("auto")) is bool:
                old=self.auto
                self.auto=body["auto"]
                try:
                    self.save_prefs()
                except OSError:
                    self.auto=old
                    raise ValueError("本机检查偏好保存失败。") from None
            elif action=="cancel":
                if self.task["state"]=="downloading":
                    self.stop.set()
                    self.task["cancelling"]=True
                    if self.transfer is not None:
                        try:
                            self.transfer.kill()
                        except OSError:
                            pass  # Already exiting or waiting for the transport timeout.
            elif action!="status":
                raise ValueError("更新操作无效。")
            return self.status()


_service=None
_guard=threading.Lock()


def handle(body):
    global _service
    with _guard:
        if _service is None:
            prefs=Path(os.environ.get("LOCALAPPDATA") or Path.home())/"CrystalDataToolkit"/"updates.json"
            _service=Updater(prefs,Path.home()/"Downloads"/"CrystalDataToolkit")
    return _service.handle(body)
