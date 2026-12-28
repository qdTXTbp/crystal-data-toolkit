"""Correlated errors in both ratios, with optional fixed intercept.

The fitted line minimizes the squared Mahalanobis distance from each
observation to its own point on the line. Profiling out the latent points
gives the York objective. Angle-space minimization handles either slope sign.
"""
import math

import numpy as np


def tail_probability(chi2, dof):
    """Survival probability for an integer number of degrees of freedom."""
    x = chi2/2
    if x <= 0:
        return 1.
    if not math.isfinite(x):
        return 0.
    a = .5 if dof % 2 else 1.
    initial = math.erfc(math.sqrt(x)) if dof % 2 else math.exp(-x)
    # Recurrence for the regularized upper incomplete gamma. Evaluate the
    # increments in log space so large degrees of freedom do not underflow.
    total = initial + math.fsum(math.exp((a+i)*math.log(x)-x-math.lgamma(a+i+1))
                                for i in range(int(dof/2-a)))
    return min(1.,total)


def _direction(x, y, sx, sy, rho, anchor):
    """Find global minimum over line orientations before reporting a slope."""
    mx = float(np.mean(x)) if anchor is None else 0.
    my = float(np.mean(y)) if anchor is None else anchor
    dx, dy = x-mx, y-my
    nx = max(float(np.max(np.abs(dx))),float(np.median(sx)))
    ny = max(float(np.max(np.abs(dy))),float(np.median(sy)))
    u, v = dx/nx, dy/ny
    xx, yy, xy = (sx/nx)**2, (sy/ny)**2, rho*(sx/nx)*(sy/ny)

    def objective(theta):
        s, c = math.sin(theta), math.cos(theta)
        variance = xx*s*s + yy*c*c - 2*xy*s*c
        w = 1/variance
        normal = v*c-u*s
        residual = normal if anchor is not None else normal-np.average(normal,weights=w)
        dvar = 2*((xx-yy)*s*c+xy*(s*s-c*c))
        first = np.sum(w*residual*(-2*(v*s+u*c)-residual*dvar*w))
        return float(np.sum(w*residual**2)), float(first)

    # Orientations differ by pi. Include a full period plus one endpoint.
    grid = np.linspace(-math.pi/2,math.pi/2,181)
    scores = [objective(q) for q in grid]
    minima = []
    for i, (left,right) in enumerate(zip(scores[:-1],scores[1:],strict=True)):
        if left[1] <= 0 <= right[1]:
            lo, hi = grid[i], grid[i+1]
            for _ in range(55):
                mid = (lo+hi)*.5
                if objective(mid)[1] < 0:
                    lo = mid
                else:
                    hi = mid
                if hi-lo < 2e-16:
                    break
            ang = (lo+hi)*.5
            minima.append((objective(ang)[0],ang))
    if not minima:
        raise ValueError("无法找到稳定的回归方向，请检查比值、误差与相关系数。")
    score,theta = min(minima)
    if any(abs(math.sin(t-theta))>1e-7 and val-score<=1e-8*max(1.,score) for val,t in minima):
        raise ValueError("存在同样可行的多个回归方向，不给出唯一年龄。")
    if abs(math.cos(theta)) < 1e-8:
        raise ValueError("拟合线趋于竖直，无法得到有限的等时线斜率。")
    return math.tan(theta)*ny/nx


