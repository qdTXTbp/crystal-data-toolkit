"""Local projects and immutable analysis records."""

from contextlib import contextmanager, closing
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import PureWindowsPath
import sqlite3
from uuid import uuid4
from threading import Lock

_schema_lock = Lock()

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


def _selection_label(series):
    numbers = ",".join(str(t["index"] + 1) for t in series["selected"])
    if len(numbers) > 48:
        return numbers[:32] + "…" + hashlib.sha256(numbers.encode()).hexdigest()[:12]
    return numbers


def input_record(asset):
    if hashlib.sha256(asset["content"]).hexdigest() != asset["sha256"]:
        raise ValueError("原始文件校验失败，请从备份恢复样品。")
    metadata = json.loads(asset["metadata"])
    if "_receipt_text" in metadata or "acquisition" in metadata.get("instrument_source", {}):
        from .acquisition_receipts import verify
        verify(asset["kind"], asset["sha256"], metadata)
    return {**{k: asset[k] for k in ("id", "name", "sha256", "kind")},
            "conditions": metadata.get("conditions", {}),
            **{k: metadata[k] for k in ("opus", "jws", "jws_reading", "spc", "jcamp", "xlsx", "instrument_text", "instrument_source") if k in metadata},
            "axis": metadata.get("axis"), "quality": metadata.get("quality"),
            **({"derivation":metadata["derivation"]} if metadata.get("derivation") else {})}


class _Schema:
    """Keep schema scripts in the caller's one transaction on all SQLite bindings.

    Connection.executescript() implicitly commits pending work in Python's
    legacy transaction mode. Use SQLite's own statement boundary check instead.
    """
    def __init__(self, connection):
        self.execute = connection.execute

    def executescript(self, sql):
        start = 0
        for i, char in enumerate(sql):
            if char == ";" and sqlite3.complete_statement(sql[start:i+1]):
                self.execute(sql[start:i+1])
                start = i+1
        if sql[start:].strip():
            raise ValueError("样品库建表语句不完整。")


def _verify_snapshot(db):
    if db.execute("PRAGMA quick_check").fetchone()[0] != "ok" or db.execute("PRAGMA foreign_key_check").fetchone():
        raise ValueError("样品库升级前的备份未通过校验。")
    for content, size, digest in db.execute("SELECT content, size, sha256 FROM assets"):
        if (not isinstance(content,bytes) or len(content)!=size or
                hashlib.sha256(content).hexdigest()!=digest):
            raise ValueError("升级前的样品原件校验失败，已取消升级。请从备份恢复。")


