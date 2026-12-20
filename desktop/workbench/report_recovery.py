"""Re-use verified inner ZIPs after interrupted multi-sample report exports.

Only a small append-only index is extra. Offsets refer to ZIP_STORED entries in
the original unfinished output, even if the ZIP central directory was never
written. Never follow a path from that index or trust it as a result record.
"""
from hashlib import sha256
from io import BytesIO
import json
import os
import re
import zlib
from uuid import uuid4
from zipfile import BadZipFile, ZipFile

from core.output import discard_created
from .store import pack

# Change when the generated publication package format or rendering changes.
_VERSION = "workflow-publication-1"


def _digest(value):
    return sha256(pack(value).encode()).hexdigest()


class Resume:
    def __init__(self, store, folder, group, token, *, extra_packages=0):
        limit = len(group["items"]) + extra_packages
        self.folder = folder
        self.scope = _digest([str(store.path.resolve()), group["project"], group["id"]])
        self.key = _digest([_VERSION, self.scope, token])
        self.prefix = ".report-" + self.scope[:24] + "-"
        self.entries = {}
        self.previous = []
        self.owner = self.index_owner = None
        self.used = 0
        self.written = set()
        self.pending = folder / (self.prefix + uuid4().hex + ".partial")
        self.index = self.pending.with_suffix(".index")
        for index in folder.glob(self.prefix + "*.index"):
            if not re.fullmatch(re.escape(self.prefix) + r"[0-9a-f]{32}\.index", index.name):
                continue
            partial = index.with_suffix(".partial")
            if index.is_symlink() or partial.is_symlink():
                continue
            try:
                with index.open("rb") as stream:
                    header = json.loads(stream.readline(256))
                    if not isinstance(header, dict) or header.get("scope") != self.scope:
                        continue
                    # Only retire files that have not changed since the scan.
                    self.previous.append((partial, partial.lstat() if partial.is_file() else None))
                    self.previous.append((index, os.fstat(stream.fileno())))
                    if header.get("key") != self.key or not partial.is_file():
                        continue
                    size = partial.stat().st_size
                    for _ in range(limit):
                        line = stream.readline(512)
                        if not line.endswith(b"\n"):
                            break
                        i, offset, length, identity, digest = json.loads(line)
                        if (type(i) is not int or not 1 <= i <= limit
                                or type(offset) is not int or type(length) is not int
                                or offset < 0 or not 0 < length <= min(1 << 30, size - offset)
                                or not isinstance(identity, str) or not isinstance(digest, str)):
                            break
                        self.entries[i] = (partial, offset, length, identity, digest)
            except (OSError, ValueError, TypeError, RecursionError):
                continue

    def start(self, owner):
        self.owner = owner
        with self.index.open("xb") as stream:
            self.index_owner = os.fstat(stream.fileno())
            stream.write((pack(dict(scope=self.scope, key=self.key)) + "\n").encode())

    def load(self, number, result, identity):
        item = self.entries.get(number)
        if not item:
            return None
        file, offset, length, expected, digest = item
        if identity != expected or file.is_symlink():
            return None
        try:
            with file.open("rb") as stream:
                stream.seek(offset)
                payload = stream.read(length)
            if len(payload) != length or sha256(payload).hexdigest() != digest:
                return None
            # Bind the nested package to the just-verified full archived result.
            record = pack(result).encode()
            with ZipFile(BytesIO(payload)) as archive:
                if (archive.getinfo("record.json").file_size != len(record)
                        or archive.read("record.json") != record
                        or "figure.png" not in archive.namelist()):
                    return None
                if result.get("operation") in ("quantitation", "pls"):
                    if result["operation"] == "pls":
                        from .pls_plot import attachment
                    else:
                        from .quantitation_plot import attachment
                    model = pack(attachment(result)).encode()
                    key = result["operation"] + "-model.json"
                    if archive.getinfo(key).file_size != len(model) or archive.read(key) != model:
                        return None
        except (OSError, BadZipFile, KeyError, ValueError, RuntimeError, EOFError, zlib.error):
            return None
        self.used += 1
        return payload

    def record(self, stream, number, length, identity, digest):
        stream.flush()
        os.fsync(stream.fileno())
        row = [number, stream.tell() - length, length, identity, digest]
        with self.index.open("r+b") as out:
            if not os.path.samestat(self.index_owner, os.fstat(out.fileno())):
                raise ValueError("报告索引已被替换，停止写入。")
            out.seek(0, os.SEEK_END)
            out.write((pack(row) + "\n").encode())
            out.flush()
            os.fsync(out.fileno())

        self.written.add(number)
        # After the last reusable entry was copied and flushed, the old
        # partial is redundant, even if the following render fails again.
        if self.previous and self.written.issuperset(self.entries):
            self._remove(self.previous)
            self.previous.clear()

    def clean(self, *, current_only=False):
        discard_created(self.pending, self.owner)
        discard_created(self.index, self.index_owner)
        if not current_only:
            self._remove(self.previous)

    @staticmethod
    def _remove(files):
        for path, owner in files:
            discard_created(path, owner, complete=True)


def identity(result, sample, style):
    return _digest([result["id"], result["params"], sample, style])
