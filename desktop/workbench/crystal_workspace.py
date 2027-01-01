"""Project-bound crystal scenes. Atom indices refer to explicit cell images in a single view."""
from collections import Counter, OrderedDict, defaultdict
from fractions import Fraction
from hashlib import sha256
from itertools import product
import json
import math
from threading import Lock
from uuid import uuid4

import numpy as np

import elements
import structurelib as sl
from . import analysis, crystal_section, lattice
from .coordination import measurements
from .store import input_record, now, pack

REVISION = "crystal-workspace-1"
TORSION = "A–B–C–D (°)"
GEOMETRY = ("hkl", "reps", "offset", "thickness")
DEFAULTS = dict(hkl=[0, 0, 1], reps=[1, 1, 1], offset=0., thickness=None)
_CACHE = OrderedDict()
_LOCK = Lock()


def _hash(raw):
    return sha256(raw).hexdigest()


def _digest(data):
    return _hash(json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"),
                            sort_keys=True).encode())


def _source(db, body):
    if any(not isinstance(body.get(k), str) or not body[k] for k in ("project", "asset", "sha256")):
        raise ValueError("缺少当前样品、结构或原件摘要。")
    asset = db.asset(body["project"], body["asset"])
    proof = input_record(asset)
    if asset["kind"] != "structure" or asset["sha256"] != body["sha256"]:
        raise ValueError("晶体结构与当前原件不匹配，请重新打开 CIF。")
    key = body.get("result")
    result = None
    if key is not None:
        if not isinstance(key, str) or not key:
            raise ValueError("结构结果标识无效。")
        result = db.result(asset["project"], key)
        trace = result["params"]["provenance"]
        identity = trace["inputs"][0]
        if (result["operation"] not in ("sites", "cell", "section", "crystal_view")
                or result["asset"] != asset["id"] or identity["id"] != asset["id"]
                or identity["sha256"] != proof["sha256"] or trace["method"] != result["operation"]
                or _hash(pack(result["data"]).encode()) != trace["output_sha256"]
                or body.get("output_sha256") != trace["output_sha256"]):
            raise ValueError("结构归档、原件或结果版本不一致。")
        if result["operation"] == "section":
            saved = result["data"]["section"].get("studio")
            params = result["params"]
            if saved is not None or params.get("studio") is not None:
                if (not saved or saved["revision"] != REVISION or saved["state"] != params.get("studio")
                        or saved["params_sha256"] != _digest({k: v for k, v in params.items() if k != "provenance"})):
                    raise ValueError("已归档的视角、测量或几何参数校验失败。")
    elif body.get("output_sha256") is not None:
        raise ValueError("原件不能带有无来源的结果摘要。")
    return asset, proof, result


def _selection(raw, count, minimum=0):
    if (not isinstance(raw, list) or not minimum <= len(raw) <= 4
            or any(type(v) is not int or not 0 <= v < count for v in raw) or len(set(raw)) != len(raw)):
        raise ValueError("请按测量顺序选择当前画布中至多 4 个不同的原子。")
    return raw


def _measure(points, chosen):
    chosen = _selection(chosen, len(points))
    selected = [points[i] for i in chosen]
    values = measurements(selected)
    if len(chosen) == 4:
        # The historical section tool and the live 3D viewer chose opposite
        # signed normals. Keep the viewer's convention for all new 3D picks.
        value = sl.dihedral(*selected)
        if value is None:
            raise ValueError("所选四点不能定义有向二面角。")
        values[TORSION] = value
    return values


