"""Live, isolated source-service exercises. Run observe52.py --workspace with Python 3.15."""
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
from threading import Timer

from observe52_cases import action
from observe52_routes import routes

# Replace only the OS picker. Keep Api.postJson (including X-Crystal-Export),
# export_prompt.plan_for, its path validation and actual delivery unchanged.
SERVER = r"""
import os
from pathlib import Path
from server import export_prompt
import server_main

out = Path(os.environ['OBS_CHOSEN'])
if out.parent != Path(os.environ['CRYSTAL_DATA_ROOT']).parent or out.resolve() != out:
    raise RuntimeError('Unexpected export location')

def choose(plan):
    suffix = Path(plan.name).suffix
    if plan.folder or suffix not in ('.csv', '.svg', '.html', '.zip'):
        raise RuntimeError('Unexpected picker request')
    name = {'.html':'Report','.zip':'Layout'}.get(suffix, 'Raman')
    return export_prompt._validate(out / (name + suffix), plan)

export_prompt.ask = choose
server_main.main()
"""


def prepare(root, stage):
    if sys.version_info[:2] != (3, 15):
        raise RuntimeError("Use python3.15.exe -B -X utf8 tests/observe52.py --workspace")
    target = stage / "python"
    target.mkdir()
    files = [root / "flutter_ui/pubspec.yaml", *root.glob("*.py"),
             *(root / "flutter_ui/assets/fonts").glob("*.ttf")]
    for module in ["core", "workbench", "server"]:
        files.extend((root / module).rglob("*.py"))
    stamp = hashlib.sha256()
    for source in sorted(files):
        relative = source.relative_to(root)
        if source.resolve() != source:
            raise ValueError("Unexpected link in service source")
        path = target / relative
        path.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(source, path)
        stamp.update(relative.as_posix().encode() + b"\0" + hashlib.sha256(path.read_bytes()).digest())
    (target / "observe_service.py").write_text(SERVER, encoding="utf8")
    return dict(python=sys.version.split()[0], files=len(files), service_tree_sha256=stamp.hexdigest())


@contextmanager
def service(exe, env, *, local_client):
    folder = Path(env["CRYSTAL_DATA_ROOT"]).parent
    chosen = folder / "chosen"
    chosen.mkdir()
    token = secrets.token_hex(32)
    env = dict(env, CRYSTAL_DESKTOP_TOKEN=token, OBS_CHOSEN=str(chosen), PYTHONUTF8="1",
               CRYSTAL_PROJECT_DB=str(folder / "store/项目/projects.sqlite3"))
    command = [sys.executable, "-B", "-X", "utf8", "observe_service.py", "--port", "0", "--watch-parent"]
    with subprocess.Popen(command, cwd=folder.parent / "python", env=env,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          creationflags=subprocess.CREATE_NO_WINDOW) as proc:
        deadline = Timer(40, proc.kill)
        deadline.start()
        try:
            for line in proc.stdout:
                match = re.fullmatch(rb"PORT (\d+)", line.strip())
                if match:
                    break
                print(line.decode("utf8", "replace").replace(token, "(omitted)")[:200])
            else:
                raise RuntimeError("Local source service did not start")
            deadline.cancel()
            yield None, int(match[1]), token
        finally:
            deadline.cancel()
            proc.stdin.close()
            try:
                proc.wait(timeout=12)
            except subprocess.TimeoutExpired:
                proc.kill()
                raise
        if proc.returncode:
            raise RuntimeError("Source service did not close normally")


def workflow(width, height):
    def step(frame, button, expect=None, **options):
        event = button if isinstance(button, list) else ["key", button]
        return action("新版拉曼", frame, event, expect, **options)

    return [
        step("home", ["home", width, height], "打开拉曼示例"),
        step("source", "start-demo", "合成拉曼.csv", pumps=25),
        step("prepare", "run-preprocess", "端点连线"),
        step("preview", "run-spectrum.preview", "预览 · 待应用", pumps=13),
        step("apply", "run-spectrum.apply", "草稿 · 未归档"),
        step("peaks", "run-peaks", "处理谱"),
        step("peak-preview", "run-spectrum.preview", "峰表 (2)", pumps=14),
        step("peak-apply", "run-spectrum.apply", "草稿 · 未归档"),
        step("archive", "run-spectrum.archive", "已归档 · v2", pumps=20),
        step("csv-dialog", "run-spectrum.export", "核对导出内容"),
        step("csv", "save-csv", "Raman.csv", pumps=18),
        step("svg-dialog", "run-spectrum.export", "核对导出内容"),
        step("svg", "save-svg", "Raman.svg", pumps=18),
        step("history", ["tap", "导出历史"], "导出历史与来源"),
        step("expand", ["contains", "光谱选区_"], "查看分析结果"),
        step("verified", ["tap", "核验文件与路径"], "文件校验一致"),
        step("close", ["tap", "关闭"], "查看分析结果"),
        step("result", ["contains", "找峰 · v2"], "已归档 · v2"),
    ]


CASES = {"studio1366": workflow(1366, 768), "studio1920": workflow(1920, 1080)}

CASES.update(routes(workflow))
