"""Windows VISA queries. This helper accepts no device command or DLL path from callers."""
import ctypes as C
import json
from pathlib import Path
import re
import sys


def canonical(value):
    """Limit addresses to explicit local message-based resources, never aliases."""
    if isinstance(value, str) and len(value) <= 160 and value.isascii():
        gpib = re.fullmatch(r"GPIB([0-9]{1,2})::([0-9]{1,2})(?:::([0-9]{1,2}))?::INSTR",
                            value, flags=re.I)
        if gpib:
            board, primary, secondary = gpib.groups()
            if max(int(primary), int(secondary or 0)) <= 30:
                addr = f"GPIB{int(board)}::{int(primary)}"
                return addr + (f"::{int(secondary)}" if secondary is not None else "") + "::INSTR"
        usb = re.fullmatch(
            r"USB([0-9]{1,2})::(0x[0-9a-f]{1,4}|[0-9]{1,5})::(0x[0-9a-f]{1,4}|[0-9]{1,5})"
            r"::([a-z0-9_.-]{1,80})(?:::([0-9]{1,3}))?::INSTR", value, flags=re.I)
        if usb:
            board, vid, pid, serial, interface = usb.groups()
            vendor, product = [int(v, 16 if v.lower().startswith("0x") else 10) for v in (vid, pid)]
            index = int(interface or 0)
            if 0 < vendor <= 65535 and product <= 65535 and index <= 255:
                return f"USB{int(board)}::{vendor}::{product}::{serial}::{index}::INSTR"
    raise ValueError("仅支持显式本地 USB 或 GPIB 仪器地址，不接受别名、网络或串口地址。")


def library_path():
    if sys.platform != "win32":
        return None
    buffer = C.create_unicode_buffer(32768)
    size = C.windll.kernel32.GetSystemDirectoryW(buffer, len(buffer))
    if not 0 < size < len(buffer):
        return None
    path = Path(buffer.value) / ("visa64.dll" if C.sizeof(C.c_void_p) == 8 else "visa32.dll")
    return path if path.is_file() else None


def _bind(dll):
    u32, pointer = C.c_uint32, C.POINTER(C.c_uint32)
    signatures = {
        "viOpenDefaultRM": (pointer,),
        "viOpen": (u32, C.c_char_p, u32, u32, pointer),
        "viSetAttribute": (u32, u32, C.c_size_t),
        "viGetAttribute": (u32, u32, C.c_void_p),
        "viWrite": (u32, C.c_char_p, u32, pointer),
        "viRead": (u32, C.c_void_p, u32, pointer),
        "viClose": (u32,),
    }
    for key, signature in signatures.items():
        fn = getattr(dll, key)
        fn.restype = C.c_int32
        fn.argtypes = signature


def _check(code):
    if code & 0xffffffff == 0xBFFF0015:
        raise TimeoutError
    if code != 0:  # No lock downgrade, truncated reply or partial information.
        raise OSError


def _query(dll, device, command):
    if command not in (b"*IDN?\n", b"*STB?\n"):
        raise ValueError
    count = C.c_uint32()
    _check(dll.viWrite(device, command, len(command), C.byref(count)))
    if count.value != len(command):
        raise OSError
    buf = C.create_string_buffer(1024)
    _check(dll.viRead(device, buf, len(buf), C.byref(count)))
    if not 0 < count.value < len(buf):
        raise OSError
    text = buf.raw[:count.value].decode("ascii").strip(" \t\r\n")
    if not text or not text.isprintable():
        raise ValueError
    return text


def read(config):
    resource = canonical(config["resource"])
    identity = [config[k] for k in ("manufacturer", "model", "firmware")]
    if not all(isinstance(s, str) and s and s.isascii() and s.isprintable() and "," not in s
               for s in identity):
        raise ValueError
    path = library_path()
    if not path:
        raise OSError
    # Resolve dependent DLLs only from the Windows system directory.
    dll = C.WinDLL(str(path), winmode=0x00000800)
    _bind(dll)
    manager, device = C.c_uint32(), C.c_uint32()
    _check(dll.viOpenDefaultRM(C.byref(manager)))
    try:
        _check(dll.viOpen(manager, resource.encode("ascii"), 1, 1200, C.byref(device)))
        try:
            _check(dll.viSetAttribute(device, 0x3FFF001A, 1500))
            interface = C.c_uint16()
            _check(dll.viGetAttribute(device, 0x3FFF0171, C.byref(interface)))
            if interface.value != (7 if resource.startswith("USB") else 1):
                raise ValueError
            parts = [s.strip() for s in _query(dll, device, b"*IDN?\n").split(",")]
            if len(parts) != 4 or [parts[0], parts[1], parts[3]] != identity:
                return {"status": "mismatch"}
            reply = _query(dll, device, b"*STB?\n")
            if not re.fullmatch(r"\+?[0-9]{1,3}", reply) or int(reply) > 255:
                raise ValueError
            return {"status": "responded", "byte": int(reply)}
        finally:
            _check(dll.viClose(device))
    finally:
        _check(dll.viClose(manager))


def main():
    try:
        config = json.loads(sys.stdin.buffer.read(4097))
        result = read(config)
    except TimeoutError:
        result = {"status": "timeout"}
    except Exception:
        # Never forward VISA diagnostics, resource strings or raw identification.
        result = {"status": "error"}
    sys.stdout.buffer.write(json.dumps(result).encode("ascii"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
