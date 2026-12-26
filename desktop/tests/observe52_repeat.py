"""Repeat the three v5.2 Release trials with an unchanged, explicitly pinned driver."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import shutil
import tempfile

from observe52 import BUILD, ROOT, digest, extract, save
import observe52_performance as measurement

RELEASE = Path("probe/build/windows/x64/runner/Release")


def fingerprint(source):
    """Check all three completed trials, original build identity and all runtime files."""
    if (Path.cwd() != ROOT or source.parent != BUILD or source.resolve(strict=True) != source or
            not re.fullmatch(r"observe52-perf-[a-z0-9_]{8}", source.name)):
        raise ValueError("Expected the original isolated observe52 Release directory")
    root = source / RELEASE
    origin = source / "origin.json"
    paths = [origin, *[source / t / "validated.json" for t in ("small","million","feedback")]]
    if (root.resolve(strict=True) != root or
            any(p.resolve(strict=True) != p or not p.is_file() for p in paths)):
        raise ValueError("Unverified or unfinished stage")
    data = json.loads(origin.read_text("utf8"))
    if ("source_service" in data or "repeat_of" in data or data.get("source") != "workspace" or
            data.get("driver") != digest(Path(measurement.__file__))):
        raise ValueError("Expected an original, frozen v5.2 observation from this test driver")
    files = [p for p in root.iterdir() if p.suffix.lower() in (".exe",".dll")]
    files.extend(p for p in (root / "data").rglob("*") if p.is_file())
    if any(p.resolve(strict=True) != p for p in files):
        raise ValueError("Unexpected linked runtime file")
    manifest = {p.relative_to(root).as_posix():digest(p) for p in files}
    if manifest["crystal_ui.exe"] != data["program"] or manifest["data/app.so"] == data["app_so"]:
        raise ValueError("Expected the instrumented application")
    stamp = hashlib.sha256(json.dumps(manifest, sort_keys=True, separators=(",",":")).encode()).hexdigest()
    return data, manifest, digest(origin), stamp


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", required=True, type=Path)
    parser.add_argument("--candidate", required=True, type=Path)
    parser.add_argument("--sums-sha256", required=True)
    parser.add_argument("--origin-sha256", required=True)
    parser.add_argument("--payload-sha256", required=True)
    args = parser.parse_args()
    data, files, origin, stamp = fingerprint(args.stage)
    if (args.sums_sha256 != data["sha256sums"] or args.origin_sha256 != origin or
            args.payload_sha256 != stamp or args.candidate.name != data["candidate"] or
            not args.candidate.name.startswith("candidate-v5.2.0-")):
        raise ValueError("Unverified build manifest, stage or Release payload")
    target = Path(tempfile.mkdtemp(prefix="observe52-perf-repeat-", dir=BUILD))
    print(target, flush=True)
    check = extract(target, args.candidate, args.sums_sha256)
    if any(data[name] != expected for name,expected in check.items()):
        raise ValueError("Package changed between trials")
    for relative, expected in files.items():
        dest = target / RELEASE / relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(args.stage / RELEASE / relative, dest)
        if digest(dest) != expected:
            raise ValueError("Release copy mismatch")
    data.update(repeat_of=args.stage.name, repeated_utc=datetime.now(timezone.utc).isoformat(),
                repeat_driver=digest(Path(__file__)), original_origin=origin, original_payload=stamp)
    save(target / "origin.json", data)
    for trial in ("million", "small", "feedback"):
        measurement.run(target, trial)


if __name__ == "__main__":
    main()
