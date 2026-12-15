"""Local projects and immutable analysis records."""

from contextlib import contextmanager, closing
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import PureWindowsPath
import sqlite3
from uuid import uuid4

from . import analysis


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def pack(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False)


def name(value, label, limit=200):
    value = str(value or "").strip()
    if not value or len(value) > limit or any(ord(char) < 32 for char in value):
        raise ValueError(f"{label}需要 1–{limit} 个有效字符。")
    return value


def measurement(values, kind):
    """Numbers have fixed units; unknown conditions stay null, never zero."""
    if values is None:
        return {}
    if not isinstance(values, dict):
        raise ValueError("测量条件格式错误。")
    fields = ["point", "run", "instrument", "temperature_c"]
    if kind in analysis.AXIS:
        fields += ["intensity_unit"]
    if kind in ("raman","ir","uvvis"):
        fields += ["direction","treatment","path_mm"]
    if kind in ("raman", "ir","uvvis"):
        fields += ["polarization", "integration_s"]
    if kind == "raman":
        fields += ["laser_nm", "power_mw"]
    if kind == "xrd":
        fields += ["wavelength_angstrom"]
    record = {}
    for key in fields:
        raw = values.get(key)
        if raw is None or not str(raw).strip():
            record[key] = None
        elif key in ("point", "run", "instrument", "polarization", "intensity_unit","direction","treatment"):
            record[key] = name(raw, key, 120)
        else:
            try:
                value = float(raw)
            except (TypeError, ValueError):
                raise ValueError(f"{key} 需要数值。") from None
            if not math.isfinite(value) or (value < -273.15 if key == "temperature_c" else value <= 0):
                raise ValueError(f"{key} 超出物理范围。")
            record[key] = value
    return record


def input_record(asset):
    if hashlib.sha256(asset["content"]).hexdigest() != asset["sha256"]:
        raise ValueError("原始文件校验失败，请从备份恢复样品。")
    metadata = json.loads(asset["metadata"])
    return {**{k: asset[k] for k in ("id", "name", "sha256", "kind")},
            "conditions": metadata.get("conditions", {}),
            "axis": metadata.get("axis"), "quality": metadata.get("quality")}


