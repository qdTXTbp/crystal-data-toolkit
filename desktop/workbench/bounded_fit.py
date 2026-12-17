"""Bound-constrained desktop fits. Keep the legacy automatic fit path intact."""
import math
import numpy as np

from .fit_profiles import profile,unit_area,voigt_scales


def needed(shape,constraints):
    return shape in ("voigt","split_gaussian") or any(
        {"area_ratio","bounds","shape"} & p.keys() for p in constraints["initial_peaks"])


def jacobian(func,x,low,high,typical):
    columns=[]
    for j,value in enumerate(x):
        step=typical[j]*2e-6
        a,b=x.copy(),x.copy()
        a[j]=max(low[j],value-step)
        b[j]=min(high[j],value+step)
        columns.append((func(b)-func(a))/(b[j]-a[j]))
    return np.column_stack(columns)


def minimize(func,values,low,high,typical):
    """Scaled damped least squares with active-set projection."""
    x,low,high,typical=map(lambda a:np.asarray(a,dtype=float),(values,low,high,typical))
    if np.any(low>=high) or np.any(x<low) or np.any(x>high):
        raise ValueError("初始参数与约束条件不相容。")
    residual=func(x)
    rss=float(residual@residual)
    if not math.isfinite(rss):
        raise ValueError("初始峰参数量级超出计算范围。")
    lam=.001
    status="iteration_limit"
    for it in range(1,101):
        j=jacobian(func,x,low,high,typical)
        scale=np.linalg.norm(j,axis=0)
        scale[scale==0]=1
        a=j/scale
        g=a.T@residual
        free=~(((x<=low)&(g>0))|((x>=high)&(g<0)))
        if not free.any() or np.max(np.abs(g[free]))<=1e-9*math.sqrt(rss):
            status="stationary"
            break
        normal=a[:,free].T@a[:,free]
        stop=False
        for _ in range(14):
            step=np.zeros_like(x)
            step[free]=np.linalg.solve(normal+lam*np.eye(len(normal)),-g[free])/scale[free]
            trial=np.clip(x+step,low,high)
            r=func(trial)
            cost=float(r@r)
            if cost<rss:
                if np.max(np.abs((trial-x)/typical))<1e-9:
                    status="step_tolerance"
                    stop=True
                elif rss-cost<=1e-11*rss:
                    status="relative_cost"
                    stop=True
                x,residual,rss=trial,r,cost
                lam=max(1e-12,lam/3)
                break
            lam*=8
        else:
            status="stalled"
            break
        if stop:
            break
    j=jacobian(func,x,low,high,typical)
    n,p=j.shape
    scale=np.linalg.norm(j,axis=0)
    cov=None
    if n>p and np.all(scale>0):
        _,s,v=np.linalg.svd(j/scale,full_matrices=False)
        if s[-1]>s[0]*1e-10:
            inverse=(v.T/s)/scale[:,None]
            cov=(inverse@inverse.T)*(rss/(n-p))
    at_limit=np.flatnonzero(np.minimum(x-low,high-x)<=typical*1e-6)
    return x,residual,cov,status,it,at_limit


def auto_seeds(xs,ys,distance,threshold,limit):
    import jws2csv as legacy
    peaks=legacy.find_peaks(xs,ys,distance,thresh_pct=threshold)
    if not peaks:
        raise ValueError("未检出初始峰，请调整阈值或添加初始峰。")
    selected=sorted(peaks,key=lambda p:-p["prominence"])[:limit]
    default=6*np.median(np.diff(xs))
    return [dict(center=float(p["x"]),height=max(1e-12,float(p["y"]-(p.get("base") or 0))),
                 fwhm=float(min(xs[-1]-xs[0],p.get("fwhm") or default)),fixed=False)
            for p in sorted(selected,key=lambda p:p["x"])]


