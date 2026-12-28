"""Third-order Birch–Murnaghan P(V) and joint (K₀, K′) confidence regions.

Fitting is linear in the three coefficients of P / z**(5/2), where
z = (V_ref / V)**(2/3). The design matrix absorbs z**(5/2) so the
least-squares objective remains in original pressure units. The physical
zero-pressure root has positive bulk modulus. No starting guess is needed.
"""
import math

import numpy as np


def pressure(v, v0, k0, kp):
    q = (v0/np.asarray(v, dtype=float))**(2/3)
    return 1.5*k0*q**2.5*(q-1)*(1 + .75*(kp-4)*(q-1))


def derivatives(v, v0, k0, kp):
    """Analytic dP/d(V₀,K₀,K′), dP/dV for fixed volume coordinates."""
    q = (v0/v)**(2/3)
    f = q-1
    c = .75*(kp-4)
    u = 1.5*q**2.5
    q_dp = k0*u*(2.5*f*(1+c*f) + q*(1+2*c*f))
    jac = np.column_stack([(2/3)*q_dp/v0, u*f*(1+c*f), .75*k0*u*f*f])
    return jac, -(2/3)*q_dp/v


def _solve(v, p, sigma):
    vref = float(np.max(v))
    z = (vref/v)**(2/3)
    center = (z.min()+z.max())/2
    half = np.ptp(z)/2
    if half < 1e-9:
        raise ValueError("体积跨度太小，不能区分三阶状态方程参数。")
    t = (z-center)/half
    design = np.column_stack((t**2,t,np.ones_like(t))) * (z**2.5/sigma)[:,None]
    coefs, _, rank, _ = np.linalg.lstsq(design, p/sigma, rcond=1e-12)
    if rank != 3:
        raise ValueError("压力与体积数据不足以确定三个独立参数。")
    a, b, c = coefs
    disc = b*b-4*a*c
    if disc <= 0:
        raise ValueError("三阶拟合没有正体积模量的零压解。请检查分段、误差及单位。")
    slope = math.sqrt(disc)
    # Solve a t² + b t + c = 0 on the increasing branch, avoiding
    # cancellation for nearly second-order data (K′ ≈ 4).
    if b >= 0:
        t0 = -2*c/(b+slope)
    elif a != 0:
        t0 = (slope-b)/(2*a)
    else:
        raise ValueError("拟合体积模量非正，请核对压缩方向。")
    z0 = center+half*t0
    if not np.isfinite(z0) or not 1e-6 < z0 < 1e6:
        raise ValueError("零压体积超出可辨识范围，请检查压力或体积单位。")
    v0 = vref/z0**1.5
    k0 = (2/3)*z0**3.5*slope/half
    kp = 4 + (4/3)*a*z0/(slope*half)
    # K is proportional to 2.5 Q(t) + (t + center/half) Q′(t).
    # It must stay positive over the measured interval and all the way to V₀.
    i, j, k = 4.5*a, 3.5*b+2*a*center/half, 2.5*c+b*center/half
    lo, hi = min(-1., t0), max(1., t0)
    candidates = [lo,hi]
    if i > 0 and lo < -j/(2*i) < hi:
        candidates.append(-j/(2*i))
    if min((i*r+j)*r+k for r in candidates) <= 0 or not 0 < k0 < 1e8:
        raise ValueError("从零压到实测区间出现非正或异常体积模量，请缩小单相拟合范围。")
    return np.array([v0,k0,kp])


def _covariance(jacobian, sigma, variance):
    if variance <= 0:
        return None, None
    scaled = jacobian/sigma[:,None]
    norm = np.linalg.norm(scaled, axis=0)
    if np.any(norm == 0):
        return None, None
    _, singular, vt = np.linalg.svd(scaled/norm, full_matrices=False)
    if singular[-1] <= singular[0]*1e-10:
        return None, None
    transform = (vt.T/singular)/norm[:,None]
    cov = variance*(transform@transform.T)
    if not np.isfinite(cov).all() or np.linalg.eigvalsh(cov)[0] <= 0:
        return None, None
    return cov, float(singular[0]/singular[-1])


def joint(k0, kp, covariance, confidence, dof, absolute):
    """Approximate joint confidence ellipse, marginalizing over fitted V₀.

    For two dimensions the χ² and F quantiles have elementary forms.
    Unlike separate normal error bars this includes the cross covariance.
    """
    if not 0 < confidence < 1 or dof <= 0:
        raise ValueError("联合置信水平或残差自由度无效。")
    if covariance is None:
        return None
    matrix = np.asarray(covariance, dtype=float)
    if (matrix.shape != (3,3) or not np.isfinite(matrix).all()
            or not np.allclose(matrix,matrix.T,rtol=1e-10,atol=1e-15)
            or np.linalg.eigvalsh(matrix)[0] <= 0):
        raise ValueError("协方差矩阵无效，不能绘制置信椭圆。")
    values, vectors = np.linalg.eigh(matrix[1:,1:])
    if values[0] <= 0:
        raise ValueError("K₀ 与 K′ 的联合协方差退化。")
    chi = -2*math.log1p(-confidence)
    radius2 = chi if absolute else dof*math.expm1(chi/dof)
    lengths = np.sqrt(values[::-1]*radius2)
    phi = math.degrees(math.atan2(vectors[1,1], vectors[0,1])) % 180
    angle = np.linspace(0, 2*math.pi, 241)
    points = np.column_stack([np.cos(angle),np.sin(angle)]) * lengths @ vectors[:,::-1].T
    points[-1] = points[0]
    return dict(center=[k0,kp], radius2=radius2, confidence=confidence,
                distribution="chi2(2)" if absolute else f"2F(2,{dof})",
                semi_axes=lengths.tolist(), angle_deg=phi, points=(points+[k0,kp]).tolist())


