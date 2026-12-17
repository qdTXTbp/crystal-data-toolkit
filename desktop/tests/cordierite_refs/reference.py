"""Generate independent occupancy and (001) slice totals with Gemmi 0.7.5."""
import hashlib
import json
from collections import defaultdict
from pathlib import Path

import gemmi

HERE = Path(__file__).resolve().parent


def describe(sites):
    totals = defaultdict(float)
    positions = defaultdict(list)
    for site in sites:
        totals[site.element.name] += site.occ
        positions[tuple(round(c, 6) % 1 for c in site.fract)].append(site.occ)
    return dict(chemistry={k: round(v, 8) for k, v in totals.items()},
                sites=len(sites), positions=len(positions),
                mixed=sum(len(v) > 1 for v in positions.values()),
                max_occupancy=round(max(map(sum, positions.values())), 8))


def reference(path):
    data = path.read_bytes().replace(b'\r\n', b'\n')
    doc = gemmi.make_small_structure_from_block(gemmi.cif.read_string(data).sole_block())
    sites = list(doc.get_all_unit_cell_sites())
    layers = sorted({round(s.fract.z % 1, 3) for s in sites})
    slab = [s for s in sites if round(s.fract.z % 1, 3) in layers[:2]]
    return dict(sha256=hashlib.sha256(data).hexdigest(), volume=doc.cell.volume,
                cell=describe(sites), slab_001=describe(slab))


if __name__ == "__main__":
    assert gemmi.__version__ == '0.7.5'
    result = {p.stem.split('_')[-1]: reference(p) for p in HERE.glob('*.cif')}
    (HERE / 'reference.json').write_text(json.dumps(result, indent=2, sort_keys=True) + '\n',
                                         encoding='utf8', newline='\n')