class Projects:
    def __init__(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS projects (
                    id TEXT PRIMARY KEY, name TEXT NOT NULL, created TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS assets (
                    id TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES projects(id),
                    name TEXT NOT NULL, kind TEXT NOT NULL, suffix TEXT NOT NULL,
                    sha256 TEXT NOT NULL, size INTEGER NOT NULL, created TEXT NOT NULL,
                    metadata TEXT NOT NULL, content BLOB NOT NULL,
                    UNIQUE(project, name, kind, sha256)
                );
                CREATE TABLE IF NOT EXISTS results (
                    id TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES projects(id),
                    asset TEXT NOT NULL REFERENCES assets(id), operation TEXT NOT NULL,
                    params TEXT NOT NULL, data TEXT NOT NULL, engine TEXT NOT NULL, created TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS tutorials (
                    project TEXT PRIMARY KEY REFERENCES projects(id),
                    result TEXT NOT NULL REFERENCES results(id),
                    kind TEXT NOT NULL CHECK(kind IN ('raman','xrd','gem')),
                    step INTEGER NOT NULL CHECK(step BETWEEN 1 AND 3)
                );
            """)

            db.execute("CREATE INDEX IF NOT EXISTS assets_hash ON assets(sha256,suffix)")
            from . import batches, outputs
            batches.init(db)
            outputs.init(db)

    @contextmanager
    def connect(self):
        with closing(sqlite3.connect(self.path, timeout=15)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            yield db

    @staticmethod
    def require(row, label):
        if row is None:
            raise LookupError(f"{label}不存在。")
        return dict(row)

    def list(self):
        with self.connect() as db:
            return [dict(row) for row in db.execute("SELECT * FROM projects ORDER BY created DESC, rowid DESC")]

    def create(self, title):
        project = {"id": uuid4().hex, "name": name(title, "样品名称", 100), "created": now()}
        with self.connect() as db:
            db.execute("INSERT INTO projects VALUES (:id, :name, :created)", project)
        return project

    def overview(self, project):
        with self.connect() as db:
            item = self.require(db.execute("SELECT * FROM projects WHERE id = ?", (project,)).fetchone(), "项目")
            item["assets"] = [dict(row) for row in db.execute(
                "SELECT id, name, kind, suffix, sha256, size, created, metadata FROM assets WHERE project = ? ORDER BY rowid", (project,))]
            item["results"] = [dict(row) for row in db.execute(
                "SELECT id, asset, operation, created, params FROM results WHERE project = ? ORDER BY rowid DESC", (project,))]
        for row in item["assets"]:
            row["metadata"] = json.loads(row["metadata"])
        for row in item["results"]:
            row["params"] = json.loads(row["params"])
        return item

    def import_file(self, project, filename, kind, content, mapping=None, conditions=None):
        if kind not in analysis.KINDS:
            raise ValueError("请选择数据类型。")
        filename = name(filename, "文件名")
        suffix = PureWindowsPath(filename).suffix.lower()
        if PureWindowsPath(filename).name != filename or "/" in filename or "\\" in filename:
            raise ValueError("请选择本地文件。")
        asset = {"id": uuid4().hex, "project": project, "name": filename, "kind": kind,
                 "suffix": suffix, "sha256": hashlib.sha256(content).hexdigest(),
                 "size": len(content), "created": now(), "content": content}
        asset["mapping"] = mapping
        conditions = measurement(conditions, kind)
        metadata = dict(analysis.inspect(asset), conditions=conditions)
        asset["metadata"] = pack(metadata)
        with self.connect() as db:
            self.require(db.execute("SELECT id FROM projects WHERE id = ?", (project,)).fetchone(), "项目")
            db.execute("""INSERT INTO assets VALUES (:id, :project, :name, :kind, :suffix, :sha256,
                          :size, :created, :metadata, :content)
                          ON CONFLICT(project, name, kind, sha256) DO NOTHING""", asset)
            stored = self.require(db.execute(
                "SELECT id, name, kind, metadata FROM assets WHERE project = ? AND name = ? AND kind = ? AND sha256 = ?",
                (project, filename, kind, asset["sha256"])).fetchone(), "数据")

        previous = json.loads(stored.pop("metadata"))
        if conditions and previous.get("conditions") != conditions:
            raise ValueError("同名原件已有不同的测量条件，请使用独立测次文件名。")
        if analysis.effective_mapping(previous) != analysis.effective_mapping(metadata):
            raise ValueError("同名原件已按其他列映射存档，请另存为新文件或使用新样品。")
        return stored

    def mapping_for(self, project, asset, content):
        with self.connect() as db:
            row = self.require(db.execute("SELECT metadata, sha256, kind FROM assets WHERE project=? AND id=?",
                                          (project, asset)).fetchone(), "样品原件")
        if hashlib.sha256(content).hexdigest() != row["sha256"]:
            raise ValueError("样品快照已更改，请重新从样品库打开。")
        if row["kind"] == "table":
            raise ValueError("当前文件是普通表格，请选择光谱。")
        return json.loads(row["metadata"]).get("mapping")

    def asset(self, project, asset):
        with self.connect() as db:
            item = self.require(db.execute(
                "SELECT * FROM assets WHERE project = ? AND id = ?", (project, asset)).fetchone(), "数据")

        item["mapping"] = json.loads(item["metadata"]).get("mapping")
        return item

    def calculate(self, project, asset_id, operation, options, parent=None, batch=None):
        asset = self.asset(project, asset_id)
        inputs = [input_record(asset)]
        previous = None
        if parent:
            previous = self.result(project, parent)
            derived = ({previous["operation"],operation} == {"peaks","baselines"} or
                       (operation == "difference" and
                        previous["operation"] in {"compare", "difference"}))
            if previous["asset"] != asset_id or (previous["operation"] != operation and not derived):
                raise ValueError("父结果与当前文件或方法不匹配。")
        if operation == "contrast":
            from .comparison import compare
            params, data = compare(self, asset, options, inputs, input_record)
        elif operation == "gem" and asset["kind"] == "gem":
            from .gemology import observation
            params, data = observation(asset["content"])
        elif operation == "absorption" and asset["kind"] in {"uvvis","ir"}:
            params, data = analysis.spectrum_operation(asset, operation, options)
        elif operation in {"peaks", "fit", "baselines"} and asset["kind"] in analysis.AXIS:
            params, data = analysis.spectrum_operation(asset, operation, options)
        elif operation in {"cell", "sites"} and asset["kind"] == "structure":
            params, data = analysis.crystal_table(asset, operation)
        elif operation in {"simulate", "compare"} and asset["kind"] == "structure":
            measured = None
            if operation == "compare":
                measured = self.asset(project, options.get("measured"))
                inputs.append(input_record(measured))
                if measured["kind"] != "xrd":
                    raise ValueError("请选择同项目下的粉末 XRD 实测数据。")
            params, data = analysis.diffraction(asset, options, measured)
        elif operation == "difference" and asset["kind"] == "structure":
            if not previous or previous["operation"] not in {"compare", "difference"}:
                raise ValueError("XRD 差值图必须从已保存的实测与模拟比对结果生成。")
            source = previous
            seen = set()
            while source and source["operation"] != "compare":
                if source["id"] in seen or source["operation"] != "difference":
                    source = None
                    break
                seen.add(source["id"])
                origin = source["params"].get("provenance", {}).get("parent")
                source = self.result(project, origin) if origin else None
            if (not source or source["operation"] != "compare" or
                    source["asset"] != asset_id):
                raise ValueError("父结果不是当前结构的 XRD 比对记录。")
            measured = self.asset(project, source["params"].get("measured"))
            if measured["kind"] != "xrd":
                raise ValueError("父比对缺少同项目下的粉末 XRD 实测数据。")
            inputs.append(input_record(measured))
            params, data = analysis.diffraction_difference(asset, options, measured, source)
        else:
            raise ValueError("该操作不适用于所选数据。")
        params["provenance"] = {
            "inputs": inputs, "parent": parent, "method": operation,
            "revision": "desktop-2", "reference_library": None,
            "output_sha256": hashlib.sha256(pack(data).encode("utf-8")).hexdigest(),
        }
        if parent:
            old = previous["params"]
            trace = params["provenance"]
            trace["parent_method"] = previous["operation"]
            trace["parent_version"] = old.get("provenance", {}).get("version")
            trace["changes"] = {k:[old.get(k), params.get(k)]
                                for k in sorted((old.keys() | params.keys()) - {"provenance"})
                                if old.get(k) != params.get(k)}
        if batch:
            params["provenance"]["batch"] = batch
        result = {"id": uuid4().hex, "project": project, "asset": asset_id, "operation": operation,
                  "params": pack(params), "data": pack(data),
                  "engine": analysis.legacy._MANUAL_VERSION, "created": now()}
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            params["provenance"]["version"] = 1 + db.execute(
                "SELECT COUNT(*) FROM results WHERE project=? AND asset=? AND operation=?",
                (project, asset_id, operation)).fetchone()[0]
            result["params"] = pack(params)
            db.execute("INSERT INTO results VALUES (:id, :project, :asset, :operation, :params, :data, :engine, :created)", result)
            if batch:
                saved=db.execute("""UPDATE analysis_items SET status='done',result=?,error=NULL
                                    WHERE job=? AND asset=? AND status='pending'""",
                                 (result["id"],batch["job"],asset_id))
                if saved.rowcount!=1:
                    raise ValueError("此任务项已由其他窗口处理。")
        return self.unpack_result(result)

    @staticmethod
    def unpack_result(result):
        result["params"] = json.loads(result["params"])
        result["data"] = json.loads(result["data"])
        return result

    def result(self, project, result):
        with self.connect() as db:
            row = db.execute("SELECT * FROM results WHERE project = ? AND id = ?", (project, result))
            return self.unpack_result(self.require(row.fetchone(), "结果"))