def fit(v, p, sigma_p=None, sigma_v=None, *, absolute=False, confidence=.95):
    """Fit one isotherm. Pressure input in GPa, volume input in Å³."""
    v, p = np.asarray(v,float), np.asarray(p,float)
    if (v.ndim!=1 or p.shape!=v.shape or len(v)<4 or len(np.unique(v))<4 or len(np.unique(p))<4):
        raise ValueError("每组至少需要 4 个不同的压力和体积，拟合后须保留残差自由度。")
    if not (np.isfinite(v).all() and np.isfinite(p).all() and np.all(v>0)):
        raise ValueError("压力、体积须有限，且体积为正。")
    if np.cov(v,p)[0,1] >= 0:
        raise ValueError("体积没有随压力升高而减小，请核对列、相变与分段。")
    for sigma in (sigma_p, sigma_v):
        if sigma is not None and (np.shape(sigma)!=v.shape or not np.isfinite(sigma).all()
                                  or np.min(sigma)<=0):
            raise ValueError("压力或体积的标准不确定度须逐行提供且为正。")
    if absolute and sigma_p is None and sigma_v is None:
        raise ValueError("已知绝对误差模式需要压力或体积的标准不确定度。")
    sigma = np.ones_like(p) if sigma_p is None else np.asarray(sigma_p,float)
    # When σV is known, use the effective variance method. Refit at the
    # propagated uncertainty, not at a guessed constant compressibility.
    for iteration in range(1, 51):
        pars = _solve(v,p,sigma)
        jac, dpdv = derivatives(v,*pars)
        if sigma_v is None:
            break
        updated = np.hypot(0 if sigma_p is None else sigma_p, dpdv*sigma_v)
        if not np.isfinite(updated).all() or np.any(updated<=0):
            raise ValueError("传播后的压力不确定度无效，请核对压缩区间。")
        if np.max(np.abs(updated/sigma - 1)) <= 1e-10:
            break
        sigma = updated
    else:
        raise ValueError("体积误差的有效方差迭代未收敛，请核对异常点与权重。")
    predicted = pressure(v,*pars)
    residual = p-predicted
    rss = float(np.sum((residual/sigma)**2))
    dof = len(v)-3
    variance = 1. if absolute else rss/dof
    # Floating-point roundoff on an exact synthetic curve is not evidence for
    # tiny sample uncertainty. Absolute supplied uncertainties remain usable.
    if not absolute and np.max(np.abs(residual)) <= 1e-11*max(1., np.max(np.abs(p))):
        variance = 0.
    cov, condition = _covariance(jac, sigma, variance)
    v0, k0, kp = pars.tolist()
    ellipse = joint(k0,kp,cov,confidence,dof,absolute)
    notes = []
    if len(p)<6:
        notes.append("可用测点偏少，参数外推与置信区间应谨慎解释。")
    if min(p)>0 or max(p)<0:
        notes.append("测量范围不含零压，V₀、K₀ 和 K′ 为外推值。")
    if absolute and rss/dof > 4:
        notes.append(f"约化 χ² = {rss/dof:.3g}，残差明显大于所给误差。请检查误差、异常点或分段。")
    if cov is None:
        deviations, corr = [None]*3, None
        notes.append("残差方差接近零或协方差退化，不报告标准不确定度和置信椭圆。")
    else:
        deviations = np.sqrt(np.diag(cov)).tolist()
        corr = float(cov[1,2]/(deviations[1]*deviations[2]))
        if abs(corr)>.98 or condition > 1e5:
            notes.append("K₀ 与 K′ 高度相关或参数病态，请结合联合区间判断。")
        if np.min(np.asarray(ellipse["points"])[:,0])<=0:
            notes.append("联合区间延伸到非正 K₀，请勿据此做稳定性结论。")
    curve_v = np.linspace(max(v),min(v),301)
    return dict(v0=v0, k0=k0, kp=kp, iterations=iteration, dof=dof, n=len(v),
                residuals=residual.tolist(), predicted=predicted.tolist(), sigma=sigma.tolist(),
                rms=float(np.sqrt(np.mean(residual**2))), weighted_rss=rss,
                reduced_chi2=rss/dof if absolute else None,
                covariance=cov.tolist() if cov is not None else None, condition=condition,
                esd=deviations, correlation=corr, ellipse=ellipse, warnings=notes,
                curve=np.column_stack([pressure(curve_v,*pars),curve_v]).tolist())
