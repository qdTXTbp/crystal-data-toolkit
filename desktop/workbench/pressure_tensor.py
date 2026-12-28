"""Instantaneous expansion and compressibility of cells in the IRE frame.

A maps fractional vectors to Cartesian coordinates. Its columns are the
lattice vectors, with X parallel to a*, Z parallel to c and Y = Z × X.
dG/ds = A.T @ (2 D) @ A for the metric G = A.T @ A. The symmetric part
removes the arbitrary rotation accompanying a change of the lattice basis.
"""
import math

import numpy as np

from structurelib import cell_matrix

_COMPONENTS = ("a", "b", "c", "alpha", "beta", "gamma")


def frame(cell):
    values = np.asarray(cell, float)
    if (values.shape != (6,) or not np.isfinite(values).all() or min(values[:3])<=0 or
            min(values[3:])<=0 or max(values[3:])>=180 or 2*max(values[3:])>=sum(values[3:])
            or sum(values[3:])>=360):
        raise ValueError("三条边长与三个角不能构成有效晶胞。")
    vectors = np.asarray(cell_matrix(values))
    if np.linalg.cond(vectors)>1e7:
        raise ValueError("晶胞趋于共面，不能可靠求主轴。")
    _, b, c = vectors
    z = c/np.linalg.norm(c)
    x = np.cross(b,c)
    x /= np.linalg.norm(x)
    y = np.cross(z,x)
    return np.stack((x,y,z)) @ vectors.T


def tensor(cell, rates, mode):
    """Return SI-per-K or per-GPa, with pressure compression taken positive."""
    a = frame(cell)
    lengths = np.asarray(cell[:3],float)
    rates = np.asarray(rates,float)
    if rates.shape != (6,) or not np.isfinite(rates).all():
        raise ValueError("需要六个有限的晶胞参数变化率。")
    dots = rates[:3]
    angles, dangles = np.radians(cell[3:]), np.radians(rates[3:])
    dg = np.diag(2*lengths*dots).astype(float)
    for angle, (i,j) in enumerate(((1,2),(0,2),(0,1))):
        dg[i,j]=dg[j,i]=((dots[i]*lengths[j]+lengths[i]*dots[j])*math.cos(angles[angle])
                         - lengths[i]*lengths[j]*math.sin(angles[angle])*dangles[angle])
    inv = np.linalg.inv(a)
    if mode not in ("thermal","pressure"):
        raise ValueError("请选择热膨胀或压缩性。")
    d = (.5 if mode=="thermal" else -.5) * inv.T @ dg @ inv
    d = (d+d.T)/2
    values, vecs = np.linalg.eigh(d)
    values, vecs = values[::-1], vecs[:,::-1]
    eps = max(float(np.max(np.abs(values)))*1e-5, 1e-13)
    axes = []
    for i, value in enumerate(values):
        tied = any(abs(float(x-value))<=eps for j,x in enumerate(values) if j!=i)
        direction = vecs[:,i].copy()
        # An axis has no intrinsic sign. This convention gives deterministic
        # labels and does not imply an oriented vector or a polar crystal.
        if direction[np.argmax(np.abs(direction))]<0:
            direction *= -1
        frac = inv @ direction
        frac /= np.max(np.abs(frac))
        axes.append(dict(value=float(value), degenerate=tied,
                         direction=None if tied else direction.tolist(),
                         fractional=None if tied else frac.tolist()))
    return dict(mode=mode, matrix=d.tolist(), frame=a.tolist(), axes=axes,
                trace=float(np.trace(d)), unit="K⁻¹" if mode=="thermal" else "GPa⁻¹",
                cell=list(map(float,cell)), rates=list(map(float,rates)))


def series(control, cells, targets, mode, model):
    x, cells = np.asarray(control,float), np.asarray(cells,float)
    if model not in ("linear","quadratic","ab2"):
        raise ValueError("晶胞参数拟合模型无效。")
    powers = {"linear":[1]*6, "quadratic":[2]*6, "ab2":[2,2,1,1,1,1]}[model]
    if (x.ndim!=1 or cells.shape!=(len(x),6) or not np.isfinite(x).all()
            or len(np.unique(x)) < max(powers)+2):
        raise ValueError("线性拟合需要至少 3 个不同测量条件，二次拟合需要至少 4 个。")
    for n, cell in enumerate(cells,1):
        try:
            frame(cell)
        except ValueError as exc:
            raise ValueError(f"所选系列第 {n} 个晶胞无效。{exc}") from exc
    if not targets or not all(min(x)<=value<=max(x) for value in targets):
        raise ValueError("所求温度或压力超出观测区间，不自动外推应变。")
    if len(set(targets)) != len(targets):
        raise ValueError("两次求值的压力必须不同。")
    center, scale = float((x.min()+x.max())/2), float(np.ptp(x)/2)
    t = (x-center)/scale
    coefficients = np.zeros((3,6))
    predicted = np.empty_like(cells)
    for j, degree in enumerate(powers):
        design = np.vander(t, degree+1, increasing=True)
        coeff, _, rank, singular = np.linalg.lstsq(design,cells[:,j],rcond=None)
        if rank < degree+1 or singular[-1] < singular[0]*1e-10:
            raise ValueError(f"{_COMPONENTS[j]} 的温压序列退化，请补充测点。")
        coefficients[:degree+1,j] = coeff
        predicted[:,j] = design @ coeff
    c, b, a = coefficients
    # Each positivity and triangle constraint is itself at most quadratic.
    # Test its interior extremum as well as endpoints. A regular sampling
    # grid could skip a narrow interval where the fitted cell is impossible.
    angular = coefficients[:,3:]
    total = angular.sum(axis=1,keepdims=True)
    constraints = np.column_stack([coefficients,total-2*angular,total])
    critical = {-1., 1.}
    for _,linear,quad in constraints.T:
        if abs(linear) < 2*abs(quad):
            critical.add(float(-linear/(2*quad)))
    for u in critical:
        frame(c + b*u + a*u**2)
    output = []
    for target in targets:
        u = (target-center)/scale
        cell = c + b*u + a*u**2
        rates = (b+2*a*u)/scale
        response = tensor(cell,rates,mode)
        response["target"] = float(target)
        output.append(response)
    return dict(mode=mode, model=model, n=len(x), center=center, scale=scale,
                coefficients=coefficients.tolist(), minimum=float(min(x)), maximum=float(max(x)),
                rms=np.sqrt(np.mean((predicted-cells)**2, axis=0)).tolist(),
                predicted=predicted.tolist(), surfaces=output)