def _settings(raw, count):
    camera = dict(yaw=.6, pitch=.35, zoom=1., pan_x=0., pan_y=0.)
    state = dict(camera=camera, mode="space", style="ballStick", cell=True, axes=True, bonds=True,
                 tool="select", picks=[], paths=[])
    if not isinstance(raw, dict) or set(raw) - set(state) - {"paused_tool"}:
        raise ValueError("晶体视图包含无效选项。")
    state.update(raw)
    if (state["mode"] not in ("space", "projection", "slice", "atoms")
            or state["style"] not in ("ballStick", "polyhedra", "wireframe", "spaceFill")
            or state["tool"] not in ("select", "rotate", "pan", "distance", "angle", "dihedral")
            or any(type(state[k]) is not bool for k in ("axes", "cell", "bonds"))):
        raise ValueError("晶体视图、工具或显示样式无效。")
    pose = state["camera"]
    # Absence means orthographic. Keep historical states byte-for-byte
    # equivalent for archive hashes and draft round trips.
    if (not isinstance(pose, dict) or set(pose) - {"perspective", "roll"} != set(camera)
            or type(pose.get("perspective", False)) is not bool
            or type(pose.get("roll", 0.)) not in (int, float)
            or not -math.pi <= pose.get("roll", 0.) <= math.pi
            or any(type(pose[k]) not in (float, int) or not math.isfinite(pose[k]) for k in camera)
            or abs(pose["pitch"]) > math.pi / 2 + 1e-9 or abs(pose["yaw"]) > 2 * math.pi + 1e-9
            or not .25 <= pose["zoom"] <= 6 or max(abs(pose[k]) for k in ("pan_x", "pan_y")) > 1):
        raise ValueError("晶体视角、平移或缩放超出范围。")
    _selection(state["picks"], count)
    # Preserve legacy states verbatim. A point count alone cannot distinguish
    # a completed distance from the start of an angle or dihedral.
    if "paused_tool" in state:
        paused = state["paused_tool"]
        limits = {"distance": 2, "angle": 3, "dihedral": 4}
        if (raw.get("tool") not in ("select", "rotate", "pan")
                or not isinstance(paused, str)
                or not 1 <= len(state["picks"]) <= limits.get(paused, 0)):
            raise ValueError("暂停的测量工具与当前工具或选点数不符。")
    if not isinstance(state["paths"], list) or len(state["paths"]) > 256:
        raise ValueError("请分次保存，每个晶体视图最多保留 256 条独立测量。")
    for path in state["paths"]:
        _selection(path, count, 2)
    return state


def _ordered_points(rows):
    return np.asarray([[r[a + " (Å)"] for a in "XYZ"] for r in rows], dtype="<f8")


def _geometry(asset, options):
    if not isinstance(options, dict) or set(options) - set(GEOMETRY):
        raise ValueError("请选择有效的晶面、超胞和切片范围。")
    structure = analysis.read_structure(asset)
    params, data = crystal_section.calculate(asset, {**DEFAULTS, **options}, structure=structure)
    del params["selected"]
    # Selection order must remain stable even when two elements share a position.
    points = _ordered_points(data["rows"])
    ids = [(r["独立位点"], r["对称操作"], r["平移"], r["元素"]) for r in data["rows"]]
    view_id = _digest([REVISION, asset["project"], asset["id"], asset["sha256"], params, ids,
                       _hash(points.tobytes())])
    points.flags.writeable = False
    return structure, params, data, points, view_id


def _operation(op):
    rotation, translation = op
    out = []
    for row, delta in zip(rotation, translation):
        s = ""
        for f, label in zip(row, "xyz"):
            if f:
                s += ("-" if f < 0 else "+" if s else "") + (f"{abs(f):g}" if abs(f) != 1 else "") + label
        if abs(delta) > 1e-12:
            ratio = Fraction(float(abs(delta))).limit_denominator(120)
            number = str(ratio) if abs(float(ratio) - abs(delta)) < 1e-9 else f"{abs(delta):.12g}"
            s += ("-" if delta < 0 else "+" if s else "") + number
        out.append(s or "0")
    return ", ".join(out)


def _color(symbol):
    return "#%02x%02x%02x" % sl.element_color(symbol) if symbol in sl.D.COLORS else elements.color_of(symbol)


