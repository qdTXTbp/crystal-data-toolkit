"""Standalone worker, executed by the trusted GSAS-II interpreter (-I -B).

The parent creates a fresh directory containing only its own numeric request,
canonical CIFs, one XYE and one generated .instprm. Never open a supplied GPX.
Do not import Crystal modules here: the worker runs in a separate environment.
"""
import json
import math
import os
from pathlib import Path
import sys


def _local_only(event, args):
    if event in ("socket.connect", "socket.getaddrinfo", "socket.sendto"):
        raise PermissionError("offline refinement")


def _progress(state):
    Path("step").write_text(str(state), encoding="ascii")


def _op_key(pair):
    matrix, offset = pair
    return (*[int(round(v)) for row in matrix for v in row],
            *[round(float(v) * 1e6) % 1_000_000 for v in offset])


def _check_phase(phase, spec, spc, np):
    gen = phase.data["General"]
    sg = gen["SGData"]
    number = spc.SpaceGroupNumber(sg["SpGrp"])
    if (phase.name != spec["alias"] or len(phase.data["Atoms"]) != spec["sites"]
            or phase.data.get("warnings") or gen.get("Modulated")
            or number < 1 or (spec["number"] and number != spec["number"])):
        raise ValueError("phase identity")
    if spec["ops"]:
        declared = {_op_key(pair) for pair in spec["ops"]}
        official = {_op_key(pair) for pair in spc.AllOps(sg)[2]}
        if declared != official:
            raise ValueError("nonstandard origin or symmetry setting")
    cell = phase.get_cell()
    a, b, c = (cell["length_" + k] for k in "abc")
    u, v, w = (math.cos(math.radians(cell["angle_" + k])) for k in ("alpha", "beta", "gamma"))
    metric = np.array([[a*a,a*b*w,a*c*v],[a*b*w,b*b,b*c*u],[a*c*v,b*c*u,c*c]])
    for matrix, _ in sg["SGOps"]:
        if not np.allclose(matrix.T @ metric @ matrix, metric, atol=1e-6, rtol=1e-5):
            raise ValueError("cell incompatible with symmetry")
    tensors = [i for i, atom in enumerate(phase.data["Atoms"], 1) if atom[9] == "A"]
    if tensors != spec["anisotropic"]:
        raise ValueError("displacement tensor mismatch")


def _step(project, stage, np):
    # Reloaded project objects are new after each call to refine().
    hist = project.histogram(0)
    if stage == "background":
        hist.set_refinements({"Background": True})
    elif stage == "scale":
        # Only phase-specific scales. A free global scale would make the
        # same fit underdetermined. Neither coefficient is a mass fraction.
        for phase in project.phases():
            phase.set_HAP_refinements({"Scale": True})
    elif stage == "cell":
        for phase in project.phases():
            phase.set_refinements({"Cell": True})
    elif stage == "zero":
        hist.set_refinements({"Instrument Parameters": ["Zero"]})
    else:
        raise ValueError("unknown refinement step")
    # The wrapper can reload a GPX after an unsuccessful solve. Never accept
    # the covariance and fit metrics left over from the preceding stage.
    project.data["Covariance"]["data"] = {}
    project.refine()
    cov = project.data["Covariance"]["data"]
    r = cov["Rvals"]
    if r.get("Aborted") or not r.get("Nvars") or r["Nobs"] <= r["Nvars"]:
        raise ValueError("insufficient observations")
    names = list(cov["varyList"])
    if len(names) != int(r["Nvars"]):
        raise ValueError("incomplete solution")
    variables = []
    for key, value, esd in zip(names, cov["variables"], cov["sig"], strict=True):
        variables.append(dict(name=key, value=float(value),
                              esd=float(esd) if esd is not None and esd > 0 else None))
    # Only report a shift ratio if a standard uncertainty is available.
    shifts = cov.get("Lastshft")
    ratios = [] if shifts is None else [abs(float(d)) / p["esd"] for d, p in zip(shifts, variables)
                                       if p["esd"]]
    matrix = np.asarray(cov["covMatrix"])
    if matrix.shape != (len(names), len(names)) or not np.isfinite(matrix).all():
        raise ValueError("invalid covariance")
    singular = bool(r.get("SVD0") or any(p["esd"] is None for p in variables))
    if not singular:
        std = np.array([v["esd"] for v in variables])
        singular = bool(np.linalg.matrix_rank(matrix / np.outer(std, std)) < len(names))
    return dict(stage=stage, rwp=float(r["Rwp"]), gof=float(r["GOF"]), chi2=float(r["chisq"]),
                nobs=int(r["Nobs"]), nvars=len(names), max_shift_esd=max(ratios, default=None),
                converged=bool(r["converged"]) if r.get("converged") is not None else None,
                singular=singular, caution=bool(r.get("msg")), variables=variables,
                frozen=len(project.get_Frozen() or []))


