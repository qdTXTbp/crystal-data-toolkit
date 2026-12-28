"""Loopback-only probe for a newly frozen onedir server in isolated staging.

No desktop install, package installation, update checks, project-folder
selection, reference-library download or existing application launch.
"""
import argparse
import csv
from io import StringIO
import hashlib
import http.client
import json
import os
from contextlib import contextmanager
from pathlib import Path
import re
import secrets
import subprocess
import time
from tempfile import TemporaryDirectory
from threading import Timer
from zipfile import ZipFile

DESKTOP = Path(__file__).resolve().parents[1]
STAGING = DESKTOP.parent / "_desktop_build"


def verification_prefix():
    from build_windows import UI, version
    current, _ = version(UI / "pubspec.yaml")
    return f"verify-v{current}-"


def require_verification_stage(stage):
    expected = re.escape(verification_prefix()) + r"[a-z0-9_]{8}"
    if (stage.parent != STAGING or not re.fullmatch(expected, stage.name)
            or not stage.is_dir() or stage.resolve(strict=True) != stage):
        raise ValueError("Only fresh verification stages are allowed")


def check(title, ok):
    if not ok:
        raise AssertionError(title)
    print("PASS", title, flush=True)


@contextmanager
def service(exe, env, *, local_client=False):
    token = secrets.token_hex(32)
    with subprocess.Popen([exe, "--port", "0", "--watch-parent"], cwd=exe.parent,
                          env=dict(env, CRYSTAL_DESKTOP_TOKEN=token), stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          creationflags=subprocess.CREATE_NO_WINDOW) as proc:
        deadline = Timer(45, proc.kill)
        deadline.start()
        try:
            port = None
            for line in proc.stdout:
                match = re.fullmatch(rb"PORT (\d+)", line.strip())
                if match:
                    port = int(match[1])
                    break
                print(line.decode("utf8","replace").strip()[:240])
            deadline.cancel()
            if port is None:
                raise RuntimeError("Frozen server did not report a port")

            def read(path, body=None, *, auth=True, binary=False):
                req = http.client.HTTPConnection("127.0.0.1",port,timeout=40)
                headers = {"Content-Type":"application/json"}
                if auth:
                    headers["X-Crystal-Desktop"] = token
                try:
                    req.request("GET" if body is None else "POST", "/api/"+path,
                                None if body is None else json.dumps(body).encode(),headers)
                    response = req.getresponse()
                    data = response.read()
                    if not auth:
                        return response.status
                    if response.status != 200:
                        raise RuntimeError(path, response.status, data.decode("utf8","replace")[:240])
                    return data if binary else json.loads(data)
                finally:
                    req.close()

            # The private Flutter runner receives an ephemeral token in memory only.
            yield (read, port, token) if local_client else read
        finally:
            deadline.cancel()
            proc.stdin.close()
            try:
                proc.wait(timeout=12)
            except subprocess.TimeoutExpired:
                proc.kill()
                raise
        check("normal shutdown",proc.returncode==0)