def fit(x,y,sx,sy,rho,*,anchor=None,sigma_anchor=0.,inflate=False):
    arrays = [np.asarray(q,dtype=float) for q in (x,y,sx,sy,rho)]
    x,y,sx,sy,rho = arrays
    if (x.ndim!=1 or len(x)<3 or any(q.shape!=x.shape or not np.isfinite(q).all() for q in arrays)
            or min(sx)<=0 or min(sy)<=0 or max(abs(rho))>=1):
        raise ValueError("至少需要 3 个完整的测点，1σ 须为正且 −1 < ρ < 1。")
    if anchor is None and (np.ptp(x)<=1e-12*max(abs(x)) or np.ptp(x)==0):
        raise ValueError("横轴比值没有有效变化，不能独立估计斜率和截距。")
    if (sigma_anchor<0 or not math.isfinite(sigma_anchor) or
            (anchor is None and sigma_anchor) or (anchor is not None and not math.isfinite(anchor))):
        raise ValueError("请核对约束截距及其标准不确定度。")
    slope = _direction(x,y,sx,sy,rho,anchor)
    cov_xy = rho*sx*sy
    variance = (slope*sx-rho*sy)**2 + sy**2*(1-rho**2)
    w = 1/variance
    intercept = float(np.average(y-slope*x,weights=w)) if anchor is None else anchor
    residual = y-(intercept+slope*x)
    h = slope*sx**2-cov_xy
    adjusted = x+h*w*residual
    chi2 = float(np.sum(w*residual**2))
    dof = len(x)-(2 if anchor is None else 1)
    mswd = chi2/dof
    factor = max(1.,mswd) if inflate else 1.
    # Adjusted x, not observed x, enters the linearized covariance after
    # projecting out the unmeasured true ratios (the York uncertainty).
    if anchor is None:
        xbar = float(np.average(adjusted,weights=w))
        dx = adjusted-xbar
        ss = float(np.dot(w,dx**2))
        if ss<=0 or ss <= 1e-14*np.dot(w,adjusted**2):
            raise ValueError("调整后的测点跨度不足，斜率与截距无法区分。")
        vb = factor/ss
        va, cab = factor/float(w.sum())+vb*xbar*xbar, -vb*xbar
        sensitivity = None
    else:
        ss = float(np.dot(w,adjusted**2))
        if ss <= 0:
            raise ValueError("测点离约束端元过近，无法估计斜率。")
        # Differentiate the slope score at the fixed external intercept.
        # Its common uncertainty affects every point coherently, once.
        k = x + 2*h*w*residual
        curvature = float(np.sum(w*(k*k-sx**2*w*residual**2)))
        if curvature <= 1e-12*ss:
            raise ValueError("约束回归退化，不能传播普通铅初始值的不确定度。")
        sensitivity = -float(np.dot(w,k))/curvature
        va = sigma_anchor**2
        cab = va*sensitivity
        vb = factor/ss+va*sensitivity*sensitivity
    matrix = np.asarray([[va,cab],[cab,vb]], float)
    if not np.isfinite(matrix).all() or vb<=0:
        raise ValueError("计算协方差无效，无法估计年龄误差。")
    return dict(intercept=intercept,slope=slope,covariance=matrix.tolist(),
                sigma_intercept=math.sqrt(va),sigma_slope=math.sqrt(vb),
                slope_anchor_derivative=sensitivity,anchor=anchor,sigma_anchor=sigma_anchor,
                chi2=chi2,mswd=mswd,dof=dof,p=tail_probability(chi2,dof),
                dispersion_factor=factor, n=len(x),adjusted_x=adjusted.tolist(),
                residuals=residual.tolist(),standardized=(residual*np.sqrt(w)).tolist(),
                variance=variance.tolist())


def ellipse(x,y,sx,sy,rho,scale):
    """Contour of a point covariance, at Mahalanobis distance scale."""
    if sx<=0 or sy<=0 or abs(rho)>=1 or scale<=0:
        raise ValueError("误差椭圆要求正的标准不确定度、非退化相关性和正的尺度。")
    angle = np.linspace(0.,2*math.pi,97)
    c, s = np.cos(angle),np.sin(angle)
    points = np.column_stack([x+scale*sx*c, y+scale*sy*(rho*c+math.sqrt(1-rho*rho)*s)])
    points[-1] = points[0]
    return points.tolist()


def prediction(fit,x,scale):
    c = np.asarray(fit["covariance"])
    y = fit["intercept"]+fit["slope"]*x
    delta = scale*np.sqrt(np.maximum(c[0,0]+2*x*c[0,1]+c[1,1]*x**2,0.))
    return np.column_stack((x,y,y-delta,y+delta)).tolist()
