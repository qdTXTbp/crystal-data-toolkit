"""The crystal data shared by the live view and structure exports."""

from collections import Counter
from itertools import product
import hashlib
import math

import elements
import structurelib as sl


def color(symbol):
    if symbol in sl.D.COLORS:
        return "#%02x%02x%02x" % sl.element_color(symbol)
    return elements.color_of(symbol)


def view_id(model):
    """Bind picks and exports to the actual ordered sites and periodic contacts."""
    digest = hashlib.sha256()
    digest.update(repr((model.get("source"), model["cell"])).encode("utf-8"))
    for atom in model["atoms"]:
        digest.update(repr((atom.get("element"), atom.get("label"), atom.get("occ"),
                            atom["cart"])).encode("utf-8"))
    for bond in model.get("bonds", ()):
        digest.update(repr((bond["i"], bond["j"], bond.get("shift"), bond.get("image"))).encode("utf-8"))
    return digest.hexdigest()


def check_view(model, query, *, action="测量"):
    if "expected_cif" in query:
        from .core import cif_path
        if query["expected_cif"] != [cif_path()]:
            raise ValueError("当前晶体结构已切换，请重新选择 CIF。")
    # Older clients and the PNG fallback do not send a view identifier.
    if "view" in query and query["view"] != [view_id(model)]:
        raise ValueError(f"当前晶体已更改，请重新载入结构后再{action}。")


def atom_details(model, index):
    if not 0 <= index < len(model["atoms"]):
        raise ValueError("原子序号越界")
    atom = model["atoms"][index]
    return {
        "index": index, "element": atom["element"], "label": atom.get("label", ""),
        "frac": [atom[k] for k in ("fx", "fy", "fz")],
        "occupancy": atom.get("occ", 1.0),
        "source_site": atom.get("source_site"), "symmetry_op": atom.get("symmetry_op"),
        "source_values": atom.get("source_values"),
        "alternatives": atom.get("alts", []),
    }


def view_geometry(model, source):
    base = model["atoms"]
    center = [sum(a["cart"][axis] for a in base) / len(base) for axis in range(3)] if base else [0.] * 3

    def relative(point):
        return [value - offset for value, offset in zip(point, center)]

    atoms = []
    for index, atom in enumerate(base):
        x, y, z = relative(atom["cart"])
        symbol = atom["element"]
        covalent = max(0.2, min(3.2, float(atom.get("r") or 0.4)))
        atoms.append({**atom_details(model, index), "x": x, "y": y, "z": z,
                      "r": round(.48 * math.sqrt(covalent), 3),
                      "color": color(symbol), "moment": atom.get("moment")})

    bonds = [{"i": b["i"], "j": b["j"], "d": b["d"]} for b in model["bonds"] if not b.get("image")]
    hulls = sl.polyhedra(model)
    images = []
    for item in sl.periodic_neighbours(hulls):
        source_index = item["index"]
        site = atoms[source_index]
        shift = item["shift"]
        x, y, z = relative(item["pos"])
        images.append(dict(index=len(base) + len(images), source_index=source_index,
                           shift=list(shift), x=x, y=y, z=z,
                           frac=[v + d for v, d in zip(site["frac"], shift)]))
    polys = [{"element": p["element"], "centre": p["index"],
              "color": color(p["element"]), "cn": p.get("cn", 0),
              "edge_masks": p["edge_masks"], "faces": [[relative(v) for v in face] for face in p["faces"]]}
             for p in hulls]
    axes = model.get("cell_matrix")
    corners = [relative(sl.to_cart(model["cell"], frac))
               for frac in product((0, 1), repeat=3)]
    counts = Counter(atom["element"] for atom in atoms)
    chemistry = model.get("chemistry") or {}
    elements_in_cell = sorted(counts.keys() | chemistry.keys(),
                              key=lambda key: (-counts[key], key))
    legend = [{"element": symbol, "name": sl.element_name_zh(symbol),
               "count": counts[symbol], "weighted": chemistry.get(symbol, 0.0),
               "color": color(symbol)} for symbol in elements_in_cell]
    mixed = [atom for atom in atoms if atom["alternatives"]]
    summary = sl.structure_summary(model)
    origin = model.get("_powder_source") or {}
    summary["source_formula"] = model.get("source_formula") or origin.get("formula_sum") or ""
    summary["repeats"] = model.get("repeat")
    summary.update(name=model.get("name") or source, chemistry=chemistry,
                   mixed_count=len(mixed),
                   mixed=[{key: a[key] for key in ("index", "label", "element", "frac",
                                                   "occupancy", "alternatives")}
                          for a in mixed[:12]],
                   warnings=model.get("warnings", []))
    return {"atoms": atoms, "bonds": bonds, "polys": polys, "periodic_sites": images, "name": source,
            "view_id": view_id(model),
            "cell": model["cell"], "cell_corners": corners, "cell_axes": axes,
            "legend": legend, "summary": summary}
