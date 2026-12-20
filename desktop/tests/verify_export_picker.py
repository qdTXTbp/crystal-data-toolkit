"""Windows-only opt-in smoke check of the system dialogs on a private desktop.

Run from desktop using python -B tests/verify_export_picker.py. Only controls
owned by the new test process on the verified inactive desktop can be used.
No foreground switching, synthetic keyboard input or user file samples.
"""
import ctypes as c
from ctypes import wintypes as w
import os
from pathlib import Path
import re
import sys
import tempfile
import threading
import time
import uuid

from private_windows import _private_child, api, ROOT


def exercise(label):
    if not re.fullmatch("SaveCheck-[0-9a-f]{32}", label):
        raise RuntimeError("Expected a private test desktop")
    user = c.WinDLL("user32", use_last_error=True)
    desktop = api(user, "GetThreadDesktop", w.HANDLE, w.DWORD)(threading.get_native_id())
    info = api(user, "GetUserObjectInformationW", w.BOOL, w.HANDLE, c.c_int,
               w.LPVOID, w.DWORD, c.POINTER(w.DWORD))
    text, used, active = c.create_unicode_buffer(128), w.DWORD(), w.BOOL()
    if (not info(desktop, 2, text, c.sizeof(text), c.byref(used)) or text.value != label
            or not info(desktop, 6, c.byref(active), c.sizeof(active), c.byref(used)) or active.value):
        raise RuntimeError("Expected an isolated inactive desktop")
    print("PRIVATE DESKTOP VERIFIED", flush=True)
    sys.path.insert(0, str(ROOT))
    from server.export_prompt import Plan, ask

    pid_for = api(user, "GetWindowThreadProcessId", w.DWORD, w.HWND, c.POINTER(w.DWORD))
    find = api(user, "FindWindowW", w.HWND, w.LPCWSTR, w.LPCWSTR)
    child_id = api(user, "GetDlgCtrlID", c.c_int, w.HWND)
    class_name = api(user, "GetClassNameW", c.c_int, w.HWND, w.LPWSTR, c.c_int)
    visible = api(user, "IsWindowVisible", w.BOOL, w.HWND)
    callback = c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    children = api(user, "EnumChildWindows", w.BOOL, w.HWND, callback, w.LPARAM)
    send = api(user, "SendMessageTimeoutW", w.LPARAM, w.HWND, w.UINT, w.WPARAM,
               w.LPARAM, w.UINT, w.UINT, c.POINTER(c.c_size_t))
    post = api(user, "PostMessageW", w.BOOL, w.HWND, w.UINT, w.WPARAM, w.LPARAM)

    def mine(hwnd):
        process = w.DWORD()
        return (hwnd and visible(hwnd) and pid_for(hwnd, c.byref(process))
                and process.value == os.getpid())

    def simulate(title, target, done):
        deadline = time.monotonic()+18
        while not done.wait(.15) and time.monotonic() < deadline:
            hwnd = find("#32770",title)
            if not mine(hwnd):
                continue
            if target is None:
                post(hwnd, 0x10, 0, 0)  # WM_CLOSE
                return
            edits = []

            @callback
            def visit(h, unused):
                buf = c.create_unicode_buffer(64)
                if mine(h) and class_name(h,buf,64) and buf.value == "Edit":
                    edits.append((child_id(h),h))
                return True
            children(hwnd,visit,0)
            if not edits:
                continue
            print("Available test edit control IDs:",[i for i,_ in edits],flush=True)
            preferred = [h for i,h in edits if i in (0x480, 0x47c, 1001)]
            if not preferred and len(edits)!=1:
                post(hwnd,0x10,0,0)
                return
            handle=preferred[0] if preferred else edits[0][1]
            value=c.create_unicode_buffer(str(target))
            result=c.c_size_t()
            if mine(handle) and send(handle,0xC,0,c.addressof(value),2,3000,c.byref(result)):
                time.sleep(.25)
                if mine(hwnd):
                    post(hwnd,0x111,1,0)  # WM_COMMAND / IDOK
                    # A typed folder path navigates into the directory before
                    # the "Select folder" button actually confirms it.
                    if target.is_dir() and not done.wait(1) and mine(hwnd):
                        post(hwnd,0x111,1,0)
                    return
        # The independent watchdog handles a shell dialog that never opens.

    timer=threading.Timer(55,lambda: os._exit(124))
    timer.daemon=True
    timer.start()
    try:
        for plan, title, target in [
            (Plan(False,"晶体.cif"),"另存为",None),
            (Plan(True),"选择导出文件夹",None),
            (Plan(False,"晶体.cif"),"另存为",Path.cwd()/"晶体 核对.cif"),
            (Plan(True),"选择导出文件夹",Path.cwd()),
        ]:
            done=threading.Event()
            thread=threading.Thread(target=simulate,args=(title,target,done),daemon=True)
            thread.start()
            try:
                value=ask(plan)
            finally:
                done.set()
                thread.join(4)
            if value!=target or (target is not None and not plan.folder and target.exists()):
                raise AssertionError("Unexpected selection or unexpected write during selection")
            print("PASS", "folder" if plan.folder else "file",
                  "cancel" if target is None else "choose",flush=True)
        # The production service creates the Tk picker on its HTTP worker.
        # Run that complete path with the repository CIF and a temporary name.
        from http.client import HTTPConnection
        import json
        from server import app
        from server.core import STATE
        STATE.update(cif=str(next((ROOT/"tests"/"cordierite_refs").glob("*1527410.cif"))),
                     edit_model=None)
        server,port=app.serve(0,"only-for-this-test")
        try:
            for selected in (None,Path.cwd()/"实测 含空格.cif"):
                done=threading.Event()
                thread=threading.Thread(target=simulate,args=("另存为",selected,done),daemon=True)
                thread.start()
                conn=HTTPConnection("127.0.0.1",port,timeout=25)
                try:
                    conn.request("GET","/api/structure/export?fmt=cif&save=1&name=edited",
                                 headers={"X-Crystal-Desktop":"only-for-this-test",
                                          "X-Crystal-Export":"choose"})
                    reply=conn.getresponse()
                    result=json.loads(reply.read())
                finally:
                    done.set()
                    thread.join(4)
                    conn.close()
                if selected is None:
                    assert reply.status==409 and result=={"cancelled":"export"}
                    assert not list(Path.cwd().glob("*.cif"))
                else:
                    assert reply.status==200 and result["saved"]==str(selected)
                    assert "_atom_site_fract_z" in selected.read_text(encoding="utf-8")
                assert not Path("导出").exists()
                print("PASS HTTP", "choose" if selected else "cancel",flush=True)
        finally:
            server.shutdown()
            server.server_close()
    finally:
        timer.cancel()