class Projects:
    def _inspect_asset(self, asset):
        return analysis.inspect(asset)

    def _window_result(self, asset, options):
        from .large_spectrum import calculate
        return calculate(asset, options)

    def __init__(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        with _schema_lock, self.connect() as db:
            from .archive import TABLES
            required = {*TABLES,"cif_index","local_research_jobs"}
            tables_sql = "SELECT name FROM sqlite_master WHERE type='table'"
            tables = {r[0] for r in db.execute(tables_sql)}
            if not required <= tables:
                # Serialize upgrades across processes, then recheck for a prior winner.
                db.execute("BEGIN IMMEDIATE")
                tables = {r[0] for r in db.execute(tables_sql)}
                if "projects" in tables and not required <= tables:
                    era = "v523" if required - tables == {"local_research_jobs"} else "v44"
                    target = path.with_name(f"{path.name}.pre-{era}-{uuid4().hex[:12]}.bak")
                    pending = target.with_suffix(".partial")
                    pending.touch(exist_ok=False)
                    try:
                        # The reserved writer cannot be its own backup source.
                        with self.connect() as source, closing(sqlite3.connect(pending)) as dest:
                            source.backup(dest)
                            _verify_snapshot(dest)
                        pending.rename(target)
                    finally:
                        pending.unlink(missing_ok=True)
                db = _Schema(db)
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
                CREATE TABLE IF NOT EXISTS cif_index (
                    asset TEXT PRIMARY KEY REFERENCES assets(id) ON DELETE CASCADE,
                    digest TEXT NOT NULL, revision INTEGER NOT NULL, info TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS peak_library (
                    id TEXT NOT NULL, version INTEGER NOT NULL CHECK (version > 0),
                    created TEXT NOT NULL, retired INTEGER NOT NULL CHECK (retired IN (0,1)),
                    entry TEXT NOT NULL, digest TEXT NOT NULL, PRIMARY KEY(id, version)
                );
                CREATE TABLE IF NOT EXISTS gem_library (
                    id TEXT NOT NULL, version INTEGER NOT NULL CHECK (version > 0),
                    created TEXT NOT NULL, retired INTEGER NOT NULL CHECK (retired IN (0,1)),
                    entry TEXT NOT NULL, digest TEXT NOT NULL, PRIMARY KEY(id, version)
                );
                CREATE TABLE IF NOT EXISTS learning (
                    lesson TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES tutorials(project),
                    asset TEXT NOT NULL REFERENCES assets(id), result TEXT REFERENCES results(id),
                    passed INTEGER NOT NULL DEFAULT 0 CHECK(passed IN (0,1)),
                    updated TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS tutorials (
                    project TEXT PRIMARY KEY REFERENCES projects(id),
                    result TEXT NOT NULL REFERENCES results(id),
                    kind TEXT NOT NULL CHECK(kind IN ('raman','xrd','gem')),
                    step INTEGER NOT NULL CHECK(step BETWEEN 1 AND 3)
                );
            """)

            db.execute("CREATE INDEX IF NOT EXISTS assets_hash ON assets(sha256,suffix)")
            from . import batches, outputs, workflows, research_jobs
            research_jobs.init(db)
            workflows.init(db)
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
            if "_receipt_text" in row["metadata"] or "acquisition" in row["metadata"].get("instrument_source", {}):
                from .acquisition_receipts import verify
                verify(row["kind"], row["sha256"], row["metadata"])
                row["metadata"].pop("_receipt_text", None)
        for row in item["results"]:
            row["params"] = json.loads(row["params"])
        return item

    def import_file(self, project, filename, kind, content, mapping=None, conditions=None, *, sheet=None, derivation=None,
                    instrument_source=None, receipt_text=None, jws_reading=None):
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
        metadata = dict(self._inspect_asset(asset), conditions=conditions)
        if "xlsx" in metadata and kind == "table":
            import re
            info = metadata["xlsx"]
            info["original_name"] = filename
            label = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", info["sheet"])[:45]
            tail = f" [XLSX {info['index']} {label}]{suffix}"
            alias = PureWindowsPath(filename).stem[:200-len(tail)] + tail
            asset["name"] = filename = name(alias, "含工作表名的文件名")
        if "jcamp" in metadata:
            block = metadata["jcamp"]
            block["original_name"] = filename
            if block["count"] > 1:
                tail = f" [JCAMP {block['id']}]{suffix}"
                alias = PureWindowsPath(filename).stem[:200-len(tail)] + tail
                asset["name"] = filename = name(alias, "含 JCAMP-DX 谱块的文件名")
        if "spc" in metadata:
            series = metadata["spc"]
            series["original_name"] = filename
            if series["count"] > 1:
                numbers = _selection_label(series)
                alias = f"{PureWindowsPath(filename).stem[:135]} [SPC {numbers}]{suffix}"
                asset["name"] = filename = name(alias, "含 SPC 子谱的文件名")
        if "opus" in metadata:
            block = metadata["opus"]
            block["original_name"] = filename
            # The same immutable file may back several independently archived channels.
            frames = " #" + _selection_label(block["series"]) if "series" in block else ""
            tail = f" [OPUS {block['id']} {block['label']}{frames}]{suffix}"
            alias = PureWindowsPath(filename).stem[:200-len(tail)] + tail
            asset["name"] = filename = name(alias, "含 OPUS 谱块的文件名")
            conditions["intensity_unit"] = block["unit"]
        if jws_reading is not None:
            if (suffix != ".jws" or jws_reading.get("source_sha256") != asset["sha256"]
                    or derivation or instrument_source):
                raise ValueError("JWS 重读来源与原件不符。")
            metadata["jws_reading"] = jws_reading
        if receipt_text is not None:
            if not instrument_source or "acquisition" not in instrument_source:
                raise ValueError("回执必须与本次仪器接收记录同时保存。")
            metadata["_receipt_text"] = receipt_text
        if instrument_source:
            from .instrument_inbox import validate_intake
            validate_intake(asset, metadata, instrument_source)
            metadata["instrument_source"] = instrument_source
        if sheet is not None:
            metadata["sheet"] = sheet
        if derivation is not None:
            metadata["derivation"]=derivation
        asset["metadata"] = pack(metadata)
        with self.connect() as db:
            self.require(db.execute("SELECT id FROM projects WHERE id = ?", (project,)).fetchone(), "项目")
            if instrument_source:
                db.execute("BEGIN IMMEDIATE")
                if "acquisition" in instrument_source:
                    from .acquisition_receipts import check_write
                    check_write(db, project, kind, metadata, asset["sha256"])
                for existing in db.execute(
                        "SELECT id,name,kind,metadata FROM assets WHERE project=? AND kind=? AND sha256=?",
                        (project, kind, asset["sha256"])):
                    old = json.loads(existing["metadata"])
                    prior_source = old.get("instrument_source", {})
                    if "acquisition" in instrument_source or "acquisition" in prior_source:
                        if (prior_source.get("acquisition", {}).get("sha256") !=
                                instrument_source.get("acquisition", {}).get("sha256")
                                or prior_source.get("profile", {}).get("id") !=
                                instrument_source.get("profile", {}).get("id")):
                            raise ValueError("该原谱已归档，不能改绑、移除或补写采集回执。")
                    if (("spc" in metadata or "jcamp" in metadata or "series" in metadata.get("opus", {}))
                            and old.get("mapping") != metadata.get("mapping")):
                        continue
                    if old.get("opus", {}).get("id") == metadata.get("opus", {}).get("id"):
                        if "profile" in instrument_source:
                            prior = old.get("instrument_source", {}).get("profile", {})
                            if any(prior.get(k) != instrument_source["profile"][k] for k in ("id", "revision")):
                                raise ValueError("此谱已按其他档案或无档案方式保存，不能覆盖其原始来源。")
                        if (analysis.effective_mapping(old) != analysis.effective_mapping(metadata)
                                or conditions and old.get("conditions") != conditions):
                            raise ValueError("此原件已归档，条件或映射不同，请在样品中核对。")
                        return dict(id=existing["id"], name=existing["name"], kind=kind, reused=True)
            db.execute("""INSERT INTO assets VALUES (:id, :project, :name, :kind, :suffix, :sha256,
                          :size, :created, :metadata, :content)
                          ON CONFLICT(project, name, kind, sha256) DO NOTHING""", asset)
            stored = self.require(db.execute(
                "SELECT id, name, kind, metadata FROM assets WHERE project = ? AND name = ? AND kind = ? AND sha256 = ?",
                (project, filename, kind, asset["sha256"])).fetchone(), "数据")

        previous = json.loads(stored.pop("metadata"))
        if jws_reading is not None and previous.get("jws_reading") != jws_reading:
            raise ValueError("已有同名记录的 JWS 重读来源不同。")
        if derivation is not None and previous.get("derivation")!=derivation:
            raise ValueError("同名数据具有不同的来源记录。")
        if conditions and previous.get("conditions") != conditions:
            raise ValueError("同名原件已有不同的测量条件，请使用独立测次文件名。")
        if analysis.effective_mapping(previous) != analysis.effective_mapping(metadata):
            raise ValueError("同名原件已按其他列映射存档，请另存为新文件或使用新样品。")
        if instrument_source:
            stored["reused"] = stored["id"] != asset["id"]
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

    def calculate(self, project, asset_id, operation, options, parent=None, batch=None, *, workflow=None,
                  review_sha256=None, instrument_record=None, quant_group=None):
        asset = self.asset(project, asset_id)
        inputs = [input_record(asset)]
        if (inputs[0].get("derivation") or {}).get("method") == "beam_correction":
            from .beam_records import verify_asset
            verify_asset(self, asset)
        sheet_reference = None
        if isinstance(options, dict) and "sheet_reference" in options:
            if operation not in ("sheet_table", "sheet_plot", "sheet_grid"):
                raise ValueError("该方法不支持跨表重算。")
            if parent or len(options) != 1:
                raise ValueError("跨表重算不能混用父结果或覆盖参数。")
            from .sheet_revisions import resolve
            options, sheet_reference = resolve(self, project, asset, operation, options["sheet_reference"])
        previous = None
        if parent:
            previous = self.result(project, parent)
            derived = ((operation=="vendor_comparison" and previous["operation"] in ("pls", "quantitation")) or
                       (workflow and previous["operation"]=="peaks" and operation=="fit"
                        and workflow["state"]["done"].get(workflow.get("parent_node_id","peaks"),{}).get("id")==parent
                        and workflow["state"].get("peak_review") is not None) or
                       (workflow and operation=="paper_table" and previous["operation"]=="sheet_table"
                        and options.get("sources")==[previous["id"]]) or
                       (operation=="absorption_bands" and previous["operation"]=="absorption") or
                       (operation=="microscopy" and previous["operation"]=="gem") or
                       (operation=="crystallite" and previous["operation"]=="fit") or
                       (operation=="cell_refine" and previous["operation"]=="multiphase") or
                       (operation=="peak_match" and previous["operation"] in ("peaks","fit")) or
                       (previous["operation"]=="fit" and operation=="joint_fit") or
                       (previous["operation"]=="preprocess" and operation in ("peaks","fit")) or
                       {previous["operation"],operation} == {"peaks","baselines"} or
                       (operation == "difference" and
                        previous["operation"] in {"compare", "difference"}))
            if previous["asset"] != asset_id or (previous["operation"] != operation and not derived):
                raise ValueError("父结果与当前文件或方法不匹配。")
        if operation in ("preprocess", "peaks", "fit", "baselines"):
            from_workspace = previous and previous["params"].get("workspace")
            reads_frozen = previous and previous["operation"] == "preprocess" and operation in ("peaks", "fit")
            if ({"workspace", "workspace_method", "range"}.intersection(options or {}) or
                    from_workspace and not reads_frozen):
                raise ValueError("光谱工作区记录带有选区和输入版本，请在工作区恢复并预览后另存。")
        from . import research
        if operation in research.METHODS:
            if (batch or workflow) and operation not in research.TEMPLATES:
                raise ValueError("该操作需要当前样品中的关联数据，请单独复核。")
            params, data = research.prepare(self, project, asset, operation, options, inputs)
            if review_sha256 is not None and review_sha256 != research.digest(operation, inputs, params, data):
                raise ValueError("参数、来源或计算结果与预览不一致，请重新预览。")
        elif operation == "vendor_comparison":
            if (instrument_record is None or not parent or workflow or batch
                    or previous["operation"] not in ("quantitation", "pls")):
                raise ValueError("请从已有定量结果预览并保存厂商对照。")
            params, data, checked = instrument_record
            prior = previous["params"]["provenance"]
            if (params["source_result"] != parent or inputs[0] != checked[0] or checked != prior["inputs"]
                    or params["source_sha256"] != hashlib.sha256(pack(previous["data"]).encode()).hexdigest()):
                raise ValueError("定量来源与预览不符。")
            inputs = checked
        elif operation == "instrument_method":
            if instrument_record is None or parent or workflow or batch:
                raise ValueError("请从仪器方法对话框预览后归档。")
            params, data, checked = instrument_record
            if inputs[0] != checked:
                raise ValueError("原谱信息已变化，请重新预览。")
        elif operation == "series_trend":
            from . import series_trend
            if batch or not review_sha256:
                raise ValueError("请预览并核对序列趋势后保存。")
            if workflow:
                from .workflow_series import verify_pending
                node = verify_pending(workflow)
                if (parent or workflow["project"] != project or workflow["asset"] != asset_id
                        or node["options"] != options or workflow["state"]["trend_review"]["digest"] != review_sha256):
                    raise ValueError("序列趋势复核与当前节点不一致。")
            if parent:
                series_trend.verified(self, project, parent)
            params, data = series_trend.calculate(asset, options, inputs[0])
            if data[operation]["valid"] < 2:
                raise ValueError("至少需要两个有效坐标和指标对才能保存趋势。")
            if series_trend.review(asset, parent, params, data, inputs[0]) != review_sha256:
                raise ValueError("原件、帧选择或窗口参数已改变，请重新预览。")
        elif operation == "beam_correction":
            from .beam_correction import calculate
            from .beam_records import review_digest
            if batch or workflow or not review_sha256:
                raise ValueError("请先预览并确认样品与参考校正。")
            params, data, inputs = calculate(self, asset, options)
            if review_digest(asset, parent, params, data, inputs) != review_sha256:
                raise ValueError("原谱、通道或参数已改变，请重新预览。")
        elif operation=="spectrum_window":
            params, data = self._window_result(asset, options)
        elif operation=="extension":
            from .extensions import calculate
            params,data=calculate(self,asset,options,previous)
        elif operation=="pls":
            from . import pls
            if isinstance(options, dict) and "transfer" in options and (not review_sha256 or parent or workflow or batch):
                raise ValueError("请单独预览并复核 PLS1 重建结果，保存为新模型。")
            params, data, inputs = pls.calculate(self, asset, options, group_prediction=quant_group is not None)
            if "source_result" in params and (not review_sha256 or (parent and parent != params["source_result"])):
                raise ValueError("沿用 PLS1 模型须复核同一来源、当批质控和预测后保存。")
            if review_sha256 is not None:
                token = pls.review_digest(asset, params, data, inputs)
                if quant_group is not None:
                    from .workflow_quantitation import review_key
                    token = review_key(quant_group, token)
                if token != review_sha256:
                    raise ValueError("PLS 原件、方法或预测与预览不符，请重新预览。")
        elif operation=="quantitation":
            from . import quantitation
            params, data, inputs = quantitation.calculate(self, asset, options)
            if "method_result" in params and (not review_sha256 or
                    parent and previous["params"].get("method_result") != params["method_result"]):
                raise ValueError("请从同一仪器方法预览并复核重建偏差和独立质控后保存。")
            if "source_result" in params and (not review_sha256 or (parent and parent != params["source_result"])):
                raise ValueError("沿用模型须从对应来源预览，核对新一批质控与预测后再保存。")
            if review_sha256 is not None:
                token = quantitation.review_digest(asset, params, data, inputs)
                if quant_group is not None:
                    from .workflow_quantitation import review_key
                    token = review_key(quant_group, token)
                if token != review_sha256:
                    raise ValueError("标定原件、来源模型、条件或结果与预览不符，请重新预览。")
        elif operation=="gem_report":
            from .gem_report import calculate
            params,data,inputs=calculate(self,asset,options,previous)
        elif operation=="colorimetry":
            from .colorimetry import calculate
            params,data=calculate(asset,options,db=self)
        elif operation=="absorption_bands":
            from .absorption_bands import calculate
            params,data=calculate(self,asset,previous,options)
        elif operation=="microscopy":
            from .microscopy import calculate
            params,data=calculate(asset,options)
        elif operation=="gsas_profile":
            from .gsas_exchange import calculate
            params,data=calculate(self,asset,options,inputs)
        elif operation in ("width_standard","crystallite"):
            from .line_width import calculate
            params,data=calculate(self,asset,previous,options,inputs,operation)
        elif operation=="cell_refine":
            from .cell_refinement import calculate
            params,data=calculate(self,asset,previous,options,inputs)
        elif operation=="multiphase" and asset["kind"]=="xrd":
            from . import xrd_phases
            if set(options)=={"labels"}:
                params,data=xrd_phases.annotate(self,previous,options,inputs)
            else:
                params,data=xrd_phases.calculate(self,asset,options,inputs)
                if options.get("labels"):
                    xrd_phases.repeat_labels(previous,params,data,inputs)
        elif operation=="section" and asset["kind"]=="structure":
            from .crystal_section import calculate
            params,data=calculate(asset,options)
        elif operation=="lattice" and asset["kind"]=="structure":
            from .lattice import calculate
            params,data=calculate(options,asset)
        elif operation=="peak_match":
            from .peak_library import match
            source=previous
            if previous and previous["operation"]=="peak_match":
                old=previous["params"]
                source=self.result(project,old["source_result"] if "source_result" in old else old["provenance"]["parent"])
                if source["asset"]!=asset_id or source["params"]["provenance"]["output_sha256"]!=old["peak_sha256"]:
                    raise ValueError("源峰表已变化，请重新选择。")
                options=dict(library_id=old["library"]["id"],library_version=old["library"]["version"],
                             tolerance=old["tolerance"])
            params, data = match(self,asset,source,options)
            params["source_result"]=source["id"]
        elif operation=="spectral_stats":
            from .spectral_statistics import calculate
            params,data=calculate(self,asset,options,inputs)
        elif operation=="spectral_map" and asset["kind"]=="table":
            from .spectral_map import calculate
            params,data=calculate(asset,options)
        elif operation=="joint_fit":
            from .joint_fit import calculate
            params,data=calculate(self,asset,options,inputs)
            if previous:
                anchor=(previous["id"] if previous["operation"]=="fit" else previous["params"]["sources"][0]["id"])
                if params["sources"][0]["id"]!=anchor:
                    raise ValueError("联合拟合起始记录不符。")
        elif operation=="preprocess":
            from .preprocessing import calculate
            params,data=calculate(asset,options)
        elif operation=="paper_table":
            from .paper_tables import compose
            params,data=compose(self,project,asset,options,inputs)
        elif operation=="sheet_grid" and asset["kind"]=="table":
            from .grid_plots import calculate
            params,data=calculate(asset,options)
        elif operation in ("sheet_plot","sheet_table") and asset["kind"]=="table":
            from .tables import sheet_result
            params, data = sheet_result(asset,operation=="sheet_plot")
        elif operation == "crystal_view" and asset["kind"]=="structure":
            from .crystal_views import compare
            params,data = compare(self,asset,options,inputs,input_record,single=True)
        elif operation == "contrast":
            from .comparison import compare
            params, data = compare(self, asset, options, inputs, input_record)
        elif operation == "gem" and asset["kind"] == "gem":
            from .gemology import observation
            params, data = observation(asset["content"])
        elif operation == "absorption" and asset["kind"] in {"uvvis","ir"}:
            params, data = analysis.spectrum_operation(asset, operation, options, db=self)
        elif operation in {"peaks", "fit", "baselines"} and asset["kind"] in analysis.AXIS:
            if operation=="fit" and workflow and previous and previous["operation"]=="peaks":
                from .workflow_peak_review import fit
                params,data=fit(self,asset,previous,options,workflow)
            elif "preparation" in options or (previous and previous["operation"]=="preprocess"):
                if operation=="baselines":
                    raise ValueError("请在预处理阶段调整背景。")
                from .preprocessing import downstream
                params,data=downstream(asset,operation,options,previous)
            else:
                params, data = analysis.spectrum_operation(asset, operation, options)
            if operation=="fit" and "reviewed_peaks" in options:
                from .workflow_peak_review import replay
                replay(self,asset,previous,options,params)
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
        if quant_group is not None:
            if (operation not in ("quantitation", "pls") or workflow or batch or not review_sha256
                    or not params.get("source_result")):
                raise ValueError("整批定量须从工作流复核已存模型后归档。")
            data["quant_group"] = quant_group
        params["provenance"] = {
            "inputs": inputs, "parent": parent, "method": operation,
            "revision": "desktop-2", "reference_library": None,
            "output_sha256": hashlib.sha256(pack(data).encode("utf-8")).hexdigest(),
        }
        if quant_group is not None:
            params["provenance"]["quant_group"] = quant_group
        if sheet_reference is not None:
            params["provenance"]["sheet_reference"] = sheet_reference
        if operation=="extension" and params["kind"]=="reference":
            params["provenance"]["reference_library"]=dict(id=params["id"],version=params["version"],
                source=params["config"]["source"],digest=params["digest"])
        if operation=="colorimetry":
            params["provenance"]["reference_library"]=params["references"]
        if operation=="gem_report" and params["reference"]:
            params["provenance"]["reference_library"] = {
                k:params["reference"][k] for k in ("id","version","digest")}
        if operation=="peak_match":
            params["provenance"]["reference_library"] = {
                k:params["library"][k] for k in ("id","version","digest")}
        if parent:
            old = previous["params"]
            trace = params["provenance"]
            trace["parent_method"] = previous["operation"]
            trace["parent_version"] = old.get("provenance", {}).get("version")
            trace["changes"] = {k:[old.get(k), params.get(k)]
                                for k in sorted((old.keys() | params.keys()) - {"provenance"})
                                if old.get(k) != params.get(k)}
        if workflow:
            params["provenance"]["workflow"] = dict(run=workflow["id"], template=workflow["template"],
                version=workflow["flow"]["version"], node=workflow.get("node_id",operation), revision=workflow["revision"])
            if workflow.get("condition_review"):
                params["provenance"]["workflow"]["condition_review"] = workflow["condition_review"]
        if batch:
            params["provenance"]["batch"] = batch
            if asset["kind"] in ("raman","ir","uvvis"):
                from .preprocessing import quality
                screen=data.get("screening")
                if not screen:
                    xs,ys,_,_=analysis.selected_series(asset,params)
                    screen=quality(asset,ys,xs=xs)
                flags=screen["flags"]+data.get("warnings",[])
                if operation=="peaks" and not data.get("rows"):
                    flags.append("未检出峰，请复核阈值。")
                params["provenance"]["review"]=list(dict.fromkeys(flags))
        result = {"id": uuid4().hex, "project": project, "asset": asset_id, "operation": operation,
                  "params": pack(params), "data": pack(data),
                  "engine": analysis.legacy._MANUAL_VERSION, "created": now()}
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if batch and batch.get("proof_sha256"):
                from .batch_plans import check_write as check_batch_write
                check_batch_write(self, db, asset, batch)
            if quant_group is not None:
                from .workflow_quantitation import check_write
                check_write(db, project, quant_group, operation, params, data, inputs)
            if operation == "quantitation" and "reconstruction" in data[operation]:
                ref = data[operation]["reconstruction"]
                origin = db.execute("""SELECT data FROM results WHERE project=? AND id=? AND asset=?
                    AND operation='instrument_method'""", (project, ref["method_result"], ref["asset"])).fetchone()
                if not origin or hashlib.sha256(origin["data"].encode()).hexdigest() != ref["output_sha256"]:
                    raise ValueError("重建关联的仪器方法已变化，请重新预览。")
            if operation in ("pls", "quantitation"):
                from .calibration_reuse import check_batch
                check_batch(db, project, operation, params, data, inputs)
            self.insert_result(db, result, params)
            if operation in ("reciprocal_volume", "spectral_volume"):
                from . import research_runs
                research_runs.seal()
            if workflow:
                from .workflows import checkpoint
                checkpoint(db,workflow,result)
            if batch:
                saved=db.execute("""UPDATE analysis_items SET status='done',result=?,error=NULL
                                    WHERE job=? AND asset=? AND status='pending'""",
                                 (result["id"],batch["job"],asset_id))
                if saved.rowcount!=1:
                    raise ValueError("此任务项已由其他窗口处理。")
        return self.unpack_result(result)

    @staticmethod
    def insert_result(db, result, params):
        """Allocate and insert under the caller's transaction, including paired workspace results."""
        params["provenance"]["version"] = 1 + db.execute(
            "SELECT COUNT(*) FROM results WHERE project=? AND asset=? AND operation=?",
            (result["project"], result["asset"], result["operation"])).fetchone()[0]
        from .research import METHODS
        if result["operation"] in METHODS or result["operation"] == "gsas_refine":
            from .research_records import before_insert
            before_insert(db, result, params)
        result["params"] = pack(params)
        db.execute("INSERT INTO results VALUES (:id, :project, :asset, :operation, :params, :data, :engine, :created)", result)

    @staticmethod
    def unpack_result(result):
        from .research import METHODS
        result["params"] = json.loads(result["params"])
        if result["operation"] in METHODS or result["operation"] == "gsas_refine":
            from .research_records import verify_identity
            verify_identity(result, result["params"])
            if hashlib.sha256(result["data"].encode()).hexdigest() != result["params"]["provenance"]["output_sha256"]:
                raise ValueError("科研结果内容与归档摘要不一致，请核对原件与备份。")
        result["data"] = json.loads(result["data"])
        return result

    def result(self, project, result):
        with self.connect() as db:
            row = db.execute("SELECT * FROM results WHERE project = ? AND id = ?", (project, result))
            return self.unpack_result(self.require(row.fetchone(), "结果"))
