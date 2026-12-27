"""Build offline static faces from *local*, pinned Adobe SC variable fonts.

Use Python with fontTools 4.69.1. Do not redistribute modified fonts under
the OFL reserved name. Preserve all encoded glyphs (including non-UI data).
The desktop runtime never downloads fonts or writes to the system font store.
"""
import argparse
import hashlib
from pathlib import Path

SOURCES = {
    "Sans": ("68f866374d8ff04d2103c5b2907f1cab2dbec91ac0fb6ad0b801c6db0c1faa80",
             "fcac737e761ec63dbfbdce11030a1780161920d80315edba9c8beff1c2bac5a2"),
    "Serif": ("04f163fb935acd9c0caa79e535a43d510a724d25e584d36212e494a9f9db64f4",
              "9ff5bb567e1b92c801fc1069e5fbf992ff8efccacb9db94e5959a5b3ba9bb903"),
}
WEIGHTS = {400: "Regular", 600: "SemiBold", 700: "Bold"}


def checked(path, expected):
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
            raise ValueError(f"Unexpected input digest for {path.name}")
    return path


def create(job):
    from fontTools.ttLib import TTFont
    from fontTools.varLib.instancer import instantiateVariableFont

    source, dest, face, weight = job
    kind = WEIGHTS[weight]
    family = "Crystal " + face + " SC"
    full = family + " " + kind
    ps_name = family.replace(" ", "") + "-" + kind
    with TTFont(source, recalcTimestamp=False) as font:
        original = set(font.getBestCmap())
        instantiateVariableFont(font, {"wght": weight}, inplace=True)
        if 'STAT' in font:
            del font['STAT']
        names = font["name"]
        names.names = [n for n in names.names if n.nameID not in
                       (1, 2, 3, 4, 6, 16, 17, 18, 20, 21, 22, 25)]
        for k, value in {
            1: full if weight == 600 else family,
            2: "Bold" if weight == 700 else "Regular",
            3: f"{font['head'].fontRevision:.3f};Crystal;{ps_name}",
            4: full, 6: ps_name, 16: family, 17: kind,
        }.items():
            names.setName(value, k, 3, 1, 0x409)
        font["head"].macStyle = 1 if weight == 700 else 0
        table = font["OS/2"]
        table.usWeightClass = weight
        table.fsSelection = (table.fsSelection & ~0x60) | (32 if weight == 700 else 64)
        target = dest / (ps_name + ".ttf")
        font.save(target)
    with TTFont(target) as face:
        if "fvar" in face or set(face.getBestCmap()) != original or face["OS/2"].usWeightClass != weight:
            raise ValueError(f"Lost characters or incorrect weight in {target}")
    return target.name, len(original), target.stat().st_size


if __name__ == "__main__":
    from concurrent.futures import ProcessPoolExecutor
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    jobs = []
    args.output.mkdir(parents=True, exist_ok=False)
    for face, (digest, ofl_digest) in SOURCES.items():
        source = checked(args.inputs / f"SourceHan{face}SC-VF.ttf", digest)
        license_file = checked(args.inputs / f"LICENSE-{face.lower()}.txt", ofl_digest)
        (args.output / license_file.name).write_bytes(license_file.read_bytes())
        for w in WEIGHTS:
            if face == "Sans" or w != 600:
                jobs.append((source, args.output, face, w))
    with ProcessPoolExecutor(max_workers=3) as pool:
        for result in pool.map(create, jobs):
            print(*result, flush=True)