def _phase_result(phase, hist, with_cell):
    cell, esd = phase.get_cell_and_esd() if with_cell else (phase.get_cell(), {})
    scale = phase.data["Histograms"][hist.name]["Scale"]
    return dict(alias=phase.name, index=int(phase.id), scale=float(scale[0]),
                space_group=str(phase.data["General"]["SGData"]["SpGrp"]),
                cell={k: float(v) for k, v in cell.items()},
                cell_esd={k: float(v) if v is not None and v > 0 else None for k, v in esd.items()})


def main(root):
    _progress(0)
    sys.addaudithook(_local_only)
    if os.name == "nt":
        import ctypes
        ctypes.windll.kernel32.SetDllDirectoryW(None)
    sys.path.insert(0, str(root))
    import numpy as np
    from GSASII import GSASIIscriptable as g2, GSASIIspc as spc, git_verinfo
    if Path(g2.__file__).resolve() != (root / "GSASII/GSASIIscriptable.py").resolve():
        raise RuntimeError("unexpected component")
    request = json.loads(Path("request.json").read_text(encoding="ascii"))
    _progress(1)
    project = g2.G2Project(newgpx=str(Path("fit.gpx").resolve()))
    hist = project.add_powder_histogram("data.xye", "crystal.instprm", fmthint="Topas")
    hist.clear_refinements({"Sample Parameters": ["Scale"]})
    hist.set_refinements({"Background": {"type":"chebyschev-1", "refine":False,
                                         "no. coeffs":request["background_terms"],
                                         "coeffs":[0.] * request["background_terms"]}})
    if request["excluded_ranges"]:
        hist.Excluded(request["excluded_ranges"])
    for i, spec in enumerate(request["phases"], 1):
        _progress(10 + i)
        phase = project.add_phase(f"p{i:02d}.cif", phasename=spec["alias"], histograms=[hist],
                                  fmthint="CIF", URL=False, useNet=False)
        _check_phase(phase, spec, spc, np)
        phase.set_HAP_refinements({"Scale": False})
        phase.set_refinements({"Cell": False})
    project.set_Controls("cycles", request["cycles"])
    steps = []
    for i, stage in enumerate(request["stages"]):
        _progress(20 + i)
        steps.append(_step(project, stage, np))
    _progress(30)
    hist = project.histogram(0)
    hist.Export("hkl", ".csv", "reflection list CSV file")
    # Numeric exchange uses the full arrays, not the six-digit display CSV.
    keys = ("X", "Yobs", "Yweight", "Ycalc", "Background", "Q")
    arrays = [hist.getdata(k) for k in keys]
    points = np.column_stack([np.ma.getdata(a) for a in arrays] + [np.ma.getmaskarray(arrays[0])])
    points.astype("<f8", copy=False).tofile("profile.f64")
    info = dict(version=git_verinfo.git_versiontag, revision=git_verinfo.git_version,
                stages=steps, histogram=hist.name,
                phases=[_phase_result(p, hist, "cell" in request["stages"]) for p in project.phases()],
                zero=float(hist.InstrumentParameters["Zero"][1]),
                wavelength=float(hist.InstrumentParameters["Lam"][1]),
                background=[float(v) for v in hist.Background[0][3:]],
                residuals={k: float(v) for k,v in hist.residuals.items()
                           if k in ("R", "Rb", "wR", "wRb", "wRmin") and v is not None
                           and math.isfinite(v)})
    Path("result.json").write_text(json.dumps(info, allow_nan=False), encoding="ascii")
    _progress(31)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(strict=True))