def _links(atoms, matrix):
    """Existing anion/radius rule, on displayed images only. Never connect across the screen edge."""
    # Use a spatial hash rather than building all O(n²) pairs in the supercell.
    buckets = defaultdict(list)
    contacts = []
    radii = {a["element"]: sl.element_radius(a["element"]) for a in atoms}
    step = max(radii.values()) * 2 * 1.12 + .15
    neighbours = tuple(product((-1, 0, 1), repeat=3))
    comparisons = 0
    for j, atom in enumerate(atoms):
        cell = tuple(math.floor(x / step) for x in atom["cart"])
        for dx, dy, dz in neighbours:
            for i in buckets.get((cell[0]+dx, cell[1]+dy, cell[2]+dz), ()):
                comparisons += 1
                if comparisons > 3_000_000 or len(contacts) > 120_000:
                    # Dense/degenerate CIFs must still be inspectable with all positions.
                    return [], [], True
                other = atoms[i]
                if sl._pair_bonds(other, atom, "anion"):
                    distance = math.dist(atom["cart"], other["cart"])
                    cutoff = 1.12 * (radii[other["element"]] + radii[atom["element"]]) + .15
                    if .4 < distance <= cutoff:
                        contacts.append(dict(i=i, j=j, d=distance))
        buckets[cell].append(j)
    hulls = sl.polyhedra(dict(atoms=atoms, bonds=contacts, cell_matrix=matrix))
    polys = [dict(centre=p["index"], element=p["element"], cn=p["cn"], color=_color(p["element"]),
                  edge_masks=p["edge_masks"], neighbours=[n["index"] for n in p["neighbours"]], faces=p["faces"]) for p in hulls]
    return contacts, polys, False


def _report(structure, atoms, clipped=False):
    """Keep overlapping sites distinct, report physical/unknown occupancies explicitly."""
    counts = Counter()
    values = defaultdict(list)
    positions = defaultdict(list)
    invalid = missing = partial = 0
    for atom in atoms:
        el, occ = atom["element"], atom["occupancy"]
        counts[el] += 1
        coords = tuple(round(v, 6) for v in atom["frac"])
        positions[coords].append(occ)
        if occ is None:
            missing += 1
        elif not 0 <= occ <= 1:
            invalid += 1
        else:
            partial += int(occ < 1)
            values[el].append(occ)
    totals = [math.fsum(group) for group in positions.values() if all(v is not None and 0 <= v <= 1 for v in group)]
    mixed = sum(len(group) > 1 for group in positions.values())
    issues = []
    warnings = structure["warnings"]
    sg = str(structure.get("sg_name") or "").replace(" ", "").lower()
    it = structure.get("it_number")
    if sg in ("", "?", ".") and not it:
        issues.append("group_unknown")
    elif not it and sg != "p1":
        issues.append("group_unverified")
    if ((it is not None and not 1 <= it <= 230) or
            (it and sg not in ("", "?", ".") and (it == 1) != (sg == "p1"))):
        issues.append("group_conflict")
    if it and 1 <= it <= 230:
        expected = {len(sl.symops_for(it)), len(sl.symops_for(it, alt=True))}
        if len(structure["ops"]) not in expected:
            issues.append("op_count")
    if structure.get("diffraction_issues"):
        issues.append("reader")
    if "no_symmetry" in warnings and sg != "p1" and it != 1:
        issues.append("identity_only")
    if "alt_setting" in warnings:
        issues.append("alt_setting")
    if any(s.startswith("bad_symop") for s in warnings):
        issues.append("bad_symop")
    if any(a.get("generated_label") or a.get("unconfirmed_element") for a in structure["sites"]):
        issues.append("label")
    if invalid or any(x > 1.000001 for x in totals):
        issues.append("occupancy_invalid")
    if missing:
        issues.append("occupancy_missing")
    if partial:
        issues.append("partial")
    if mixed:
        issues.append("shared")
    if clipped:
        issues.append("dense")
    return dict(issues=issues, counts=dict(counts), mixed=mixed, positions=len(positions),
                max_occupancy=max(totals, default=None), missing=missing, invalid=invalid, partial=partial,
                chemistry={k: math.fsum(v) for k, v in values.items()})



