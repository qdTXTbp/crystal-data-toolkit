"""Opt-in GSAS-II scripting components. No component trust travels with a project."""
from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

from . import components523_manifest as kit
from . import components523_remove as removal
from .components523_fetch import DOWNLOAD_LIMIT, EXPANDED_LIMIT, checkpoint, provision


_PROBE = r"""
import sys, os, struct
def offline(event, args):
    if event in ('socket.connect','socket.getaddrinfo','socket.sendto','subprocess.Popen','os.system'):
        raise PermissionError("Offline component check")
sys.addaudithook(offline)
sys.path.insert(0, sys.argv[1])
import CifFile, numpy, scipy, PIL
from GSASII import GSASIIscriptable as g, GSASIIpwd, GSASIIspc
g.LoadG2fil()
assert struct.calcsize('P') == 8 and callable(g.G2Project)
assert g.GSASIIpath.BinaryPathLoaded and not g.GSASIIpath.BinaryPathFailed
assert any('topas' in reader.formatName.lower() for reader in g.Readers['Pwdr'])
assert any(reader.formatName == 'CIF' for reader in g.Readers['Phase'])
assert not GSASIIspc.SpcGroup('F m -3 m')[0]
assert callable(GSASIIpwd.getPeakProfile)
version = f"{g.GSASIIpath.GetVersionTag()} ({g.GSASIIpath.GetVersionNumber()})"
assert version == sys.argv[2]
print('CRYSTAL_GSAS_OK ' + version)
"""

_CHANGE = threading.Lock()
_SLOT = removal.SLOT
_DIGEST = re.compile(r"[0-9a-f]{64}")
_LAB = "gsas-lab-5f6695f4"
_LAB_PYTHON = "f5159e0f519eae0b277ff5c7a4050932b8ffee5fe9dec8cc30be66563a11a430"
_NOTICE = ("首次安装从 APS、Astral 的 GitHub 仓库及 PyPI 获取固定版本，仅安装本机计算环境。"
           "不上传样品，不改系统 Python、PATH 或文件关联。关联已有安装会运行该目录的解释器及其依赖，"
           "请先核对来源。自检验证运行能力，精修结果仍需专业复核。")


def _supported():
    return sys.platform == "win32" and platform.machine().lower() in ("amd64", "x86_64")


def _filehash(path, cancel=None):
    with path.open("rb") as stream:
        digest = hashlib.sha256()
        while block := stream.read(1024 ** 2):
            checkpoint(cancel)
            digest.update(block)
        return digest.hexdigest()


