"""Exercise the packaged engine in an isolated data directory."""

import argparse
from contextlib import closing
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
from urllib import error, parse, request


def run(exe, cif_name, reference):
    with tempfile.TemporaryDirectory(prefix="crystal-desktop-") as tmp:
        root = Path(tmp)
        samples = []
        for i in range(4):
            sample = root / f"spectrum-{i}.csv"
            xs = range(200, 801, 2)
            sample.write_text("Raman shift,Intensity\n" + "".join(
                f"{x},{10 + (100+i)*math.exp(-((x-464-i)/8)**2) + 65*math.exp(-((x-610)/12)**2):.8f}\n"
                for x in xs), encoding="utf-8")
            samples.append(str(sample))
        refs = root / "参考谱库"
        shutil.copytree(reference, refs) if reference else refs.mkdir()
        shutil.copyfile(samples[0], refs / "sample-reference.csv")
        env = dict(os.environ, CRYSTAL_DATA_ROOT=tmp,
                   CRYSTAL_PROJECT_DB=str(root / "project.sqlite3"), CRYSTAL_DESKTOP_TOKEN="desktop-smoke-key")
        with subprocess.Popen([str(exe), "--port", "0", "--watch-parent"], env=env, cwd=exe.parent,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as process:
            try:
                line = process.stdout.readline().decode("utf-8", "replace").strip()
                if not line.startswith("PORT "):
                    raise RuntimeError("分析引擎启动失败：" + line)
                base = "http://127.0.0.1:" + line.split()[1]
                checks = []

                def check(title, condition, detail=""):
                    checks.append(bool(condition))
                    print(("[OK]   " if condition else "[FAIL] ") + title +
                          ("" if condition or not detail else " " + str(detail)), flush=True)

                def read(route, body=None, *, raw=False, token=True):
                    path = request.Request(base + route,
                        data=None if body is None else json.dumps(body).encode("utf-8"),
                        headers={"Content-Type": "application/json",
                                 **({"X-Crystal-Desktop": "desktop-smoke-key"} if token else {})})
                    with closing(request.urlopen(path, timeout=100)) as response:
                        data = response.read()
                        return data if raw else json.loads(data)

                try:
                    read("/api/state", token=False)
                    check("未经桌面窗口认证的接口被拒绝", False)
                except error.HTTPError as exc:
                    check("未经桌面窗口认证的接口被拒绝", exc.code == 403)
                check("打包引擎启动", read("/api/health")["frozen"])
                check("快照数据根", read("/api/desktop/data")["path"] == tmp)
                project = read("/api/desktop/project/create", {"name": "发布版冒烟"})["id"]
                check("创建并读取样品", read("/api/desktop/projects")["projects"][0]["id"] == project)
                checked = read("/api/desktop/project/check", {"path": samples[0], "kind": "raman"})
                check("全文件质检与预览", len(checked["rows"]) == 20 and checked["quality"]["points"] == 301)
                invalid = root / "missing.csv"
                invalid.write_text("X,Y\n1,5\n2,\n3,7\n", encoding="utf8")
                issue = read("/api/desktop/project/check", {"path": str(invalid), "kind": "raman"})
                check("缺失值定位", "[missing]" in issue["error"] and "第 3 行" in issue["error"])
                imported = read("/api/desktop/project/import", {"project": project, "kind": "raman", "paths": samples,
                    "checked_path": samples[0], "sha256": checked["sha256"], "mapping": checked["mapping"],
                    "conditions": {"laser_nm": 532, "point": "P1"}})
                check("导入四条曲线", len(imported["added"]) == 4 and not imported["errors"])
                asset = imported["added"][0]["id"]
                opened = read("/api/desktop/project/open", {"project": project, "asset": asset})
                check("打开样品文件及原始字节一致",
                      sha256(Path(opened["active"]).read_bytes()).digest() == sha256(Path(samples[0]).read_bytes()).digest())
                check("光谱预览", read("/api/preview?w=500&h=320", raw=True).startswith(b"\x89PNG"))
                result = read("/api/desktop/project/analyze", {"project": project, "asset": asset, "operation": "peaks"})
                check("找峰入档", len(result["data"]["rows"]) >= 2)
                trace = result["params"]["provenance"]
                check("测量条件和输入哈希", trace["inputs"][0]["conditions"]["laser_nm"] == 532
                      and trace["inputs"][0]["sha256"] == checked["sha256"])
                repeated = read("/api/desktop/project/analyze", {"project": project, "asset": asset,
                                "operation": "peaks", "parent": result["id"]})["params"]["provenance"]
                check("按原参数复算", repeated["version"] == 2 and repeated["parent"] == result["id"]
                      and repeated["output_sha256"] == trace["output_sha256"])
                fit = read("/api/desktop/project/analyze", {"project": project, "asset": asset,
                           "operation": "fit", "options": {"lo": 435, "hi": 500, "max_peaks": 1}})
                check("分峰拟合入档", len(fit["data"]["rows"]) == 1)
                check("记录可重读", read("/api/desktop/project/result?" +
                      parse.urlencode({"id": project, "result": result["id"]}))["asset"] == asset)
                csv_path = read("/api/desktop/project/csv?" +
                      parse.urlencode({"id": project, "result": result["id"]}))["path"]
                check("样品结果 CSV 下载", Path(csv_path).is_file())
                json_path = read("/api/desktop/project/json?" +
                      parse.urlencode({"id": project, "result": result["id"]}))["path"]
                check("样品结果 JSON 下载",
                      json.loads(Path(json_path).read_text(encoding="utf-8"))["id"] == result["id"])
                report = read("/api/desktop/project/report?id=" + project)["path"]
                check("HTML 分析报告", "SHA-256" in Path(report).read_text(encoding="utf-8"))
                for fmt in ("png", "svg", "pdf", "csv", "peaks", "xlsx"):
                    info = read(f"/api/export?fmt={fmt}&save=1")
                    check("导出 " + fmt, Path(info.get("path") or info.get("saved") or "").is_file())
                for tool in ("overlay", "grid", "cluster", "map"):
                    check(tool + " 出图", bool(read("/api/tool?name=" + tool).get("png_b64")))
                check("本地参考配对", bool(read("/api/tool?name=pair").get("rows")))
                check("矿物库查询", read("/api/mineral?" + parse.urlencode({"q": "石英"}))["count"] > 0)
                check("RRUFF 本地包管理", bool(read("/api/rruff/packs?op=list")["packages"]))
                read("/api/batch/start", {"paths": samples[:3], "formats": ["csv"], "out": str(root / "批处理")})
                batch = {}
                for _ in range(80):
                    batch = read("/api/batch/status")
                    if not batch.get("running"):
                        break
                    time.sleep(.10)
                check("批处理结束", batch.get("done") == 3 and not batch.get("failed"))
                check("载入 CIF", bool(read("/api/cif", {"path": str(cif_name)}).get("path")))
                geometry = read("/api/structure?w=500&h=320&meta=1")
                atoms = geometry.get("geom", {}).get("atoms", [])
                check("晶体结构渲染", len(atoms) > 2)
                measure = read(f"/api/structure/measure?i={atoms[0]['i']}&j={atoms[1]['i']}")
                check("晶体键长", (measure.get("d12") or measure.get("d11") or 0) > 0)
                check("XRD 模拟", read("/api/xrd")["count"] > 0)
                imported_cif = read("/api/desktop/project/import", {
                    "project": project, "kind": "structure", "paths": [str(cif_name)],
                })
                cif_asset = imported_cif["added"][0]["id"]
                simulated = read("/api/desktop/project/analyze", {
                    "project": project, "asset": cif_asset, "operation": "simulate",
                })["data"]["series"][0]
                check("样品 CIF 模拟入档", len(simulated["x"]) >= 30)
                measured = root / "synthetic-powder.csv"
                measured.write_text("2theta,Intensity\n" + "".join(
                    f"{x},{y}\n" for x, y in zip(simulated["x"], simulated["y"])),
                    encoding="utf-8")
                xrd = read("/api/desktop/project/import", {
                    "project": project, "kind": "xrd", "paths": [str(measured)],
                })["added"][0]["id"]
                compared = read("/api/desktop/project/analyze", {
                    "project": project, "asset": cif_asset, "operation": "compare",
                    "options": {"measured": xrd},
                })
                check("模拟与输入 XRD 比对入档", compared["data"]["metrics"]["r"] > .9)
                difference = read("/api/desktop/project/analyze", {
                    "project": project, "asset": cif_asset, "parent": compared["id"],
                    "operation": "difference",
                    "options": {"grid": "measured", "scale_mode": "least_squares",
                                "background": "none"}})
                check("XRD 显式差值入档",
                      difference["data"]["difference"]["source_result"] == compared["id"] and
                      difference["data"]["residual"]["label"] == "差值 · 实测 − 模拟")
                molecule = read("/api/molecule/geometry?smiles=CCO")
                check("RDKit 三维分子", len(molecule["atoms"]) >= 3 and bool(molecule["bonds"]))
                check("分量及残差", len(fit["data"]["series"]) == 3 and len(fit["data"]["residual"]["x"]) > 10)
                for method in ["cell", "sites"]:
                    tab = read("/api/desktop/project/analyze", {
                        "project": project, "asset": cif_asset, "operation": method})
                    check("晶体表格 " + method, bool(tab["data"]["rows"]))
                publish = "/api/desktop/project/publication?" + parse.urlencode({"id":project,"result":fit["id"]})
                check("出版图预览", read(publish+"&preview=1",raw=True).startswith(b"\x89PNG"))
                from zipfile import ZipFile
                package=read(publish)
                with ZipFile(package["path"]) as bundle:
                    required={"figure.png","figure.svg","figure.pdf","report.html",
                              "caption.txt","record.json","table.csv","table.tex",
                              "table.xlsx","manifest.json"}
                    missing=required-set(bundle.namelist())
                    check("图表包必要附件齐全",not missing and bundle.testzip() is None,missing)
                contrast = read("/api/desktop/project/analyze", {"project":project,"operation":"contrast",
                    "asset":asset,"options":{"items":[{"id":a["id"],"project":project} for a in imported["added"]],
                                              "normalize":True,"facets":True}})
                check("四谱分面对照",len(contrast["data"]["series"])==4)
                for demo in ("gem","xrd","raman"):
                    guided=read("/api/desktop/project/tutorial",{"kind":demo})
                    check("教学样品 "+demo,bool(guided["result"]))
                batch="/api/desktop/project/batch"
                template=read(batch,{"action":"save","project":project,"title":"教学找峰","result":result["id"]})
                job=read(batch,{"action":"create","project":project,"template":template["id"],"assets":[asset]})
                done=read(batch,{"action":"step","project":project,"job":job["id"]})
                check("批处理结果入档",done["items"][0]["status"]=="done")
                backups="/api/desktop/project/archive"
                backup=read(backups,{"action":"backup"})
                restored=read(backups,{"action":"restore","path":backup["path"]})
                check("备份恢复记录校验",backup["counts"]==restored["counts"] and
                      (Path(restored["path"])/"项目"/"projects.sqlite3").exists())
                diag=read(backups,{"action":"diagnostics"})
                check("诊断不含样品名","发布版冒烟" not in Path(diag["path"]).read_text(encoding="utf8"))
                print(f"发布版冒烟：{sum(checks)}/{len(checks)} 通过")
                return 0 if all(checks) else 1
            finally:
                process.stdin.close()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.terminate()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("exe", type=Path)
    parser.add_argument("cif", type=Path)
    parser.add_argument("--reference", type=Path)
    args = parser.parse_args()
    raise SystemExit(run(args.exe.resolve(), args.cif.resolve(), args.reference))