def spectrum_worker(read, scratch, project):
    """Verify the actual frozen subprocess and both commit paths over loopback."""
    path = scratch / "双通道后台检查.csv"
    raw = ("Shift,A,B\n" + "".join(f"{i},{8 if i == 42 else 2},1\n" for i in range(150001))).encode()
    path.write_bytes(raw)
    digest = hashlib.sha256(raw).hexdigest()
    route = "desktop/spectroscopy/window"

    def wait(endpoint, **options):
        state = read(endpoint, dict(project=project, background=True, **options))
        query = dict(project=project, action="job_status", job=state["job"])
        if "asset" in options:
            query["asset"] = options["asset"]
        deadline = time.monotonic() + 60
        while state["state"] in ("running", "cancelling", "committing"):
            if time.monotonic() > deadline:
                read(route, dict(query, action="job_cancel"))
                raise TimeoutError(endpoint)
            time.sleep(.04)
            state = read(route, query)
        if state["state"] != "done":
            raise RuntimeError(endpoint, state["state"], state["message"])
        return state["result"]

    preview = wait("desktop/project/check", path=str(path), kind="raman")
    check("frozen worker preflight", preview["large"] and preview["sha256"] == digest)
    items = wait("desktop/project/import", kind="raman", paths=[str(path)], checked_path=str(path),
                 sha256=digest, mapping=preview["mapping"])
    check("frozen worker import", not items["errors"] and len(items["added"]) == 1)
    window = dict(asset=items["added"][0]["id"], sha256=digest, lo=40, hi=46, channel=0, compare=[1])
    probe = wait(route, action="probe", target=42.2, **window)
    check("frozen worker probe", probe["x"] == 42)
    derived = wait(route, action="derive", **window)
    output = wait(route, action="export", **window)
    with Path(output["path"]).open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.reader(stream))
    check("frozen worker derive and export", derived["asset"] != window["asset"]
          and derived["record"]["id"] != output["record"]["id"] and output["points"] == 7
          and [list(map(float, row)) for row in rows[1:]] == [
              [i, 8 if i == 42 else 2, 1] for i in range(40, 47)]
          and path.read_bytes() == raw)


def mcp_broker(exe, scratch, version):
    """Run after the isolated local HTTP service has exited. Never pair."""
    from mcp_smoke523 import transcript
    for readonly in (True, False):
        mode = "--mcp-readonly" if readonly else "--mcp"
        with TemporaryDirectory(prefix=f"MCP {mode} ", dir=scratch) as temp:
            count = transcript([exe], Path(temp), readonly, version=version)
            check(f"isolated stdio {mode}: catalog, permissions and 33 sources", count == 10)


