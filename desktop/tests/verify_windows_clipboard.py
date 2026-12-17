"""Exercise Flutter Clipboard and independently read Unicode TSV on a new hidden WinSta.

Run from desktop. No reads, writes or backup/restore on WinSta0. The release
test runner lives under tests only. No Office, real projects or network needed.
"""
from contextlib import contextmanager
import csv
import ctypes as c
from ctypes import wintypes as w
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sys
import subprocess
import tempfile
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent))
from private_windows import api, _private_child

ROOT = Path(__file__).resolve().parents[1]
ROWS = ROOT/'tests/windows_clipboard_cases.json'


def require_hidden(user, expected):
    if not re.fullmatch('CDTClip-[0-9a-f]{32}', expected):
        raise ValueError('Not a test station')
    station = api(user, 'GetProcessWindowStation', w.HANDLE)()
    get = api(user, 'GetUserObjectInformationW', w.BOOL, w.HANDLE, c.c_int,
              w.LPVOID, w.DWORD, c.POINTER(w.DWORD))
    name, flags, size = c.create_unicode_buffer(120), (w.DWORD*3)(), w.DWORD()
    if (not station or not get(station, 2, name, c.sizeof(name), c.byref(size))
            or name.value != expected
            or not get(station, 1, flags, c.sizeof(flags), c.byref(size))
            or size.value != 12 or flags[2] & 1):
        raise RuntimeError('Expected private noninteractive window station')


@contextmanager
def private_station():
    user = c.WinDLL('user32', use_last_error=True)
    original = api(user, 'GetProcessWindowStation', w.HANDLE)()
    create = api(user, 'CreateWindowStationW', w.HANDLE, w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID)
    switch = api(user, 'SetProcessWindowStation', w.BOOL, w.HANDLE)
    close = api(user, 'CloseWindowStation', w.BOOL, w.HANDLE)
    name = 'CDTClip-'+uuid.uuid4().hex
    if not original:
        raise c.WinError(c.get_last_error())
    # CWF_CREATE_ONLY rejects existing objects. Never fall back to WinSta0.
    handle = create(name, 1, 0x37f, None)
    if not handle:
        raise c.WinError(c.get_last_error())
    try:
        if not switch(handle):
            raise c.WinError(c.get_last_error())
        try:
            require_hidden(user, name)
            yield name
        finally:
            if not switch(original):
                raise c.WinError(c.get_last_error())
    finally:
        if not close(handle):
            raise c.WinError(c.get_last_error())


def read_unicode(name):
    user = c.WinDLL('user32', use_last_error=True)
    kernel = c.WinDLL('kernel32', use_last_error=True)
    require_hidden(user, name)
    if not api(user, 'OpenClipboard', w.BOOL, w.HWND)(None):
        raise c.WinError(c.get_last_error())
    try:
        handle = api(user, 'GetClipboardData', w.HANDLE, w.UINT)(13)  # CF_UNICODETEXT
        if not handle:
            raise c.WinError(c.get_last_error())
        size = api(kernel, 'GlobalSize', c.c_size_t, w.HANDLE)(handle)
        if not 0 < size <= 32*1024*1024:
            raise ValueError('Unexpected clipboard size')
        data = api(kernel, 'GlobalLock', w.LPVOID, w.HANDLE)(handle)
        if not data:
            raise c.WinError(c.get_last_error())
        try:
            raw = c.string_at(data, size)
        finally:
            api(kernel, 'GlobalUnlock', w.BOOL, w.HANDLE)(handle)
    finally:
        api(user, 'CloseClipboard', w.BOOL)()
    return unicode_text(raw)


def unicode_text(raw):
    # Ignore allocator padding after the first complete UTF-16 terminator.
    end = raw.find(b'\0\0')
    while end >= 0 and end % 2:
        end = raw.find(b'\0\0', end+1)
    if end < 0:
        raise ValueError('Missing UTF-16 termination')
    return raw[:end].decode('utf-16-le')


def validate(text, samples):
    if len(samples) != 8 or not all(len(row)==3 for row in samples):
        raise ValueError('Unexpected fixture')
    reader = csv.reader(io.StringIO(text, newline=''), delimiter='\t', strict=True)
    for index, row in zip(range(100000), reader, strict=True):
        if row != [str(index+1), *samples[index % 8]]:
            raise ValueError(f'Clipboard mismatch at row {index+1}')
    data = text.encode('utf-16-le')
    return dict(rows=100000, columns=4, bytes_utf16=len(data),
                sha256=hashlib.sha256(data).hexdigest())


def run(folder, program):
    system = Path(os.environ['SystemRoot'])
    env = dict(SystemRoot=system, WINDIR=system, PATH=system/'System32', USERPROFILE=folder,
               APPDATA=folder, LOCALAPPDATA=folder, TMP=folder, TEMP=folder,
               CDT_CLIP_ROWS=ROWS, PYTHONUTF8='1')
    with private_station() as name:
        env['CDT_CLIP_STATION'] = name
        for label, cwd, args in [
                ('Writer', program.parent, [str(program)]),
                ('Reader', folder, [sys.executable, '-B', '-I', str(Path(__file__).resolve()), '--reader'])]:
            status = _private_child(label, cwd, env, args, station=name)
            if status != 0:
                raise RuntimeError(f'Private clipboard {label} exited with {status}')
    return json.loads((folder/'receipt.json').read_text('ascii'))


def codec(folder, samples):
    target, source = folder/'output.bin', folder/'input.tsv'
    with source.open('x', encoding='utf8', newline='') as stream:
        writer = csv.writer(stream, delimiter='\t', quoting=csv.QUOTE_ALL, lineterminator='\r\n')
        for i in range(100000):
            writer.writerow([str(i+1), *samples[i % 8]])
    subprocess.run([r'F:\toolchains\flutter\bin\cache\dart-sdk\bin\dart.exe',
                    'test/clipboard_wire.dart', ROWS, target, source],
                   cwd=ROOT/'flutter_ui', check=True, timeout=120)
    return validate(unicode_text(target.read_bytes()), samples)


def main():
    if sys.platform != 'win32':
        raise RuntimeError('Requires Windows')
    if sys.argv[1:] == ['--reader']:
        name = os.environ['CDT_CLIP_STATION']
        samples = json.loads(ROWS.read_text('utf8'))
        result = validate(read_unicode(name), samples)
        with Path('receipt.json').open('x', encoding='ascii') as out:
            json.dump(result, out)
        return
    if sys.argv[1:] == ['--codec'] and Path.cwd() == ROOT:
        with tempfile.TemporaryDirectory(dir=ROOT/'tests', prefix='wire_') as temp:
            result = codec(Path(temp), json.loads(ROWS.read_text('utf8')))
            print('PASS TSV and UTF-16 only, no Windows clipboard', result)
        return
    if sys.argv[1:] or Path.cwd() != ROOT:
        raise RuntimeError('Run from desktop without arguments')
    try:
        with private_station():
            pass
    except PermissionError:
        raise SystemExit('Private window station denied. Native test not run. No clipboard accessed.') from None
    from measure_workspace import build
    with tempfile.TemporaryDirectory(dir=ROOT/'tests', prefix='clip_') as temp:
        folder = Path(temp)
        program, hashes = build(folder, Path(r'F:\toolchains\flutter\bin\flutter.bat'), clipboard=True)
        result = run(folder, program)
        print('PASS isolated Windows clipboard', result, hashes['lib/ui/sheet_clipboard.dart'])


if __name__ == '__main__':
    main()