def preview_issues(structure):
    """Use all independent rows, including species hidden by display merging."""
    atoms = []
    for row in sl.expand(structure, merge_disorder=False):
        # The display engine uses 1 as a drawing fallback. The input token
        # alone establishes whether an occupancy is known and in bounds.
        occupancy = sl._num(row["source_values"][3])
        atoms.append(dict(element=row["element"], frac=[row[k] for k in ("fx", "fy", "fz")],
                          occupancy=occupancy if occupancy is not None and math.isfinite(occupancy) else None))
    return _report(structure, atoms)["issues"]


def _scene(structure, params, data, points, view_id):
    cell, matrix = lattice.basis(structure["cell"])
    atoms = []
    for i, (row, coords) in enumerate(zip(data["rows"], points.tolist(), strict=True)):
        site = structure["sites"][row["独立位点"]-1]
        el = row["元素"]
        radius = .48 * math.sqrt(max(.2, min(3.2, float(sl.element_radius(el) or .4))))
        frac = [row[k + " / 超胞"] * n for k, n in zip("xyz", params["reps"])]
        occ = sl._num(site["source_values"][3])
        if occ is not None and not math.isfinite(occ):
            occ = None
        atoms.append(dict(index=i, element=el, label=row["标签"], source_site=row["独立位点"],
                          symmetry_op=row["对称操作"], shift=list(map(int, row["平移"].split())),
                          frac=frac, x=coords[0], y=coords[1], z=coords[2], cart=coords,
                          source_values=site["source_values"], occupancy=occ, color=_color(el),
                          r=round(radius, 4), depth=row["法向深度 (Å)"]))
    bonds, polys, dense = _links(atoms, matrix)
    for atom in atoms:
        del atom["cart"]
    report = _report(structure, atoms, dense)
    reps = params["reps"]
    corners = (np.array(list(product(*[(0, n) for n in reps]))) @ matrix).tolist()
    spacing = 1 / float(np.linalg.norm(np.linalg.solve(matrix, params["hkl"])))
    report.update(space_group=structure.get("sg_name"), it_number=structure.get("it_number"),
                  cell_raw=structure["cell_raw"], cell_volume=sl.cell_volume(cell),
                  operations=[_operation(op) for op in structure["ops"]], independent=len(structure["sites"]),
                  d_spacing=spacing, axes=data["section"]["axes"], warnings=structure["warnings"])
    return dict(atoms=atoms, bonds=bonds, polys=polys, cell=cell, cell_corners=corners,
                summary=report, view_id=view_id)


