"""Optional, offline public reference check. Run from desktop with a sample folder."""
from pathlib import Path
import hashlib
import os
import sys
import tempfile

FILES = {
    "test.0000": ("449fd7ebe693e6902b6a9e18aa95724ff3e8e3cd02d577eee3a44a9670736d70",
                  {"b8": 2567, "b9": 2567, "b17": 2573}),
    "background.0": ("1eddaab08784c4c0d3bc78d7bdccb522ebe4cdd7fe1aefbcf5195c89fab2e326",
                     {"b3": 4096}),
    "file.0": ("d500f4f04114a4b9fe3864d903ed4880c4a82e511f5dfe198212b0465b3ccc7c",
               {"b7": 4927, "b8": 4927, "b16": 4933}),
}


def verify(folder, root):
    os.environ.update(CRYSTAL_DATA_ROOT=str(root), CRYSTAL_PROJECT_DB=str(root / "check.sqlite3"))
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from server import routes_desktop as api
    from workbench import analysis, optical_units
    db = api.store()
    project = db.create("OPUS reference")["id"]
    for name, (digest, expected) in FILES.items():
        path = folder / name
        preview = api.project_opus(dict(path=str(path), kind="ir"))
        assert digest == preview["sha256"]
        assert {b["id"]: b["points"] for b in preview["blocks"] if b["available"]} == expected
        ids = set()
        for block, count in expected.items():
            choice = dict(sha256=digest, block=block)
            request = dict(project=project, paths=[str(path)], kind="ir",
                           opus_selections={str(path): choice})
            result = api.project_add(request)
            assert not result["errors"], result["errors"]
            key = result["added"][0]["id"]
            assert key not in ids
            ids.add(key)
            asset = api.store().asset(project, key)
            assert hashlib.sha256(asset["content"]).hexdigest() == digest
            assert asset["mapping"] == {"opus_block": block}
            _, xs, ((label, ys),) = analysis.read_series(asset)
            assert len(xs) == len(ys) == count and xs[0] < xs[-1]
            if analysis.instrument_signal(asset, 0) == "SINGLE BEAM":
                try:
                    optical_units.check_measurement(asset, 0, label, "absorbance", db)
                except ValueError:
                    pass
                else:
                    raise AssertionError("Single beam accepted as absorbance")
            if (name, block) == ("test.0000", "b9"):
                i = min(range(count), key=lambda i: abs(xs[i] - 2303.8694))
                print(f"AB {xs[i]:.6f} {ys[i]:.8f}")
                assert abs(xs[i] - 2303.8694) < 0.001 and abs(ys[i] - 2.72740) <= 2.72740e-5
                result = db.calculate(project, key, "peaks", {})
                trace = db.result(project, result["id"])["params"]["provenance"]["inputs"][0]
                assert trace["opus"]["id"] == block and trace["sha256"] == digest
                settings = trace["opus"]["settings"]
                assert settings["sample"]["NSS"] == settings["reference"]["NSR"] == 32
                assert settings["sample"]["RES"] == 4
                from workbench.app import result_report
                report = result_report(db, project).decode()
                assert "OPUS b9" in report and "NSS 32" in report and "NSR 32" in report
                assert api.project_add(request)["added"][0]["id"] == key
                choice["sha256"] = "0" * 64
                assert not api.project_add(request)["added"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest
        print(name, len(ids), "blocks verified")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir="flutter_ui/build") as tmp:
        verify(Path(sys.argv[1]).resolve(), Path(tmp).resolve())
