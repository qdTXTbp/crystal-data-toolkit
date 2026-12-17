"""Generate frozen test vectors using Gemmi only. Never imports the product.

Run with Gemmi 0.7.5 in an isolated environment. Output goes to stdout for
review, never to the expected-data file automatically.
"""
import hashlib
import json
import math
from itertools import product
from pathlib import Path

import gemmi as g

WAVELENGTH = 1.5406
ROOT = Path(__file__).parent


def peaks(crystal, hi):
    """Choose at most three distinct, non-absent lines by calculated |F|."""
    cell = crystal.cell
    sg = crystal.spacegroup.operations()
    engine = g.StructureFactorCalculatorX(cell)
    crystal.change_occupancies_to_crystallographic()
    candidates = []
    for h, k, l in product(range(7), range(-6, 7), range(-6, 7)):
        if (h, k, l) <= (0, 0, 0):
            continue
        hkl = [h, k, l]
        d = cell.calculate_d(hkl)
        if d < WAVELENGTH / 2 or sg.is_systematically_absent(hkl):
            continue
        t = math.degrees(2 * math.asin(WAVELENGTH / (2 * d)))
        if 5.1 < t < hi - .1:
            sf = abs(engine.calculate_sf_from_small_structure(crystal, hkl))
            if sf > 1e-3:
                candidates.append((-round(sf, 6), hkl, d, t))
    chosen = []
    for _, hkl, d, t in sorted(candidates):
        if all(abs(t - line["two_theta"]) > .2 for line in chosen):
            chosen.append(dict(hkl=hkl, d=d, two_theta=t))
        if len(chosen) == 3:
            break
    return chosen


def geometry(crystal):
    cell = crystal.cell
    sites = crystal.get_all_unit_cell_sites()
    base = sites[0].fract.wrap_to_unit()
    origin = cell.orthogonalize(base)
    points = []
    for s in sites:
        for shift in product(range(-2, 3), repeat=3):
            f = s.fract.wrap_to_unit() + g.Fractional(*shift)
            p = cell.orthogonalize(f)
            points.append((p.dist(origin), s.label, list(f), p))
    points.sort(key=lambda row: (round(row[0], 8), row[1], row[2]))
    radius = round(points[1][0] * 1.08, 6)
    # Any omitted translation has at least one fractional component > 2.
    assert radius < 2 * min(cell.calculate_d(hkl) for hkl in
                            ([1, 0, 0], [0, 1, 0], [0, 0, 1]))
    # Choose a compact path of four distinct images with well-defined planes.
    path = [points[0], points[1]]
    for _ in range(2):
        start, end = (row[3] for row in path[-2:])
        eligible = [row for row in points if row not in path and
                    .25 < g.calculate_angle(start, end, row[3]) < math.pi - .25]
        path.append(min(eligible, key=lambda row: round(end.dist(row[3]), 8)))
    a, b, c, d = (row[3] for row in path)
    return dict(sites=len(sites), radius=radius,
                neighbors=sum(0 < row[0] <= radius for row in points),
                picks=[dict(label=row[1], frac=row[2]) for row in path],
                distances=[a.dist(b), b.dist(c), c.dist(d)],
                angles=[math.degrees(g.calculate_angle(*triple)) for triple in [(a,b,c), (b,c,d)]],
                torsion=math.degrees(g.calculate_dihedral(a, b, c, d)))


def record(path):
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    block = g.cif.read_string(raw).sole_block()
    crystal = g.make_small_structure_from_block(block)
    cell = crystal.cell
    sg = crystal.spacegroup
    hi = 25 if sg.number == 2 else 105
    original = block.find_value("_cell_volume")
    return dict(file=path.name, sha256=hashlib.sha256(raw).hexdigest(),
                system=sg.crystal_system_str(), number=sg.number, cell=cell.parameters,
                volume=cell.volume, reported=g.cif.as_number(original) if original else None,
                geometry=geometry(crystal), hi=hi, lines=peaks(crystal, hi))


if __name__ == "__main__":
    if g.__version__ != "0.7.5":
        raise RuntimeError("Reference data pinned to Gemmi 0.7.5")
    data = dict(gemmi=g.__version__, wavelength=WAVELENGTH,
                structures=[record(p) for p in sorted(ROOT.glob("*.cif"))])
    print(json.dumps(data, indent=2, allow_nan=False))