def main():
    if os.name!="nt" or Path.cwd()!=ROOT:
        raise ValueError("Run inside the Windows desktop source folder")
    with tempfile.TemporaryDirectory(dir=ROOT/"flutter_ui"/"build",prefix="save-check-") as tmp:
        root=Path(tmp).resolve()
        label="SaveCheck-"+uuid.uuid4().hex
        env={k:v for k,v in os.environ.items() if not k.upper().startswith("CRYSTAL_")}
        env.update(TEMP=tmp,TMP=tmp,TMPDIR=tmp,CRYSTAL_DATA_ROOT=tmp,PYTHONDONTWRITEBYTECODE="1")
        result=_private_child(label,root,env,[sys.executable,"-B",str(Path(__file__).resolve()),label])
        output=(root/"test.log").read_text(encoding="utf-8")
        print(output)
        if result!=0 or output.count("PASS ")!=6:
            raise SystemExit("Picker smoke failed: %s"%result)


if __name__=="__main__":
    if len(sys.argv)==1:
        main()
    elif (len(sys.argv)==2 and Path.cwd().parent==ROOT/"flutter_ui"/"build"
            and Path.cwd().name.startswith("save-check-")):
        sys.stdout=sys.stderr=Path("test.log").open("x",encoding="utf-8",buffering=1)
        exercise(sys.argv[1])
    else:
        raise SystemExit(2)