def run(stage, *, dist=None):
    stage = stage.absolute()
    if stage.resolve()!=stage or stage.parent!=STAGING:
        raise ValueError("Use a fresh isolated staging directory")
    dist = stage / "dist" if dist is None else Path(dist)
    if (not dist.is_relative_to(stage) or dist == stage or ".." in dist.parts
            or not dist.is_dir() or dist.resolve(strict=True) != dist):
        raise ValueError("Expected an application in the current isolated stage")
    exe = dist/"CrystalServer"/"CrystalServer.exe"
    if not exe.is_file() or exe.resolve()!=exe:
        raise FileNotFoundError(exe)
    docs = dist/"docs"
    sample = (docs if docs.exists() else DESKTOP/"docs")/"示例工程"/"科研工作台-合成示例-v50-8.crystalproject"
    with TemporaryDirectory(dir=stage,prefix="空目录 μm ") as tmp:
        scratch = Path(tmp)
        data = scratch/"项目 数据"
        data.mkdir()
        system = Path(os.environ["SystemRoot"])
        env = dict(SystemRoot=str(system),WINDIR=str(system),PATH=str(system/"System32"),
                   CRYSTAL_DATA_ROOT=str(data),MPLBACKEND="Agg",MPLCONFIGDIR=str(scratch/"mpl"),
                   USERPROFILE=tmp,APPDATA=tmp,LOCALAPPDATA=tmp,TMP=tmp,TEMP=tmp,
                   PYINSTALLER_RESET_ENVIRONMENT="1")
        with service(exe,env) as read:
            check("unauthenticated access denied",read("state",auth=False)==403)
            health=read("health")
            check("frozen health",health["frozen"] and health["writable"] and Path(health["data_root"])==data)
            check("isolated Unicode data path", Path(read("desktop/data")["path"])==data)
            check("empty database", read("desktop/projects")["projects"]==[])
            version=read("desktop/updates",{"action":"status"})["current"]
            check("local version metadata only",version in (health["version"],health["version"]+".0"))
            course=read("desktop/learning",{"action":"catalog"})
            check("offline course catalog",len(course["chapters"])==39 and len(course["lessons"])==36 and
                  {"identifier","methods","review_fit","quantitation","series_flow","jasco_beams"}<={v["key"] for v in course["lessons"]})
            chapters={v["key"]:v["topics"] for v in course["chapters"]}
            check("offline intake, references and MCP guides",len(chapters)==39 and
                  all(len(chapters.get(k,()))>=5 for k in ("autoIntake","referenceDesk","aiAccess")))
            refs=read("desktop/references",{"action":"catalog"})
            sources={v["id"] for v in refs["sources"]}
            check("offline reference directory",len(refs["sources"])==len(sources)==refs["lessonCount"]==33 and
                  {"heas","rruff","cod","pubchem"}<=sources and
                  refs["topics"]==sum(map(len,chapters.values())))
            quartz=read("desktop/references",{"action":"feed","scope":"mineral","query":"Quartz SiO₂","limit":2})
            check("local mineral filter",bool(quartz["items"]) and
                  quartz["items"][0]["kind"]=="mineral" and quartz["items"][0]["id"]=="Quartz")
            check("extension registry empty",read("desktop/extensions",{"action":"catalog"})["installed"]==[])
            copied = scratch/"教学 工程.crystalproject"
            copied.write_bytes(sample.read_bytes())
            restored = read("desktop/project/protection",{"action":"import","path":str(copied)})
            target = Path(restored["path"])
            check("sample project in isolated copy", restored["unavailable"]==0 and
                  target.resolve().parent==data/"恢复副本" and
                  (target/"项目"/"projects.sqlite3").is_file() and copied.read_bytes()==sample.read_bytes())
            check("sample counts", [restored["counts"][k]["count"] for k in
                  ("projects","assets","results")]==[4,7,13])
            check("main library unchanged", not read("desktop/projects")["projects"])
            project = read("desktop/project/create",{"name":"合成白板 · D65"})["id"]
            src = scratch/"合成 透过率 μm.csv"
            src.write_bytes(("nm,T\n"+"".join(f"{n},1\n" for n in range(360,831))).encode())
            digest = hashlib.sha256(src.read_bytes()).hexdigest()
            asset = read("desktop/project/import",dict(project=project,kind="uvvis",
                         paths=[str(src)]))["added"][0]["id"]
            opts = dict(path_mm=1,illuminant="D65",observer="2",unit="fraction",range="full",confirmed=True)
            body = dict(project=project,asset=asset,options=opts)
            result = read("desktop/project/analyze",dict(body,operation="colorimetry"))
            cie = result["data"]["colorimetry"]
            check("CIE D65 2-degree white",len(cie["grid"])==471 and cie["lab"]==[100,0,0] and
                  all(abs(a-b)<3e-5 for a,b in zip(cie["xy"],[.31271,.32902],strict=True)))
            check("CIE preview",read("desktop/gemology/colorimetry",body)["plot"].startswith("iVBOR"))
            check("unchanged original",hashlib.sha256(src.read_bytes()).hexdigest()==digest)
        with service(exe,dict(env,CRYSTAL_DATA_ROOT=str(target))) as read:
            projects = read("desktop/projects")["projects"]
            items = [read("desktop/project?id="+p["id"]) for p in projects]
            check("reopen sample",len(items)==4 and sum(len(p["results"]) for p in items)==13)
            project,peak = next((p["id"],r["id"]) for p in items for r in p["results"]
                                if r["operation"]=="peaks")
            catalog = read("desktop/workflows",dict(action="list",project=project))
            run = read("desktop/workflows",dict(action="status",project=project,run=catalog["runs"][0]["id"]))
            check("archived Raman workflow",set(run["state"]["done"])=={"quality","preprocess","peaks","fit"})
            image = read(f"desktop/project/publication?id={project}&result={peak}&preview=1",binary=True)
            check("archived peak publication",image.startswith(b"\x89PNG"))
            app = read(f"desktop/project/publication?id={project}&result={peak}&width=85&dpi=300&tiff=1&eps=1&docx=1")
            outputs = Path(app["path"])
            check("local publication output",outputs.resolve().parent==target/"分析结果")
            with ZipFile(outputs) as export:
                names = {"figure."+fmt for fmt in ("png","pdf","svg","tiff","eps")} | {"table.docx","table.xlsx"}
                manifest = json.loads(export.read("manifest.json"))
                check("seven publication formats",names<=set(manifest["sha256"]) and export.testzip() is None and
                      all(hashlib.sha256(export.read(k)).hexdigest()==manifest["sha256"][k] for k in names))
            def pair(kind):
                return next(dict(project=p["id"],asset=a["id"]) for p in items for a in p["assets"]
                            if a["kind"]==kind)
            crystal = pair("structure")
            cell = read("desktop/project/source",crystal)
            check("offline CIF cell and sites",cell["cell"] and cell["sites"])
            xrd = read("desktop/project/analyze",dict(crystal,operation="simulate"))
            check("powder XRD simulation",len(xrd["data"]["series"][0]["x"])>30)
            check("gem observation",bool(read("desktop/project/source",pair("gem"))["fields"]))
            # Test the bundled source parser, project service, chart model and
            # export pipeline together. The original measurements must survive.
            source = scratch/"合成双轴.csv"
            raw = b"x,a,u,b,s\n1,1,0.5,10,2\n2,2,1,20,1\n3,3,0.5,30,1"
            source.write_bytes(raw)
            project = read("desktop/project/create", {"name":"合成双轴检查"})["id"]
            imported = read("desktop/project/import",dict(project=project,paths=[str(source)],kind="table"))
            check("synthetic table import",not imported["errors"] and len(imported["added"])==1)
            columns = [dict(role="X", unit="nm"),dict(role="Y", unit="mV", yOffset=12.5),
                       dict(role="误差", unit="mV"),dict(role="右Y", unit="K", yOffset=-2),dict(role="误差")]
            sheet = read("desktop/tables",dict(project=project,asset=imported["added"][0]["id"],
                         action="save",sha256=hashlib.sha256(raw).hexdigest(),columns=columns,
                         header=True,rows=list(csv.reader(raw.decode().splitlines()))))
            record = read("desktop/project/analyze",dict(project=project,asset=sheet["id"],operation="sheet_plot"))
            chart = record["data"]
            check("two independent display offsets", [s["y"][0] for s in chart["series"]]==[13.5,8]
                  and [s["errors"][0] for s in chart["series"]]==[.5,2] and not chart["warnings"])
            bundle = read(f"desktop/project/publication?id={project}&result={record['id']}&width=125")
            with ZipFile(bundle["path"]) as z:
                table = list(csv.reader(StringIO(z.read("table.csv").decode("utf-8-sig"))))
                check("unchanged measurement table and source",source.read_bytes()==raw and
                      list(map(float,table[1]))==[1,1,.5,10,2])
                check("caption and offset manifest","原值 + ΔY" in z.read("caption.txt").decode() and
                      json.loads(z.read("manifest.json"))["display_offsets"]==chart["display_offsets"])
            spectrum_worker(read, scratch, project)
        spec = json.loads((DESKTOP/"docs/extensions/twice.json").read_text(encoding="utf8"))
        worker_env = {k:env[k] for k in ("SystemRoot","WINDIR","TEMP","TMP","PYINSTALLER_RESET_ENVIRONMENT")}
        payload = json.dumps(dict(spec=spec,data=[[461,1],[462,2.5],[463,3]])).encode()
        output = subprocess.run([exe,"--extension-worker"],input=payload,env=worker_env,
                                cwd=exe.parent/"_internal",capture_output=True,timeout=20,
                                creationflags=subprocess.CREATE_NO_WINDOW)
        check("isolated Wasmtime worker",output.returncode==0 and json.loads(output.stdout)=={"value":[2,5,6]})
        mcp_broker(exe, scratch, version)


if __name__=="__main__":
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument("stage",type=Path)
    run(args.parse_args().stage)
