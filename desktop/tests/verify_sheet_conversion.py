"""Dart editor conversion rules through a temporary local Python project."""
import hashlib
import os
from pathlib import Path
import secrets
import subprocess
import sys
from tempfile import TemporaryDirectory


def verify(dart):
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    with TemporaryDirectory(dir=root / "tests") as temp:
        path = Path(temp) / "conversion.sqlite3"
        os.environ.update(CRYSTAL_DATA_ROOT=temp, CRYSTAL_PROJECT_DB=str(path))
        from server.app import serve
        from workbench.store import Projects
        from workbench import tables

        db = Projects(path)
        project = db.create("conversion")["id"]
        raw = ("code,date,signal,error,flag,wavelength,double\n"
               "0007,2024/2/29,0.012300000000000000001,3.0e-4,是,500.0,\n"
               "0012,2025.9.8,2.3400,,false,550.00,\n").encode("utf-8")
        aid = db.import_file(project, "synthetic.csv", "table", raw)["id"]
        nonce = secrets.token_hex(24)
        server, port = serve(token=nonce)
        try:
            subprocess.run([dart, "test/sheet_conversion_wire.dart", str(port), project, aid],
                           cwd=root / "flutter_ui", env=dict(os.environ, SHEET_TEST_SESSION=nonce),
                           check=True, timeout=90)
            stored = Projects(path)
            derived, = [item for item in stored.overview(project)["assets"] if item["id"] != aid]
            output = stored.asset(project, derived["id"])
            assert stored.asset(project, aid)["content"] == raw
            params, data = tables.sheet_result(output, False)
            assert params["source_asset"] == aid
            assert params["source_sha256"] == hashlib.sha256(raw).hexdigest()
            assert len(data["rows"]) == 2 and data["sheet_uncertainty"]
            records = tables.original(output, {"sheet": True})
            assert records[1][:6] == ["S-0007", "2024-02-29", "1.2300000000000000001e-2",
                                      "0.00030", "1", "500"]
            assert records[2][:6] == ["S-0012", "2025-09-08", "2.3400e+0", "", "0", "550"]
            assert [float(row[6]) for row in records[1:]] == [1000, 1100]
            print("PASS six conversions, raw CSV digits, uncertainties, formula, draft, SHA-256")
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    verify(sys.argv[1])
