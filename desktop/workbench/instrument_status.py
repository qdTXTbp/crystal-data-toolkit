"""On-demand status observations. No background probe, start, reset or retry."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from . import visa_status_worker
from .store import now


def event(status, message, *, byte=None, observed="", firmware="", digest="", state=""):
    return dict(status=status, message=message, byte=byte, observed=observed, checked=now(),
                firmware=firmware, sha256=digest, state=state)


def _unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("状态快照有重复字段。")
    return dict(pairs)


def snapshot(profile, value):
    from .instrument_inbox import _folder, _read
    if not isinstance(value, str) or not value:
        raise ValueError("请选择 UTF-8 JSON 状态快照。")
    path = Path(value)
    if path.suffix.lower() != ".json" or ":" in path.name:
        raise ValueError("仅接受单份 JSON 状态快照。")
    file = _folder(str(path.parent)) / path.name
    if file.lstat().st_size > 65536:
        raise ValueError("状态快照不能超过 64 KiB。")
    raw, digest, _ = _read(file)
    if len(raw) > 65536:
        raise ValueError("状态快照不能超过 64 KiB。")
    try:
        data = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique)
    except (ValueError, RecursionError) as exc:
        raise ValueError("请使用无重复键的 UTF-8 JSON 对象。") from exc
    fields = {"schema", "label", "vendor", "model", "firmware", "observed", "state"}
    if (not isinstance(data, dict) or set(data) - {"byte"} != fields
            or not all(isinstance(data[k], str) and len(data[k]) <= 100 for k in fields)
            or data["schema"] != "crystal.status/1" or
            ("byte" in data and (type(data["byte"]) is not int or not 0 <= data["byte"] <= 255))):
        raise ValueError("快照格式应为 crystal.status/1，状态字节可省略或填 0–255 整数。")
    states = dict(idle="空闲", busy="忙碌", fault="故障", offline="离线", unknown="未知")
    if data["state"] not in states:
        raise ValueError("快照状态应为 idle、busy、fault、offline 或 unknown。")
    text = data["observed"]
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
                        r"(?:\.[0-9]{1,6})?(?:Z|[+-][0-9]{2}:[0-5][0-9])", text):
        raise ValueError("快照时间应为含秒和时区的 ISO 8601 时间。")
    try:
        instant = datetime.fromisoformat(text.replace("Z", "+00:00"))
        age = (datetime.now(timezone.utc) - instant).total_seconds()
    except (ValueError, OverflowError) as exc:
        raise ValueError("请核对快照时间和时区。") from exc
    if age < 0:
        raise ValueError("快照时间晚于本机时间，请核对时钟。")
    if any(profile[k] != data[k] for k in ("label", "vendor", "model", "firmware")):
        return event("mismatch", "快照标识、厂商、型号或固件与本机登记不一致，未采信状态。",
                     observed=text, digest=digest)
    desc = "外部记录为" + states[data["state"]] + "，仅代表文件记录的时刻。"
    if age > 300:
        desc = "导入时已超过五分钟。" + desc
    return event("stale" if age > 300 else "reported", desc, observed=text, digest=digest,
                 byte=data.get("byte"), firmware=data["firmware"], state=data["state"])


def visa(profile):
    root = Path(__file__).resolve().parents[1]
    command = [sys.executable, "--visa-status-worker"]
    if not getattr(sys, "frozen", False):
        command = [sys.executable, "-I", "-B", "-S", str(Path(visa_status_worker.__file__).resolve())]
    payload = {k: profile[k] for k in ("resource", "manufacturer", "model", "firmware")}
    env = {k: os.environ[k] for k in ("SystemRoot", "WINDIR", "TEMP", "TMP", "ProgramData",
                                      "ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA") if k in os.environ}
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    try:
        proc = subprocess.run(command, input=json.dumps(payload).encode("ascii"), cwd=root, env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=12,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if proc.returncode or len(proc.stdout) > 512:
            raise ValueError
        out = json.loads(proc.stdout)
        if not isinstance(out, dict):
            raise ValueError
    except subprocess.TimeoutExpired:
        out = {"status": "timeout"}
    except (OSError, ValueError, RecursionError):
        out = {"status": "error"}
    if out.get("status") == "timeout":
        return event("timeout", "查询超时，设备状态未知。请在原厂软件中复核，未自动重试。")
    if out.get("status") == "mismatch":
        return event("mismatch", "厂商、型号或固件不符，未发送状态查询。请核对设备。")
    byte = out.get("byte")
    if out.get("status") != "responded" or type(byte) is not int or not 0 <= byte <= 255:
        return event("error", "未完成查询。请检查本机 VISA、设备占用、连接和响应格式。")
    return event("responded", f"身份字段相符，状态字节 {byte}（0x{byte:02X}）。请按该机型手册解释，不表示就绪。",
                 byte=byte, firmware=profile["firmware"], observed=now())