def _script_hash(file):
    if not file.is_file() or file.stat().st_size > 512 * 1024:
        raise ValueError("GSAS-II 文件缺失或版本不匹配。")
    return hashlib.sha256(file.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def _local(path):
    return (path.is_absolute() and not str(path).startswith(("\\\\", "//"))
            and not path.is_symlink() and path.resolve() == path)


@dataclass(frozen=True)
class _Engine:
    python: Path
    root: Path
    version: str
    id: str
    slot: str

    def describe(self, removable=False):
        managed = bool(self.slot)
        license_url = (kit.LICENSE if self.version == kit.VERSION else
                       "https://github.com/AdvancedPhotonSource/GSAS-II/blob/main/LICENSE")
        detail = ("工作台托管 · Windows x64 · CPython 3.12.16" if managed
                  else "本机已有安装 · 由本机用户或管理员维护")
        return dict(id=self.id, version=self.version, managed=managed, removable=bool(managed and removable),
                    path=str(self.root.parent if managed else self.root), description=detail,
                    license=license_url, license_url=license_url, license_name=kit.GSAS_TERMS)

    def fingerprint(self, cancel=None):
        """A moved or replaced executable or engine requires fresh consent.

        External environments remain the operator's responsibility. Hash the external
        engine and interpreter, not unrelated user files or an entire shared Conda tree.
        For a private kit include the bundled interpreter, native libraries and wheels.
        """
        if self.slot:
            return removal.inventory(self.root.parent, self.id, cancel).fingerprint
        digest = hashlib.sha256(self.id.encode("ascii"))
        digest.update(bytes.fromhex(_filehash(self.python, cancel)))
        trees = [self.root / "GSASII"]
        trees.extend(self.root / k for k in ("GSASII-bin", "bindist") if (self.root / k).is_dir())

        def reject(exc):
            raise exc

        for tree in trees:
            for here, dirs, files in os.walk(tree, onerror=reject):
                checkpoint(cancel)
                dirs.sort()
                here = Path(here)
                if (not _local(here) or any(
                        (here / name).is_symlink() or getattr(here / name, "is_junction", lambda: False)()
                        for name in dirs)):
                    raise ValueError("计算组件目录包含链接，无法确认实际版本。")
                for name in sorted(files):
                    path = here / name
                    if path.is_symlink() or not path.is_file():
                        raise ValueError("计算组件包含链接或特殊文件。")
                    digest.update(path.relative_to(tree.parent).as_posix().encode("utf-8"))
                    digest.update(b"\0")
                    digest.update(bytes.fromhex(_filehash(path, cancel)))
        return digest.hexdigest()


def _engine(python, root, slot="", *, lab=False):
    if (not _local(root) or not _local(python) or not python.is_file()
            or not 1 <= python.stat().st_size <= 32 * 1024 ** 2):
        raise ValueError("未检测到本机 GSAS-II 环境。")
    folder = root / "GSASII"
    if (not _local(folder) or _script_hash(folder / "GSASIIscriptable.py") != kit.SCRIPT_SHA256):
        raise ValueError("此 GSAS-II 脚本版本尚未通过兼容性检查。")
    version = kit.VERSIONS.get(_script_hash(folder / "git_verinfo.py"))
    if not version or (slot and version != kit.VERSION):
        raise ValueError("此 GSAS-II 版本尚未登记。")
    pyhash = _filehash(python)
    if lab and pyhash != _LAB_PYTHON:
        raise ValueError("本机验证解释器已变化。")
    token = "\0".join((str(python), str(root), version, pyhash, slot))
    return _Engine(python, root, version, hashlib.sha256(token.encode("utf-8")).hexdigest(), slot)


def _locations(allow_lab):
    # Never search the current directory, PATH, user projects or any request field.
    for parent in (Path.home(), Path.home() / "AppData/Local", Path(Path.home().anchor)):
        for name in ("g2main", "g2full", "GSAS-II", "G2"):
            base = parent / name
            if not _local(base) or not (base / "python.exe").is_file():
                continue
            for relative in ("", "GSAS-II", "GSASII", "G2", "Lib/site-packages"):
                yield base / "python.exe", base / relative, False
    if allow_lab:
        # Explicit validation mode, available in source and in a candidate under
        # this repository. Still requires selecting the detected ID and consenting.
        executable = sys.executable if getattr(sys, "frozen", False) else __file__
        for parent in Path(executable).resolve().parents:
            if (parent / ".git").is_dir():
                lab = parent / "desktop/flutter_ui/build" / _LAB
                yield lab / "ref/Scripts/python.exe", lab, True
                break


def _probe(engine, private, cancel, timeout=100):
    system = Path(os.environ.get("SystemRoot", r"C:\Windows"))
    with tempfile.TemporaryDirectory(dir=private, prefix="check-") as scratch:
        env = dict.fromkeys(("HOME", "USERPROFILE", "TEMP", "TMP", "LOCALAPPDATA", "APPDATA"), scratch)
        env.update(SystemRoot=str(system), WINDIR=str(system), PATH=str(system / "System32"),
                   MPLBACKEND="Agg", MPLCONFIGDIR=str(Path(scratch) / "mpl"),
                   OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1")
        command = [str(engine.python), "-I", "-B", "-X", "utf8", "-c", _PROBE,
                   str(engine.root), engine.version]
        checkpoint(cancel)
        with tempfile.TemporaryFile(dir=scratch) as out, subprocess.Popen(
                command, cwd=scratch, env=env, stdin=subprocess.DEVNULL,
                stdout=out, stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as proc:
            deadline = time.monotonic() + timeout
            try:
                while proc.poll() is None:
                    checkpoint(cancel)
                    if time.monotonic() > deadline:
                        raise ValueError("GSAS-II 自检超时，请检查本机环境。")
                    time.sleep(.1)
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
            checkpoint(cancel)
            out.seek(max(0, out.tell() - 4096))
            expected = ("CRYSTAL_GSAS_OK " + engine.version).encode("ascii")
            if proc.returncode or expected not in out.read().splitlines():
                raise ValueError("GSAS-II 自检失败。请核对 64 位解释器、计算库及 XYE、CIF 读取器。")


def _empty():
    return dict(schema=1, active=None, previous=None, owned=[], healthy=False)


def _record(data):
    if data is None:
        return None
    if (not isinstance(data, dict) or set(data) != {"id", "fingerprint", "slot"}
            or not all(isinstance(value, str) for value in data.values())
            or not _DIGEST.fullmatch(data["id"]) or not _DIGEST.fullmatch(data["fingerprint"])
            or data["slot"] and not _SLOT.fullmatch(data["slot"])):
        raise ValueError("本机组件记录异常，请重新核对安装来源。")
    return data


def _verified(engine, record, cancel=None):
    if not engine or not record or engine.fingerprint(cancel) != record["fingerprint"]:
        raise ValueError("组件文件已变化，请重新检查来源并关联或安装。")


class ComponentManager:
    """Use a private, machine-local path outside any restored project or archive."""

    def __init__(self, root, *, allow_lab=False):
        self.root = Path(root).absolute()
        self.state = self.root / "gsas.json"
        self.allow_lab = allow_lab is True

    def _read(self):
        if not _local(self.root) or not _local(self.state):
            raise ValueError("组件记录必须存放在本机独立目录。")
        if not self.state.exists():
            return _empty()
        with self.state.open("rb") as stream:
            raw = stream.read(65537)
        try:
            data = json.loads(raw) if len(raw) <= 65536 else None
            if (not isinstance(data, dict) or set(data) != set(_empty()) or data["schema"] != 1
                    or type(data["healthy"]) is not bool or not isinstance(data["owned"], list)
                    or len(data["owned"]) > 64):
                raise ValueError
            for record in data["owned"]:
                if not _record(record) or not record["slot"]:
                    raise ValueError
            if any(len({entry[k] for entry in data["owned"]}) != len(data["owned"]) for k in ("id", "slot")):
                raise ValueError
            for record in (data["active"], data["previous"]):
                if _record(record) and record["slot"] and record not in data["owned"]:
                    raise ValueError
            return data
        except (ValueError, RecursionError, UnicodeError):
            raise ValueError("本机组件记录损坏。请检查组件目录，勿从项目恢复执行权限。") from None

    def _write(self, state):
        stream = tempfile.NamedTemporaryFile(dir=self.root, delete=False)
        temp = Path(stream.name)
        try:
            with stream:
                stream.write(json.dumps(state, sort_keys=True).encode("utf-8"))
                stream.flush()
                os.fsync(stream.fileno())
            temp.replace(self.state)
        finally:
            temp.unlink(missing_ok=True)

    @contextmanager
    def _exclusive(self):
        if not _CHANGE.acquire(blocking=False):
            raise ValueError("另一个组件操作正在运行，请稍后重试。")
        try:
            if not _local(self.root):
                raise ValueError("专业组件只可安装到本机独立目录。")
            self.root.mkdir(parents=True, exist_ok=True)
            lock = self.root / "gsas.lock"
            if not _local(lock):
                raise ValueError("组件锁文件路径异常。")
            with lock.open("a+b") as stream:
                if os.name == "nt":
                    import msvcrt
                    stream.seek(0)
                    try:
                        msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                    except OSError:
                        raise ValueError("其他工作台正在管理组件，请稍后重试。") from None
                yield
        finally:
            _CHANGE.release()

    def _engines(self, state):
        found = {}
        for record in state["owned"]:
            if not _record(record):
                continue
            slot = record["slot"]
            folder = self.root / slot
            try:
                engine = _engine(folder / "python/python.exe", folder / "engine", slot)
            except (OSError, ValueError):
                continue
            if engine.id == record["id"] and removal.owns(folder, engine.id):
                found[engine.id] = engine
        for python, root, lab in _locations(self.allow_lab):
            try:
                engine = _engine(python, root, lab=lab)
            except (OSError, ValueError):
                continue
            found[engine.id] = engine
        return found

    def status(self):
        """Pure detection. No programs, downloads, files or directories are created."""
        state = self._read()
        engines = self._engines(state)
        active = engines.get((state["active"] or {}).get("id"))
        previous = engines.get((state["previous"] or {}).get("id"))
        ready = bool(active and state["healthy"])
        # Offer only structurally eligible inactive slots. The job re-checks the
        # entire tree under the exclusive lock before moving even one file.
        def describe(engine):
            return engine.describe(engine != active and (engine != previous or ready))

        return dict(id="gsas", name="GSAS-II", version=kit.VERSION,
                    available=_supported(), ready=ready, install_root=str(self.root),
                    required_bytes=DOWNLOAD_LIMIT + EXPANDED_LIMIT,
                    active=describe(active) if active else None, linked=bool(state["active"]),
                    previous=describe(previous) if previous else None, can_rollback=bool(previous),
                    candidates=[describe(e) for e in engines.values()],
                    download_bytes=DOWNLOAD_LIMIT, download_is_limit=True,
                    source=kit.SOURCE, license=kit.LICENSE, license_url=kit.LICENSE,
                    license_name=kit.GSAS_TERMS, publisher="Advanced Photon Source",
                    notice=_NOTICE, sources=kit.sources())

    @contextmanager
    def computation(self):
        """Keep the same installation locked until the computation worker exits."""
        with self._exclusive():
            yield self.runtime()

    def runtime(self):
        """Only pass this to the local, trusted GSAS-II worker, never into a response."""
        try:
            state = self._read()
            if not state["active"] or not state["healthy"]:
                raise ValueError("请先安装或关联 GSAS-II 并通过自检。")
            engine = self._engines(state).get(state["active"]["id"])
            _verified(engine, state["active"])
            return dict(python=str(engine.python), root=str(engine.root), version=engine.version)
        except OSError:
            raise ValueError("无法读取本机组件，请重新检查。") from None

    def run(self, action, *, candidate="", confirmed=False, cancel=None, progress=None):
        """Blocking operation for the desktop job queue. Cancel with a threading.Event."""
        if action not in ("install", "link", "check", "rollback", "unlink", "remove"):
            raise ValueError("未知的专业组件操作。")
        if action in ("install", "link", "rollback", "remove") and confirmed is not True:
            raise ValueError("请核对来源、许可和版本，再确认组件操作。")
        if (not isinstance(candidate, str) or
                (not _DIGEST.fullmatch(candidate) if action in ("link", "remove") else candidate != "")):
            raise ValueError("请在本机检测结果中选择组件。")
        if action != "unlink" and not _supported():
            raise ValueError("当前仅支持 Windows x64 的 GSAS-II 组件。")
        if action == "remove" and not self.state.is_file():
            raise ValueError("未检测到可卸载的工作台副本。")
        progress = progress or (lambda percent, message: None)
        checkpoint(cancel)
        try:
            with self._exclusive():
                state = self._read()
                if action == "remove":
                    clean = self._remove(state, candidate, cancel, progress)
                    status = self.status()
                    if not clean:
                        status["cleanup_warning"] = "副本已停用，部分临时文件仍被占用。"
                    return status
                if action == "unlink":
                    state.update(active=None, previous=None, healthy=False)
                    checkpoint(cancel)
                    self._write(state)
                else:
                    self._activate(state, action, candidate, cancel, progress)
                return self.status()
        except InterruptedError:
            raise
        except OSError:
            checkpoint(cancel)
            raise ValueError("组件操作失败，请检查本机目录权限、可用空间及网络。") from None

    def _remove(self, state, candidate, cancel, progress):
        engines = self._engines(state)
        engine = engines.get(candidate)
        record = next((r for r in state["owned"] if r["id"] == candidate), None)
        if not engine or not engine.slot or not record or record["slot"] != engine.slot:
            raise ValueError("只能卸载本工作台检测到的托管副本，外部安装由用户管理。")
        if record == state["active"]:
            raise ValueError("组件正在使用，请先解除关联或切换版本。")
        prior = record == state["previous"]
        if prior:
            if not state["healthy"] or not state["active"]:
                raise ValueError("当前组件尚未通过自检，已保留回退版本。")
            _verified(engines.get(state["active"]["id"]), state["active"], cancel)
        folder = self.root/engine.slot
        progress(5, "核对工作台归属、版本和文件清单")
        plan = removal.inventory(folder, candidate, cancel, before_removal=True)
        if plan.fingerprint != record["fingerprint"]:
            raise ValueError("组件内容已修改或存在额外文件，已保留全部文件。")
        updated = dict(state, owned=[r for r in state["owned"] if r != record],
                       previous=None if prior else state["previous"])
        return removal.retire(self.root, folder, plan, lambda: self._write(updated), cancel, progress)

    def _activate(self, state, action, candidate, cancel, progress):
        engines = self._engines(state)
        old = state["active"]
        expected = None
        slot = None
        saved = False
        testing = None
        try:
            if action == "install":
                # A freshly verified, managed copy is reusable even after unlinking.
                engine = None
                for record in reversed(state["owned"]):
                    existing = engines.get(record["id"])
                    if existing and existing.version == kit.VERSION:
                        if existing.fingerprint(cancel) == record["fingerprint"]:
                            engine = existing
                            expected = record
                            break
                if not engine:
                    if len(state["owned"]) >= 64:
                        raise ValueError("本机组件版本过多，请先清理不再使用的工作台组件。")
                    slot = Path(tempfile.mkdtemp(prefix="gsas-", dir=self.root))
                    provision(slot, cancel, progress)
                    engine = _engine(slot / "python/python.exe", slot / "engine", slot.name)
                    removal.create_receipt(slot, engine.id)
            elif action == "link":
                engine = engines.get(candidate)
                if not engine:
                    raise ValueError("检测结果已变化，请刷新后重新选择。")
                if engine.slot:
                    expected = next(row for row in state["owned"] if row["id"] == candidate)
            else:
                expected = old if action == "check" else state["previous"]
                engine = engines.get((expected or {}).get("id"))
                if not engine:
                    raise ValueError("未找到关联的 GSAS-II 版本，请重新检测或安装。")

            checkpoint(cancel)
            progress(80, "核对解释器和计算库")
            record = dict(id=engine.id, fingerprint=engine.fingerprint(cancel), slot=engine.slot)
            if expected is not None and record != expected:
                raise ValueError("组件文件摘要已变化，请重新检查来源并关联或安装。")
            progress(90, "正在自检晶体对称性与 XYE、CIF 读取器")
            testing = engine.id
            _probe(engine, self.root, cancel)
            checkpoint(cancel)
            progress(98, "核验本机运行环境")
            _verified(engine, record, cancel)
            checkpoint(cancel)
            testing = None
            if slot:
                state["owned"].append(record)
            if old and old["id"] != record["id"]:
                state["previous"] = old
            state.update(active=record, healthy=True)
            self._write(state)
            saved = True
        except InterruptedError:
            raise
        except (OSError, ValueError) as error:
            if old and (action == "check" or testing):
                # An in-place recheck can fail. Do not automatically switch versions,
                # and do not report an existing installation ready until retested.
                same = action == "check" or old["id"] == testing
                previous = state["previous"] if same else old
                if same:
                    state["healthy"] = False
                    self._write(state)
                if previous and previous["id"] != testing:
                    fallback = engines.get(previous["id"])
                    try:
                        progress(99, "正在复验上次使用的版本")
                        _verified(fallback, previous, cancel)
                        _probe(fallback, self.root, cancel)
                        _verified(fallback, previous, cancel)
                    except InterruptedError:
                        raise
                    except (ValueError, OSError):
                        if not same:
                            state["healthy"] = False
                            self._write(state)
                        raise ValueError("组件检查失败，上一版本也未通过复验。请重新安装或关联。") from None
                    detail = "可选择回退。" if same else "原版本保持启用。"
                    reason = str(error) if isinstance(error, ValueError) else "组件切换失败。"
                    raise ValueError(f"{reason} 上一版本复验通过，{detail}") from None
            raise
        finally:
            if not saved and slot and slot.exists():
                # The only recursive cleanup is the unique slot we created this run.
                if _SLOT.fullmatch(slot.name) and slot.parent == self.root and _local(slot):
                    shutil.rmtree(slot)
