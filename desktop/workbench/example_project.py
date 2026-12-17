"""Create an offline, synthetic training library. No live store or settings are accepted."""
from pathlib import Path
from tempfile import TemporaryDirectory

from . import outputs, project_package, publication, tutorial, workflows
from .store import Projects


def raman_flow(db, source, check):
    nodes = [
        dict(op="quality", **{"from":"source"}, options={}),
        dict(op="preprocess", **{"from":"quality"}, options=dict(baseline="linear")),
        dict(op="peaks", **{"from":"preprocess"}, options=dict(threshold=7)),
        dict(op="fit", **{"from":"quality"}, options=dict(lo=450, hi=480, max_peaks=1, shape="gaussian")),
    ]
    spec = dict(kind="raman", schema=1, channel=0, nodes=nodes)
    project = source["project"]
    flow = workflows.handle(db, dict(action="save", project=project, spec=spec, title="教学 · 拉曼双峰与局部拟合"))
    run = workflows.handle(db, dict(action="start", project=project, template=flow["id"], asset=source["asset"]))
    for node in nodes:
        check()
        run = workflows.handle(db, dict(action="step", project=project, run=run["id"], revision=run["revision"]))
        state = run["state"]
        if node["op"] not in state["done"] or state.get("error") or state["done"]["quality"]["warnings"]:
            raise ValueError("教学样品工作流未通过，请核对合成数据。")
    peaks = db.result(project, run["state"]["done"]["peaks"]["id"])
    if not all(any(abs(r["x"]-x)<1 for r in peaks["data"]["rows"]) for x in (464,608)):
        raise ValueError("教学峰位超出预期范围。")
    return peaks


def cell_pair(db, source):
    project, key = source["project"], source["asset"]
    raw = db.asset(project, key)["content"]
    # Change just a in the P1 teaching cell, preserving all fractional coordinates.
    before = b"_cell_length_a 5.431\n"
    if raw.count(before) != 1:
        raise ValueError("教学晶胞参数已变更。")
    other = db.create("教学示例 · 假设 a 增大 1%")["id"]
    item = db.import_file(other, "假设晶胞.cif", "structure",
                          raw.replace(before, b"_cell_length_a 5.48531\n"))
    db.calculate(other,item["id"],"cell",{})
    items = [dict(project=project,id=key),dict(project=other,id=item["id"])]
    record = db.calculate(project,key,"contrast",dict(items=items, direction="001",
        palette="accessible", camera=dict(yaw=25, pitch=20, roll=5, zoom=.65)))
    if abs(record["data"]["rows"][1]["相对首图 ΔV (%)"] - 1) > 1e-8:
        raise ValueError("教学晶胞体积差异常。")
    return record


def generate(destination, check=lambda: None):
    """Build and restore in private temporary folders before exposing a package."""
    from .first_run import publish
    destination = Path(destination)
    if destination.exists():
        raise FileExistsError(destination)
    with TemporaryDirectory(dir=destination.parent) as work:
        root = Path(work)
        db = Projects(root/"teaching.sqlite3")
        folder = root/"分析结果"
        folder.mkdir()
        for kind, title in (("raman","拉曼峰表"),("xrd","晶胞对照"),("gem","相对密度")):
            check()
            context = tutorial.create(db,kind)
            if kind=="raman":
                result = raman_flow(db, context, check)
            elif kind=="xrd":
                result = cell_pair(db,context)
            else:
                result = db.result(context["project"],context["result"])
            check()
            cfg = dict(width=180, dpi=300) if kind=="xrd" else dict(width=85,dpi=300)
            content = publication.build(result,"合成教学 · "+title,cfg)
            path = folder/("教学-"+title+".zip")
            path.write_bytes(content)
            outputs.register(db,context["project"],"publication",path,[(result["id"],None)],content)
        check()
        review = project_package.preview(db,root,None)
        package = project_package.export(db,root,dict(project=None,review=review["review"],confirmed=True))
        path = Path(package["path"])
        check()
        restored = project_package.restore(path,root)
        if restored["unavailable"] or any(entry["count"]!=package["counts"][key]
                                          for key,entry in restored["counts"].items()):
            raise ValueError("示例工程恢复校验失败。")
        check()
        publish(path,destination)
        return package["counts"]
