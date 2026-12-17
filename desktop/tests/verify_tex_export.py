"""Optional XeTeX smoke check, synthetic files only. No model or project data."""
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[1]


def fixtures(folder):
    from test_report_nodes import Reports, recipe
    from test_tex_export import example, long_table, workflow_reports, tex_report
    case=Reports("test_all_formats")
    try:
        case.setUp()
        plan=recipe()
        plan["output"][0]["options"]["plate"]=case.plate()
        run=case.begin(plan)
        query=dict(single=run["id"],confirmed=True)
        preview=case.request("summary",**query)
        bundle=case.request("export",token=preview["token"],**query)
        with ZipFile(bundle["path"]) as z:
            raw=z.read("report.tex")
            if sha256(raw).hexdigest()!=json.loads(z.read("workflow.json"))["reports"]["tex"]:
                raise ValueError("报告摘要不匹配")
            (folder/"report.tex").write_bytes(raw)
            (folder/"figures").mkdir()
            for name in ("0000.png","0001.png"):
                (folder/"figures"/name).write_bytes(z.read("figures/"+name))
            with ZipFile(BytesIO(z.read("0001.zip"))) as sub:
                (folder/"tables.tex").write_bytes(sub.read("tables.tex"))
    finally:
        case.doCleanups()
    (folder/"glyphs.tex").write_bytes(workflow_reports.tex(example()))
    (folder/"long.tex").write_bytes(long_table())
    head=[f"参数 {n+1}" for n in range(17)]
    rows=[[f"R{i}C{j} −0.123" for j in range(17)] for i in range(3)]
    (folder/"wide.tex").write_bytes(tex_report.standalone("跨列核对",head,rows,[],[],3,""))


def check(folder):
    program=shutil.which("tectonic")
    if not program:
        raise RuntimeError("请先准备 Tectonic 与 ctexart 离线缓存。")
    for file in sorted(folder.glob("*.tex")):
        proc=subprocess.run([program,"-C","--untrusted","--keep-logs","--reruns","1",file.name],
                            cwd=folder,capture_output=True,timeout=120)
        if proc.returncode:
            raise RuntimeError((proc.stdout+proc.stderr).decode("utf8","replace")[-1100:])
        log=file.with_suffix(".log").read_text("utf8",errors="replace")
        problems=[s for s in log.splitlines() if any(key in s for key in
                  ("Missing character:",r"Overfull \hbox",r"Overfull \vbox","undefined references"))]
        if problems:
            raise ValueError(file.name+"\n"+"\n".join(problems[:10]))
        pdf=file.with_suffix(".pdf")
        if not pdf.read_bytes().startswith(b"%PDF-"):
            raise ValueError(file.name)
        print(file.name,"OK",pdf.stat().st_size,"bytes")


def main():
    if Path.cwd().resolve()!=ROOT:
        raise RuntimeError("请从 desktop 源码目录运行")
    sys.path[:0]=[str(ROOT),str(ROOT/"vendor")]
    with TemporaryDirectory(dir=ROOT/"tests") as directory:
        folder=Path(directory)
        os.environ.update(TMP=directory,TEMP=directory,CRYSTAL_DATA_ROOT=directory)
        fixtures(folder)
        check(folder)


if __name__=="__main__":
    main()
