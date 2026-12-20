"""Exercise a real Flutter widget with only an ephemeral local service and synthetic spectrum."""
from hashlib import sha256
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
        dbpath = Path(temp)/"synthetic.db"
        os.environ["CRYSTAL_PROJECT_DB"] = str(dbpath)
        from workbench.store import Projects
        from server.app import serve
        db = Projects(dbpath)
        project = db.create("spectrum wire")["id"]
        source = Path(temp)/"synthetic.csv"
        with source.open("wb") as stream:
            stream.write(b"Shift,A,B\n")
            for hi in range(999999,0,-10000):
                stream.write("".join(f"{x},{11 if x==500000 else 1},{-33 if x==499999 else 3}\n"
                                     for x in range(hi,hi-10000,-1)).encode())
        digest = sha256(source.read_bytes()).hexdigest()
        reference = Path(temp)/"reference.csv"
        with reference.open("wb") as stream:
            stream.write(b"Shift,Ref\n")
            for base in range(0,200000,10000):
                stream.write("".join(f"{100000+4*i}.25,{71 if i==100000 else 6}\n"
                                     for i in range(base,base+10000)).encode())
        reference_digest = sha256(reference.read_bytes()).hexdigest()
        nonce = secrets.token_hex(24)
        server,port = serve(token=nonce)
        try:
            env = dict(os.environ, SPECTRUM_WIRE_TOKEN=nonce,SPECTRUM_WIRE_PORT=str(port),
                       SPECTRUM_WIRE_PROJECT=project,SPECTRUM_WIRE_FILE=str(source),
                       SPECTRUM_WIRE_REFERENCE=str(reference))
            subprocess.run([sys.argv[1],"--no-version-check","test","--no-pub","--reporter","expanded","test/spectrum_wire.dart"],
                           cwd=root/"flutter_ui",env=env,check=True,timeout=120)
            info = db.overview(project)
            assert len(info["assets"])==2 and not info["results"]
            assert sha256(db.asset(project,info["assets"][1]["id"])["content"]).hexdigest()==reference_digest
            assert sha256(db.asset(project,info["assets"][0]["id"])["content"]).hexdigest()==digest
            assert sha256(source.read_bytes()).hexdigest()==digest
        finally:
            server.shutdown()
            server.server_close()


if __name__=="__main__":
    verify()