def _archive(db, asset, proof, previous, body, params, data, points, view_id, scene):
    state = _settings(body.get("state"), len(points))
    request = body.get("request_id")
    if not isinstance(request, str) or not request.isprintable() or not 1 <= len(request) <= 160:
        raise ValueError("请重新提交带有请求标识的归档操作。")
    selected = state["picks"]
    # Historical section rows and publication plots are 1-based. Only the interactive
    # geometry and draft wire protocol use zero-based atom indices.
    numbers = [i+1 for i in selected]
    for mark, index in zip("ABCD", selected):
        data["rows"][index]["选中"] = mark
    data["section"]["selected"] = numbers
    data["metrics"].update(_measure(points, selected))
    extra = [dict(atoms=[i+1 for i in path], metrics=_measure(points, path)) for path in state["paths"]]
    params.update(selected=numbers, studio=state)
    source = {k: body.get(k) for k in ("project", "asset", "sha256", "result", "output_sha256")}
    summary = scene["summary"]
    data["section"]["studio"] = dict(state=state, revision=REVISION, view_id=view_id, source=source,
        measurements=extra, units=dict(distance="Å", angle="°", camera="rad"),
        convention="explicit Cartesian images · structurelib.dihedral · 0-based state · 1-based report",
        summary=summary, cell=scene["cell"], cell_corners=scene["cell_corners"])
    if state["mode"] != "atoms":
        from .crystal_studio_render import freeze, frame
        studio = data["section"]["studio"]
        frozen = studio["render"] = freeze(scene, state, body.get("viewport"))
        params.update(viewport=frozen["viewport"], render_revision=frozen["revision"])
        projected = frame(data)
        frozen.update(refit=projected["refit"], cropped=projected["cropped"])
        if frozen["refit"]:
            data["warnings"].append("当前视野中没有原子。出版图已保持方向并重新居中，归档视角不变。")
        elif frozen["cropped"]:
            data["warnings"].append("当前视野裁切了部分原子。若需完整视图，请复位后重新归档。")
        if state["mode"] != "projection":
            data["summary"] = data["summary"].replace("法向投影", "切片基准")
        projection = "透视" if projected["perspective"] else "正交"
        data["summary"] += f" · 三维视图（{projection}）"
    else:
        data["summary"] += " · 原子表"
    data["section"]["studio"]["params_sha256"] = _digest(params)
    data["summary"] += f" · {len(extra)} 条保留测量"
    data["warnings"].append("测量使用已选晶胞像的三维笛卡尔坐标。二面角按三维视图有向定义，旧切片工具的符号约定相反。")
    if summary["issues"]:
        data["warnings"].append("请复核结构提示 · " + " / ".join(summary["issues"]))
    packed = pack(data)
    parent = previous if previous and previous["operation"] == "section" else None
    trace = dict(inputs=[proof], parent=parent["id"] if parent else None, method="section",
                 revision=REVISION, request_id=request, reference_library=None,
                 output_sha256=_hash(packed.encode()))
    if parent:
        before = parent["params"]["provenance"]
        trace.update(parent_version=before["version"], parent_method="section", parent_sha256=before["output_sha256"],
                     changes={k: [parent["params"].get(k), params.get(k)]
                              for k in sorted((parent["params"].keys() | params.keys()) - {"provenance"})
                              if params.get(k) != parent["params"].get(k)})
    params["provenance"] = trace
    result = dict(id=uuid4().hex, project=asset["project"], asset=asset["id"], operation="section",
                  data=packed, engine=analysis.legacy._MANUAL_VERSION, created=now())
    with db.connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        current = conn.execute("SELECT * FROM assets WHERE project=? AND id=?",
                               (asset["project"], asset["id"])).fetchone()
        if not current or any(current[k] != asset[k] for k in current.keys()):
            raise ValueError("归档前 CIF 原件发生变化，请重新打开该结构。")
        if previous:
            old = conn.execute("SELECT * FROM results WHERE project=? AND id=?",
                               (asset["project"], previous["id"])).fetchone()
            if (not old or old["asset"] != asset["id"] or old["operation"] != previous["operation"]
                    or json.loads(old["params"]) != previous["params"]
                    or _hash(old["data"].encode()) != body["output_sha256"]):
                raise ValueError("原结构结果已变化，请重新打开该版本。")
        if conn.execute("""SELECT 1 FROM results WHERE project=? AND asset=?
                          AND json_extract(params,'$.provenance.request_id')=? LIMIT 1""",
                        (asset["project"], asset["id"], request)).fetchone():
            raise ValueError("本次测量已经归档，请查看历史版本。")
        db.insert_result(conn, result, params)
    return db.unpack_result(result)