class Model:
    def __init__(self,x,y,seeds,shape,background,settings,lo,hi):
        self.x=x
        self.peaks=[dict(center=s["center"],height=s["height"],fwhm=s["fwhm"],
                         shape=s.get("shape",shape),seed_id=i+1) for i,s in enumerate(seeds)]
        self.keys=[]
        self.values=[]
        self.low=[]
        self.high=[]
        self.typical=[]
        self.links={}
        self.ratios={}
        self.bindings=[]
        spread=max(float(np.ptp(y)),1e-12)
        def add(i,key,value,limits,typical,shared=False):
            ref=(0 if shared else i,key)
            if ref in self.links:
                j=self.links[ref]
                self.low[j]=max(self.low[j],limits[0])
                self.high[j]=min(self.high[j],limits[1])
            else:
                j=len(self.keys)
                self.links[ref]=j
                self.keys.append((i,key))
                self.values.append(value)
                self.low.append(limits[0])
                self.high.append(limits[1])
                self.typical.append(typical)
            self.bindings.append((i,key,j))
        for i,(s,p) in enumerate(zip(seeds,self.peaks)):
            limits=s.get("bounds",{})
            w=s["fwhm"]
            if not s["fixed"]:
                add(i,"center",s["center"],limits.get("center",(lo,hi)),w)
            if "area_ratio" in s:
                self.ratios[i]=s["area_ratio"]
            else:
                add(i,"height",s["height"],limits.get("height",(0.,math.inf)),s["height"])
            add(i,"fwhm",w,limits.get("fwhm",(1e-9,hi-lo)),w,settings["share_width"])
            if p["shape"]=="pseudo_voigt":
                add(i,"eta",.5,(0,1),1.,settings["share_eta"])
            elif p["shape"]=="split_gaussian":
                add(i,"asymmetry",0.,(-.9,.9),1.)
            elif p["shape"]=="voigt":
                add(i,"lorentz_fraction",.5,(.001,.999),1.)
        if background=="exponential":
            # Origin is the first actual sample in the requested interval. Avoid
            # extrapolating to x=0 (often far outside a spectrometer's range).
            self.origin=float(x[0])
            span=float(x[-1]-x[0])
            # Require at least three measured points per initial e-fold.
            rate_limit=1/float(x[2]-x[0])
            if not math.isfinite(span) or span<=0 or not 0<rate_limit<math.inf:
                raise ValueError("采样范围不适合指数衰减背景，请调整横坐标单位。")
            edge=min(25,max(2,len(x)//12))
            amplitude=max(float(np.median(y[:edge])),spread*.01)
            tail=max(float(np.median(y[-edge:])),amplitude*1e-6)
            rate=min(.8*rate_limit,max(.1,math.log(amplitude)-math.log(tail))/span)
            add("bg","amplitude",amplitude,(0.,math.inf),amplitude)
            add("bg","decay",rate,(0.,rate_limit),1/span)
        elif background!="none":
            add("bg","c0",float(np.percentile(y,10)),(-math.inf,math.inf),spread)
        if background=="linear":
            add("bg","c1",0.,(-math.inf,math.inf),spread/(hi-lo))

    def decode(self,theta):
        peaks=[dict(p) for p in self.peaks]
        bg={}
        for i,key,j in self.bindings:
            dest=bg if i=="bg" else peaks[i]
            dest[key]=float(theta[j])
        for i,pk in enumerate(peaks):
            f=unit_area(pk)*pk["fwhm"]
            if i in self.ratios:
                pk["height"]=peaks[0]["area"]*self.ratios[i]/f
            pk["area"]=pk["height"]*f
            if pk["shape"]=="voigt":
                sigma,gamma,_=voigt_scales(pk["lorentz_fraction"])
                pk.update(sigma=sigma*pk["fwhm"],gamma=gamma*pk["fwhm"])
            if pk["shape"]=="split_gaussian":
                pk.update(left_hwhm=pk["fwhm"]*(1-pk["asymmetry"])/2,
                          right_hwhm=pk["fwhm"]*(1+pk["asymmetry"])/2)
        if "decay" in bg:
            bg["origin"]=self.origin
        return peaks,bg

    def __call__(self,theta):
        peaks,bg=self.decode(theta)
        signal=sum(profile(self.x,pk) for pk in peaks)
        if "decay" in bg:
            return signal+bg["amplitude"]*np.exp(-bg["decay"]*(self.x-bg["origin"]))
        return signal+bg.get("c0",0.)+bg.get("c1",0.)*self.x

    def propagated(self,theta,cov):
        peaks,bg=self.decode(theta)
        names=("center","height","fwhm","area")
        def measures(t):
            return np.array([p[k] for p in self.decode(t)[0] for k in names])
        if cov is not None:
            gradient=jacobian(measures,theta,self.low,self.high,self.typical)
            variance=np.sum((gradient@cov)*gradient,axis=1)
        for i,pk in enumerate(peaks):
            for j,k in enumerate(names):
                idx=i*len(names)+j
                pk[k+"_err"]=(math.sqrt(variance[idx]) if cov is not None and
                              variance[idx]>=0 and np.any(gradient[idx]) else None)
        return peaks,bg


def _shoulder(solution):
    """Screen for a structured, positive residual. Do not infer peak count from this alone."""
    fit=solution["result"]
    if (fit["termination"] not in ("stationary","relative_cost","step_tolerance") or
            fit["boundary"] or not fit["covariance_valid"] or fit["n"]<30):
        return False
    r=np.subtract(solution["y"],solution["fit"])
    centered=r-r.mean()
    power=float(centered@centered)
    if power<=0 or float(centered[1:]@centered[:-1])<.5*power:
        return False
    diff=np.diff(r)
    sigma=float(np.median(abs(diff-np.median(diff))))/(math.sqrt(2)*.67448975)
    return float(r.max())>max(4*sigma,1e-7*float(np.ptp(solution["y"])))


def solve(xs,ys,lo,hi,distance,threshold,limit,shape,background,constraints):
    fit=_solve(xs,ys,lo,hi,distance,threshold,limit,shape,background,constraints)
    if background!="exponential" or not _shoulder(fit):
        return fit
    # At most one extra trial on the original, unmodified signal. Keep manual
    # peak lists, ties and the peak-count limit authoritative.
    risk="残差仍有明显连续结构，可能有重叠峰或背景不匹配。请复核初始峰与拟合区间。"
    fit["residual_risk"]=risk
    current=fit["result"]
    if constraints["initial_peaks"] or len(current["peaks"])>=limit:
        return fit
    seeds=[dict(center=p["center"],height=p["height"],fwhm=p["fwhm"],fixed=False)
           for p in current["peaks"]]
    residual=np.subtract(fit["y"],fit["fit"]).tolist()
    try:
        candidates=auto_seeds(fit["xs"],residual,distance,threshold,limit)
    except ValueError:
        return fit
    viable=[p for p in candidates if p["height"]>0 and
            all(abs(p["center"]-s["center"])>=max(distance,1e-9) for s in seeds)]
    if not viable:
        return fit
    extra=max(viable,key=lambda p:p["height"])
    if constraints["share_width"]:
        extra["fwhm"]=seeds[0]["fwhm"]
    proposed=sorted(seeds+[extra],key=lambda p:p["center"])
    try:
        trial=_solve(xs,ys,lo,hi,distance,threshold,limit,shape,background,
                     {**constraints,"initial_peaks":proposed})
    except ValueError:
        return fit
    result=trial["result"]
    if (result["termination"] not in ("stationary","relative_cost","step_tolerance")
            or result["boundary"] or not result["covariance_valid"]
            or result["n"]<=result["p"]+2 or _shoulder(trial)):
        return fit
    ordered=sorted(result["peaks"],key=lambda p:p["center"])
    if any(b["center"]-a["center"]<max(distance,(a["fwhm"]+b["fwhm"])/2)
           for a,b in zip(ordered,ordered[1:])):
        return fit
    # A candidate whose background/peak parameters are weak or nearly
    # indistinguishable must not silently replace the simpler result.
    cov=np.asarray(result["cov"])
    sd=np.sqrt(np.diag(cov))
    if not np.all(sd>0):
        return fit
    corr=cov/sd[:,None]/sd[None,:]
    if np.max(abs(corr-np.eye(len(corr))))>=.99:
        return fit
    for (idx,key),se in zip(result["keys"],sd):
        if key in ("height","fwhm","amplitude","decay"):
            item=result["background"] if idx=="bg" else result["peaks"][idx]
            if item[key]<=1.95996398454*se:
                return fit
    before=math.fsum(v*v for v in residual)
    after=math.fsum((v-w)**2 for v,w in zip(trial["y"],trial["fit"]))
    if after<=0 or before<=after:
        return fit
    n=current["n"]
    gain=n*(math.log(before)-math.log(after))-(result["p"]-current["p"])*math.log(n)
    if gain<=10:
        return fit
    trial["residual_seed"]=dict(center=extra["center"],bic_gain=gain,initial_count=len(seeds))
    return trial


def _solve(xs,ys,lo,hi,distance,threshold,limit,shape,background,constraints):
    idx=[i for i,x in enumerate(xs) if lo<=x<=hi]
    x=[xs[i] for i in idx]
    y=[ys[i] for i in idx]
    seeds=constraints["initial_peaks"] or auto_seeds(x,y,distance,threshold,limit)
    if constraints["share_width"] and not constraints["initial_peaks"]:
        width=float(np.median([p["fwhm"] for p in seeds]))
        for p in seeds:
            p["fwhm"]=width
    x,y=np.asarray(x,dtype=float),np.asarray(y,dtype=float)
    model=Model(x,y,seeds,shape,background,constraints,lo,hi)
    p=len(model.keys)
    if p>=len(x):
        raise ValueError("拟合采样点数必须大于自由参数数目，请精简峰数。")
    with np.errstate(over="raise",divide="raise",invalid="raise"):
        try:
            theta,r,cov,status,it,hits=minimize(lambda v:model(v)-y,model.values,
                                                 model.low,model.high,model.typical)
            peaks,bg=model.propagated(theta,cov)
        except (np.linalg.LinAlgError,FloatingPointError,OverflowError) as e:
            raise ValueError("约束拟合数值不稳定，请调整初始值与参数边界。") from e
    sst=float(np.sum((y-y.mean())**2))
    fit=dict(n=len(x),p=p,r2=1-float(r@r)/sst if sst else 0.,termination=status,
             iterations=it,peaks=peaks,background=bg,keys=model.keys,
             covariance_valid=cov is not None,cov=cov.tolist() if cov is not None else [],
             boundary=[dict(seed=None if model.keys[j][0]=="bg" else model.keys[j][0]+1,
                            parameter=model.keys[j][1],
                            value=float(theta[j])) for j in hits])
    return dict(xs=x.tolist(),y=y.tolist(),fit=model(theta).tolist(),result=fit,
                components=[profile(x,pk).tolist() for pk in peaks])
