"""Two offline lessons using the same picker and preview as a real analysis."""
from hashlib import sha256
import math

from .practice_files import source_root

FILES = {
    "diamond_counts": ("钻石磷光.csv", "table", "cb84ee85b37966e487d8fac7905277571298c63ed09642d204b10c63436868ff"),
    "displacements": ("配位与位移椭球.cif", "structure", "816e55c7aaaac2007aa46bd2362e830ea79f78de383b448c62c5d88dea77fe17"),
}


def start(store, project, key):
    filename, kind, expected = FILES[key]
    folder = source_root()
    file = folder/"科研制图"/filename
    if (not file.is_file() or file.is_symlink() or file.stat().st_size>65536
            or not file.resolve().is_relative_to(folder.resolve())):
        raise ValueError(f"教学文件 {filename} 不完整。请检查随软件提供的离线示例。")
    content = file.read_text("utf-8-sig").encode("utf-8")
    if sha256(content).hexdigest()!=expected:
        raise ValueError(f"{filename} 与课程数据不符。请恢复随软件提供的示例。")
    return store.import_file(project, filename, kind, content)["id"]


def verify(key, params, data):
    if key == "diamond_counts":
        plot = data.get("frequency", {})
        return (params.get("category") == "磷光" and params.get("group") == "体色"
                and params.get("normalize") == "percent"
                and plot.get("groups") == ["无色","浅黄","灰色"]
                and plot.get("totals") == [4,3,0] and plot.get("missing") == [1,0,2]
                and any(row["体色"]=="无色" and row["磷光"]=="蓝色" and row["频数"]==3
                        and row["组内百分比 (%)"]==75 for row in data["rows"]))
    view = data.get("adp_scene", {})
    centers = [r for r in data["rows"] if r.get("位点")=="Mg1"]
    return (view.get("probability")==50 and view.get("scope")=="local"
            and view["counts"]["anisotropic"]==7 and len(view["polyhedra"])==1
            and params.get("element")=="O" and params.get("radius")==2.4
            and len(centers)==1 and math.isclose(centers[0]["长半轴 (Å)"],.30763445,abs_tol=1e-7))