def _restore(record, state, data, points, view_id, cell):
    if record and record["operation"] == "section":
        section = record["data"]["section"]
        saved = section.get("studio")
        if saved:
            if saved["view_id"] != view_id:
                raise ValueError("晶体网格或原子顺序发生改变，已停止还原选点。")
            return _settings(saved["state"], len(points))
        # Only restore historical indices after comparing the stored grid, not just the count.
        old = record["data"]["rows"]
        if len(old) != len(points) or not np.allclose(_ordered_points(old), points, rtol=0, atol=1e-8):
            raise ValueError("原切片与当前坐标不一致，请保留历史结果并从原件重新选点。")
        for a, b in zip(old, data["rows"]):
            if any(a.get(k) != b[k] for k in ("标签", "元素", "独立位点", "对称操作", "平移")):
                raise ValueError("切片编号与原位点不符，已停止还原选点。")
        state.update(mode="slice", picks=[i-1 for i in section["selected"]])
    elif record and record["operation"] == "sites":
        state["mode"] = "atoms"
    elif record and record["operation"] == "crystal_view":
        from .crystal_views import workspace_pose
        state["camera"] = workspace_pose(cell, record["data"]["projection"])
    restored = _settings(state, len(points))
    # Only a newly opened structure opts in. Explicit draft states and older
    # archives without this field retain their original projection and hash.
    if record is None:
        restored["camera"]["perspective"] = True
    return restored


def handle(db, body):
    if not isinstance(body, dict) or body.get("action") not in ("read", "measure", "archive"):
        raise ValueError("请选择当前结构的读取、测量或归档操作。")
    action = body["action"]
    owner = {k: body.get(k) for k in ("project", "asset", "sha256", "result", "output_sha256")}
    allowed = set(owner) | {"action", "options", "request_id", "view_id"}
    allowed.update({"read": {"state"}, "measure": {"picks"}, "archive": {"state", "viewport"}}[action])
    if body.keys() - allowed:
        raise ValueError("晶体工作区请求中存在无法确认的参数。")
    asset, proof, previous = _source(db, body)
    initial = "options" not in body
    options = body.get("options", {})
    if initial and previous and previous["operation"] == "section":
        options = {k: previous["params"][k] for k in GEOMETRY}
    if action != "read" or "state" in body:
        if not isinstance(body.get("view_id"), str) or len(body["view_id"]) != 64:
            raise ValueError("请先读取当前晶体视图，再恢复选点或归档。")
    token = _digest([owner, options, body.get("view_id")])
    if action == "measure":
        with _LOCK:
            cached = _CACHE.get(token)
        if cached is not None:
            return dict(owner, view_id=body["view_id"], metrics=_measure(cached, body.get("picks")))
    structure, params, data, points, view_id = _geometry(asset, options)
    if body.get("view_id") is not None and body["view_id"] != view_id:
        raise ValueError("晶面、原件或当前超胞已变化，请重新核对选点。")
    if action == "measure":
        return dict(owner, view_id=view_id, metrics=_measure(points, body.get("picks")))
    scene = _scene(structure, params, data, points, view_id)
    if action == "archive":
        return _archive(db, asset, proof, previous, body, params, data, points, view_id, scene)
    state = (_settings(body["state"], len(points)) if "state" in body else
             _restore(previous if initial else None, {}, data, points, view_id, scene["cell"]))
    if state["style"] == "polyhedra" and not scene["polys"]:
        state["style"] = "ballStick"
    saved = [_measure(points, path) for path in state["paths"]]
    previous_metrics = None
    if previous and initial and previous["operation"] == "section" and not previous["params"].get("studio"):
        previous_metrics = previous["data"]["metrics"]
    with _LOCK:
        _CACHE[_digest([owner, params, view_id])] = points
        while len(_CACHE) > 12:
            _CACHE.popitem(last=False)
    return dict(owner, options=params, geometry=scene, state=state, view_id=view_id, saved_metrics=saved,
                metrics=_measure(points, state["picks"]), historical_metrics=previous_metrics)

