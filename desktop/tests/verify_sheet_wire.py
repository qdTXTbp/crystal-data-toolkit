"""Optional Dart ↔ local Python integration check. Pass Dart as argv[1] and optionally Flutter as argv[2]."""
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile


def verify():
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0,str(root))
    with tempfile.TemporaryDirectory(dir=root/"tests") as temp:
        os.environ["CRYSTAL_DATA_ROOT"] = temp
        dbpath = Path(temp)/"mock.db"
        os.environ["CRYSTAL_PROJECT_DB"] = str(dbpath)
        from workbench.store import Projects
        from server.app import serve
        db = Projects(dbpath)
        project = db.create("wire fixture")["id"]
        raw = ("x,y\n"+"\n".join(f"{i},0" for i in range(100000))).encode()
        asset = db.import_file(project,"synthetic.csv","table",raw)["id"]
        nonce = secrets.token_hex(24)
        server,port = serve(token=nonce)
        try:
            subprocess.run([sys.argv[1],"test/sheet_wire.dart",str(port),project,asset],
                           cwd=root/"flutter_ui",env=dict(os.environ,SHEET_TEST_SESSION=nonce),
                           check=True, timeout=120)
            assert db.asset(project,asset)["content"]==raw
            assert len(db.overview(project)["assets"])==2
            if len(sys.argv)>2:
                from workbench import documents,tables
                env=dict(os.environ,SHEET_TEST_SESSION=nonce,SHEET_TEST_PORT=str(port),
                         SHEET_TEST_PROJECT=project,SHEET_TEST_ASSET=asset)
                subprocess.run([sys.argv[2],"--no-version-check","test","--no-pub","--reporter","expanded","test/sheet_view_wire.dart"],
                               cwd=root/"flutter_ui",env=env,check=True,timeout=180)
                stored=Projects(dbpath)
                position=documents.read(stored,stored.overview(project))["sheetViews"][asset]
                opened=tables.handle(stored,dict(action="open",project=project,asset=asset,paged=True))
                assert opened["revision"]==position["revision"] and position["r"]==100000
                assert stored.asset(project,asset)["content"]==raw
                assert len(stored.overview(project)["assets"])==2
                print("PASS Flutter view, SQLite draft revision, original and version isolation")
        finally:
            server.shutdown()
            server.server_close()


if __name__=="__main__":
    verify()
